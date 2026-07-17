import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.base import BaseEstimator, RegressorMixin
# Use HistGradientBoostingRegressor as a robust alternative to LightGBM (which requires libomp)
# It implements the same histogram-based algorithm and supports quantile loss.
from sklearn.ensemble import HistGradientBoostingRegressor

class ChongqingTwoStagePredictor(BaseEstimator, RegressorMixin):
    """
    重庆电力市场两阶段预测器 (v4.0 - Concept Drift Adaptation)：
    1. 状态分类 (XGBoost Classifier)
    2. 分位数回归 (预测目标改为 price - recent_mode 的差值)
    3. 专家规则：动态锚点吸附 (窗口缩短到3天) + 夜间尖峰释放
    """
    
    def __init__(self, clf_params=None, reg_params=None):
        # 默认分类参数
        self.clf_params = clf_params or {
            'objective': 'multi:softmax',
            'num_class': 3,
            'eval_metric': 'mlogloss',
            'learning_rate': 0.05,
            'max_depth': 6,
            'n_estimators': 500,
            'verbosity': 0
        }
        # 默认回归参数 (适用于 HistGradientBoostingRegressor)
        self.reg_params = reg_params or {
            'learning_rate': 0.05,
            'max_iter': 500,
            'max_depth': 6,
            'random_state': 42
        }
        
        # 模型组件
        self.classifier = xgb.XGBClassifier(**self.clf_params)
        
        # 回归器字典：{regime: {'q10': model, 'q50': model, 'q90': model}}
        self.regressors = {}
        
        # 价格锚点 (用于谷段吸附)
        self.price_anchors = []
        
    def _get_regime(self, y):
        """将连续电价离散化为三个状态标签"""
        regimes = np.zeros_like(y, dtype=int)
        regimes[y <= 350] = 0
        regimes[(y > 350) & (y <= 450)] = 1
        regimes[y > 450] = 2
        return regimes

    def fit(self, X, y, sample_weight=None, **kwargs):
        """
        训练流程 (v4):
        1. 训练状态分类器 (输入X, 输出Regime)
        2. 计算 Target Diff = y - recent_3day_mode
        3. 训练分位数回归器 (预测 Target Diff)
        4. 计算动态锚点 (窗口缩短到最近3-5天)
        """
        # 0. 数据检查
        if 'recent_3day_mode' not in X.columns:
            raise ValueError("Feature 'recent_3day_mode' missing! Required for Target Transformation.")
            
        # 1. 训练分类器
        regimes = self._get_regime(y)
        print(f"Training Regime Classifier... Distribution: {np.bincount(regimes)}")
        self.classifier.fit(X, regimes, sample_weight=sample_weight)
        
        # 2. 计算价格锚点 (Dynamic Window: Recent 5 days from training end)
        # 获取训练集中时间最晚的5天数据
        # 假设 X 有 'timestamp' 或我们根据 index 倒推
        # 简单起见，我们取最后 5 * 96 个样本
        n_samples = len(y)
        recent_window = 5 * 96
        start_idx = max(0, n_samples - recent_window)
        
        y_recent = y.iloc[start_idx:] if hasattr(y, 'iloc') else y[start_idx:]
        regimes_recent = regimes[start_idx:]
        
        # 仅针对谷段 Regime 0
        y_valley = y_recent[regimes_recent == 0]
        y_valley_clean = y_valley[y_valley > 50.0]
        
        if len(y_valley_clean) > 0:
            self.price_anchors = pd.Series(y_valley_clean).value_counts().head(3).index.tolist()
            print(f"Identified Dynamic Price Anchors (Last 5 days): {self.price_anchors}")
        else:
            # Fallback to global anchors if recent history is empty (e.g. no valley recently)
            y_valley_global = y[regimes == 0]
            y_valley_global = y_valley_global[y_valley_global > 50.0]
            if len(y_valley_global) > 0:
                self.price_anchors = pd.Series(y_valley_global).value_counts().head(3).index.tolist()
                print(f"Identified Global Price Anchors (Fallback): {self.price_anchors}")
            else:
                self.price_anchors = []
        
        # 3. 目标变换 (Target Transformation)
        # diff = y - baseline
        baseline = X['recent_3day_mode']
        y_diff = y - baseline
        
        # 4. 训练分位数回归器 (预测 y_diff)
        for r_id in [0, 1, 2]:
            mask = regimes == r_id
            X_subset = X[mask]
            y_subset = y_diff[mask] # 注意这里用 y_diff
            w_subset = sample_weight[mask] if sample_weight is not None else None
            
            if len(y_subset) > 10:
                print(f"Training Quantile Regressors for Regime {r_id} (Target=Diff, samples: {len(y_subset)})...")
                self.regressors[r_id] = {}
                
                for q, name in [(0.1, 'q10'), (0.5, 'q50'), (0.9, 'q90')]:
                    model = HistGradientBoostingRegressor(
                        loss='quantile', 
                        quantile=q,
                        **self.reg_params
                    )
                    model.fit(X_subset, y_subset, sample_weight=w_subset)
                    self.regressors[r_id][name] = model
            else:
                print(f"Warning: Not enough samples for regime {r_id}, skipping.")
                self.regressors[r_id] = None
        
        return self

    def predict(self, X, df_context=None):
        """
        预测流程 (v4):
        1. 分类器预判状态
        2. 分位数回归预测 Diff
        3. 还原绝对价格: pred = diff + recent_3day_mode
        4. 专家规则后处理
        """
        if len(X) == 0:
            return np.array([])
            
        if 'recent_3day_mode' not in X.columns:
             # Emergency fallback
             print("Warning: recent_3day_mode missing in X_test. Using 343.0 as default.")
             baseline = 343.0
        else:
             baseline = X['recent_3day_mode']
            
        # 1. 状态预测
        pred_regimes = self.classifier.predict(X)
        
        # 初始化结果数组
        y_pred_diff_main = np.zeros(len(X))
        y_pred_diff_lower = np.zeros(len(X))
        y_pred_diff_upper = np.zeros(len(X))
        
        # 2. 分位数回归预测 (Diff)
        for r_id in [0, 1, 2]:
            mask = pred_regimes == r_id
            if mask.any() and r_id in self.regressors and self.regressors[r_id] is not None:
                models = self.regressors[r_id]
                y_pred_diff_lower[mask] = models['q10'].predict(X[mask])
                y_pred_diff_main[mask]  = models['q50'].predict(X[mask])
                y_pred_diff_upper[mask] = models['q90'].predict(X[mask])
            elif mask.any():
                # Fallback
                y_pred_diff_main[mask] = 0.0 
                y_pred_diff_lower[mask] = -20.0
                y_pred_diff_upper[mask] = 20.0

        # 3. 还原绝对价格
        y_pred_main = y_pred_diff_main + baseline
        y_pred_lower = y_pred_diff_lower + baseline
        y_pred_upper = y_pred_diff_upper + baseline

        # 4. 专家规则后处理
        if df_context is not None:
            y_final = self._apply_expert_rules(y_pred_main, y_pred_upper, pred_regimes, df_context)
            return y_final
        
        return y_pred_main

    def _apply_expert_rules(self, pred_main, pred_upper, pred_regimes, df):
        """
        核心业务干预逻辑 (v2.0)
        """
        # 确保 df 与 pred 长度一致
        if len(df) != len(pred_main):
            print("Warning: Context DF size mismatch, skipping expert rules.")
            return pred_main
            
        res = pred_main.copy()
        
        # 提取时间辅助信息
        if 'timestamp' in df.columns:
            df['hour'] = df['timestamp'].dt.hour
            df['month'] = df['timestamp'].dt.month
        
        # --- Rule A: 价格锚点吸附 (Snap to Anchor) ---
        # 如果预测状态为 0 (谷段)，且 pred_main 落在 [310, 390] 之间 (放宽上限以适应383)
        if self.price_anchors:
            mask_anchor = (pred_regimes == 0) & (res >= 310) & (res <= 390)
            
            if mask_anchor.any():
                values_to_snap = res[mask_anchor]
                anchors = np.array(self.price_anchors)
                
                diffs = np.abs(values_to_snap[:, None] - anchors[None, :])
                closest_idx = np.argmin(diffs, axis=1)
                res[mask_anchor] = anchors[closest_idx]
                
        # --- Rule B: 夜间尖峰释放 (Night Peak Release) ---
        release_mask = np.zeros(len(res), dtype=bool)
        
        if 'is_night_risk' in df.columns and 'net_load_ramp_1h' in df.columns:
            is_night = df['is_night_risk'] == 1
            is_ramp_up = df['net_load_ramp_1h'] > 0
            release_mask = is_night & is_ramp_up
            
            # 释放逻辑：加权平均
            res[release_mask] = 0.4 * pred_main[release_mask] + 0.6 * pred_upper[release_mask]
            
        # --- Rule C: 丰水期压制规则 ---
        # 适应性调整：如果基线已经很高(>400)，压制线也应该相应抬高
        # 但目前先保持 450 硬顶
        is_wet_season = df['month'].isin([6, 7, 8, 9, 10])
        is_peak_hours = (df['hour'] >= 8) & (df['hour'] < 22)
        lag_over_ceiling = df.get('lag_96', pd.Series([0]*len(df))) > 450
        
        wet_mask = is_wet_season & is_peak_hours & (~lag_over_ceiling) & (~release_mask)
        res[wet_mask] = np.clip(res[wet_mask], a_min=None, a_max=450.0)
        
        # --- Rule D: 光伏熔断规则 ---
        if 'solar_fcst' in df.columns:
            max_solar = df['solar_fcst'].max()
            is_solar_peak = (df['hour'] >= 11) & (df['hour'] < 15)
            is_high_output = df['solar_fcst'] > (max_solar * 0.7)
            
            solar_mask = is_solar_peak & is_high_output & (~release_mask)
            # 向 343 (或 recent_mode) 收敛
            # v4: 收敛到 recent_3day_mode 如果存在，否则 343
            if 'recent_3day_mode' in df.columns:
                target = df['recent_3day_mode']
                # 向量化混合
                res[solar_mask] = res[solar_mask] * 0.3 + target[solar_mask] * 0.7
            else:
                res[solar_mask] = res[solar_mask] * 0.3 + 343.0 * 0.7
            
        return res
