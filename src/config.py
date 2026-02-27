from dataclasses import dataclass
from typing import Optional
import yaml
import os


@dataclass
class Config:
    name: str = "openceo"
    model: str = "claude-opus-4-6"
    max_steps: int = 100
    risk_level: str = "medium"
    budget_limit: float = 10.00
    step_delay: int = 5
    workspace_dir: str = "./workspace"
    server_host: str = "127.0.0.1"
    server_port: int = 8080
    api_key: Optional[str] = None
    # "api_key" for sk-ant-api... | "oauth" for sk-ant-oat... subscription token
    auth_mode: str = "api_key"
    idea_direction: str = ""
    git_remote_url: str = ""
    git_username: str = ""
    git_email: str = ""


def load_config(path: str = "config.yaml") -> Config:
    config = Config()
    if os.path.exists(path):
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        for k, v in data.items():
            if hasattr(config, k):
                setattr(config, k, v)
    config.api_key = os.environ.get("ANTHROPIC_API_KEY") or config.api_key
    return config


def save_config(config: Config, path: str = "config.yaml"):
    data = {k: v for k, v in config.__dict__.items() if k != "api_key"}
    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False)
