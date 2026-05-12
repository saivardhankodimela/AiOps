# 🚀 AIOps Agentic Pipeline: Demo Guide

This guide outlines the steps to perform a live demonstration of the Autonomous AIOps Agentic Pipeline.

## 📋 Prerequisites
1. Ensure your `.env` file has a valid `GEMINI_API_KEY`.
2. Ensure dependencies are installed: `uv sync`.

## 🛠️ Demo Steps

### 1. Start the Pipeline
Open a terminal in the root directory and run:
```powershell
uv run python -u src/main.py
```
*   **What to explain:** Explain that the system is now in "Producer-Consumer" mode. The Producer polls telemetry every 5 seconds, and 5 Consumer Workers are waiting for anomalies.

### 2. Observe the Baseline
Watch the logs for ~30 seconds.
*   **Visual:** You will see "Status: Normal" messages for various hosts.
*   **What to explain:** Highlight the **Predictive Analytics Engine**. It is calculating the "Time-To-Full" (TTF) for every disk and the "Dynamic Median" for CPU in real-time.

### 3. Automatic Anomaly Detection (The Spike)
The simulator is programmed to spike `enrmzmue.example.com` after 5-8 ticks.
*   **Visual:** You will see `!!! ANOMALY DETECTED: Predictive Hard Limit: Disk rapidly filling !!!`
*   **What to explain:** Mention the **Sustain Logic**. The system waits for 3 consecutive anomalous readings to prevent "flapping" alerts before involving the AI.

### 4. AI Reasoning & Remediation
Once the sustain limit is hit, a Worker will pick up the task.
*   **Visual:** Watch for `[Worker 0] Routing to AI Agentic Decision Graph...`.
*   **Observe the RCA:** The AI will analyze simulated logs (containing a `NullReferenceException` loop) and determine that log files are filling the disk.
*   **Tool Execution:** The AI will trigger `compress_to_gcs`.
*   **Recovery:** You will see the metric for `enrmzmue.example.com` drop back to 40% in the next polling cycle.

### 5. Manual Injection (Optional)
To show versatility, you can manually trigger a CPU spike. 
1. Create/Open `live_telemetry.json`.
2. Paste and save the following:
```json
[
  {
    "_time": "2026-05-07T12:00:00Z",
    "host": "manual-server.example.com",
    "path": "/data",
    "used_pct": 20.0,
    "cpu_pct": 99.9,
    "instance_count": 1
  }
]
```
*   **Note:** You must do this **3 times** (save, wait for log, save again) to satisfy the sustain counter.
*   **Visual:** The AI will recommend `kill_process` or `graceful_restart`.

## 🛡️ Key Talking Points for Demo
- **Predictive vs. Reactive:** We don't wait for the disk to be full; we predict it 4 hours in advance.
- **Zero-Trust Security:** The AI is physically blocked by a hardcoded Policy Engine from touching sensitive paths (e.g., `/etc/`).
- **Spike-Centric Windowing:** We only send the AI logs from the exact moment of the spike, saving 90% in token costs.
