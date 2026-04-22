import pandas as pd
import numpy as np

class BaselineEvaluator:
    def __init__(self):
        # Stores the 14-day mathematical baseline (Median and MAD)
        self.baseline = pd.DataFrame()
        
        # last 15 minutes of live data to calculate velocity
        self.recent_history_buffer = pd.DataFrame() 

    def build_14_day_baseline(self, df_14_days: pd.DataFrame):
        """
        Builds a seasonal baseline using Median and MAD. 
        These metrics are immune to past data poisoning (unlike Mean and Standard Deviation).
        """
        if df_14_days.empty:
            print("[Warning] No historical data provided for baseline.")
            return

        print("Building robust 14-day seasonal baseline...")
        
        df_14_days['timestamp'] = pd.to_datetime(df_14_days['_time'])
        df_14_days['hour'] = df_14_days['timestamp'].dt.hour
        
        # calculate Median Absolute Deviation (MAD)
        def calculate_mad(series):
            median = series.median()
            return np.median(np.abs(series - median))

        # Calculate the Median and MAD for every combination of host, path, and specific hour
        self.baseline = df_14_days.groupby(['host'])['used_pct'].agg(
            median='median',
            mad=calculate_mad
        ).reset_index()

        self.baseline['mad'] = self.baseline['mad'].replace(0, 0.1)
        
        print(f"Robust baseline built successfully for {len(self.baseline)} host combinations.")
        print(self.baseline)

    def update_recent_history(self, df_current: pd.DataFrame):
        """
        Maintains a rolling 15-minute memory of telemetry to calculate how fast the disk is filling.
        """
        if self.recent_history_buffer.empty:
            self.recent_history_buffer = df_current.copy()
        else:
            self.recent_history_buffer = pd.concat([self.recent_history_buffer, df_current])
            
        self.recent_history_buffer['timestamp'] = pd.to_datetime(self.recent_history_buffer['_time'])
        
        # Drop data older than 15 minutes to keep memory usage low
        cutoff_time = self.recent_history_buffer['timestamp'].max() - pd.Timedelta(minutes=15)
        self.recent_history_buffer = self.recent_history_buffer[self.recent_history_buffer['timestamp'] >= cutoff_time]

    def detect_anomalies(self, df_current: pd.DataFrame) -> pd.DataFrame:
        """
        Analyzes live data against the baseline to find statistical spikes, rapid velocity, or critical hard limits.
        """
        if df_current.empty or self.baseline.empty:
            return pd.DataFrame()

        df_current['timestamp'] = pd.to_datetime(df_current['_time'])
        df_current['hour'] = df_current['timestamp'].dt.hour

        self.update_recent_history(df_current)

        merged = pd.merge(df_current, self.baseline, on=['host'], how='left')

        
        # This tells us how many "deviations" away from normal the current usage is.
        merged['robust_z_score'] = 0.6745 * (merged['used_pct'] - merged['median']) / merged['mad']

        # 5. Calculate Velocity (Rate of change over the last 15 mins)
        min_recent = self.recent_history_buffer.groupby(['host'])['used_pct'].min().reset_index()
        min_recent.rename(columns={'used_pct': 'used_pct_15m_ago'}, inplace=True)
        
        merged = pd.merge(merged, min_recent, on=['host'], how='left')
        
        merged['used_pct_15m_ago'] = merged['used_pct_15m_ago'].fillna(merged['used_pct'])
        merged['velocity_15m'] = merged['used_pct'] - merged['used_pct_15m_ago']

    
        condition_hard_limit = merged['used_pct'] > 95.0      # Disk is almost completely full
        condition_stat_spike = merged['robust_z_score'] > 3.5 # Statistically highly abnormal for this hour
        condition_velocity   = merged['velocity_15m'] > 10.0  # Disk filled more than 10% in the last 15 mins

        # Filter the dataframe to only keep the rows that break the rules
        anomalies = merged[condition_hard_limit | condition_stat_spike | condition_velocity].copy()

        # Tag the anomaly type
        def categorize_anomaly(row):
            if row['used_pct'] > 95.0: 
                return "Critical Hard Limit Reached"
            if row['velocity_15m'] > 10.0: 
                return "Rapid Velocity Spike"
            return "Statistical Baseline Deviation"
            
        if not anomalies.empty:
            anomalies['anomaly_reason'] = anomalies.apply(categorize_anomaly, axis=1)

        return anomalies