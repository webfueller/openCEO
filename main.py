#!/usr/bin/env python3
"""OpenCEO — Autonomous AI Startup Runner"""

import argparse
import os
import sys
import threading
import time
import webbrowser


def resolve_auth(config):
    """
    Resolve authentication. Priority:
      1. ANTHROPIC_API_KEY env var  (regular sk-ant-api... key)
      2. Claude subscription OAuth token from macOS Keychain (sk-ant-oat...)
      3. Leave blank — user can set it in the dashboard Settings
    """
    if config.api_key:
        return

    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if key and key.startswith("sk-ant-"):
        config.api_key = key
        if key.startswith("sk-ant-oat"):
            config.auth_mode = "oauth"
        return

    # Try macOS Keychain for Claude Code OAuth token
    result = _get_claude_oauth_token()
    if result:
        token, mode = result
        config.api_key = token
        config.auth_mode = mode
        if mode == "oauth":
            print("✓ Using Claude subscription account (OAuth)")
        else:
            print("✓ Using Anthropic API key from Claude CLI")
        return

    print("No API key found. Open the dashboard → Settings → paste your API key → Save.")


def _refresh_oauth_token(config) -> bool:
    """
    Attempt to get a fresh OAuth token.
    Strategy: re-read from macOS Keychain (Claude Code refreshes it there automatically).
    Falls back to calling the OAuth refresh endpoint directly.
    Returns True if config.api_key was updated.
    """
    result = _get_claude_oauth_token()
    if result:
        token, mode = result
        if token != config.api_key:  # Got a newer token
            config.api_key = token
            config.auth_mode = mode
            import os
            os.environ["ANTHROPIC_API_KEY"] = token
            return True

    # Try OAuth refresh endpoint directly using the stored refresh token
    try:
        import json, subprocess, urllib.request
        raw = subprocess.check_output(
            ["security", "find-generic-password", "-s", "Claude Code-credentials",
             "-a", "markus", "-w"],
            stderr=subprocess.DEVNULL, timeout=5,
        ).decode().strip()
        creds = json.loads(raw)
        refresh_token = creds.get("claudeAiOauth", {}).get("refreshToken", "")
        if not refresh_token:
            return False

        payload = json.dumps({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": "9d1c250a-e61b-48ad-ad98-fca1d9a5e2d6",  # Claude Code client ID
        }).encode()
        req = urllib.request.Request(
            "https://auth.anthropic.com/oauth/token",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        new_token = data.get("access_token", "")
        if new_token and new_token.startswith("sk-ant-"):
            config.api_key = new_token
            config.auth_mode = "oauth" if "oat" in new_token else "api_key"
            import os
            os.environ["ANTHROPIC_API_KEY"] = new_token
            return True
    except Exception:
        pass
    return False


def _get_claude_oauth_token():
    """
    Read Claude Code credentials from macOS Keychain.
    Returns (token, mode) or None.
    mode is 'oauth' for subscription tokens, 'api_key' for regular keys.
    """
    import json, subprocess

    # macOS Keychain lookup — this is where Claude Code stores credentials
    try:
        raw = subprocess.check_output(
            ["security", "find-generic-password", "-s", "Claude Code-credentials",
             "-a", "markus", "-w"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).decode().strip()
        data = json.loads(raw)
        oauth = data.get("claudeAiOauth", {})
        token = oauth.get("accessToken", "")
        if token and token.startswith("sk-ant-"):
            mode = "oauth" if token.startswith("sk-ant-oat") else "api_key"
            return token, mode
    except Exception:
        pass

    # Fallback: scan ~/.claude.json and nearby files for any sk-ant- key
    import re, glob
    candidates = [
        os.path.expanduser("~/.claude.json"),
        os.path.expanduser("~/.claude/.credentials.json"),
    ]
    candidates += glob.glob(os.path.expanduser("~/.claude/**/*.json"), recursive=True)

    for path in candidates:
        if not os.path.isfile(path):
            continue
        try:
            with open(path) as f:
                content = f.read()
            matches = re.findall(r'sk-ant-(?:api|oat)\w{20,}', content)
            if matches:
                token = matches[0]
                mode = "oauth" if "oat" in token else "api_key"
                return token, mode
        except Exception:
            continue
    return None


def main():
    parser = argparse.ArgumentParser(
        description="OpenCEO — Autonomous AI Startup Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    # Start with defaults
  python main.py --port 9090        # Use a custom port
  python main.py --no-browser       # Don't open browser
  python main.py --config my.yaml   # Use a custom config file
        """,
    )
    parser.add_argument("--config", default="config.yaml", help="Config YAML path")
    parser.add_argument("--port",   type=int, help="Dashboard port (overrides config)")
    parser.add_argument("--host",   help="Dashboard host (overrides config)")
    parser.add_argument("--no-browser", action="store_true", help="Don't open browser")
    args = parser.parse_args()

    # Resolve paths relative to this file
    script_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(script_dir)

    # Load modules after chdir so relative imports work
    from src.config import load_config
    from src.state import state as global_state
    from src.orchestrator import Orchestrator
    import server.app as server_app

    config = load_config(args.config)
    if args.port:
        config.server_port = args.port
    if args.host:
        config.server_host = args.host

    resolve_auth(config)

    orchestrator = Orchestrator(config, global_state)

    # Wire up the FastAPI app with our instances
    server_app.configure(config, global_state, orchestrator)

    url = f"http://{config.server_host}:{config.server_port}"

    print(f"""
╔══════════════════════════════════════════════╗
║            OpenCEO  v0.1.0                  ║
║      Autonomous AI Startup Runner           ║
╠══════════════════════════════════════════════╣
║  Dashboard : {url:<32}║
║  Model     : {config.model:<32}║
║  Workspace : {config.workspace_dir:<32}║
╚══════════════════════════════════════════════╝

Press Ctrl+C to stop.
""")

    # Open the browser after a short delay
    if not args.no_browser:
        def _open():
            time.sleep(1.5)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    import uvicorn
    uvicorn.run(
        server_app.app,
        host=config.server_host,
        port=config.server_port,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
