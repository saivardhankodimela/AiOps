import pandas as pd
import numpy as np
import asyncio
import os
from eview.logger_config import setup_logger
from eview.inventory import inventory

logger = setup_logger("Ingestion")

# --- MOCK INFLUXDB FOR LOGS ---
# --- DYNAMIC LOG GENERATOR ---
async def fetch_recent_logs_from_influx(host: str, path: str, context_type: str = "cpu", t_spike: str = "", top_process: str = "unknown") -> str:
    """
    Expert: Generates dynamic logs that match the specific anomaly being simulated.
    """
    logger.info(f"Generating dynamic logs for {host} ({top_process} on {path})...")
    await asyncio.sleep(0.5)
    
    timestamp = pd.Timestamp.now().strftime('%Y-%m-%d %H:%M:%S')
    
    if context_type == "cpu":
        if top_process == "python":
            reason = "RecursionError: maximum recursion depth exceeded in comparison"
        elif top_process == "java":
            reason = "OutOfMemoryError: Java heap space - full GC cycling"
        elif top_process == "nginx":
            reason = "Worker process 1234 exited on signal 11 (Segmentation fault)"
        elif "redis" in top_process:
            reason = "OOM command not allowed when used memory > 'maxmemory'"
        elif "postgres" in top_process:
            reason = "FATAL: remaining connection slots are reserved for non-replication superuser connections"
        else:
            reason = f"Unexpected high load detected for {top_process}"
            
        logs = f"[{timestamp}] [CRITICAL] {host} | {top_process} | {reason}\n" * 20
        
    elif context_type == "disk":
        logs = f"[{timestamp}] [ERROR] {host} | Path {path} is filling rapidly due to unrotated .log files.\n"
        logs += f"[{timestamp}] [INFO] Cleaning up older archives failed: Permission Denied.\n"
        logs = logs * 15
        
    else:
        logs = f"[{timestamp}] [INFO] {host} | Standard operational logs for {context_type}.\n" * 10
        
    return logs

# --- MOCK GCS UPLOAD ---
async def upload_to_gcs(local_filepath: str, bucket_name: str = "aiops-archive-logs") -> bool:
    """
    MOCK: Simulates uploading a file to Google Cloud Storage with a 90-day retention policy.
    """
    logger.info(f"Initiating upload of {local_filepath} to gs://{bucket_name}/...")
    await asyncio.sleep(1) # Simulate upload time
    logger.info(f"Upload successful for {local_filepath}. 200 OK.")
    return True

# --- LOCAL SIMULATION GENERATOR ---
class LocalTelemetrySimulator:
    def __init__(self):
        self.step = 0
        self.state = {}
        self._refresh_profiles()
        
    def _refresh_profiles(self):
        current_inventory = inventory.get_all()
        for p in current_inventory:
            host = p['host']
            if host not in self.state:
                self.state[host] = {
                    "disk": p['base'],
                    "cpu": 20.0,
                    "top_proc": "systemd"
                }

    def get_next_telemetry(self) -> pd.DataFrame:
        self.step += 1
        self._refresh_profiles()
        current_time = pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%dT%H:%M:%SZ')
        
        # 1. LOAD MANUAL CONTROL (If exists)
        overrides = {}
        if os.path.exists("live_control.json"):
            try:
                with open("live_control.json", "r") as f:
                    overrides = json.load(f) # Map of host -> {cpu, disk, proc}
            except: pass

        data = []
        for p in inventory.get_all():
            host = p['host']
            
            # Use override if present, else use jitter
            if host in overrides:
                o = overrides[host]
                self.state[host]["cpu"] = o.get("cpu", self.state[host]["cpu"])
                self.state[host]["disk"] = o.get("disk", self.state[host]["disk"])
                self.state[host]["top_proc"] = o.get("process", "python")
            else:
                # Natural Jitter
                self.state[host]["cpu"] += np.random.uniform(-1, 1)
                self.state[host]["cpu"] = max(10, min(95, self.state[host]["cpu"]))
                self.state[host]["disk"] += np.random.uniform(-0.01, 0.01)
                self.state[host]["top_proc"] = "nginx" if self.step % 2 == 0 else "java"

            data.append({
                "_time": current_time,
                "host": host,
                "path": p['path'],
                "used_pct": self.state[host]["disk"],
                "cpu_pct": self.state[host]["cpu"],
                "top_process": self.state[host]["top_proc"],
                "instance_count": 1
            })
            
        return pd.DataFrame(data)

# Global simulator instance
simulator = LocalTelemetrySimulator()

def initialize_mock_filesystem():
    """Expert: Ensures test_logs directory and dummy files exist for remediation testing."""
    if not os.path.exists("test_logs"):
        os.makedirs("test_logs")
    for profile in inventory.get_all():
        host_dir = os.path.join("test_logs", profile["host"])
        if not os.path.exists(host_dir):
            os.makedirs(host_dir)
        for i in range(10):
            log_path = os.path.join(host_dir, f"app_{i}.log")
            if not os.path.exists(log_path):
                with open(log_path, "w") as f:
                    f.write(f"Sample log data {i} for {profile['host']}")

# Initialize on import
initialize_mock_filesystem()