import pandas as pd
import numpy as np
import json
import os
from eview.logger_config import setup_logger

logger = setup_logger("Analytics-Engine")

KNOWLEDGE_FILE = "knowledge_base.json"

class AIOpsAnalyticsEngine:
    def __init__(self):
        # host -> DataFrame of history
        self.history_buffer = pd.DataFrame()
        self.max_window = 60 # ticks
        
        # Behavioral Cache: (host, process_name) -> True
        self.safe_processes = {} 
        self.load_knowledge()

    def load_knowledge(self):
        if os.path.exists(KNOWLEDGE_FILE):
            try:
                with open(KNOWLEDGE_FILE, "r") as f:
                    data = json.load(f)
                    # Convert list of pairs back to dict with tuple keys
                    self.safe_processes = {tuple(k.split(":")): True for k in data.keys()}
                logger.info(f"Loaded {len(self.safe_processes)} learned behaviors.")
            except Exception as e:
                logger.error(f"Failed to load knowledge: {e}")

    def save_knowledge(self):
        try:
            # Store as "host:process" keys for JSON compatibility
            serializable = {f"{k[0]}:{k[1]}": True for k in self.safe_processes.keys()}
            with open(KNOWLEDGE_FILE, "w") as f:
                json.dump(serializable, f, indent=4)
        except Exception as e:
            logger.error(f"Failed to save knowledge: {e}")

    def mark_process_safe(self, host: str, process_name: str):
        """AI calls this to teach the system that a specific workload is normal."""
        self.safe_processes[(host, process_name)] = True
        self.save_knowledge()
        logger.info(f"  [Learning] Host {host}: Process '{process_name}' marked as SAFE (Persisted).")

    def update_history(self, df_current: pd.DataFrame):
        if df_current.empty: return
        self.history_buffer = pd.concat([self.history_buffer, df_current])
        self.history_buffer = self.history_buffer.groupby('host').tail(self.max_window).reset_index(drop=True)

    def evaluate(self, df_current: pd.DataFrame) -> pd.DataFrame:
        if df_current.empty: return pd.DataFrame()
        self.update_history(df_current)

        anomalies = []
        
        # Calculate individual stats
        stats = self.history_buffer.groupby('host').agg({
            'cpu_pct': ['mean', 'std'],
            'used_pct': ['mean', 'std']
        })
        stats.columns = ['_'.join(col).strip() for col in stats.columns.values]
        df_eval = df_current.set_index('host').join(stats)
        
        for host, row in df_eval.iterrows():
            # --- BEHAVIORAL CPU CHECK ---
            cpu_val = row['cpu_pct']
            top_proc = row.get('top_process', 'unknown')
            
            # 1. CHECK SAFE-LIST (The Learning Fix)
            if self.safe_processes.get((host, top_proc)):
                # If AI already said this process is safe, we ignore it even if CPU is 100%
                continue

            # 2. SLOPE ANALYSIS (Cliff vs Square)
            host_hist = self.history_buffer[self.history_buffer['host'] == host]
            if len(host_hist) >= 10:
                y = host_hist['cpu_pct'].values
                x = np.arange(len(y))
                slope = np.polyfit(x, y, 1)[0]
                
                # Logic:
                # If slope is near 0, it's a "Square Wave" (Steady Cron/User load).
                # If slope is POSITIVE and high, it's a "Cliff" (Likely a Bug/Leak).
                is_rising_cliff = slope > 0.5 # Gaining 0.5% CPU every 5 seconds
                
                z_cpu = (cpu_val - row['cpu_pct_mean']) / (row['cpu_pct_std'] if row['cpu_pct_std'] > 0 else 1.0)
                
                # We only alert if it's a rising cliff OR a catastrophic limit break (>95%)
                if (z_cpu > 3.0 and is_rising_cliff) or cpu_val > 95.0:
                    anomalies.append({
                        "host": host,
                        "metric": "cpu",
                        "value": cpu_val,
                        "top_process": top_proc,
                        "reason": f"Rising CPU Cliff: {cpu_val:.1f}% (Slope: {slope:.2f})",
                        "severity": "HIGH"
                    })

            # --- DISK TRENDING ---
            # (Same logic as before, but keeping it for completeness)
            if len(host_hist) >= 5:
                dy = host_hist['used_pct'].values
                dx = np.arange(len(dy))
                d_slope = np.polyfit(dx, dy, 1)[0]
                ttf = (100.0 - row['used_pct']) / d_slope if d_slope > 0 else float('inf')
                
                if (ttf < 240 and d_slope > 0) or row['used_pct'] > 98.0:
                    anomalies.append({
                        "host": host,
                        "metric": "disk",
                        "value": row['used_pct'],
                        "reason": f"Disk Exhaustion Prediction (TTF: {ttf:.1f} ticks)",
                        "severity": "CRITICAL"
                    })

        return pd.DataFrame(anomalies)