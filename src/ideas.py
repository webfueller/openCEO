import json
import os
import time
from typing import List, Dict, Any


class Ideas:
    """Persistent store for saved idea directions."""

    def __init__(self, workspace_dir: str):
        os.makedirs(workspace_dir, exist_ok=True)
        self.path = os.path.join(workspace_dir, ".openceo_ideas.json")
        self.ideas: List[Dict[str, Any]] = []
        self._load()

    def _load(self):
        if os.path.exists(self.path):
            try:
                with open(self.path) as f:
                    self.ideas = json.load(f)
            except Exception:
                self.ideas = []

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(self.ideas, f, indent=2)

    def add(self, text: str) -> Dict[str, Any]:
        text = text.strip()[:100]
        if not text:
            return None
        idea = {
            "id": int(time.time() * 1000),
            "text": text,
            "saved_at": time.strftime("%Y-%m-%d %H:%M"),
        }
        self.ideas.insert(0, idea)
        self._save()
        return idea

    def delete(self, idea_id: int) -> bool:
        before = len(self.ideas)
        self.ideas = [i for i in self.ideas if i["id"] != idea_id]
        if len(self.ideas) < before:
            self._save()
            return True
        return False

    def get_all(self) -> List[Dict[str, Any]]:
        return list(self.ideas)
