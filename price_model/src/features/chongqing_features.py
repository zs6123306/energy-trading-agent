
import pandas as pd
import numpy as np

def build_chongqing_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    构建针对重庆电力市场的科研级特征工程函数。
    严格遵守日前市场规则，防止数据穿越。
    
    参数:
    df (pd.DataFrame): 包含基础数据的DataFrame，必须包含以下列：
        - timestamp: 时间戳
        - price: 历史电价 (用于构建lag特征)
        - temp_fcst: 气温预测 (如果只有实际气温，请确保它是D-1日能获取到的预测值)
        - load_fcst: 负荷预测 (如果只有实际负荷，请确保它是D-1日能获取到的预测值)
        
    返回:
    pd.DataFrame: 包含所有新构建特征的DataFrame
    """
    
    # -------------------------------------------------------------------------
    # 1. 基础检查与预处理
    # -------------------------------------------------------------------------
    # 确保时间戳是datetime类型并排序
    df = df.copy()
    if 'timestamp' not in df.columns:
        raise ValueError("DataFrame必须包含 'timestamp' 列")
        
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    df = df.sort_values('timestamp').reset_index(drop=True)
    
    # -------------------------------------------------------------------------
    # 2. 严防数据穿越 (Critical!) - 价格滞后特征
    # -------------------------------------------------------------------------
    # 背景：日前市场在D-1日申报D日的电价。
    # 申报截止时间通常为D-1日上午（如10:00）。
    # 此时：
    # - D-1日的电价（lag_96）可能尚未完全出清或刚出清，但在模型训练时通常可用作强特征。
    # - D-2日的电价（lag_192）是完全已知的。
    # - 绝对禁止使用 D日（lag_0）或 D日未来时刻的数据。
    # - 禁止使用 lag_1 到 lag_95，因为这些代表D日内的过去时刻，在申报D日全天电价时是未知的。
    
    # 96点/天，滞后特征构建
    # lag_96: 前一日(D-1)同时刻电价
    df['lag_96'] = df['price'].shift(96)
    
    # lag_192: 前两日(D-2)同时刻电价
    df['lag_192'] = df['price'].shift(192)
    
    # lag_672: 上周(D-7)同时刻电价 (7 * 96 = 672)
    # 用于捕捉周度周期性（如周二与上周二相似）
    df['lag_672'] = df['price'].shift(672)
    
    # -------------------------------------------------------------------------
    # 3. 96点高频时序特征 (Cyclic Encoding)
    # -------------------------------------------------------------------------
    # 提取基础时间特征
    df['month'] = df['timestamp'].dt.month
    df['day_of_week'] = df['timestamp'].dt.dayofweek # 0=周一, 6=周日
    df['hour'] = df['timestamp'].dt.hour
    df['minute'] = df['timestamp'].dt.minute
    
    # 构建 interval_id (0-95)
    # 计算公式: hour * 4 + minute / 15
    df['interval_id'] = (df['hour'] * 4 + df['minute'] // 15).astype(int)
    
    # 周期性编码 (Sin/Cos Encoding)
    # 原理：时间是循环的（23:59后是00:00），直接用数字无法体现这种首尾相接的特性。
    # 使用sin/cos变换可以将线性时间映射到圆上，保留周期性信息。
    
    # 3.1 月份周期性 (12个月)
    df['month_sin'] = np.sin(2 * np.pi * df['month'] / 12)
    df['month_cos'] = np.cos(2 * np.pi * df['month'] / 12)
    
    # 3.2 星期周期性 (7天)
    df['day_week_sin'] = np.sin(2 * np.pi * df['day_of_week'] / 7)
    df['day_week_cos'] = np.cos(2 * np.pi * df['day_of_week'] / 7)
    
    # 3.3 日内时刻周期性 (96个点)
    df['interval_sin'] = np.sin(2 * np.pi * df['interval_id'] / 96)
    df['interval_cos'] = np.cos(2 * np.pi * df['interval_id'] / 96)
    
    # 3.4 节假日特征 (Is_Holiday)
    # 这里需要维护一个节假日列表。实际工程中应从配置或数据库读取。
    # 示例包含 2025年主要节假日（根据通用规则推算，需根据国务院发布的实际安排调整）
    holidays = [
        '2025-01-01', # 元旦
        '2025-01-28', '2025-01-29', '2025-01-30', '2025-01-31', '2025-02-01', '2025-02-02', '2025-02-03', # 春节
        '2025-04-04', # 清明
        '2025-05-01', '2025-05-02', '2025-05-03', '2025-05-04', '2025-05-05', # 劳动节
        '2025-06-02', # 端午
        '2025-10-01', '2025-10-02', '2025-10-03', '2025-10-04', '2025-10-05', '2025-10-06', '2025-10-07' # 国庆
    ]
    df['date_str'] = df['timestamp'].dt.strftime('%Y-%m-%d')
    df['is_holiday'] = df['date_str'].isin(holidays).astype(int)
    
    # 周末特征 (周六=5, 周日=6)
    # 注意：节假日调休导致的工作日/周末互换通常需要专门的日历表。此处简化处理。
    df['is_weekend'] = df['day_of_week'].isin([5, 6]).astype(int)
    
    # 综合节假日类型 (0=工作日, 1=周末, 2=长假)
    # 简单逻辑：如果是holiday列表中的，设为2；否则如果是周末，设为1；否则0
    df['day_type_code'] = 0
    df.loc[df['is_weekend'] == 1, 'day_type_code'] = 1
    df.loc[df['is_holiday'] == 1, 'day_type_code'] = 2
    
    # -------------------------------------------------------------------------
    # 4. 重庆特色非线性特征 (Chongqing Specific)
    # -------------------------------------------------------------------------
    # 重庆夏季极端高温（常超40度），导致空调负荷激增，推高电价。
    # 这种关系是非线性的：温度在20-28度时，负荷变化不大；超过28度后，每升1度负荷指数级上升。
    
    if 'temp_fcst' in df.columns:
        # 4.1 制冷度 (Cooling Degree)
        # 阈值设为 28.0 度 (可根据实际业务调整，如 CDD 基础温度)
        # 逻辑：max(0, temp - 28)
        # 捕捉高温带来的边际效应
        df['cooling_degree'] = (df['temp_fcst'] - 28.0).clip(lower=0)
        
        # 4.2 极热标识
        # 超过 35 度定义为极热，往往对应电价尖峰
        df['is_extreme_hot'] = (df['temp_fcst'] >= 35.0).astype(int)
        
        # 4.3 负荷与温度的交叉项 (Interaction Term)
        # 捕捉“高温”且“高负荷”同时发生时的乘数效应
        if 'load_fcst' in df.columns:
            # 仅在温度较高时，温度对负荷的影响才显著转化为价格敏感度
            # 构造：load * cooling_degree
            df['load_temp_cross'] = df['load_fcst'] * df['cooling_degree']
            
            # 负荷率 (Load Ratio) - 假设某时刻负荷 / 历史最大负荷
            # 这里用滑窗最大值来模拟
            # 注意：必须只用过去的数据来计算max，防止穿越。
            # 简单起见，这里可以用 load / 20000 (假设重庆某区域最大负荷常量) 或动态计算
            # 暂不硬编码常量，仅保留交叉项
            
    # -------------------------------------------------------------------------
    # 5. 爬坡与夜间风险特征 (New in v2)
    # -------------------------------------------------------------------------
    # 5.1 净负荷爬坡 (Net Load Ramp)
    # net_load = load_fcst - renewable (if available)
    # ramp_1h = net_load - net_load(t-1h)
    
    # 确定负荷列 (优先用 load_fcst, 其次用 load, 最后用 gen_power)
    load_col = 'load_fcst' if 'load_fcst' in df.columns else ('load' if 'load' in df.columns else 'gen_power')
    
    if load_col in df.columns:
        # 计算净负荷
        if 'renewable' in df.columns:
            # 填充缺失值为0
            ren_power = df['renewable'].fillna(0)
            net_load = df[load_col] - ren_power
        else:
            net_load = df[load_col]
            
        # 计算1小时前的净负荷 (4个点)
        # 注意：这里直接shift(4)会产生NaN，需由调用者处理
        df['net_load_ramp_1h'] = net_load - net_load.shift(4)
    else:
        # 如果没有负荷数据，填0 (虽不太可能)
        df['net_load_ramp_1h'] = 0.0
        
    # 5.2 夜间风险标识 (Night Risk)
    # 22:00 - 02:00 (即 22, 23, 00, 01)
    # 注意：包含跨天
    df['is_night_risk'] = df['hour'].isin([22, 23, 0, 1]).astype(int)

    # -------------------------------------------------------------------------
    # 6. 严防数据穿越 - 市场特征构造 (New in v3)
    # -------------------------------------------------------------------------
    # 调用专门的防穿越函数
    df = build_lagged_market_features(df)

    # -------------------------------------------------------------------------
    # 7. 清理与返回
    # -------------------------------------------------------------------------
    # 移除辅助列，保留模型所需特征
    # drop_cols = ['date_str']
    # df = df.drop(columns=drop_cols)
    
    # 注意：生成Lag特征会产生NaN值（前几天的数据缺失Lag），
    # 在训练前需要 dropna()，但在特征工程函数中通常保留，交给调用者处理。
    
    return df

def build_lagged_market_features(df: pd.DataFrame, panic_threshold: float = 1000.0) -> pd.DataFrame:
    """
    严防数据穿越的特征构造函数 (v3.0)
    处理实际备用和节点电价等“事后数据”，确保仅使用D-1日及之前的数据。
    
    参数:
    df: 包含 'actual_pos_res', 'actual_neg_res', 'nodal_price_std' 等列的 DataFrame
    panic_threshold: 恐慌指数的阈值 (MW)，当正备用低于此值时计数
    """
    df = df.copy()
    
    # --- 1. 实际备用的“市场情绪记忆”特征 ---
    if 'actual_pos_res' in df.columns and 'actual_neg_res' in df.columns:
        # 构造 lag96 (D-1) 和 lag192 (D-2)
        df['pos_res_lag96'] = df['actual_pos_res'].shift(96)
        df['pos_res_lag192'] = df['actual_pos_res'].shift(192)
        
        df['neg_res_lag96'] = df['actual_neg_res'].shift(96)
        df['neg_res_lag192'] = df['actual_neg_res'].shift(192)
        
        # 市场恐慌指数 (Panic Index)
        # 计算过去 3 天内 (lag96 到 lag288)，正备用低于阈值的次数
        # 窗口大小: 3天 * 96点 = 288点。
        # shift(96) 确保从D-1开始往前看
        # rolling(288) 计算过去3天的窗口
        
        # 先创建一个 boolean series: 1 if < threshold else 0
        low_res_flag = (df['actual_pos_res'] < panic_threshold).astype(int)
        
        # Shift 96 points first to move "today's" data to "yesterday"
        # Then rolling sum over 3 days (288 points)
        df['panic_index'] = low_res_flag.shift(96).rolling(window=288, min_periods=1).sum()
        
    else:
        # 如果没有数据，填0或NaN
        df['pos_res_lag96'] = np.nan
        df['pos_res_lag192'] = np.nan
        df['neg_res_lag96'] = np.nan
        df['neg_res_lag192'] = np.nan
        df['panic_index'] = 0

    # --- 2. 节点电价的“阻塞预警”特征 ---
    if 'nodal_price_std' in df.columns:
        # 节点电价 std 代表阻塞程度。
        # 我们只能看到 D-1 日的节点电价 std
        df['nodal_price_std_lag96'] = df['nodal_price_std'].shift(96)
        
        # 阻塞预警 flag
        congestion_threshold = 50.0
        df['grid_congestion_flag'] = (df['nodal_price_std_lag96'] > congestion_threshold).astype(int)
    else:
        df['nodal_price_std_lag96'] = 0.0
        df['grid_congestion_flag'] = 0

    # --- 3. 近期极值/众数锚点特征 (New in v4: Concept Drift Adaptation) ---
    # 物理意义：最近3天内，真实电价出现频率最高的值（市场铁底）和95%分位数。
    # 必须严格使用滞后数据：对于D日预测，只能用D-1, D-2, D-3的数据。
    # 窗口大小：3天 * 96点 = 288点。shift(96) 确保从D-1开始。
    
    # recent_3day_mode (近似计算)
    # 由于 rolling mode 计算较慢且 pandas rolling 不直接支持 mode，
    # 我们用 rolling median 近似替代 mode 作为中心锚点，或者用最近3天同一时刻的均值
    # 用户要求：真实电价出现频率最高的值。这其实是一个全局统计量，或者按日统计。
    # 更好的做法是：对每一天，统计过去3天（全天）的 mode。
    # 这里我们采用一种高效的近似：每天计算一次过去3天的mode，然后广播到当天的96个点。
    
    # 辅助函数：计算过去3天的众数 (保留一位小数以增加“撞车”概率)
    # 为了效率，我们先按天聚合，再 rolling
    
    # 1. 确保有 date 列
    if 'date' not in df.columns:
        df['date'] = df['timestamp'].dt.date
        
    # 2. 按天计算当天的众数 (Mode) 和 95% Quantile
    daily_stats = df.groupby('date')['price'].agg([
        lambda x: x.round(1).mode().iloc[0] if not x.mode().empty else np.nan,
        lambda x: x.quantile(0.95)
    ]).rename(columns={'<lambda_0>': 'daily_mode', '<lambda_1>': 'daily_q95'})
    
    # 3. 计算过去3天的统计量 (shift 1 day first to avoid leakage)
    # rolling(3) on daily data -> sum/mean is easy, but mode of modes?
    # Let's simplify: Average of past 3 days' modes is risky (383+383+343)/3 != 383.
    # We want the mode of the last 3 days' data combined.
    # Since we can't easily do rolling mode on aggregated data, let's use the D-1 daily mode as a strong proxy
    # OR, compute strictly from hourly data.
    
    # Strict implementation:
    # recent_3day_mode = Mode(Price[t-96-288 : t-96])
    # This is too slow for rolling.
    # Compromise: Use D-1's daily mode as "recent_1day_mode", and D-1's q95.
    # 用户要求 "recent_3day_mode". Let's try to approximate it using daily stats rolling mean? No.
    # Let's use the median of the past 3 days as a robust central tendency anchor.
    # Median is often close to Mode in these distributions and robust to outliers.
    
    # REVISION: User specifically asked for MODE (383.0). Median might be 360.
    # Let's calculate the mode of the past 3 days for each day.
    
    # 重新实现：按天循环计算过去3天的 mode，然后 merge 回去。
    # 这是一个低频特征（每天一个值），所以效率尚可。
    unique_dates = df['date'].unique()
    date_map = {} # date -> (mode_3d, max_3d)
    
    # 预先计算每天的 values
    daily_prices = df.groupby('date')['price'].apply(list).to_dict()
    sorted_dates = sorted(unique_dates)
    
    for i, current_date in enumerate(sorted_dates):
        # 找过去3天 (不含今天)
        # i-3, i-2, i-1
        past_prices = []
        for k in range(1, 4):
            if i - k >= 0:
                past_date = sorted_dates[i-k]
                past_prices.extend(daily_prices.get(past_date, []))
        
        if past_prices:
            # Calculate Mode
            # Round to 1 decimal to bucketize
            arr = np.array(past_prices)
            arr_rounded = np.round(arr, 1)
            # numpy mode
            vals, counts = np.unique(arr_rounded, return_counts=True)
            mode_val = vals[np.argmax(counts)]
            q95_val = np.percentile(arr, 95)
            
            date_map[current_date] = (mode_val, q95_val)
        else:
            # Default fallback (e.g. for the first few days)
            date_map[current_date] = (343.0, 450.0) # Conservative defaults
            
    # Map back to dataframe
    # optimize using map
    df['recent_3day_mode'] = df['date'].map(lambda d: date_map.get(d, (343.0, 450.0))[0])
    df['recent_3day_max'] = df['date'].map(lambda d: date_map.get(d, (343.0, 450.0))[1])
    
    # --- 4. 早高峰风险布尔开关 (is_morning_squeeze) (New in v6) ---
    # 彻底删除 morning_ramp 连续特征，改用布尔开关
    # 逻辑：
    # 1. 时间窗口：06:00 - 08:00 (即 hour 6, 7)
    # 2. 滞后价格条件：lag_96 (昨日同时刻价格) > 450
    
    # 初始化为 0
    df['is_morning_squeeze'] = 0
    
    # 构造条件 mask
    # 注意：hour range 6-8 (含6,7,8)？用户说 06:00 - 08:00。通常指 [06:00, 08:00]。
    # 对应 hour 6, 7。如果包含 08:00 整点，则可能包含 hour 8 的第一个点 (interval 33)。
    # 简单起见，覆盖 hour 6, 7, 8
    time_mask = df['hour'].isin([6, 7, 8])
    
    # 检查 lag_96 是否存在
    if 'lag_96' in df.columns:
        price_mask = df['lag_96'] > 450.0
        
        # 组合条件
        squeeze_mask = time_mask & price_mask
        
        df.loc[squeeze_mask, 'is_morning_squeeze'] = 1
    else:
        # 如果 lag_96 还没生成 (不太可能，因为前面生成了)，或者被 drop 了
        # 这里假设 lag_96 存在。如果不存在，这个特征就全0
        pass

    # --- 5. 数据拼接与安全校验 ---
    # 必须 Drop 原始的“事后数据”列
    cols_to_drop = ['actual_pos_res', 'actual_neg_res', 'nodal_price_std', 'nodal_price_mean', 'morning_ramp'] # 确保 morning_ramp 也被清理
    # 只 drop 存在的列
    existing_cols_to_drop = [c for c in cols_to_drop if c in df.columns]
    
    if existing_cols_to_drop:
        df = df.drop(columns=existing_cols_to_drop)
        
    # Assert 校验
    for col in cols_to_drop:
        # morning_ramp might not be in cols_to_drop list originally, but we added it to be safe
        if col == 'morning_ramp': continue 
        assert col not in df.columns, f"CRITICAL ERROR: Data Leakage! Column {col} still exists in features."
        
    return df
