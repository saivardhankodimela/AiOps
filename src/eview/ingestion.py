import pandas as pd
import numpy as np
import time
import os

# --- MOCK INFLUXDB FOR LOGS ---
def fetch_recent_logs_from_influx(host: str, path: str, context_type: str = "disk", t_spike: str = "") -> str:
    """
    MOCK: Simulates querying InfluxDB for the logs.
    Implements Spike-Centric Windowing: T_spike - 30s to T_spike + 10s.
    Caps payload at 32KB.
    """
    print(f"\n[InfluxDB Mock] Fetching logs around {t_spike} for {host} ({context_type})...")
    time.sleep(1) # simulate network latency
    
    logs = ""
    if context_type == "process":
        logs = """
        2026-04-21 10:00:01 [INFO] billing-service starting...
        2026-04-21 10:00:01 [WARN] Port 8080 already in use!
        2026-04-21 10:00:02 [ERROR] Failed to bind to 0.0.0.0:8080. Process crashed.
        2026-04-21 10:00:02 [INFO] Kubernetes restarting pod...
        2026-04-21 10:00:03 [ERROR] Failed to bind to 0.0.0.0:8080. Process crashed.
        (x145 more identical lines indicating a CrashLoopBackOff)
        """
    elif context_type == "cpu":
        logs = """
        2026-04-21 11:30:00 [INFO] Accepted connection from 192.168.1.100
        2026-04-21 11:30:01 [INFO] Processing request /api/v1/checkout
        2026-04-21 11:30:01 [INFO] Transaction successful.
        2026-04-21 11:30:02 [INFO] Accepted connection from 10.0.0.55
        2026-04-21 11:30:02 [INFO] Processing request /api/v1/checkout
        2026-04-21 11:30:02 [INFO] Transaction successful.
        (x145 more identical lines indicating massive legitimate traffic)
        """
    else:
        # Disk context
        logs = """
        2026-04-21 12:45:00 [ERROR] NullReferenceException in module PaymentGateway.
        2026-04-21 12:45:00 [ERROR] Stacktrace: at line 452 in gateway.py
        2026-04-21 12:45:00 [ERROR] NullReferenceException in module PaymentGateway.
        2026-04-21 12:45:00 [ERROR] Stacktrace: at line 452 in gateway.py
        (x145 more identical lines indicating an infinite error loop rapidly filling the disk)
        """
    
    # Simulate Byte-Size Truncator (cap at 32000 bytes)
    if len(logs.encode('utf-8')) > 32000:
        logs = logs[:32000]
        
    return logs

# --- MOCK GCS UPLOAD ---
def upload_to_gcs(local_filepath: str, bucket_name: str = "aiops-archive-logs") -> bool:
    """
    MOCK: Simulates uploading a file to Google Cloud Storage with a 90-day retention policy.
    """
    print(f"\n[GCS Mock] Initiating upload of {local_filepath} to gs://{bucket_name}/...")
    time.sleep(2) # Simulate upload time
    print(f"[GCS Mock] Upload successful. 200 OK. Retention policy set to 90 days.")
    return True

# --- LOCAL SIMULATION GENERATOR ---
class LocalTelemetrySimulator:
    """
    Simulates a time-series database returning live data point-by-point.
    """
    def __init__(self, scenario="disk_spike"):
        self.scenario = scenario
        self.step = 0
        
        # Using the provided InfluxDB profiles
        self.profiles = [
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
        
        self.state = {}
        for p in self.profiles:
            # Initialize state with base disk usage, and random normal cpu/instances
            self.state[p['host']] = {
                "disk": p['base'],
                "cpu": np.random.uniform(20.0, 45.0),
                "instances": 1
            }
        
    def get_next_telemetry(self) -> pd.DataFrame:
        self.step += 1
        current_time = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ')
        
        data = []
        for p in self.profiles:
            host = p['host']
            
            # Introduce slight natural jitter
            self.state[host]["disk"] += np.random.uniform(-0.1, 0.1)
            self.state[host]["disk"] = max(0, min(100, self.state[host]["disk"]))
            
            self.state[host]["cpu"] += np.random.uniform(-2.0, 2.0)
            self.state[host]["cpu"] = max(0, min(100, self.state[host]["cpu"]))
            
            # --- SCENARIOS ---
            if self.scenario == "disk_spike" and host == "enrmzmue.example.com":
                if self.step > 5:
                    self.state[host]["disk"] += 1.5 # Rapid fill! 1.5% every interval
                    self.state[host]["disk"] = min(100, self.state[host]["disk"])
                    
            elif self.scenario == "cpu_spike" and host == "bujlbaoi.example.com":
                if self.step > 5:
                    self.state[host]["cpu"] = 99.9 # Sudden CPU lockup
                    
            elif self.scenario == "duplicate_process" and host == "ktkzessn.example.com":
                if self.step > 5:
                    self.state[host]["instances"] = 3 # Sudden duplicates
                    
            data.append({
                "_time": current_time,
                "host": host,
                "path": p['path'],
                "used_pct": self.state[host]["disk"],
                "cpu_pct": self.state[host]["cpu"],
                "instance_count": self.state[host]["instances"]
            })
            
        return pd.DataFrame(data)

# Global simulator instance to allow tools to mutate the simulation state directly
simulator = LocalTelemetrySimulator(scenario="disk_spike")