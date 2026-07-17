
import pandas as pd
import numpy as np
import os
import glob
from datetime import datetime, timedelta
import warnings

# Suppress openpyxl warnings
warnings.filterwarnings('ignore', category=UserWarning, module='openpyxl')

class AdvancedDataLoader:
    """
    Advanced Data Loader for Chongqing Power Market Data (May 2025)
    Handles specific Excel formats and folder structures.
    """
    
    def __init__(self, data_root: str):
        self.data_root = data_root
        self.date_format = "%Y-%m-%d"
        # Mapping from logical name to folder name
        self.folders = {
            'load': '实际负荷',
            'tie_line': '联络线',
            'renewable': '新能源总出力预测',
            'hydro': '水电出力总预测',
            'gen_total': '发电总出力',
            'unit_status': '机组状态'
        }
    
    def _parse_date_from_filename(self, filename: str) -> str:
        """
        Parses '5-10.xlsx' to '2025-05-10'
        Assumes year 2025.
        """
        basename = os.path.basename(filename)
        name_part = os.path.splitext(basename)[0] # '5-10'
        try:
            month, day = map(int, name_part.split('-'))
            return f"2025-{month:02d}-{day:02d}"
        except ValueError:
            return None

    def _load_time_series_file(self, folder_name: str, date_str: str) -> pd.DataFrame:
        """
        Loads a single daily file (e.g., 5-10.xlsx) and converts to 96-point series.
        Returns DataFrame with ['timestamp', 'value']
        """
        dt = datetime.strptime(date_str, self.date_format)
        short_name = f"{dt.month}-{dt.day}.xlsx"
        
        # Determine folder path(s) to try
        folder_keys = [folder_name]
        if folder_name == 'load':
            # Try Actual Load first, then Day-Ahead Forecast
            folder_keys = ['load', 'load_forecast']
            
        file_path = None
        current_folder_name = folder_name
        
        for key in folder_keys:
            # Handle special fallback key
            if key == 'load_forecast':
                folder_dir = os.path.join(self.data_root, '日前负荷预测')
            else:
                folder_dir = os.path.join(self.data_root, self.folders[key])
                
            # Try direct path
            p = os.path.join(folder_dir, short_name)
            if os.path.exists(p):
                file_path = p
                current_folder_name = key
                break
                
            # Try nested month folder (e.g. 5/5-10.xlsx)
            p = os.path.join(folder_dir, str(dt.month), short_name)
            if os.path.exists(p):
                file_path = p
                current_folder_name = key
                break
        
        if not file_path:
            # Print warning only if it's not a fallback attempt that failed (we only care if ALL failed)
            print(f"Warning: File not found for {folder_name} on {date_str}")
            return None

        try:
            # Row 2 contains headers (V0015...)
            df = pd.read_excel(file_path, header=2)
            
            # Filter for Afternoon data if available
            # Check for column '数据类型' (Data Type)
            if '数据类型' in df.columns:
                # Look for '下午' (Afternoon)
                afternoon_mask = df['数据类型'].astype(str).str.contains('下午')
                if afternoon_mask.any():
                    df = df[afternoon_mask]
                else:
                    # If no afternoon, try morning '上午' or keep as is
                    pass
            
            # Identify data columns (V0015 to V2400)
            # They usually start from column index 2 or where name matches V...
            # But let's look for 'V0015'
            
            if 'V0015' not in df.columns:
                # Try to find columns that look like V...
                v_cols = [c for c in df.columns if str(c).startswith('V') and len(str(c)) == 5]
                if not v_cols:
                    print(f"Error: Could not find time columns in {file_path}")
                    return None
            else:
                # Get all V columns sorted
                v_cols = [c for c in df.columns if str(c).startswith('V') and len(str(c)) == 5]
                # Filter strictly V0015 to V2400?
                # Just take all V columns, assuming they are sorted
            
            # Select the correct row
            target_row = None
            
            # Strategy: Look for '重庆' in any of the first few columns
            # or just take the last row for Hydro/Renewable if multiple exist
            
            # Search for '重庆' in object columns
            mask = df.apply(lambda row: row.astype(str).str.contains('重庆').any(), axis=1)
            
            if mask.any():
                # If multiple rows match (like Hydro), take the last one
                target_row = df[mask].iloc[-1]
            else:
                # Fallback: take the first row with valid numeric data in V columns
                target_row = df.iloc[0]
            
            values = target_row[v_cols].values
            
            # Ensure we have 96 points
            if len(values) != 96:
                # If we have 97 (maybe V2400 is next day 00:00?), truncate or pad
                # Usually V0015...V2400 is 96 points.
                pass

            # Convert to numeric, forcing errors to NaN
            values = pd.to_numeric(values, errors='coerce')
            
            # Create timestamps
            timestamps = []
            for i in range(len(values)):
                hours = i // 4
                minutes = (i % 4) * 15
                # Start from 00:15
                ts = datetime.combine(dt.date(), datetime.min.time()) + timedelta(hours=hours, minutes=minutes) + timedelta(minutes=15)
                timestamps.append(ts)
                
            return pd.DataFrame({
                'timestamp': timestamps,
                f'{folder_name}': values
            })
            
        except Exception as e:
            print(f"Error loading {folder_name} for {date_str}: {e}")
            return None

    def load_price_data(self) -> pd.DataFrame:
        """
        Loads the main price file. Scans for all files in '日前出清电价' folder.
        Handles both May format (Chinese columns) and June format (English columns).
        """
        folder_path = os.path.join(self.data_root, '日前出清电价')
        files = glob.glob(os.path.join(folder_path, "*.xlsx")) + glob.glob(os.path.join(folder_path, "*.csv"))
        
        if not files:
            # Fallback to real-time folder if day-ahead is empty (legacy logic)
            path = os.path.join(self.data_root, '实时出清电价', 'ClearingResults_20250502_20250531.xlsx')
            if os.path.exists(path):
                files = [path]
            else:
                print("Error: No price files found.")
                return None
        
        all_dfs = []
        for path in files:
            if os.path.basename(path).startswith('._'): continue # Skip hidden files
            
            try:
                print(f"Loading price file: {path}")
                df = pd.read_csv(path) if path.endswith('.csv') else pd.read_excel(path)
                
                # Check format
                if '日期' in df.columns:
                    # May Format: ['日期', '时段', '当前时间点', '日前出清电价', '发电功率', '火电开机数量']
                    df = df.rename(columns={
                        '日期': 'date',
                        '时段': 'period',
                        '日前出清电价': 'spot_price',
                        '发电功率': 'gen_power',
                        '火电开机数量': 'thermal_unit_count'
                    })
                elif 'infoDate' in df.columns:
                    # June Format: ['infoDate', 'end_point_time', 'info_value', 'time_index', 'margin_price', 'sumenergy']
                    df = df.rename(columns={
                        'infoDate': 'date',
                        'time_index': 'period',
                        'margin_price': 'spot_price',
                        'sumenergy': 'gen_power',
                        'info_value': 'thermal_unit_count'
                    })
                else:
                    print(f"Unknown format in {path}, columns: {df.columns}")
                    continue
                
                # Create timestamp
                # Period 1 -> 00:15. Period 96 -> 00:00 (next day) or 24:00
                # ADJUSTMENT: Shift back by 15 mins so Period 1 -> 00:00, Period 96 -> 23:45
                # This ensures all points for a day fall within that date (00:00 to 23:45)
                # and aligns with 0-indexed interval_id (0-95).
                def create_ts(row):
                    try:
                        d = datetime.strptime(str(row['date']), self.date_format)
                        period = int(row['period'])
                        # minutes = period * 15  <-- OLD
                        minutes = (period - 1) * 15 # <-- NEW
                        return d + timedelta(minutes=minutes)
                    except:
                        return pd.NaT
                    
                df['timestamp'] = df.apply(create_ts, axis=1)
                df = df.dropna(subset=['timestamp'])
                
                all_dfs.append(df[['timestamp', 'spot_price', 'gen_power', 'thermal_unit_count']])
                
            except Exception as e:
                print(f"Error loading price data from {path}: {e}")
        
        if not all_dfs:
            return None
            
        # Merge and Sort
        df_final = pd.concat(all_dfs, ignore_index=True)
        df_final = df_final.sort_values('timestamp').drop_duplicates('timestamp').reset_index(drop=True)
        
        return df_final

    def load_and_merge_all(self) -> pd.DataFrame:
        """
        Main method to load everything and merge.
        """
        print("Loading price data...")
        df_main = self.load_price_data()
        if df_main is None:
            return None
            
        # Get unique dates from price data
        dates = df_main['timestamp'].dt.strftime(self.date_format).unique()
        print(f"Found dates: {dates}")
        
        # Load component files for each date
        components = ['load', 'tie_line', 'renewable', 'hydro']
        
        for comp in components:
            print(f"Loading {comp} data...")
            comp_dfs = []
            for date_str in dates:
                df_comp = self._load_time_series_file(comp, date_str)
                if df_comp is not None:
                    comp_dfs.append(df_comp)
            
            if comp_dfs:
                df_all_comp = pd.concat(comp_dfs, ignore_index=True)
                # Merge
                df_main = pd.merge(df_main, df_all_comp, on='timestamp', how='left')
            else:
                print(f"Warning: No data found for {comp}")
                
        # Load Reserves (Actual) - Special Handling
        print("Loading Actual Reserves...")
        df_reserves = self.load_actual_reserves()
        if df_reserves is not None:
            df_main = pd.merge(df_main, df_reserves, on='timestamp', how='left')
            
        # Load Nodal Prices (Actual/DayAhead) - Special Handling
        print("Loading Nodal Prices...")
        df_nodal = self.load_nodal_prices()
        if df_nodal is not None:
            df_main = pd.merge(df_main, df_nodal, on='timestamp', how='left')
        
        # Handle missing values (fill with 0 or interpolate)
        df_main = df_main.fillna(method='ffill').fillna(method='bfill')
        
        return df_main

    def load_actual_reserves(self) -> pd.DataFrame:
        """
        Loads actual positive and negative reserves.
        File: 实际正负备用/export_px-open-platform_disclose_v1_getActualReserve_*.xlsx
        Pivot to ['timestamp', 'actual_pos_res', 'actual_neg_res']
        """
        folder_path = os.path.join(self.data_root, '实际正负备用')
        files = glob.glob(os.path.join(folder_path, "*.xlsx"))
        if not files:
            print("Warning: No actual reserve files found.")
            return None
            
        # Assuming only one file or taking the first one
        path = files[0]
        try:
            df = pd.read_excel(path)
            # Columns: infoDate, sys_name ('正备用'/'负备用'), V0015...V2400
            
            # Melt
            id_vars = ['infoDate', 'sys_name']
            value_vars = [c for c in df.columns if str(c).startswith('V') and len(str(c)) == 5]
            
            df_melt = df.melt(id_vars=id_vars, value_vars=value_vars, var_name='time_str', value_name='value')
            
            # Create timestamp
            def create_ts(row):
                d = datetime.strptime(str(row['infoDate'])[:10], self.date_format)
                # V0015 -> 00:15 -> 15 mins. But our system aligns V0015 to 00:00 (period 0) or 00:15 (period 1)?
                # In _load_time_series_file, we assumed V... implies 96 points.
                # Let's align with the new standard: period 1 (00:00) to 96 (23:45).
                # But V0015 usually means 00:15.
                # If we shifted everything back by 15 mins in load_price_data, we should do the same here?
                # load_price_data: Period 1 -> 00:00.
                # If V0015 is period 1, then V0015 -> 00:00.
                
                # Let's parse HHMM from VHHMM
                hh = int(row['time_str'][1:3])
                mm = int(row['time_str'][3:5])
                
                # If we want to align with price data where period 1 (00:15 orig) became 00:00:
                # Then 00:15 should be mapped to 00:00.
                delta = timedelta(hours=hh, minutes=mm) - timedelta(minutes=15)
                return d + delta
                
            df_melt['timestamp'] = df_melt.apply(create_ts, axis=1)
            
            # Pivot to get pos and neg columns
            df_pivot = df_melt.pivot_table(index='timestamp', columns='sys_name', values='value').reset_index()
            df_pivot.columns.name = None
            
            # Rename columns
            # sys_name: '正备用' -> actual_pos_res, '负备用' -> actual_neg_res
            rename_map = {
                '正备用': 'actual_pos_res',
                '负备用': 'actual_neg_res'
            }
            df_pivot = df_pivot.rename(columns=rename_map)
            
            return df_pivot
            
        except Exception as e:
            print(f"Error loading actual reserves: {e}")
            return None

    def load_nodal_prices(self) -> pd.DataFrame:
        """
        Loads nodal prices and calculates std dev for each timestamp.
        Folder: 日前节点电价/日前节点价格/*.xlsx
        Returns: ['timestamp', 'nodal_price_std', 'nodal_price_mean']
        """
        folder_path = os.path.join(self.data_root, '日前节点电价', '日前节点价格')
        files = glob.glob(os.path.join(folder_path, "*.xlsx"))
        if not files:
            print("Warning: No nodal price files found.")
            return None
            
        all_stats = []
        
        for path in files:
            if os.path.basename(path).startswith('._'): continue
            
            try:
                # Header at row 2
                df = pd.read_excel(path, header=2)
                
                # Filter for actual nodal prices
                # 数据类型 == '节点价格'
                if '数据类型' in df.columns:
                    df_nodes = df[df['数据类型'] == '节点价格']
                else:
                    continue
                    
                if df_nodes.empty:
                    continue
                    
                # Extract V columns
                v_cols = [c for c in df.columns if str(c).startswith('V') and len(str(c)) == 5]
                
                # Calculate Std and Mean per column (time step)
                # Result is Series with index=V_cols
                std_series = df_nodes[v_cols].std()
                mean_series = df_nodes[v_cols].mean()
                
                # Get Date from filename or content
                # Filename: 0501.xlsx -> 2025-05-01
                basename = os.path.basename(path)
                month = int(basename[0:2])
                day = int(basename[2:4])
                date_obj = datetime(2025, month, day)
                
                # Create DataFrame for this day
                # 96 points
                day_stats = pd.DataFrame({
                    'time_str': v_cols,
                    'nodal_price_std': std_series.values,
                    'nodal_price_mean': mean_series.values
                })
                
                def create_ts(row):
                    hh = int(row['time_str'][1:3])
                    mm = int(row['time_str'][3:5])
                    # Shift back by 15 mins to align with system
                    delta = timedelta(hours=hh, minutes=mm) - timedelta(minutes=15)
                    return date_obj + delta
                    
                day_stats['timestamp'] = day_stats.apply(create_ts, axis=1)
                
                all_stats.append(day_stats[['timestamp', 'nodal_price_std', 'nodal_price_mean']])
                
            except Exception as e:
                print(f"Error loading nodal prices from {path}: {e}")
                
        if not all_stats:
            return None
            
        return pd.concat(all_stats, ignore_index=True).sort_values('timestamp')

if __name__ == "__main__":
    loader = AdvancedDataLoader('./data/market_data')
    df = loader.load_and_merge_all()
    if df is not None:
        print("\n--- Final Data Shape ---")
        print(df.shape)
        print(df.head())
        print("\n--- Columns ---")
        print(df.columns)
        
        # Save for inspection
        df.to_csv('merged_data_check.csv', index=False)
