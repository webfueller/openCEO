import asyncio
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

# Ensure the project root is on the path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import save_config

# Module-level instances (set via configure() before server starts)
_config = None
_state = None
_orchestrator = None

active_websockets: Set[WebSocket] = set()
# Per-connection send queues — only one sender per socket at a time
_ws_queues: dict = {}


def configure(config, state, orchestrator):
    global _config, _state, _orchestrator
    _config = config
    _state = state
    _orchestrator = orchestrator


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_broadcast_loop())
    yield
    task.cancel()


app = FastAPI(title="OpenCEO Dashboard", lifespan=lifespan)


async def _broadcast_loop():
    """
    Drain the thread-safe broadcast_queue from state and fan out to each
    WebSocket's dedicated asyncio.Queue. Also sends a periodic state ping.
    """
    tick = 0
    while True:
        try:
            # Drain up to 50 messages per cycle
            drained = 0
            while drained < 50:
                try:
                    import queue as _q
                    msg = _state.broadcast_queue.get_nowait()
                except _q.Empty:
                    break
                for q in list(_ws_queues.values()):
                    await q.put(msg)
                drained += 1

            # Every 3 s push a full state refresh
            tick += 1
            if tick >= 30:
                tick = 0
                state_msg = {"type": "state", "data": _state.get_state_dict()}
                for q in list(_ws_queues.values()):
                    await q.put(state_msg)
        except Exception:
            pass
        await asyncio.sleep(0.1)


async def _ws_sender(websocket: WebSocket, q: asyncio.Queue):
    """Dedicated sender coroutine — one per WebSocket connection."""
    while True:
        msg = await q.get()
        try:
            await websocket.send_json(msg)
        except Exception:
            break


# ── WebSocket ────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await websocket.accept()
    q = asyncio.Queue()
    ws_id = id(websocket)
    active_websockets.add(websocket)
    _ws_queues[ws_id] = q

    # Seed the queue with full initial state
    await q.put({"type": "state",      "data": _state.get_state_dict()})
    await q.put({"type": "feed_batch", "data": _state.get_feed_dict()})
    await q.put({"type": "memory",     "data": _state.get_memory_dict()})

    sender = asyncio.create_task(_ws_sender(websocket, q))
    try:
        # Keep the connection alive by waiting for client messages/disconnect
        while True:
            await websocket.receive_text()
    except (WebSocketDisconnect, Exception):
        pass
    finally:
        sender.cancel()
        active_websockets.discard(websocket)
        _ws_queues.pop(ws_id, None)


# ── REST API ─────────────────────────────────────────────────────────────────

@app.get("/api/state")
def api_state():
    return _state.get_state_dict()


@app.get("/api/feed")
def api_feed(after_id: int = 0):
    return _state.get_feed_dict(after_id)


@app.get("/api/memory")
def api_memory():
    return _state.get_memory_dict()


@app.get("/api/files")
def api_files():
    from src.tools.file_ops import FileOps
    return FileOps(_config.workspace_dir).file_tree()


@app.get("/api/files/content")
def api_file_content(path: str):
    from src.tools.file_ops import FileOps
    content = FileOps(_config.workspace_dir).read_file(path)
    return {"path": path, "content": content}


@app.get("/api/config")
def api_config():
    cfg = {k: v for k, v in _config.__dict__.items() if k != "api_key"}
    cfg["has_api_key"] = bool(_config.api_key)
    cfg["auth_mode"] = getattr(_config, "auth_mode", "api_key")
    return cfg


class ControlRequest(BaseModel):
    action: str  # start | stop | pause | resume | reset
    idea_direction: str = ""


@app.post("/api/control")
def api_control(req: ControlRequest):
    actions = {
        "stop": _orchestrator.stop,
        "pause": _orchestrator.pause,
        "resume": _orchestrator.resume,
        "reset": _orchestrator.reset,
    }
    if req.action == "start":
        _orchestrator.start(idea_direction=req.idea_direction)
        return {"status": "ok", "action": "start"}
    fn = actions.get(req.action)
    if not fn:
        raise HTTPException(400, f"Unknown action: {req.action}")
    fn()
    return {"status": "ok", "action": req.action}


class AuthRequest(BaseModel):
    api_key: str


