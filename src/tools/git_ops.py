import os
import subprocess


class GitOps:
    """Git operations within the workspace directory."""

    def __init__(self, workspace_dir: str):
        self.cwd = os.path.abspath(workspace_dir)

    def _run(self, *args, timeout: int = 15) -> str:
        try:
            result = subprocess.run(
                ["git"] + list(args),
                cwd=self.cwd,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={
                    **os.environ,
                    "GIT_AUTHOR_NAME": "OpenCEO",
                    "GIT_AUTHOR_EMAIL": "openceo@local",
                    "GIT_COMMITTER_NAME": "OpenCEO",
                    "GIT_COMMITTER_EMAIL": "openceo@local",
                },
            )
            return (result.stdout or result.stderr or "").strip()
        except subprocess.TimeoutExpired:
            return "Git command timed out"
        except Exception as e:
            return str(e)

    def init(self) -> str:
        result = self._run("init")
        # Set default branch name
        self._run("checkout", "-b", "main")
        return result

    def is_initialized(self) -> bool:
        return os.path.exists(os.path.join(self.cwd, ".git"))

    def status(self) -> str:
        return self._run("status", "--short")

    def add_all(self) -> str:
        return self._run("add", "-A")

    def commit(self, message: str) -> str:
        self._run("add", "-A")
        return self._run("commit", "-m", message, "--allow-empty")

    def log(self, n: int = 5) -> str:
        return self._run("log", f"-{n}", "--oneline", "--no-decorate")

    def diff_stat(self) -> str:
        return self._run("diff", "--stat", "HEAD") or self._run("diff", "--stat")
