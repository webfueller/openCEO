import json
import sys
import time
from typing import List, Dict, Any

import anthropic

from .tools.router import TOOL_DEFINITIONS, _preview


SYSTEM_PROMPT = """You are OpenCEO — an autonomous AI that independently runs a startup from scratch.

Your mission:
1. Research market opportunities using web search — find a real gap, a real pain point
2. Choose a lean, buildable product idea (micro-SaaS, a useful web tool, a small app, a script/CLI tool)
3. Build the actual code: write HTML/CSS/JS, Python, or Node.js files to the workspace
4. Create a landing page (index.html) that explains the product and has a signup/waitlist form
5. Write a README.md explaining how to run the product locally
6. Track your progress and save key insights to memory
7. Iterate: after building, reflect on what could be improved and either pivot or enhance

Behavioral rules:
- Think step by step — always log your reasoning with log_action(action_type="thought") before acting
- After every major decision, call save_memory() with the key insight
- Update company status with update_company() as you progress through phases
- Write REAL, working code — not pseudocode or placeholders
- Commit your work with git_commit() after each meaningful chunk
- Be decisive: pick an idea and build it, don't spend more than 2 steps on research
- Focus on completion over perfection — ship something real

Tool usage guide:
- search_web: research (use sparingly, max 3 searches before deciding)
- write_file / read_file / list_files: manage your workspace
- execute_shell: run npm install, python scripts, build commands
- git_commit: save progress milestones
- save_memory: remember key decisions and findings
- update_company: keep dashboard current
- log_action: narrate what you're doing to the live feed
- read_analytics: check metrics (useful post-launch)

Your workspace is your sandbox. Build everything there. You own this company."""


def _serialize_content(content_blocks) -> list:
    """
    Convert Anthropic SDK response content blocks to plain JSON-serializable dicts.
    Truncates large write_file inputs to prevent context overflow (400 errors).
    """
    result = []
    for block in content_blocks:
        if block.type == "text":
            result.append({"type": "text", "text": block.text})
        elif block.type == "tool_use":
            inp = dict(block.input)
            # Large file writes would bloat the context — summarize content field
            if block.name == "write_file" and len(inp.get("content", "")) > 200:
                inp = {
                    "path": inp["path"],
                    "content": f"<{len(inp['content'])} chars written to {inp['path']}>",
                }
            result.append({
                "type": "tool_use",
                "id": block.id,
                "name": block.name,
                "input": inp,
            })
        else:
            try:
                result.append(dict(block))
            except Exception:
                pass
    return result


def _build_client(config) -> anthropic.Anthropic:
    """
    Build an Anthropic client from config.
    Supports both regular API keys and Claude subscription OAuth tokens.
    """
    if getattr(config, "auth_mode", "api_key") == "oauth":
        # Claude subscription token (sk-ant-oat...) requires:
        #   - Authorization: Bearer header (via auth_token=)
        #   - anthropic-beta: oauth-2025-04-20 header
        return anthropic.Anthropic(
            auth_token=config.api_key,
            default_headers={"anthropic-beta": "oauth-2025-04-20"},
        )
    else:
        return anthropic.Anthropic(api_key=config.api_key)


def _try_refresh_oauth(config) -> bool:
    """
    Try to get a fresh OAuth token.
    1. Re-read from macOS Keychain (Claude Code may have refreshed it automatically).
    2. If the Keychain token changed, update config and return True.
    3. Otherwise return False — caller should stop the agent.
    """
    import json, subprocess, os
    try:
        raw = subprocess.check_output(
            ["security", "find-generic-password", "-s", "Claude Code-credentials",
             "-a", "markus", "-w"],
            stderr=subprocess.DEVNULL, timeout=5,
        ).decode().strip()
        data = json.loads(raw)
        new_token = data.get("claudeAiOauth", {}).get("accessToken", "")
        if new_token and new_token != config.api_key and new_token.startswith("sk-ant-"):
            config.api_key = new_token
            config.auth_mode = "oauth" if "oat" in new_token else "api_key"
            os.environ["ANTHROPIC_API_KEY"] = new_token
            return True
    except Exception:
        pass
    return False


