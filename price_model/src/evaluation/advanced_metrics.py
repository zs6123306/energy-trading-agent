
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
import io
import base64

def evaluate_chongqing_forecast(y_true: np.ndarray, y_pred: np.ndarray, datetime_index: pd.DatetimeIndex):
    """
    评估与可视化函数，针对重庆电力市场的尖峰特性。
    
    参数:
    y_true (np.ndarray): 真实电价
    y_pred (np.ndarray): 预测电价
    datetime_index (pd.DatetimeIndex): 对应的时间索引
    
    返回:
    dict: 包含评估指标的字典
    dict: 包含Base64编码图像的字典
    """
    
    # 确保输入对齐
    df = pd.DataFrame({
        'timestamp': datetime_index,
        'true': y_true,
        'pred': y_pred
    })
    df['abs_error'] = (df['true'] - df['pred']).abs()
    df['error'] = df['pred'] - df['true']
    
    # 1. 基础指标
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    mae = mean_absolute_error(y_true, y_pred)
    r2 = r2_score(y_true, y_pred)
    
    # 2. 尖峰捕获率 (Spike Metrics)
    # 定义尖峰：真实电价前5%
    threshold = np.percentile(y_true, 95)
    spike_mask = df['true'] >= threshold
    
    spike_metrics = {}
    if spike_mask.any():
        df_spike = df[spike_mask]
        spike_mae = mean_absolute_error(df_spike['true'], df_spike['pred'])
        
        # 方向准确率 (Directional Accuracy) in Spikes
        # 定义为：如果实际是尖峰，预测值是否也显著高于均值（例如 > 均值 + 1std）
        # 或者更简单的：在尖峰时刻，预测值是否呈上升趋势？
        # 这里使用简单的定义：实际涨（相对于前一刻），预测也涨
        # 但因为是离散点，更实用的定义是：预测值是否也超过了 90% 分位数（捕获到了高价状态）
        pred_threshold = np.percentile(y_pred, 90)
        spike_hit_rate = (df_spike['pred'] >= pred_threshold).mean()
        
        spike_metrics = {
            'spike_threshold': threshold,
            'spike_mae': spike_mae,
            'spike_hit_rate': spike_hit_rate
        }
    else:
        spike_metrics = {'msg': 'No spikes detected in validation set'}
        
    # 3. 96点误差热力图
    # X: Time (0-95), Y: Day of Week
    df['interval_id'] = (df['timestamp'].dt.hour * 4 + df['timestamp'].dt.minute // 15).astype(int)
    df['day_of_week'] = df['timestamp'].dt.day_name()
    
    # 计算每个 (Day, Interval) 的平均 MAE
    pivot_table = df.pivot_table(index='day_of_week', columns='interval_id', values='abs_error', aggfunc='mean')
    
    # 排序 Y 轴
    days_order = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
    pivot_table = pivot_table.reindex(days_order)
    
    # 绘图
    plt.figure(figsize=(15, 6))
    sns.heatmap(pivot_table, cmap='YlOrRd', cbar_kws={'label': 'MAE (元/MWh)'})
    plt.title('96点误差热力图 (按时刻和星期)')
    plt.xlabel('时刻 (0-95)')
    plt.ylabel('星期')
    
    # 保存热力图
    buf = io.BytesIO()
    plt.savefig(buf, format='png', bbox_inches='tight')
    plt.close()
    heatmap_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    
    # 4. 日前预测复盘曲线图
    # 画一段连续 7 天（如果有的话），或者全部数据
    # 为了清晰，如果数据超过 7 天，只画最后 7 天
    # 标出绝对偏差 > 150 的区域
    
    plot_df = df.copy()
    if len(plot_df) > 7 * 96:
        plot_df = plot_df.tail(7 * 96)
        
    plt.figure(figsize=(15, 6))
    plt.plot(plot_df['timestamp'], plot_df['true'], label='真实电价', color='blue', alpha=0.8)
    plt.plot(plot_df['timestamp'], plot_df['pred'], label='预测电价', color='red', linestyle='--', alpha=0.8)
    
    # 标记大误差区域
    large_error_mask = plot_df['abs_error'] > 150
    # 我们需要填充这些区域。使用 fill_between
    # 为了处理不连续的区域，我们可以简单地画出误差曲线或者用 broken_barh
    # 这里用 scatter 标记大误差时刻可能更清晰，或者 fill_between
    plt.fill_between(plot_df['timestamp'], plot_df['true'].min(), plot_df['true'].max(), 
                     where=large_error_mask, color='red', alpha=0.2, label='偏差 > 150')
    
    plt.title('日前电价预测复盘 (最近7天)')
    plt.xlabel('时间')
    plt.ylabel('电价 (元/MWh)')
    plt.legend()
    plt.grid(True, alpha=0.3)
    
    # 保存曲线图
    buf = io.BytesIO()
    plt.savefig(buf, format='png', bbox_inches='tight')
    plt.close()
    lineplot_base64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    
    metrics = {
        'rmse': rmse,
        'mae': mae,
        'r2': r2,
        **spike_metrics
    }
    
    plots = {
        'heatmap': heatmap_base64,
        'lineplot': lineplot_base64
    }
    
    return metrics, plots

def generate_html_report(metrics, plots, filename="evaluation_report.html"):
    """
    生成HTML报告
    """
    html = f"""
    <html>
    <head>
        <title>重庆电力市场预测评估报告</title>
        <style>
            body {{ font-family: Arial, sans-serif; margin: 20px; }}
            .metric-card {{ background: #f0f0f0; padding: 15px; margin: 10px; border-radius: 5px; display: inline-block; width: 200px; }}
            .chart {{ margin: 20px 0; border: 1px solid #ddd; padding: 10px; }}
            h2 {{ border-bottom: 2px solid #333; padding-bottom: 10px; }}
        </style>
    </head>
    <body>
        <h1>重庆电力市场预测评估报告</h1>
        
        <h2>1. 基础指标</h2>
        <div>
            <div class="metric-card">
                <h3>RMSE</h3>
                <p>{metrics['rmse']:.2f}</p>
            </div>
            <div class="metric-card">
                <h3>MAE</h3>
                <p>{metrics['mae']:.2f}</p>
            </div>
            <div class="metric-card">
                <h3>R²</h3>
                <p>{metrics['r2']:.4f}</p>
            </div>
        </div>
        
        <h2>2. 尖峰时刻表现 (Top 5% Prices)</h2>
        <div>
            <div class="metric-card">
                <h3>尖峰阈值</h3>
                <p>{metrics.get('spike_threshold', 0):.2f}</p>
            </div>
            <div class="metric-card">
                <h3>尖峰 MAE</h3>
                <p>{metrics.get('spike_mae', 0):.2f}</p>
            </div>
            <div class="metric-card">
                <h3>尖峰命中率</h3>
                <p>{metrics.get('spike_hit_rate', 0)*100:.1f}%</p>
            </div>
        </div>
        
        <h2>3. 96点误差热力图</h2>
        <div class="chart">
            <p>分析模型在不同星期和时刻的稳定性。颜色越深代表误差越大。</p>
            <img src="data:image/png;base64,{plots['heatmap']}" style="max-width: 100%;">
        </div>
        
        <h2>4. 预测复盘 (最近7天)</h2>
        <div class="chart">
            <p>红色阴影区域表示绝对偏差超过 150 元/MWh 的时刻。</p>
            <img src="data:image/png;base64,{plots['lineplot']}" style="max-width: 100%;">
        </div>
    </body>
    </html>
    """
    
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(html)
    print(f"Report saved to {filename}")
