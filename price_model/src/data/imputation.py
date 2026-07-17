import pandas as pd
import numpy as np
from datetime import timedelta

class AdvancedImputer:
    """
    高级时序插补器 (v3.0)
    1. 废除 0 值填充，使用 D-7 (上周同日) 映射插补。
    2. 生成 sample_weight，将插补过的样本权重设为 0，防止模型学习虚假目标。
    """
    
    def __init__(self, target_cols=['price', 'load_fcst', 'load', 'actual_pos_res', 'actual_neg_res']):
        self.target_cols = target_cols
        
    def impute_and_mark(self, df: pd.DataFrame, target_date=None) -> pd.DataFrame:
        """
        执行插补并生成权重列 (支持时间衰减权重)
        target_date: 用于计算时间衰减的基准日期 (Predict Day)
        """
        df = df.copy()
        
        # 1. 初始化 sample_weight 为 1.0
        if 'sample_weight' not in df.columns:
            df['sample_weight'] = 1.0
            
        # 确保时间戳排序
        if 'timestamp' not in df.columns:
            raise ValueError("DataFrame must have 'timestamp' column")
        df = df.sort_values('timestamp').reset_index(drop=True)
        
        # 2. 识别缺失或异常值 (0.0)
        mask_needs_impute = pd.Series(False, index=df.index)
        
        for col in self.target_cols:
            if col not in df.columns:
                continue
                
            is_nan = df[col].isnull()
            is_zero = (df[col] == 0.0)
            col_mask = is_nan | is_zero
            mask_needs_impute = mask_needs_impute | col_mask
            
            # 创建 D-7 和 D-14 的 shift 版本
            col_d7 = df[col].shift(672)
            col_d14 = df[col].shift(1344)
            
            # 应用插补
            df.loc[col_mask, col] = col_d7[col_mask]
            
            still_bad = df[col].isnull() | (df[col] == 0.0)
            mask_d14_needed = col_mask & still_bad
            df.loc[mask_d14_needed, col] = col_d14[mask_d14_needed]
            
            df[col] = df[col].interpolate(method='linear', limit_direction='both')
            
        # 3. 应用时间衰减权重 (New in v4)
        # 5月初的数据权重衰减，近期数据权重高
        if target_date is not None:
            # Calculate days difference
            # Ensure target_date is datetime
            if isinstance(target_date, str):
                target_dt = pd.to_datetime(target_date)
            else:
                target_dt = target_date
                
            # Delta in days
            diff_days = (target_dt - df['timestamp']).dt.total_seconds() / (24 * 3600)
            
            # Decay function: w = exp(-alpha * diff_days)
            # We want w=0.5 at 10 days ago -> 0.5 = exp(-alpha * 10) -> alpha = -ln(0.5)/10 ≈ 0.069
            # We want w=0.1 at 30 days ago -> 0.1 = exp(-alpha * 30) -> alpha = -ln(0.1)/30 ≈ 0.076
            # Let's pick alpha = 0.07
            alpha = 0.07
            decay_weights = np.exp(-alpha * diff_days)
            
            # Apply to existing weights (which are 1.0 initially)
            # Clip max weight to 1.0 (for future data if any) and min to 0.0
            decay_weights = np.clip(decay_weights, 0.0, 1.0)
            
            print(f"[AdvancedImputer] Applying time-decay weights (alpha={alpha}).")
            print(f"  Example weights: 1 day ago={np.exp(-alpha*1):.2f}, 10 days ago={np.exp(-alpha*10):.2f}, 30 days ago={np.exp(-alpha*30):.2f}")
            
            df['sample_weight'] = df['sample_weight'] * decay_weights
        
        # 4. 强制设置插补行为 0 权重 (优先级最高)
        df.loc[mask_needs_impute, 'sample_weight'] = 0.0
        
        # 统计插补情况
        n_imputed = mask_needs_impute.sum()
        if n_imputed > 0:
            print(f"[AdvancedImputer] Imputed {n_imputed} rows using D-7/D-14 fallback.")
            print(f"[AdvancedImputer] Sample weights for these rows set to 0.0.")
            
        return df
