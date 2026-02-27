import queue
import threading
import time
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum


class CompanyStatus(str, Enum):
    IDLE = "Idle"
    IDEATING = "Ideating"
    BUILDING = "Building"
    TESTING = "Testing"
    DEPLOYING = "Deploying"
    LAUNCHED = "Launched"
    PIVOTING = "Pivoting"
    PAUSED = "Paused"
    STOPPED = "Stopped"


class AgentControl(str, Enum):
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"


@dataclass
class FeedEntry:
    id: int
    timestamp: float
    message: str
    action_type: str  # thought | action | result | error | info

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "time_str": time.strftime("%H:%M:%S", time.localtime(self.timestamp)),
            "message": self.message,
            "action_type": self.action_type,
        }


@dataclass
class Company:
    name: str = "Unnamed"
    pitch: str = ""
    status: CompanyStatus = CompanyStatus.IDLE
    age_seconds: int = 0
    started_at: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "pitch": self.pitch,
            "status": self.status.value,
            "age_seconds": self.age_seconds,
            "started_at": self.started_at,
        }


@dataclass
class Metrics:
    page_views: int = 0
    signups: int = 0
    conversions: int = 0
    revenue: float = 0.0
    api_calls: int = 0
    steps_completed: int = 0

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class AppState:
    def __init__(self):
        self._lock = threading.Lock()
        self.company = Company()
        self.metrics = Metrics()
        self.feed: List[FeedEntry] = []
        self.memory: Dict[str, Any] = {}
        self.control: AgentControl = AgentControl.STOPPED
        self._feed_counter = 0
        # Thread-safe queue for broadcasting to WebSocket clients
        self.broadcast_queue: queue.Queue = queue.Queue()

    def add_feed_entry(self, message: str, action_type: str = "info") -> FeedEntry:
        with self._lock:
            self._feed_counter += 1
            entry = FeedEntry(
                id=self._feed_counter,
                timestamp=time.time(),
                message=message,
                action_type=action_type,
            )
            self.feed.append(entry)
            if len(self.feed) > 1000:
                self.feed = self.feed[-1000:]
        self.broadcast_queue.put({"type": "feed", "data": entry.to_dict()})
        return entry

    def update_company(self, **kwargs):
        with self._lock:
            for k, v in kwargs.items():
                if hasattr(self.company, k):
                    setattr(self.company, k, v)
        self._push_state()

    def update_metrics(self, **kwargs):
        with self._lock:
            for k, v in kwargs.items():
                if hasattr(self.metrics, k):
                    setattr(self.metrics, k, v)

    def set_memory(self, key: str, value: Any):
        with self._lock:
            self.memory[key] = value

    def _push_state(self):
        self.broadcast_queue.put({"type": "state", "data": self.get_state_dict()})

    def get_state_dict(self) -> dict:
        with self._lock:
            return {
                "company": self.company.to_dict(),
                "metrics": self.metrics.to_dict(),
                "control": self.control.value,
                "memory_count": len(self.memory),
            }

    def get_feed_dict(self, after_id: int = 0) -> List[dict]:
        with self._lock:
            return [e.to_dict() for e in self.feed if e.id > after_id]

    def get_memory_dict(self) -> dict:
        with self._lock:
            return self.memory.copy()

    def reset(self):
        with self._lock:
            self.company = Company()
            self.metrics = Metrics()
            self.feed = []
            self.memory = {}
            self.control = AgentControl.STOPPED
            self._feed_counter = 0


# Global singleton
state = AppState()
