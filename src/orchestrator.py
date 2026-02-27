import os
import threading
import time

from .config import Config, save_config
from .state import AppState, AgentControl, CompanyStatus
from .memory import Memory
from .ideas import Ideas
from .agent import CEOAgent
from .tools.router import ToolRouter


class Orchestrator:
    """Manages the CEO agent lifecycle: start, pause, resume, stop, reset."""

    def __init__(self, config: Config, state: AppState):
        self.config = config
        self.state = state
        self.workspace = os.path.abspath(config.workspace_dir)
        os.makedirs(self.workspace, exist_ok=True)

        self.memory = Memory(self.workspace)
        self.ideas = Ideas(self.workspace)
        self.router = ToolRouter(self.workspace, state, self.memory)
        self.agent = CEOAgent(config, state, self.memory, self.router)
        self._thread: threading.Thread = None

        # Sync persisted memory into state for dashboard display
        for k, v in self.memory.get_all().items():
            state.set_memory(k, v)

    def start(self, idea_direction: str = ""):
        if self.state.control == AgentControl.RUNNING:
            return
        if self._thread and self._thread.is_alive():
            return
        if idea_direction:
            self.config.idea_direction = idea_direction[:100]
        self.state.control = AgentControl.RUNNING
        self.state.update_company(
            status=CompanyStatus.IDEATING, started_at=time.time()
        )
        hint = f' Direction: "{self.config.idea_direction}"' if self.config.idea_direction else ""
        self.state.add_feed_entry(f"OpenCEO is starting...{hint}", "info")
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="openceo-agent")
        self._thread.start()

    def pause(self):
        if self.state.control != AgentControl.RUNNING:
            return
        self.state.control = AgentControl.PAUSED
        self.state.update_company(status=CompanyStatus.PAUSED)
        self.state.add_feed_entry("OpenCEO paused.", "info")

    def resume(self):
        if self.state.control != AgentControl.PAUSED:
            return
        self.state.control = AgentControl.RUNNING
        self.state.update_company(status=CompanyStatus.BUILDING)
        self.state.add_feed_entry("OpenCEO resumed.", "info")

    def stop(self):
        self.state.control = AgentControl.STOPPED
        self.state.update_company(status=CompanyStatus.STOPPED)
        self.state.add_feed_entry("OpenCEO stopped.", "info")

    def reset(self):
        self.stop()
        # Give the thread a moment to notice the stop signal
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self.agent.reset()
        self.memory.clear()
        self.router.analytics.reset()
        self.state.reset()
        self.state.add_feed_entry("OpenCEO reset. Ready to start.", "info")

    def update_config(self, **kwargs):
        for k, v in kwargs.items():
            if hasattr(self.config, k):
                setattr(self.config, k, v)
        save_config(self.config)

    def _run_loop(self):
        """Main agent loop running in a background thread."""
        # Initialize git if needed
        if not self.router.git.is_initialized():
            self.router.git.init()
            self.state.add_feed_entry("Initialized git repo in workspace.", "info")

        while self.state.control == AgentControl.RUNNING:
            try:
                # Keep age counter up to date
                if self.state.company.started_at:
                    age = int(time.time() - self.state.company.started_at)
                    self.state.update_company(age_seconds=age)

                should_continue = self.agent.run_step()

                if not should_continue:
                    self.state.add_feed_entry(
                        f"Reached max_steps ({self.config.max_steps}). Mission complete.",
                        "info",
                    )
                    self.state.update_company(status=CompanyStatus.LAUNCHED)
                    self.state.control = AgentControl.STOPPED
                    break

                # Cooldown between steps — respect pause/stop
                for _ in range(self.config.step_delay * 10):
                    if self.state.control != AgentControl.RUNNING:
                        break
                    time.sleep(0.1)

                # Block while paused
                while self.state.control == AgentControl.PAUSED:
                    time.sleep(0.5)

            except Exception as e:
                self.state.add_feed_entry(
                    f"Orchestrator error: {e}", "error"
                )
                time.sleep(5)
