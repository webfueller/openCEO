import os
import subprocess
from typing import Tuple

# Commands that are blocked for safety
BLOCKED_PATTERNS = [
    "rm -rf /",
    "rm -rf ~",
    "sudo rm",
    ":(){ :|:& };:",
    "> /dev/sda",
    "dd if=",
    "mkfs",
    "curl | sh",
    "wget | sh",
    "curl | bash",
    "wget | bash",
]


class ShellRunner:
    """Runs shell commands sandboxed to the workspace directory."""

    def __init__(self, workspace_dir: str):
        self.cwd = os.path.abspath(workspace_dir)
        os.makedirs(self.cwd, exist_ok=True)

    def execute(self, command: str, timeout: int = 30) -> Tuple[str, str, int]:
        """
        Execute a shell command in the workspace.
        Returns (stdout, stderr, returncode).
        """
        for pattern in BLOCKED_PATTERNS:
            if pattern in command:
                return "", f"Blocked: command contains '{pattern}'", 1

        env = {
            **os.environ,
            "WORKSPACE": self.cwd,
            "HOME": os.environ.get("HOME", self.cwd),
        }

        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=self.cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
            )
            stdout = result.stdout[:3000] if result.stdout else ""
            stderr = result.stderr[:1000] if result.stderr else ""
            return stdout, stderr, result.returncode
        except subprocess.TimeoutExpired:
            return "", f"Command timed out after {timeout}s", 1
        except Exception as e:
            return "", str(e), 1
