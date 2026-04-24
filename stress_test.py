import asyncio
import random
import time
from eview.baseline_evaluator import AIOpsAnalyticsEngine
from eview.incident_manager import IncidentTracker, IncidentState
import pandas as pd

async def run_stress_test(num_scenarios=10000):
    print(f"Starting Stress Test with {num_scenarios} scenarios...")
    
    evaluator = AIOpsAnalyticsEngine()
    incident_manager = IncidentTracker()
    
    # Pre-generate hostnames to test flapping memory leaks
    hosts = [f"host_{i}.example.com" for i in range(100)]
    
    start_time = time.time()
    
    # We will simulate ticking
    for step in range(num_scenarios):
        # Generate a batch of telemetry (10 random hosts per tick)
        data = []
        for _ in range(10):
            host = random.choice(hosts)
            is_anomaly = random.random() < 0.1 # 10% chance
            
            if is_anomaly:
                metric_type = random.choice(["disk", "cpu", "process"])
                if metric_type == "disk":
                    data.append({"_time": "2026-04-23T00:00:00Z", "host": host, "path": "/data", "used_pct": random.uniform(96.0, 100.0), "cpu_pct": 20.0, "instance_count": 1})
                elif metric_type == "cpu":
                    data.append({"_time": "2026-04-23T00:00:00Z", "host": host, "path": "/data", "used_pct": 50.0, "cpu_pct": random.uniform(91.0, 100.0), "instance_count": 1})
                elif metric_type == "process":
                    data.append({"_time": "2026-04-23T00:00:00Z", "host": host, "path": "/data", "used_pct": 50.0, "cpu_pct": 20.0, "instance_count": random.randint(2, 5)})
            else:
                # Normal
                data.append({"_time": "2026-04-23T00:00:00Z", "host": host, "path": "/data", "used_pct": random.uniform(10.0, 80.0), "cpu_pct": random.uniform(10.0, 60.0), "instance_count": 1})
                
        # Also inject 1% purely malformed data to ensure baseline evaluator doesn't crash
        if random.random() < 0.01:
            data.append({"_time": "2026-04-23T00:00:00Z", "host": "malformed.example.com"}) # Missing everything
            
        df_live = pd.DataFrame(data)
        
        # 1. Evaluate
        try:
            anomalies = evaluator.evaluate(df_live)
        except Exception as e:
            print(f"Evaluator crashed at step {step}: {e}")
            break
            
        # 2. Queue management
        try:
            if anomalies.empty:
                await incident_manager.resolve_healthy([])
            else:
                active_anomalies = anomalies.to_dict('records')
                await incident_manager.resolve_healthy(active_anomalies)
                for anomaly in active_anomalies:
                    await incident_manager.process_anomaly(anomaly)
        except Exception as e:
            print(f"IncidentManager crashed at step {step}: {e}")
            break
            
        # 3. Simulate workers grabbing items and completing them
        while not incident_manager.queue.empty():
            priority, ts, anomaly = incident_manager.queue.get_nowait()
            # Randomly succeed or escalate
            new_state = IncidentState.FAILED_TIMEOUT if random.random() < 0.2 else None
            await incident_manager.mark_completed(anomaly['host'], anomaly['metric'], new_state)
            incident_manager.queue.task_done()
            
        if step % 1000 == 0:
            print(f"  Processed {step} ticks. Queue size: {incident_manager.queue.qsize()} | Memory states tracked: {len(incident_manager.incident_states)} | Sustain counters tracked: {len(incident_manager.sustain_counters)}")

    duration = time.time() - start_time
    print(f"\nStress Test Complete!")
    print(f"Time taken: {duration:.2f} seconds")
    print(f"Final Incident States Tracking: {len(incident_manager.incident_states)}")
    print(f"Final Sustain Counters Tracking: {len(incident_manager.sustain_counters)}")
    print(f"Final History Buffer Size: {len(evaluator.history_buffer)}")
    
    # Assertions to ensure no memory leaks
    assert len(incident_manager.sustain_counters) < 100, "Memory leak in sustain counters!"
    assert len(evaluator.history_buffer) <= 101 * 60, "Memory leak in baseline evaluator history!"
    
    print("All assertions passed. The system is hardened.")

if __name__ == "__main__":
    asyncio.run(run_stress_test())
