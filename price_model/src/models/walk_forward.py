
import pandas as pd
import numpy as np

def chongqing_96_cv(df: pd.DataFrame, train_days: int, test_days: int, target_col: str = 'price'):
    """
    针对96点分辨率的日前市场前向滚动验证生成器 (Walk-Forward Validator)。
    严格遵守时间顺序，按"天"步进，严防数据穿越。

    参数:
    df (pd.DataFrame): 包含时间序列数据的DataFrame，必须包含 'timestamp' 列，且已按时间排序。
                       假设数据是连续的96点/天。
    train_days (int): 每次训练的窗口大小（天数）。例如 90 天。
    test_days (int): 每次测试的窗口大小（天数）。通常为 1 天（D+1日）。
    target_col (str): 目标变量列名，默认为 'price'。

    Yields:
    (train_X, train_y, test_X, test_y): 
        train_X (pd.DataFrame): 训练集特征
        train_y (pd.Series): 训练集目标
        test_X (pd.DataFrame): 测试集特征
        test_y (pd.Series): 测试集目标
    """
    
    # 1. 基础检查
    if 'timestamp' not in df.columns:
        raise ValueError("DataFrame必须包含 'timestamp' 列")
    
    # 确保按时间排序
    df = df.sort_values('timestamp').reset_index(drop=True)
    
    points_per_day = 96
    train_size = train_days * points_per_day
    test_size = test_days * points_per_day
    step_size = points_per_day # 步长为1天
    
    total_samples = len(df)
    
    # 检查数据量是否足够进行至少一次验证
    if total_samples < train_size + test_size:
        raise ValueError(f"数据量不足。需要至少 {train_size + test_size} 行，实际只有 {total_samples} 行。")
        
    # 2. 滚动验证循环
    # start_idx 是训练集的起始点
    # 我们使用固定窗口大小 (Rolling Window) 还是 扩展窗口 (Expanding Window)?
    # 用户要求："每次训练集必须包含完整的 N 天"，通常暗示固定窗口（Rolling）。
    # 如果是 Expanding，通常会说 "包含所有历史数据"。
    # 这里采用 Rolling Window (固定 train_days)。
    
    current_idx = 0
    
    fold_count = 1
    
    while current_idx + train_size + test_size <= total_samples:
        # 计算索引范围
        train_start = current_idx
        train_end = current_idx + train_size
        
        test_start = train_end
        test_end = test_start + test_size
        
        # 切片数据
        train_fold = df.iloc[train_start:train_end]
        test_fold = df.iloc[test_start:test_end]
        
        # 打印验证信息 (供审查)
        train_min_date = train_fold['timestamp'].min()
        train_max_date = train_fold['timestamp'].max()
        test_min_date = test_fold['timestamp'].min()
        test_max_date = test_fold['timestamp'].max()
        
        print(f"\n[Fold {fold_count}]")
        print(f"  Train: {train_min_date} -> {train_max_date} ({len(train_fold)} rows, {len(train_fold)/96:.1f} days)")
        print(f"  Test : {test_min_date} -> {test_max_date} ({len(test_fold)} rows, {len(test_fold)/96:.1f} days)")
        
        # 严防穿越检查: 测试集的开始时间必须严格晚于训练集的结束时间
        if test_min_date <= train_max_date:
            raise ValueError(f"CRITICAL: Data Leakage Detected! Test start {test_min_date} <= Train end {train_max_date}")
            
        # 分离特征和目标
        # 假设除了 target_col 和 timestamp 以外的都是特征
        # 或者用户可以在外部处理特征列。这里简单排除 timestamp 和 target
        feature_cols = [c for c in df.columns if c not in [target_col, 'timestamp']]
        
        train_X = train_fold[feature_cols]
        train_y = train_fold[target_col]
        
        test_X = test_fold[feature_cols]
        test_y = test_fold[target_col]
        
        yield train_X, train_y, test_X, test_y
        
        # 步进: 向前滚动 1 天
        current_idx += step_size
        fold_count += 1

