# Autonomous AIOps Agentic Pipeline

Welcome to the Autonomous AIOps pipeline. This project is a fully automated, multi-agent AI system designed to monitor infrastructure health, detect statistical anomalies in server metrics, and autonomously execute remediations (such as killing runaway processes or compressing logs) with policy guardrails.

---

## 🚀 What It Is Doing

The application operates in a continuous polling loop, executing the following workflow:

1. **Telemetry Ingestion**: Gathers live server metrics (CPU, Disk Usage, Process instances).
2. **Baseline Evaluation**: The `AIOpsAnalyticsEngine` analyzes the telemetry in real-time, checking for statistical anomalies (Z-Score deviations) or hard threshold breaches.
3. **Contextual Log Retrieval**: When an anomaly is detected, the system automatically pulls the last 150 log lines for the failing server from a time-series database (InfluxDB).
4. **AI Agentic Reasoning**: The data and logs are routed to a LangGraph-powered AI (Gemini). The AI analyzes the log stack traces and metric data to formulate a Root Cause Analysis (RCA) and selects a remediation tool with a confidence score.
5. **Policy Guardrails**: The LLM's decision is vetted against hardcoded safety checks (e.g., verifying paths against a whitelist, preventing infinite loops by not repeating the same failed action).
6. **Execution**: The system executes the selected tool (e.g., `compress_to_gcs`, `kill_process`) to resolve the server failure.

---

## 🧪 How We Are Passing Dummy Data (For Now)

Because this is a localized development environment, we rely on three mock mechanisms to supply data safely without requiring live infrastructure:

1. **`LocalTelemetrySimulator`**: Instead of pulling from a live Prometheus instance, this class generates fake server clusters in-memory. Every 5 seconds, it increments disk/CPU usage with a slight random jitter. At step 6, it artificially spikes the data to trigger an anomaly.
2. **Mock InfluxDB & GCS**: The functions `fetch_recent_logs_from_influx()` and `upload_to_gcs()` are simulated. Instead of making real network calls, they return hardcoded log strings (like a simulated `NullReferenceException` loop) and `time.sleep()` to mimic network latency.
3. **Mock File System**: Upon startup, the app creates a `test_logs/` directory, generating 10 physical `.log` files for every simulated server. This allows the AI's `compress_to_gcs` tool to actually zip and delete real local files to demonstrate disk space recovery.

---

## 🛠️ How to Test It

### 1. Prerequisites
Ensure you have activated your virtual environment and that your `.env` file contains your valid `GEMINI_API_KEY`.

```powershell
uv sync
.\.venv\Scripts\activate
```

### 2. Run the Application
Start the monitoring loop. The script is configured to run for a 10-minute maximum cycle.
```powershell
$env:PYTHONPATH="src"
python -u src/main.py
```

### 3. Automatic Testing
Once you run the script, simply watch the terminal. The simulator will establish a normal baseline for ~30 seconds, and then artificially spike a server's disk usage. You will see the AI graph intercept the failure, fetch logs, read the RCA, and either kill the process or navigate to `test_logs/` to compress the log files.

### 4. Manual Testing (Injecting Custom Anomalies)
We added a feature allowing you to instantly trigger custom anomalies on demand using the `live_telemetry.json` file. 

1. Start `src/main.py` in your terminal.
2. Open `live_telemetry.json`.
3. Paste the following JSON array into the file and hit Save (`Ctrl+S`):

```json
[
  {
    "_time": "2026-04-22T12:00:00Z",
    "host": "manual-test.example.com",
    "path": "/data",
    "used_pct": 20.0,
    "cpu_pct": 99.9,
    "instance_count": 1
  }
]
```
The application will instantly detect the file, read your custom telemetry, and route it to the AI for diagnostics. The JSON file will automatically wipe itself clean so it doesn't double-trigger.

---

## 🏢 How to Make It Production Ready

To transition this pipeline from a local simulation into an enterprise-grade production service, the following changes must be implemented:

1. **Connect Real Data Sources**:
   - Replace `LocalTelemetrySimulator` with the official Python client for Prometheus or Datadog to fetch live `df_live` dataframes.
   - Replace `fetch_recent_logs_from_influx` with actual `InfluxDBClient` or Elasticsearch queries to grab real stack traces.

2. **Deploy Actual Remediation Tools**:
   - Update `src/eview/agents/tools.py`. Replace print statements with actual infrastructure commands using `paramiko` (for SSH executions), Kubernetes Python Client (to restart pods), or Google Cloud Storage SDK (to actually upload zipped logs to `gs://your-bucket`).

3. **Persistent Memory State**:
   - Currently, `ACTION_MEMORY` (which prevents the AI from getting stuck in an infinite remediation loop) is stored in a Python dictionary. For production, migrate this to a Redis cache or a PostgreSQL database so memory persists across application restarts.

4. **Adjust Polling Intervals**:
   - Change the monitoring loop's `time.sleep(5)` to a more realistic `time.sleep(60)` or rely on a webhook-based alert trigger rather than constant polling.
   - Remove the 10-minute timeout limit (`time.time() - start_time < 600`), replacing it with a robust `while True` loop backed by a process manager like systemd or Docker.
