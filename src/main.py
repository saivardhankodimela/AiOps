import asyncio
import time
import os
import json
import pandas as pd
from eview.ingestion import LocalTelemetrySimulator, simulator
from eview.baseline_evaluator import AIOpsAnalyticsEngine
from eview.agents.graph import aiops_graph
from eview.incident_manager import IncidentTracker, IncidentState

# Global instances
evaluator = AIOpsAnalyticsEngine()
incident_manager = IncidentTracker()

async def async_producer():
    """Polls telemetry every 5 seconds and pushes anomalies to IncidentManager."""
    print("\n[Producer] Monitoring Loop Active. Polling every 5 seconds...")
    start_time = time.time()
    
    while time.time() - start_time < 600:
        df_live = pd.DataFrame()
        
        # Check for manual telemetry
        if os.path.exists("live_telemetry.json") and os.path.getsize("live_telemetry.json") > 4:
            try:
                with open("live_telemetry.json", "r") as f:
                    manual_data = json.load(f)
                if manual_data:
                    df_live = pd.DataFrame(manual_data)
                    print("\n[INFO] Loaded manual telemetry from live_telemetry.json!")
                    with open("live_telemetry.json", "w") as f:
                        f.write("[]")
            except Exception as e:
                print(f"\n[ERROR] Failed to read live_telemetry.json: {e}")
        
        if df_live.empty:
            df_live = simulator.get_next_telemetry()
        
        if not df_live.empty:
            anomalies = evaluator.evaluate(df_live) 
            
            if anomalies.empty:
                print(f"[{df_live.iloc[0]['_time']}] Status: Normal. No statistical anomalies detected.")
                await incident_manager.resolve_healthy([])
            else:
                active_anomalies = anomalies.to_dict('records')
                await incident_manager.resolve_healthy(active_anomalies)
                for anomaly in active_anomalies:
                    # Send to Incident Manager for sustain logic and queuing
                    await incident_manager.process_anomaly(anomaly)
        else:
            print(f"Status: No live telemetry received. Monitoring idle...")
            
        await asyncio.sleep(5)

async def async_consumer(worker_id: int):
    """Pulls anomalies from IncidentManager priority queue and processes them via LangGraph."""
    while True:
        try:
            priority, timestamp, anomaly = await incident_manager.queue.get()
            
            print(f"\n[Worker {worker_id}] Handling Anomaly (Priority {priority}) on {anomaly['host']}")
            print(f"    Reason: {anomaly['anomaly_reason']}")
            print(f"    Metric: {anomaly['metric']} | Value: {anomaly['value']:.2f}")
            
            initial_state = {
                "anomaly_data": anomaly,
                "context_payload": "",
                "decision": None,
                "is_safe_to_execute": False,
                "execution_result": "",
                "past_actions": []
            }
            
            print(f"    -> [Worker {worker_id}] Routing to AI Agentic Decision Graph...")
            
            # Using memory config thread_id based on host and metric
            config = {"configurable": {"thread_id": f"{anomaly['host']}_{anomaly['metric']}"}}
            
            final_state = await aiops_graph.ainvoke(initial_state, config=config)
            
            decision = final_state['decision']
            print(f"  -> Agent RCA: {decision.root_cause_hypothesis}")
            print(f"  -> Action Selected: {decision.recommended_action} (Confidence: {decision.confidence_score}%)")
            print(f"  -> Execution Status: {final_state['execution_result']}\n")
            
            # If the final action was to escalate or it failed due to security, set a terminal state
            new_state = None
            if decision.recommended_action == "escalate_to_human" or "[ALERT]" in final_state['execution_result']:
                new_state = IncidentState.FAILED_TIMEOUT
                
            # Reset incident state so it can be handled again if it flaps/persists, or leave terminal
            await incident_manager.mark_completed(anomaly['host'], anomaly['metric'], new_state)
            
            incident_manager.queue.task_done()
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"[Worker {worker_id}] Error processing anomaly: {e}")

async def run_pipeline():
    print("=========================================")
    print(" Eview Alert AIOps Async Agentic Flow    ")
    print("=========================================")
    print("\nStarting local simulation mode...")
    
    # Create test_logs directory and populate logs
    if not os.path.exists("test_logs"):
        os.makedirs("test_logs")
    for profile in simulator.profiles:
        host_dir = os.path.join("test_logs", profile["host"])
        if not os.path.exists(host_dir):
            os.makedirs(host_dir)
        for i in range(10):
            log_path = os.path.join(host_dir, f"app_{i}.log")
            if not os.path.exists(log_path):
                with open(log_path, "w") as f:
                    f.write(f"Sample log data {i} for {profile['host']}")

    # Start the Producer
    producer_task = asyncio.create_task(async_producer())
    
    # Start 5 Consumer Workers
    consumers = [asyncio.create_task(async_consumer(i)) for i in range(5)]
    
    try:
        await producer_task
    except asyncio.CancelledError:
        pass
    
    # Cancel consumers when producer finishes
    for c in consumers:
        c.cancel()
    
    await asyncio.gather(*consumers, return_exceptions=True)

if __name__ == "__main__":
    try:
        asyncio.run(run_pipeline())
    except KeyboardInterrupt:
        print("\nPipeline stopped by user. Shutting down gracefully.")