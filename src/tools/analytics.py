import json
import os
import time
from typing import Any, Dict, List


class Analytics:
    """Simple analytics tracker stored in the workspace."""

    def __init__(self, workspace_dir: str):
        self.path = os.path.join(workspace_dir, ".openceo_analytics.json")
        self.data: Dict[str, Any] = {
            "page_views": 0,
            "signups": 0,
            "conversions": 0,
            "revenue": 0.0,
            "events": [],
        }
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path) as f:
                    self.data = json.load(f)
            except Exception:
                pass

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.data, f, indent=2)

    def record_event(self, event_type: str, data: dict = None):
        self.data["events"].append(
            {"type": event_type, "timestamp": time.time(), "data": data or {}}
        )
        # Keep only last 100 events
        if len(self.data["events"]) > 100:
            self.data["events"] = self.data["events"][-100:]

        if event_type == "page_view":
            self.data["page_views"] += 1
        elif event_type == "signup":
            self.data["signups"] += 1
        elif event_type == "conversion":
            self.data["conversions"] += 1
        self._save()

    def get_summary(self) -> Dict[str, Any]:
        return {
            "page_views": self.data.get("page_views", 0),
            "signups": self.data.get("signups", 0),
            "conversions": self.data.get("conversions", 0),
            "revenue": self.data.get("revenue", 0.0),
            "recent_events": self.data.get("events", [])[-10:],
        }

    def reset(self):
        self.data = {
            "page_views": 0,
            "signups": 0,
            "conversions": 0,
            "revenue": 0.0,
            "events": [],
        }
        self._save()
