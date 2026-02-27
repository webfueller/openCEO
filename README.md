# OpenCEO — Autonomous AI Startup Runner

> Run your own autonomous AI startup locally.

OpenCEO uses Claude to act as an independent CEO: it searches for market opportunities, chooses a product idea, writes code, builds a landing page, and iterates — all on its own. You observe from a live web dashboard.

---

## Quick Start

### 1. Install dependencies

```bash
cd openCEO
pip install -r requirements.txt
```

### 2. Set your API key

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

Or enter it interactively when prompted.

### 3. Run

```bash
python main.py
```

The dashboard opens at **http://127.0.0.1:8080** automatically.

### 4. Click **Start**

The AI starts working. Watch the Live Feed.

---

## Dashboard Sections

| Section | Description |
|---------|-------------|
| **Live Feed** | Real-time stream of AI thoughts, actions, and results |
| **Overview** | Company name, pitch, status, age, revenue |
| **Files** | Browse and read workspace files the AI created |
| **Memory** | Key insights the AI saved across steps |
| **Metrics** | Page views, signups, conversions, API calls |
| **Settings** | Model, risk level, max steps, budget, step delay |

---

## Controls

| Button | Effect |
|--------|--------|
| **Start** | Launch the agent |
| **Pause** | Suspend after current step completes |
| **Resume** | Continue from where it paused |
| **Stop** | Halt the agent |
| **Reset** | Wipe state and start fresh |

---

## Configuration (`config.yaml`)

```yaml
name: openceo
model: claude-opus-4-6      # Model to use
max_steps: 100              # Stop after this many steps
risk_level: medium          # low | medium | high
budget_limit: 10.00         # Soft budget limit (informational)
step_delay: 5               # Seconds between steps
workspace_dir: ./workspace  # Where the AI builds things
server_host: 127.0.0.1
server_port: 8080
```

### Models

| Model | Speed | Cost | Quality |
|-------|-------|------|---------|
| `claude-opus-4-6` | Slow | High | Best |
| `claude-sonnet-4-6` | Fast | Med | Great |
| `claude-haiku-4-5-20251001` | Fastest | Low | Good |

---

## Tools Available to the Agent

- `search_web` — DuckDuckGo search (no extra API key needed)
- `read_file / write_file / list_files` — Workspace file management
- `execute_shell` — Run commands (npm, python, etc.) in workspace
- `git_commit` — Save progress milestones
- `read_analytics` — Check metrics
- `save_memory` — Persist insights across steps
- `update_company` — Update the dashboard profile
- `log_action` — Write to the live feed

---

## Security & Privacy

- API key stored in memory / env var only (never written to disk)
- All agent file operations are sandboxed to `./workspace`
- No telemetry or external data collection
- Shell commands are restricted (dangerous patterns are blocked)

---

## Project Structure

```
openCEO/
├── main.py              # CLI entry point
├── config.yaml          # Configuration
├── requirements.txt
├── src/
│   ├── agent.py         # CEO agent (Claude + tool use loop)
│   ├── orchestrator.py  # Lifecycle manager (start/pause/stop/reset)
│   ├── state.py         # Runtime state & WebSocket broadcast queue
│   ├── memory.py        # Persistent key-value memory
│   ├── config.py        # Config dataclass & YAML loader
│   └── tools/
│       ├── router.py    # Tool dispatch + Anthropic tool definitions
│       ├── web_search.py
│       ├── file_ops.py
│       ├── shell.py
│       ├── git_ops.py
│       └── analytics.py
├── server/
│   ├── app.py           # FastAPI server + WebSocket
│   └── static/
│       ├── index.html   # Dashboard SPA
│       ├── style.css
│       └── app.js
└── workspace/           # Agent's sandbox — all built files go here
```

---

## License

MIT