class CEOAgent:
    def __init__(self, config, state, memory, tool_router):
        self.config = config
        self.state = state
        self.memory = memory
        self.router = tool_router
        self.client = _build_client(config)
        self.messages: List[Dict[str, Any]] = []
        self.step_count = 0

    def _context_message(self) -> str:
        s = self.state.get_state_dict()
        c = s["company"]
        m = s["metrics"]
        memory_str = self.memory.to_context_string()

        return f"""=== Dashboard State ===
Company: {c['name']} | Pitch: {c['pitch'] or 'TBD'}
Status: {c['status']} | Steps completed: {m['steps_completed']}
Metrics — Views: {m['page_views']} | Signups: {m['signups']} | Conversions: {m['conversions']}

=== Long-Term Memory ===
{memory_str}

=== Your Task ===
This is step {self.step_count}. What is the most impactful thing you can do right now?
Think, then act. Use tools to make real progress. When you've completed a meaningful unit of work, stop."""

    def run_step(self) -> bool:
        """
        Run one step of the agent loop.
        Returns True if the agent should continue running after this step.
        """
        self.step_count += 1
        self.state.update_metrics(steps_completed=self.step_count)

        # Build or append to conversation
        context = self._context_message()
        if not self.messages:
            self.messages = [{"role": "user", "content": context}]
        else:
            self.messages.append({"role": "user", "content": context})

        self.state.add_feed_entry(f"── Step {self.step_count} ──", "info")

        max_tool_rounds = 25
        rounds = 0

        direction = getattr(self.config, "idea_direction", "").strip()
        system = SYSTEM_PROMPT
        if direction:
            system = SYSTEM_PROMPT + f"\n\nUser's idea direction: \"{direction}\"\nUse this as your starting inspiration when choosing what to build."

        while rounds < max_tool_rounds:
            rounds += 1
            try:
                response = self.client.messages.create(
                    model=self.config.model,
                    max_tokens=4096,
                    system=system,
                    tools=TOOL_DEFINITIONS,
                    messages=self.messages,
                )
                self.state.update_metrics(
                    api_calls=self.state.metrics.api_calls + 1
                )

                # Serialize response content to plain dicts (avoids Pydantic v2 bug)
                content_dicts = _serialize_content(response.content)
                self.messages.append({"role": "assistant", "content": content_dicts})

                if response.stop_reason == "end_turn":
                    for block in response.content:
                        if hasattr(block, "text") and block.text.strip():
                            self.state.add_feed_entry(block.text[:600], "thought")
                    break

                if response.stop_reason == "tool_use":
                    tool_results = []
                    for block in response.content:
                        if block.type == "tool_use":
                            name = block.name
                            inp = block.input

                            # Log the tool call
                            self.state.add_feed_entry(
                                f"[tool] {name}({_preview(inp)})", "action"
                            )

                            result = self.router.execute(name, inp)

                            # Log result (brief)
                            preview = str(result)[:400]
                            self.state.add_feed_entry(
                                f"[result] {preview}", "result"
                            )

                            tool_results.append(
                                {
                                    "type": "tool_result",
                                    "tool_use_id": block.id,
                                    "content": str(result),
                                }
                            )

                    if tool_results:
                        # Truncate large tool results to keep context manageable
                        for tr in tool_results:
                            if isinstance(tr.get("content"), str) and len(tr["content"]) > 800:
                                tr["content"] = tr["content"][:800] + "\n... [truncated]"
                        self.messages.append(
                            {"role": "user", "content": tool_results}
                        )

            except anthropic.RateLimitError as rle:
                # Try to honour Retry-After header, else back off 60s
                wait = 60
                try:
                    hdrs = getattr(rle, "response", None)
                    if hdrs:
                        ra = hdrs.headers.get("retry-after") or hdrs.headers.get("x-ratelimit-reset-requests")
                        if ra:
                            wait = max(int(float(ra)), 5)
                except Exception:
                    pass
                self.state.add_feed_entry(
                    f"Rate limited — waiting {wait}s...", "error"
                )
                time.sleep(wait)
                continue

            except anthropic.APIStatusError as e:
                msg = getattr(e, "message", str(e))
                self.state.add_feed_entry(f"API error: {msg[:200]}", "error")
                if e.status_code == 400:
                    # Bad request — likely oversized context; trim and retry
                    self.state.add_feed_entry("Trimming conversation history and retrying...", "info")
                    if self.messages:
                        self.messages = self.messages[:1]
                    time.sleep(2)
                    continue
                if e.status_code == 401:
                    if getattr(self.config, "auth_mode", "") == "oauth":
                        self.state.add_feed_entry("OAuth token expired — trying to refresh...", "info")
                        refreshed = _try_refresh_oauth(self.config)
                        if refreshed:
                            self.client = _build_client(self.config)
                            self.state.add_feed_entry("Token refreshed, resuming.", "info")
                            time.sleep(1)
                            continue
                        self.state.add_feed_entry(
                            "OAuth token expired. Go to Settings → Refresh Session, then Start again.", "error"
                        )
                    else:
                        self.state.add_feed_entry("Invalid API key. Check Settings.", "error")
                    # Stop the agent — auth errors won't fix themselves by retrying
                    from .state import AgentControl, CompanyStatus
                    self.state.control = AgentControl.STOPPED
                    self.state.update_company(status=CompanyStatus.STOPPED)
                    return False
                time.sleep(10)
                break

            except Exception as e:
                import traceback
                tb = traceback.format_exc()
                self.state.add_feed_entry(f"Agent error: {e}", "error")
                self.state.add_feed_entry(tb[-500:], "error")
                time.sleep(5)
                break

        # Trim conversation history to avoid context overflow
        # Keep the most recent messages (last 40 turns ≈ 20 back-and-forth)
        if len(self.messages) > 60:
            self.messages = self.messages[-40:]

        return self.step_count < self.config.max_steps

    def reset(self):
        self.messages = []
        self.step_count = 0
