import asyncio
import os
import json
import pandas as pd
from fastapi import FastAPI, WebSocket
from fastapi.staticfiles import StaticFiles
from eview.web_server import fleet_state, FleetState
from eview.baseline_evaluator import AIOpsAnalyticsEngine
from eview.ingestion import simulator, fetch_recent_logs_from_influx
from eview.incident_manager import IncidentTracker
from eview.agents.graph import app as agent_graph
from eview.logger_config import setup_logger
from eview.inventory import inventory
import uvicorn

logger = setup_logger("AIOps-Web")

app = FastAPI()
app.mount("/static", StaticFiles(directory="src/static"), name="static")

# Initialize Tracker
tracker = IncidentTracker()

async def run_agent_graph(anomaly: dict):
    """
    Core AI Remediation Logic.
    Returns the final state for the Tracker to learn from.
    """
    host = anomaly["host"]
    metric = anomaly["metric"]
    logger.info(f"  [AI Task] Analyzing {host} ({metric})...")
    
    try:
        # 1. Fetch Context Logs
        logs = await fetch_recent_logs_from_influx(
            host=host, 
            path=anomaly.get("path", "/"), 
            context_type=metric,
            t_spike=anomaly.get("_time", ""),
            top_process=anomaly.get("top_process", "unknown")
        )
        
        # 2. Invoke LangGraph
        inputs = {
            "anomaly": anomaly,
            "context_logs": logs,
            "decision": None,
            "execution_log": []
        }
        
        fleet_state.add_log(host, f"AI analysis started for {metric}")
        result = await agent_graph.ainvoke(inputs)
        
        # 3. Log results to Web UI
        fleet_state.add_log(host, f"AI Decision: {result.get('decision')} (Conf: {result.get('confidence', 0)}%)")
        
        return {
            "execution_log": result.get("execution_log", []),
            "reasoning": result.get("reasoning", "No reasoning provided."),
            "action_taken": result.get("decision", "analyzed"),
            "confidence": result.get("confidence", 0)
        }
        
    except Exception as e:
        logger.error(f"  [AI Task Failed] {host}: {e}")
        fleet_state.add_log(host, f"AI analysis failed: {str(e)}")
        raise e

# Link Tracker and Agent
tracker.agent_executor = run_agent_graph

@app.get("/api/snapshot")
async def get_snapshot():
    lc = len(tracker.analytics_engine.safe_processes) if tracker.analytics_engine else 0
    return fleet_state.get_snapshot(lc, tracker.history)

@app.get("/api/inventory")
async def get_inventory():
    return inventory.get_all()

@app.post("/api/inventory")
async def add_to_inventory(server: dict):
    success = inventory.add_server(server['host'], server['path'], server.get('base', 20.0))
    return {"status": "success" if success else "already_exists"}

@app.delete("/api/inventory/{host}")
async def remove_from_inventory(host: str, path: str = None):
    success = inventory.remove_server(host, path)
    return {"status": "success" if success else "not_found"}

@app.get("/api/simulation")
async def get_sim_control():
    if os.path.exists("live_control.json"):
        with open("live_control.json", "r") as f:
            return json.load(f)
    return {}

@app.post("/api/simulation")
async def update_sim_control(data: dict):
    with open("live_control.json", "w") as f:
        json.dump(data, f, indent=4)
    return {"status": "success"}

@app.websocket("/ws/fleet")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            lc = len(tracker.analytics_engine.safe_processes) if tracker.analytics_engine else 0
            await websocket.send_json(fleet_state.get_snapshot(lc, tracker.history))
            await asyncio.sleep(2)
    except Exception:
        pass

async def async_producer():
    """Main Orchestrator: Telemetry Ingestion -> Analysis -> Remediation."""
    analytics = AIOpsAnalyticsEngine()
    # Link analytics to tracker so they can "teach" each other
    tracker.analytics_engine = analytics
    
    logger.info("AIOps Core Orchestrator Started.")
    
    while True:
        try:
            # 1. Ingest Data
            df = simulator.get_next_telemetry()
            
            # 2. Check for manual demo overrides
            if os.path.exists("live_telemetry.json") and os.path.getsize("live_telemetry.json") > 10:
                with open("live_telemetry.json", "r") as f:
                    manual_data = json.load(f)
                if manual_data:
                    df = pd.DataFrame(manual_data)
                    logger.info("!!! LIVE DEMO: Anomaly Injected !!!")
                    with open("live_telemetry.json", "w") as f:
                        json.dump([], f)

            # 3. Update Visual Fleet State
            for _, row in df.iterrows():
                fleet_state.update_host(row['host'], row.to_dict())

            # 4. Behavioral Analysis (Individual Baselines + Slopes)
            anomalies = analytics.evaluate(df)
            
            # 5. Incident Lifecycle Management (Deduplication & Escalation)
            await tracker.resolve_healthy(anomalies.to_dict('records') if not anomalies.empty else [])
            
            for _, anomaly in anomalies.iterrows():
                await tracker.process_anomaly(anomaly.to_dict())
            
            await asyncio.sleep(5)
        except Exception as e:
            logger.error(f"Orchestrator Loop Error: {e}")
            await asyncio.sleep(5)

@app.on_event("startup")
async def startup_event():
    asyncio.create_task(async_producer())

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
