import os
from langchain_core.tools import tool
from eview.ingestion import upload_to_gcs, simulator

import zipfile
import glob

@tool
async def compress_to_gcs(host: str, path: str) -> str:
    """Compresses logs and uploads to GCS with 90-day retention."""
    print(f"\n[Tool Execution] compress_to_gcs triggered for {host} at {path}")
    
    host_log_dir = os.path.join("test_logs", host)
    log_files = glob.glob(os.path.join(host_log_dir, "*.log"))
    
    if not log_files:
        return f"[WARNING] No log files found to compress for {host}."

    gz_file = os.path.join(host_log_dir, "archived_logs.zip")
    os.makedirs(host_log_dir, exist_ok=True)
    
    try:
        with zipfile.ZipFile(gz_file, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for f in log_files:
                zipf.write(f, os.path.basename(f))
                
        for f in log_files:
            os.remove(f)
            
        print(f"  -> Compressed {len(log_files)} files into {gz_file} and deleted originals.")
    except Exception as e:
        return f"[ERROR] Compression failed: {e}"
    
    # Simulate upload to GCS (NOW ASYNC)
    success = await upload_to_gcs(gz_file)
    
    if success:
        if host in simulator.state:
            simulator.state[host]["disk"] = 40.0 # reset disk back to normal
        return f"[SUCCESS] Compressed logs in {path} and uploaded to GCS. Local files deleted, saving disk space."
    else:
        return f"[ERROR] GCS upload failed. Local files retained."

@tool
async def kill_process(host: str, process_name: str) -> str:
    """Forces termination of duplicate processes."""
    print(f"\n[Tool Execution] kill_process triggered for {host} ({process_name})")
    if host in simulator.state:
        simulator.state[host]["cpu"] = 30.0 # recovered CPU
        simulator.state[host]["instances"] = 1 # fixed instances
    return f"[SUCCESS] Gracefully terminated duplicate instances of {process_name} on {host}."

@tool
async def graceful_restart(host: str, service_name: str) -> str:
    """Executes a rolling restart of a service using SIGTERM."""
    print(f"\n[Tool Execution] graceful_restart triggered for {host} ({service_name})")
    if host in simulator.state:
        simulator.state[host]["cpu"] = 30.0
    return f"[SUCCESS] Sent SIGTERM to {service_name} on {host}. Rolling restart completed."

@tool
async def escalate_to_human(host: str, reason: str) -> str:
    """Creates an incident ticket for manual review."""
    print(f"\n[Tool Execution] escalate_to_human triggered for {host}")
    return f"[ALERT] Escalated to operators for {host}. Reason: {reason}"