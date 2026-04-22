from datetime import datetime
import time
from eview.ingestion import fetch_dummy_live_telemetry, fetch_live_telemetry, fetch_14_day_history, fetch_14_day_history_dummy, fetch_live_telemetry_dynamic
from eview.baseline_evaluator import BaselineEvaluator
from eview.agents.graph import aiops_graph
import pandas as pd
import numpy as np

def run_pipeline():
    print("=========================================")
    print(" Eview Alert AIOps Agentic Flow Started  ")
    print("=========================================")
    
    evaluator = BaselineEvaluator()
    # historical_data = fetch_14_day_history()
    print("fetching historical data...")  
    historical_data = fetch_14_day_history_dummy()

    evaluator.build_14_day_baseline(historical_data)
    
    print("\nStarting real-time monitoring loop...")
    try:
        while True:

            # df_live = fetch_live_telemetry()

            # df_live = fetch_dummy_live_telemetry()  

            df_live = fetch_live_telemetry_dynamic()
            
           
            if not df_live.empty:
                anomalies = evaluator.detect_anomalies(df_live) 
                if anomalies.empty:
                    print("Status: Normal. No statistical anomalies detected.")
                else:
                    for _, anomaly in anomalies.iterrows():
                        print(f"[!] STATISTICAL ANOMALY on {anomaly['host']} at {anomaly['path']}")
                        print(f"    Current: {anomaly['used_pct']:.1f}% | Normal for this hour: {anomaly['median']:.1f}% | Z-Score: {anomaly['robust_z_score']:.2f}")
                        
                        initial_state = {
                            "anomaly_data": anomaly.to_dict(),
                            "decision": None,
                            "is_safe_to_execute": False,
                            "execution_result": ""
                        }
                        
                        final_state = aiops_graph.invoke(initial_state)
                        
                        decision = final_state['decision']
                        print(f"  -> Gemini Action: {decision.recommended_action} (Confidence: {decision.confidence_score}%)")
                        print(f"  -> Execution: {final_state['execution_result']}")
            else:
                current_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                print(f"[{current_time}] Status: No live telemetry received. Monitoring idle...")
                
                
            time.sleep(15) 
            
    except KeyboardInterrupt:
        print("\nPipeline stopped by user. Shutting down gracefully.")



def generate_scale_telemetry():
    print("Generating 1.2 million rows of high-frequency telemetry (Global/Non-Seasonal)...")
    print()
    
    server_profiles = [
        {"host": "enrmzmue.example.com", "device": "dm-0", "fstype": "xfs", "path": "/data", "total": 2198922592256, "base": 87.0},
        {"host": "bujlbaoi.example.com", "device": "dm-1", "fstype": "xfs", "path": "/data2", "total": 8793951830016, "base": 28.0},
        {"host": "qtbduoza.example.com", "device": "efivarfs", "fstype": "efivarfs", "path": "/sys/firmware/efi/efivars", "total": 262128, "base": 12.0},
        {"host": "mzpsrwrgh.example.com", "device": "sda1", "fstype": "vfat", "path": "/boot/efi", "total": 268152832, "base": 2.0},
        {"host": "cvkzaahl.example.com", "device": "sda2", "fstype": "xfs", "path": "/boot", "total": 603979776, "base": 46.0},
        {"host": "ktkzessn.example.com", "device": "sda3", "fstype": "xfs", "path": "/", "total": 6538919936, "base": 43.0},
        {"host": "ntinfnwv.example.com", "device": "sda5", "fstype": "xfs", "path": "/var", "total": 5807013888, "base": 18.0},
        {"host": "pkwvcfzs.example.com", "device": "dm-0", "fstype": "xfs", "path": "/data", "total": 2198922592256, "base": 88.0},
        {"host": "cnzkiiur.example.com", "device": "dm-1", "fstype": "xfs", "path": "/data2", "total": 8793951830016, "base": 28.0},
        {"host": "zoamhdec.example.com", "device": "efivarfs", "fstype": "efivarfs", "path": "/sys/firmware/efi/efivars", "total": 262128, "base": 12.0}
    ]

    # 14 days * 24 hrs * 60 mins * 6 segments of 10-sec = 120,960 intervals
    periods = 120960 
    timestamps = pd.date_range(end=pd.Timestamp.now(tz='UTC'), periods=periods, freq='10s')
    
    # Format exactly as InfluxDB strings
    string_times = timestamps.strftime('%Y-%m-%dT%H:%M:%SZ')

    all_dataframes = []

    for p in server_profiles:
        # 1. Start with the base usage for this specific server
        pct = np.full(periods, p['base'])
        
        # 2. Add Jitter: Simulate constant background noise instead of daily seasonality
        pct += np.random.uniform(-1.5, 1.5, periods)
        
        # 3. Inject Anomalies: 0.05% chance of a massive spike (to test the MAD logic)
        anomaly_mask = np.random.rand(periods) > 0.9995
        pct[anomaly_mask] = np.random.uniform(92.0, 99.0, np.sum(anomaly_mask))
        
        # Ensure we don't accidentally go over 100% or under 0%
        pct = np.clip(pct, 0.0, 100.0)
        
        # Calculate raw bytes used
        used_bytes = (pct / 100.0) * p['total']

        # Build the DataFrame for this specific host
        df_host = pd.DataFrame({
            "_time": string_times,
            "device": p['device'],
            "fstype": p['fstype'],
            "host": p['host'],
            "path": p['path'],
            "total": p['total'],
            "used": used_bytes.astype(np.int64),
            "used_pct": pct
        })
        all_dataframes.append(df_host)

    # Combine all 10 servers into one massive table
    final_df = pd.concat(all_dataframes, ignore_index=True)
    
    # Sort by time to perfectly replicate a real database query
    final_df.sort_values(by="_time", inplace=True)
    final_df.reset_index(drop=True, inplace=True)
    
    print(f"Success! Generated {len(final_df)} rows of data.")
    print()
    return final_df




if __name__ == "__main__":
    # start the production pipeline; no hardcoded demos
    run_pipeline()


    # df = (fetch_14_day_history_dummy())
    # df_1 = df.host.unique()
    # print(df_1.shape)
    # print(df.shape)

    # host_stats = df.groupby('host').agg({
    #     'host': 'count'
    # }).rename(columns={'host': 'record_count'})

    # print(host_stats)

    # df_live = fetch_dummy_live_telemetry()
    # print(df_live.shape)
    # print(df_live)