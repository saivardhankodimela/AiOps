import json
import os
from typing import List, Dict, Any
from eview.logger_config import setup_logger

logger = setup_logger("Inventory")

INVENTORY_FILE = "servers.json"

class InventoryManager:
    """Manages the fleet of servers to be monitored."""
    def __init__(self):
        self.servers: List[Dict[str, Any]] = []
        self.load()

    def load(self):
        if os.path.exists(INVENTORY_FILE):
            try:
                with open(INVENTORY_FILE, "r") as f:
                    self.servers = json.load(f)
                logger.info(f"Loaded {len(self.servers)} servers from {INVENTORY_FILE}")
            except Exception as e:
                logger.error(f"Failed to load inventory: {e}")
                self.servers = self._get_default_inventory()
        else:
            self.servers = self._get_default_inventory()
            self.save()

    def save(self):
        try:
            with open(INVENTORY_FILE, "w") as f:
                json.dump(self.servers, f, indent=4)
            logger.info("Inventory saved to servers.json")
        except Exception as e:
            logger.error(f"Failed to save inventory: {e}")

    def add_server(self, host: str, path: str, base_usage: float = 20.0):
        # Prevent duplicates
        if any(s['host'] == host and s['path'] == path for s in self.servers):
            logger.warning(f"Server {host} with path {path} already exists.")
            return False
        
        self.servers.append({
            "host": host,
            "path": path,
            "base": base_usage,
            "device": "dm-0",
            "fstype": "xfs"
        })
        self.save()
        return True

    def remove_server(self, host: str, path: str = None):
        original_count = len(self.servers)
        if path:
            self.servers = [s for s in self.servers if not (s['host'] == host and s['path'] == path)]
        else:
            self.servers = [s for s in self.servers if s['host'] != host]
        
        if len(self.servers) < original_count:
            self.save()
            return True
        return False

    def get_all(self):
        return self.servers

    def _get_default_inventory(self):
        """Initial bootstrap list if no file exists."""
        return [
            {"host": "enrmzmue.example.com", "device": "dm-0", "fstype": "xfs", "path": "/data", "base": 87.0},
            {"host": "bujlbaoi.example.com", "device": "dm-1", "fstype": "xfs", "path": "/data2", "base": 28.0},
            {"host": "ntinfnwv.example.com", "device": "sda5", "fstype": "xfs", "path": "/var", "base": 18.0},
            {"host": "pkwvcfzs.example.com", "device": "dm-0", "fstype": "xfs", "path": "/data", "base": 88.0}
        ]

inventory = InventoryManager()
