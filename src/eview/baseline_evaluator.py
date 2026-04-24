import pandas as pd
import numpy as np

class AIOpsAnalyticsEngine:
    def __init__(self):
        # Stores the last 60 data points per host for rolling evaluations
        self.history_buffer = pd.DataFrame()
        
    def update_history(self, df_current: pd.DataFrame):
        if self.history_buffer.empty:
            self.history_buffer = df_current.copy()
        else:
            self.history_buffer = pd.concat([self.history_buffer, df_current])
            
        self.history_buffer['timestamp'] = pd.to_datetime(self.history_buffer['_time'])
        
        # Keep only the last 60 minutes. Assuming 1 point per minute or 15s. 
        # For our simulator (which ticks every loop), we'll keep the last 60 ticks per host.
        # This keeps the dataframe small and efficient.
        self.history_buffer = self.history_buffer.groupby('host').tail(60).reset_index(drop=True)

    def evaluate(self, df_current: pd.DataFrame) -> pd.DataFrame:
        """
        Evaluates current telemetry against predictive and dynamic thresholds.
        Returns a DataFrame of detected anomalies.
        """
        if df_current.empty:
            return pd.DataFrame()

        self.update_history(df_current)
        
        anomalies_list = []
        
        # We group by host to evaluate each individually
        for host, group in df_current.groupby('host'):
            current_row = group.iloc[0]
            host_history = self.history_buffer[self.history_buffer['host'] == host]
            
            if len(host_history) < 2:
                continue # Not enough data for trending
                
            # --- 1. PREDICTIVE DISK EVALUATION (Time-To-Full) ---
            # We use indices as "time" for the linear regression
            if 'used_pct' in host_history.columns and 'used_pct' in current_row:
                y = host_history['used_pct'].dropna().values
                if len(y) > 1:
                    x = np.arange(len(y))
                    slope, intercept = np.polyfit(x, y, 1)
                    
                    # TTF = (100 - current) / slope (per tick)
                    ttf_ticks = float('inf')
                    if slope > 0:
                        ttf_ticks = (100.0 - current_row['used_pct']) / slope
                        
                    # If disk will fill in next 240 ticks (e.g. 4 hours if 1 tick = 1 min), OR disk > 95%
                    if (ttf_ticks < 240 and slope > 0) or current_row['used_pct'] > 95.0:
                        reason = "Predictive Hard Limit: Disk rapidly filling" if ttf_ticks < 240 else "Critical Hard Limit Reached"
                        anomalies_list.append({
                            "host": host,
                            "path": current_row.get('path', 'N/A'),
                            "metric": "disk",
                            "value": current_row['used_pct'],
                            "anomaly_reason": reason,
                            "ttf": ttf_ticks,
                            "severity": "CRITICAL"
                        })
                
            # --- 2. DYNAMIC CPU EVALUATION (Rolling Median) ---
            if 'cpu_pct' in host_history.columns and 'cpu_pct' in current_row:
                # Instead of 14 days, we check if it spiked heavily relative to recent history
                recent_median_cpu = host_history['cpu_pct'].dropna().median()
                current_cpu = current_row['cpu_pct']
                
                if pd.notna(current_cpu) and current_cpu > 90.0 and (current_cpu - recent_median_cpu) > 30.0:
                    anomalies_list.append({
                        "host": host,
                        "path": "N/A",
                        "metric": "cpu",
                        "value": current_cpu,
                        "anomaly_reason": "Dynamic Spike: CPU severely elevated vs recent median",
                        "recent_median": recent_median_cpu,
                        "severity": "HIGH"
                    })
                
            # --- 3. PROCESS EVALUATION ---
            current_instances = current_row.get('instance_count', 1)
            if current_instances > 1:
                anomalies_list.append({
                    "host": host,
                    "path": "N/A",
                    "metric": "process",
                    "value": current_instances,
                    "anomaly_reason": "Process Anomaly: Multiple instances detected (Possible Auto-Scaling or Rogue Process)",
                    "expected_instances": 1,
                    "severity": "MEDIUM"
                })

        return pd.DataFrame(anomalies_list)