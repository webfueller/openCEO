import json
from typing import Any, Dict, List

from .web_search import search_web
from .file_ops import FileOps
from .shell import ShellRunner
from .git_ops import GitOps
from .analytics import Analytics

# Tool definitions in Anthropic tool-use format
TOOL_DEFINITIONS: List[Dict] = [
    {
        "name": "search_web",
        "description": (
            "Search the internet for information. Use this to research market "
            "opportunities, competitors, technologies, and trends."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query string"},
                "max_results": {
                    "type": "integer",
                    "description": "Max results to return (1-10, default 5)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "read_file",
        "description": "Read the contents of a file in the workspace.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file within workspace",
                }
            },
            "required": ["path"],
        },
    },
    {
        "name": "write_file",
        "description": (
            "Write content to a file in the workspace. "
            "Creates parent directories automatically. Overwrites if exists."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path within workspace",
                },
                "content": {"type": "string", "description": "Content to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "list_files",
        "description": "List all files in the workspace or a subdirectory.",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Directory path relative to workspace, defaults to '.' (root)",
                }
            },
        },
    },
    {
        "name": "execute_shell",
        "description": (
            "Execute a shell command in the workspace directory. "
            "Use for running scripts, npm, python, installing packages, etc."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to run"},
                "timeout": {
                    "type": "integer",
                    "description": "Timeout in seconds (default 30, max 120)",
                },
            },
            "required": ["command"],
        },
    },
    {
        "name": "git_commit",
        "description": "Stage all workspace changes and create a git commit.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Commit message"}
            },
            "required": ["message"],
        },
    },
    {
        "name": "read_analytics",
        "description": "Read current analytics metrics for the project (views, signups, conversions).",
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "save_memory",
        "description": (
            "Save an important insight, decision, or piece of information to "
            "long-term memory. Use this to remember key findings across steps."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "key": {
                    "type": "string",
                    "description": "Short category label (e.g. 'product_idea', 'target_market')",
                },
                "value": {
                    "type": "string",
                    "description": "The insight or information to remember",
                },
            },
            "required": ["key", "value"],
        },
    },
    {
        "name": "update_company",
        "description": "Update the company profile displayed in the dashboard.",
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Company/product name"},
                "pitch": {
                    "type": "string",
                    "description": "One-sentence pitch describing the product",
                },
                "status": {
                    "type": "string",
                    "description": "Current status: Ideating | Building | Testing | Deploying | Launched | Pivoting",
                    "enum": [
                        "Ideating",
                        "Building",
                        "Testing",
                        "Deploying",
                        "Launched",
                        "Pivoting",
                    ],
                },
            },
        },
    },
    {
        "name": "log_action",
        "description": "Add an entry to the live feed dashboard.",
        "input_schema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Message to display"},
                "action_type": {
                    "type": "string",
                    "description": "Entry type: thought | action | result | error | info",
                    "enum": ["thought", "action", "result", "error", "info"],
                    "default": "info",
                },
            },
            "required": ["message"],
        },
    },
]


class ToolRouter:
    """Routes tool calls from the agent to the appropriate implementation."""

    def __init__(self, workspace_dir: str, state, memory):
        self.file_ops = FileOps(workspace_dir)
        self.shell = ShellRunner(workspace_dir)
        self.git = GitOps(workspace_dir)
        self.analytics = Analytics(workspace_dir)
        self.state = state
        self.memory = memory

    def execute(self, tool_name: str, tool_input: Dict[str, Any]) -> str:
        try:
            if tool_name == "search_web":
                results = search_web(
                    tool_input["query"], tool_input.get("max_results", 5)
                )
                return json.dumps(results, indent=2)

            elif tool_name == "read_file":
                return self.file_ops.read_file(tool_input["path"])

            elif tool_name == "write_file":
                return self.file_ops.write_file(
                    tool_input["path"], tool_input["content"]
                )

            elif tool_name == "list_files":
                files = self.file_ops.list_files(tool_input.get("path", "."))
                return "\n".join(files) if files else "(workspace is empty)"

            elif tool_name == "execute_shell":
                stdout, stderr, code = self.shell.execute(
                    tool_input["command"], tool_input.get("timeout", 30)
                )
                parts = [f"Exit code: {code}"]
                if stdout:
                    parts.append(f"STDOUT:\n{stdout}")
                if stderr:
                    parts.append(f"STDERR:\n{stderr}")
                return "\n".join(parts)

            elif tool_name == "git_commit":
                return self.git.commit(tool_input["message"])

            elif tool_name == "read_analytics":
                return json.dumps(self.analytics.get_summary(), indent=2)

            elif tool_name == "save_memory":
                key = tool_input["key"]
                value = tool_input["value"]
                self.memory.set(key, value)
                self.state.set_memory(key, value)
                return f"Memory saved: [{key}] = {value}"

            elif tool_name == "update_company":
                from src.state import CompanyStatus

                updates: Dict[str, Any] = {}
                if "name" in tool_input:
                    updates["name"] = tool_input["name"]
                if "pitch" in tool_input:
                    updates["pitch"] = tool_input["pitch"]
                if "status" in tool_input:
                    try:
                        updates["status"] = CompanyStatus(tool_input["status"])
                    except ValueError:
                        pass
                if updates:
                    self.state.update_company(**updates)
                return f"Company updated: {tool_input}"

            elif tool_name == "log_action":
                self.state.add_feed_entry(
                    tool_input["message"], tool_input.get("action_type", "info")
                )
                return "Logged to feed"

            else:
                return f"Unknown tool: {tool_name}"

        except Exception as e:
            return f"Tool error ({tool_name}): {e}"


def _preview(d: dict, max_len: int = 120) -> str:
    """Short JSON preview of tool input for logging."""
    s = json.dumps(d, ensure_ascii=False)
    return s[:max_len] + "..." if len(s) > max_len else s
