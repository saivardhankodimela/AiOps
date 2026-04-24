import asyncio
from typing import Dict, Any, Tuple
from enum import Enum
import time

class IncidentState(Enum):
    NEW = "NEW"
    IN_PROGRESS = "IN_PROGRESS"
    FAILED_TIMEOUT = "FAILED_TIMEOUT"
    SECURITY_VIOLATION = "SECURITY_VIOLATION"

class IncidentTracker:
    def __init__(self):
        # host_metric -> count
        self.sustain_counters: Dict[str, int] = {}
        # host_metric -> state
        self.incident_states: Dict[str, IncidentState] = {}
        # Priority queue for async consumer workers
        self.queue = asyncio.PriorityQueue()
        # concurrency lock
        self.lock = asyncio.Lock()
        
    async def process_anomaly(self, anomaly: dict):
        host = anomaly["host"]
        metric = anomaly["metric"]
        key = f"{host}_{metric}"
        
        async with self.lock:
            # Sustain logic
            self.sustain_counters[key] = self.sustain_counters.get(key, 0) + 1
            
            if self.sustain_counters[key] < 3:
                return # Not sustained yet
            
            state = self.incident_states.get(key)
            if state in (IncidentState.IN_PROGRESS, IncidentState.FAILED_TIMEOUT, IncidentState.SECURITY_VIOLATION):
                return # Already being handled or in a terminal state
            
            # Put in queue
            self.incident_states[key] = IncidentState.IN_PROGRESS
            # Priority: High (1) if critical, otherwise 2
            priority = 1 if anomaly.get("severity") == "CRITICAL" else 2
            
            await self.queue.put((priority, time.time(), anomaly))
            
    async def mark_completed(self, host: str, metric: str, new_state: IncidentState = None):
        key = f"{host}_{metric}"
        async with self.lock:
            self.sustain_counters[key] = 0
            if new_state:
                self.incident_states[key] = new_state
            else:
                self.incident_states.pop(key, None)

    async def resolve_healthy(self, active_anomalies: list):
        """Clears states for anomalies that are no longer active, allowing them to be tracked again if they return."""
        active_keys = {f"{a['host']}_{a['metric']}" for a in active_anomalies}
        async with self.lock:
            # We must clear from BOTH incident_states and sustain_counters to prevent flapping anomalies from permanently accumulating
            keys_to_remove = [key for key in self.sustain_counters.keys() if key not in active_keys]
            for key in keys_to_remove:
                self.incident_states.pop(key, None)
                self.sustain_counters.pop(key, None)
