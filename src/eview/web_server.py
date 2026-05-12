import asyncio
from typing import Dict, List, Any
from datetime import datetime
from eview.logger_config import setup_logger
from eview.inventory import inventory
import eview.config as config

logger = setup_logger("FleetState")

class FleetState:
    """Manages the real-time state of all hosts for the dashboard."""
    def __init__(self):
        self.hosts: Dict[str, Dict[str, Any]] = {}
        self.logs: List[Dict[str, Any]] = []
        self._lock = asyncio.Lock()

    def update_host(self, host_id: str, data: Dict[str, Any]):
        if host_id not in self.hosts:
            self.hosts[host_id] = {"history": [], "logs": []}
        
        self.hosts[host_id].update(data)
        # Keep last 20 metrics for sparklines
        if "history" not in self.hosts[host_id]:
            self.hosts[host_id]["history"] = []
        
        self.hosts[host_id]["history"].append(data)
        if len(self.hosts[host_id]["history"]) > 20:
            self.hosts[host_id]["history"].pop(0)

    def add_log(self, host_id: str, message: str):
        log_entry = {
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "host": host_id,
            "message": message
        }
        self.logs.append(log_entry)
        if host_id in self.hosts:
            if "logs" not in self.hosts[host_id]:
                self.hosts[host_id]["logs"] = []
            self.hosts[host_id]["logs"].append(log_entry)
            if len(self.hosts[host_id]["logs"]) > 10:
                self.hosts[host_id]["logs"].pop(0)
        
        if len(self.logs) > 50:
            self.logs.pop(0)
        logger.info(f"[{host_id}] {message}")

    def get_snapshot(self, learned_count: int = 0, history: list = None):
        return {
            "hosts": self.hosts,
            "global_logs": self.logs,
            "learned_count": learned_count,
            "incident_history": history or [],
            "system_specs": {
                "llm_provider": config.LLM_PROVIDER,
                "model": config.LLM_MODEL,
                "concurrency": config.CONCURRENCY_MODEL,
                "whitelist": config.WHITELISTED_CLEANUP_PATHS,
                "blacklist": config.BLACKLIST
            },
            "inventory": inventory.get_all()
        }

fleet_state = FleetState()
