import pandas as pd
import numpy as np
import os
import sys
import argparse
import matplotlib.pyplot as plt
from datetime import datetime, timedelta

# Add src to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.data.advanced_loader import AdvancedDataLoader
from src.data.imputation import AdvancedImputer
from src.features.chongqing_features import build_chongqing_features
from src.models.chongqing_two_stage_model import ChongqingTwoStagePredictor
from src.evaluation.advanced_metrics import evaluate_chongqing_forecast, generate_html_report

# -------------------------------------------------------------------------
# 1. Load & Process Data
# -------------------------------------------------------------------------
def load_and_process_data(target_date_str):
    print(f"Loading data for target date: {target_date_str}...")
    data_root = os.getenv("PRICE_DATA_PATH", "./data/market_data")
    loader = AdvancedDataLoader(data_root)
    df = loader.load_and_merge_all()
    
    if df is None: return None
    
    # Rename & Preprocess
    df = df.rename(columns={'spot_price': 'price', 'gen_power': 'load_fcst'})
    
    # --- Advanced Imputation (v4: Concept Drift Adaptation) ---
    print(f"Executing advanced imputation with target date {target_date_str}...")
    imputer = AdvancedImputer(target_cols=['price', 'load_fcst', 'load', 'actual_pos_res', 'actual_neg_res'])
    df = imputer.impute_and_mark(df, target_date=target_date_str)
    
    # Merge Weather (Optional/Simplified)
    df['temp_fcst'] = 25.0 
        
    # Feature Engineering (Includes recent_3day_mode, etc.)
    print("Building features...")
    df_feat = build_chongqing_features(df)
    
    # Add dummy solar_fcst for Expert Rules (if missing)
    if 'solar_fcst' not in df_feat.columns:
        df_feat['hour'] = df_feat['timestamp'].dt.hour
        df_feat['solar_fcst'] = np.maximum(0, 1000 * np.sin((df_feat['hour'] - 6) * np.pi / 12))
        
    return df_feat

# -------------------------------------------------------------------------
# 2. Main Execution
# -------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description='Chongqing Price Prediction Script')
    parser.add_argument('--date', type=str, default='2025-06-04', help='Target date (YYYY-MM-DD)')
    args = parser.parse_args()
    
    target_date_str = args.date
    target_dt = datetime.strptime(target_date_str, '%Y-%m-%d')
    
    df = load_and_process_data(target_date_str)
    if df is None: return
    
    # Split: All data before target date is training
    # For day-ahead prediction on D, we use history up to D-1.
    train_end_dt = target_dt - timedelta(days=1)
    train_end_str = train_end_dt.strftime('%Y-%m-%d')
    
    mask_train = df['date_str'] <= train_end_str
    df_train = df[mask_train].copy()
    
    # Identify numeric features
    exclude = ['timestamp', 'price', 'date_str', 'interval_id', 'date', 'time_str', 'sys_name', 'data_type', 'node_type', 'node_name', 'sample_weight']
    features = [c for c in df_train.columns if c not in exclude]
    
    print(f"Features used ({len(features)}): {features}")
    
    X_train = df_train[features]
    y_train = df_train['price']
    w_train = df_train['sample_weight']
    
    # Train Model (v4)
    print("Training Model (v4: Concept Drift Adaptation)...")
    model = ChongqingTwoStagePredictor()
    model.fit(X_train, y_train, sample_weight=w_train)
    
    # Predict Target Date
    print(f"Predicting {target_date_str}...")
    df_target = df[df['date_str'] == target_date_str].copy()
    
    if df_target.empty:
        print(f"Error: No data found for {target_date_str}. Check if features (lags) can be built.")
        return

    # Handle missing features in target set
    if df_target[features].isnull().any().any():
        print(f"Warning: Missing values in features for {target_date_str}. Filling...")
        df_target[features] = df_target[features].fillna(method='ffill').fillna(method='bfill')

    # Predict
    y_pred = model.predict(df_target[features], df_context=df_target)
    
    # Save Results
    df_target['predicted_price'] = y_pred
    output_csv = f"prediction_{target_date_str.replace('-', '')}.csv"
    df_target[['timestamp', 'predicted_price']].to_csv(output_csv, index=False)
    print(f"Prediction saved to {output_csv}")

    # Evaluation
    if 'price' in df_target.columns and not df_target['price'].isnull().all():
        print(f"Actual price available for {target_date_str}. Generating report...")
        df_eval = df_target.copy()
        df_eval['price_pred'] = y_pred
        
        metrics_dict, plots_dict = evaluate_chongqing_forecast(
            df_eval['price'].values, 
            df_eval['price_pred'].values, 
            pd.DatetimeIndex(df_eval['timestamp'])
        )
        
        report_path = f"report_{target_date_str.replace('-', '')}.html"
        generate_html_report(metrics_dict, plots_dict, report_path)
        print(f"Report saved to {report_path}")
            
    else:
        print(f"Actual price not available for {target_date_str}. Skipping comparison.")

if __name__ == "__main__":
    main()