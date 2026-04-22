import pandas as pd
import numpy as np
from influxdb_client import InfluxDBClient
from eview import config
import os, json

def fetch_live_telemetry() -> pd.DataFrame:
    """Fetches ONLY the last 5 minutes of data for fast polling."""
    client = InfluxDBClient(url=config.INFLUX_URL, token=config.INFLUX_TOKEN, org=config.INFLUX_ORG)
    query = f'''
        from(bucket: "{config.INFLUX_BUCKET}")
        |> range(start: -5m)
        |> filter(fn: (r) => r._measurement == "disk_metrics")
        |> pivot(rowKey:["_time", "host", "path"], columnKey: ["_field"], valueColumn: "_value")
    '''
    try:
        query_api = client.query_api()
        return query_api.query_data_frame(query)
    except Exception as e:
        print(f"[Error] Live fetch failed: {e}")
        return pd.DataFrame()
    finally:
        client.close()

def fetch_dummy_live_telemetry() -> pd.DataFrame:
    """Generates synthetic live telemetry for testing the pipeline without InfluxDB."""
    # Generate dummy live data for ~30 mins with controlled anomalies
    now = pd.Timestamp.now(tz='UTC')
    live_periods = 180  # 30 mins * 60 secs
    live_timestamps = pd.date_range(end=now, periods=live_periods, freq='10s')
    live_string_times = live_timestamps.strftime('%Y-%m-%dT%H:%M:%SZ')

    live_data = []
    for p in [
        {"host": "enrmzmue.example.com", "device": "dm-0", "fstype": "xfs", "path": "C:\\Users\\saiva\\Documents\\Python\\Eview-Agents\\test_logs\\serverA", "total": 2198922592256, "base": 87.0},
        {"host": "bujlbaoi.example.com", "device": "dm-1", "fstype": "xfs", "path": "C:\\Users\\saiva\\Documents\\Python\\Eview-Agents\\test_logs\\serverB", "total": 8793951830016, "base": 28.0}
    ]:
        pct = np.full(live_periods, p['base'])
        pct += np.random.uniform(-1.0, 1.0, live_periods)
        
        # Anomalies in first 3 mins (0-18 intervals)
        pct[0:18] += np.where(np.random.rand(18) > 0.5, np.random.uniform(8.0, 15.0, 18), 0)
        
        # No anomalies in next 5 mins (18-48 intervals)
        # (already handled by base + jitter)
        
        # Anomalies in next 1 min (48-54 intervals)
        pct[48:54] += np.where(np.random.rand(6) > 0.3, np.random.uniform(10.0, 18.0, 6), 0)
        
        pct = np.clip(pct, 0.0, 100.0)
        used_bytes = (pct / 100.0) * p['total']
        
        live_data.append(pd.DataFrame({
            "_time": live_string_times,
            "device": p['device'],
            "fstype": p['fstype'],
            "host": p['host'],
            "path": p['path'],
            "total": p['total'],
            "used": used_bytes.astype(np.int64),
            "used_pct": pct
        }))

    df_live1 = pd.concat(live_data, ignore_index=True)
    df_live1.sort_values(by="_time", inplace=True)
    df_live1.reset_index(drop=True, inplace=True)        
    
    return df_live1


def fetch_live_telemetry_dynamic() -> pd.DataFrame:
    """Reads current server state from a live JSON file with error handling."""
    config_file = "live_telemetry.json"
    
    if not os.path.exists(config_file):
        with open(config_file, "w") as f:
            f.write("[]")

    try:
        with open(config_file, "r") as f:
            content = f.read().strip()
            if not content:
                return pd.DataFrame()
            live_list = json.loads(content)
        
        with open(config_file, "w") as f:
            f.write("[]")

        df = pd.DataFrame(live_list)
        df["_time"] = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ')
        return df
    except json.JSONDecodeError:
        print("[Warning] live_telemetry.json is empty or invalid. Skipping this poll...")
        return pd.DataFrame()
    except Exception as e:
        print(f"[Error] Unexpected error reading telemetry: {e}")
        return pd.DataFrame()
    

def fetch_14_day_history_dummy() -> pd.DataFrame:
    """Return synthetic 14‑day telemetry for all servers, used for development.

    This mirrors the behaviour of :func:`generate_scale_telemetry` from
    ``main.py`` but lives in the ingestion module so that the pipeline can
    pull its baseline data without importing the script.
    """
    import pandas as pd, numpy as np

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

    # 14 days worth of per-second data:
    # 14 * 24 * 3600 = 1,209,600 intervals
    periods = 14 * 24 * 3600
    timestamps = pd.date_range(end=pd.Timestamp.now(tz='UTC'), periods=periods, freq='1s')
    string_times = timestamps.strftime('%Y-%m-%dT%H:%M:%SZ')

    all_dataframes = []
    for p in server_profiles:
        pct = np.full(periods, p['base'])
        pct += np.random.uniform(-1.5, 1.5, periods)
        anomaly_mask = np.random.rand(periods) > 0.9995
        pct[anomaly_mask] = np.random.uniform(92.0, 99.0, np.sum(anomaly_mask))
        pct = np.clip(pct, 0.0, 100.0)
        used_bytes = (pct / 100.0) * p['total']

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

    final_df = pd.concat(all_dataframes, ignore_index=True)
    final_df.sort_values(by="_time", inplace=True)
    final_df.reset_index(drop=True, inplace=True)
    return final_df

def fetch_14_day_history() -> pd.DataFrame:
    """Fetches 14 days of data to build the baseline. Runs rarely."""
    client = InfluxDBClient(url=config.INFLUX_URL, token=config.INFLUX_TOKEN, org=config.INFLUX_ORG)
    
    # We use aggregateWindow to pull hourly averages from Influx to prevent crashing Pandas with millions of raw rows
    query = f''' from(bucket: "disk_telemetry")
    |> range(start: -14d)
    |> filter(fn: (r) => r._measurement == "disk_telemetry")
    |> filter(fn: (r) => r._field == "used_pct")
    |> aggregateWindow(every: 1h, fn: mean, createEmpty: false)
    |> pivot(
        rowKey:["_time", "host", "device", "fstype", "path"], 
        columnKey: ["_field"], 
        valueColumn: "_value"
    )  
    '''
   
    try:
        print("Fetching 14 days of historical data from InfluxDB. This may take a moment...")
        query_api = client.query_api()
        return query_api.query_data_frame(query)
    except Exception as e:
        print(f"[Error] Historical fetch failed: {e}")
        return pd.DataFrame()
    finally:
        client.close()