@app.post("/api/auth")
def api_set_auth(req: AuthRequest):
    key = req.api_key.strip()
    if not key:
        raise HTTPException(400, "api_key cannot be empty")
    _config.api_key = key
    _config.auth_mode = "oauth" if key.startswith("sk-ant-oat") else "api_key"
    import os
    os.environ["ANTHROPIC_API_KEY"] = key
    # Rebuild the agent's Anthropic client with the new credentials
    from src.agent import _build_client
    _orchestrator.agent.client = _build_client(_config)
    mode = "subscription (OAuth)" if _config.auth_mode == "oauth" else "API key"
    return {"status": "ok", "auth_mode": _config.auth_mode, "mode_label": mode}


@app.post("/api/auth/detect")
def api_detect_auth():
    """Auto-detect Claude subscription token from this machine."""
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from main import _get_claude_oauth_token
    result = _get_claude_oauth_token()
    if not result:
        return {"status": "not_found"}
    token, mode = result
    _config.api_key = token
    _config.auth_mode = mode
    import os
    os.environ["ANTHROPIC_API_KEY"] = token
    from src.agent import _build_client
    _orchestrator.agent.client = _build_client(_config)
    mode_label = "Claude subscription (OAuth)" if mode == "oauth" else "Anthropic API key"
    return {"status": "ok", "auth_mode": mode, "mode_label": mode_label}


@app.post("/api/auth/refresh")
def api_refresh_auth():
    """
    Re-read the macOS Keychain for a fresh OAuth token.
    The user should have run 'claude auth login' in their terminal first
    if the token was expired.
    """
    import os
    from main import _get_claude_oauth_token
    result = _get_claude_oauth_token()
    if not result:
        return {"status": "not_found",
                "message": "No token found. In a terminal run: claude auth login — then click Refresh."}
    token, mode = result
    if token == _config.api_key:
        return {"status": "unchanged",
                "message": "Token unchanged. In a terminal run: claude auth login — then click Refresh."}
    _config.api_key = token
    _config.auth_mode = mode
    os.environ["ANTHROPIC_API_KEY"] = token
    from src.agent import _build_client
    _orchestrator.agent.client = _build_client(_config)
    mode_label = "Claude subscription (OAuth)" if mode == "oauth" else "Anthropic API key"
    return {"status": "ok", "auth_mode": mode, "mode_label": mode_label}


class ConfigUpdate(BaseModel):
    risk_level: str = None
    budget_limit: float = None
    max_steps: int = None
    step_delay: int = None
    model: str = None
    idea_direction: str = None
    git_remote_url: str = None
    git_username: str = None
    git_email: str = None


@app.post("/api/config")
def api_update_config(req: ConfigUpdate):
    updates = {k: v for k, v in req.dict().items() if v is not None}
    _orchestrator.update_config(**updates)
    return {"status": "ok", "updated": updates}


# ── Ideas ─────────────────────────────────────────────────────────────────────

@app.get("/api/ideas")
def api_list_ideas():
    return _orchestrator.ideas.get_all()


class IdeaSaveRequest(BaseModel):
    text: str


@app.post("/api/ideas")
def api_save_idea(req: IdeaSaveRequest):
    idea = _orchestrator.ideas.add(req.text)
    if not idea:
        raise HTTPException(400, "Idea text is empty")
    return idea


@app.delete("/api/ideas/{idea_id}")
def api_delete_idea(idea_id: int):
    ok = _orchestrator.ideas.delete(idea_id)
    if not ok:
        raise HTTPException(404, "Idea not found")
    return {"status": "ok"}


@app.post("/api/ideas/{idea_id}/restore")
def api_restore_idea(idea_id: int):
    ideas = _orchestrator.ideas.get_all()
    idea = next((i for i in ideas if i["id"] == idea_id), None)
    if not idea:
        raise HTTPException(404, "Idea not found")
    _orchestrator.config.idea_direction = idea["text"]
    save_config(_orchestrator.config)
    return {"status": "ok", "idea_direction": idea["text"]}


# ── Static files / SPA ───────────────────────────────────────────────────────

_static = Path(__file__).parent / "static"
if _static.exists():
    app.mount("/static", StaticFiles(directory=str(_static)), name="static")


@app.get("/")
def index():
    return FileResponse(str(_static / "index.html"))
