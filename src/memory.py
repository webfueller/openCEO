import json
import os
from typing import Any, Dict


class Memory:
    """Persistent key-value memory store for the CEO agent."""

    def __init__(self, workspace_dir: str):
        os.makedirs(workspace_dir, exist_ok=True)
        self.path = os.path.join(workspace_dir, ".openceo_memory.json")
        self.data: Dict[str, Any] = {}
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path) as f:
                    self.data = json.load(f)
            except Exception:
                self.data = {}

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2)

    def set(self, key: str, value: Any):
        self.data[key] = value
        self._save()

    def get(self, key: str, default=None) -> Any:
        return self.data.get(key, default)

    def get_all(self) -> Dict[str, Any]:
        return self.data.copy()

    def clear(self):
        self.data = {}
        self._save()

    def to_context_string(self) -> str:
        if not self.data:
            return "No memories yet."
        lines = [f"- {k}: {v}" for k, v in self.data.items()]
        return "\n".join(lines)
