import asyncio
from typing import Dict, Any, Optional, Callable, TypedDict
from eview.logger_config import setup_logger

logger = setup_logger("IncidentManager")

class IncidentStatus(TypedDict):
    status: str # 'PENDING', 'IN_PROGRESS', 'RESOLVED_NORMAL', 'RESOLVED_FIXED'
    last_val: float
    sustain_count: int
    task: Optional[asyncio.Task]

class IncidentTracker:
    def __init__(self, agent_executor: Callable = None):
        self.incidents: Dict[str, IncidentStatus] = {}
        self.history = [] # List of resolved incident records
        self.agent_executor = agent_executor
        self.analytics_engine = None # Reference to teach safe processes
        self.lock = asyncio.Lock()

    async def process_anomaly(self, anomaly: dict):
        host = anomaly['host']
        metric = anomaly['metric']
        key = f"{host}_{metric}"
        val = anomaly['value']
        
        async with self.lock:
            if key not in self.incidents:
                self.incidents[key] = {'status': 'PENDING', 'last_val': 0.0, 'sustain_count': 0, 'task': None}
            
            state = self.incidents[key]
            
            # STABILITY GUARDRAIL:
            # If we already analyzed this and it was NORMAL, don't re-trigger
            # unless it gets significantly worse (>15% jump)
            if state['status'] == 'RESOLVED_NORMAL':
                if val < state['last_val'] + 15.0:
                    return # Suppress: Situations hasn't changed enough since last AI check
                else:
                    logger.warning(f"  [Escalation] {host} {metric} jumped from {state['last_val']}% to {val}%! Re-triggering AI.")
                    state['status'] = 'PENDING'

            if state['status'] == 'IN_PROGRESS':
                return # Already being handled
                
            state['sustain_count'] += 1
            if state['sustain_count'] >= 3: # 15 seconds of sustained trouble
                state['status'] = 'IN_PROGRESS'
                state['last_val'] = val
                state['task'] = asyncio.create_task(self._run_fix(anomaly))
                state['sustain_count'] = 0

    async def _run_fix(self, anomaly: dict):
        host = anomaly['host']
        metric = anomaly['metric']
        key = f"{host}_{metric}"
        
        logger.info(f"  [Tracker] Spawning AI Agent for {host} ({metric})...")
        
        try:
            # The agent_executor (run_agent_graph) should return a dict with result info
            result = await self.agent_executor(anomaly)
            
            # BEHAVIORAL LEARNING:
            exec_log = result.get('execution_log', [])
            last_msg = exec_log[-1] if exec_log else "No log"
            
            # Record structured history
            history_record = {
                "timestamp": anomaly.get("timestamp", "now"),
                "host": host,
                "metric": metric,
                "peak_value": val,
                "root_cause": result.get("reasoning", "Unknown"),
                "action": result.get("action_taken", "analyzed"),
                "status": "NORMAL" if ("No action taken" in last_msg or "none_detected" in last_msg) else "FIXED"
            }
            
            if "none_detected" in last_msg:
                async with self.lock:
                    self.incidents[key]['status'] = 'RESOLVED_NORMAL'
                if self.analytics_engine and 'top_process' in anomaly:
                    self.analytics_engine.mark_process_safe(host, anomaly['top_process'])
            else:
                async with self.lock:
                    self.incidents[key]['status'] = 'RESOLVED_FIXED'
            
            async with self.lock:
                self.history.insert(0, history_record) # Newest first
                if len(self.history) > 50: self.history.pop() # Keep last 50
                
        except Exception as e:
            logger.error(f"  [Tracker] Agent Task Failed for {host}: {e}")
            async with self.lock:
                self.incidents[key]['status'] = 'PENDING'
        finally:
            async with self.lock:
                self.incidents[key]['task'] = None

    async def resolve_healthy(self, active_anomalies: list):
        """Wipes the 'RESOLVED' flags if a server goes healthy, allowing for new separate incidents."""
        active_keys = {f"{a['host']}_{a['metric']}" for a in active_anomalies}
        async with self.lock:
            # We only remove keys that are NOT in the active anomalies list
            # and are NOT currently being worked on by an AI.
            keys_to_clear = [k for k, s in self.incidents.items() if k not in active_keys and s['status'] != 'IN_PROGRESS']
            for k in keys_to_clear:
                self.incidents.pop(k)
