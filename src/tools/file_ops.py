import os
from typing import List


class FileOps:
    """Sandboxed file operations within the workspace directory."""

    def __init__(self, workspace_dir: str):
        self.root = os.path.abspath(workspace_dir)
        os.makedirs(self.root, exist_ok=True)

    def _safe_path(self, path: str) -> str:
        """Resolve path and ensure it stays within the workspace."""
        full = os.path.abspath(os.path.join(self.root, path.lstrip("/")))
        if not full.startswith(self.root):
            raise ValueError(f"Path escapes workspace: {path}")
        return full

    def read_file(self, path: str) -> str:
        full = self._safe_path(path)
        if not os.path.exists(full):
            return f"Error: File not found: {path}"
        if os.path.isdir(full):
            return f"Error: {path} is a directory, not a file"
        try:
            with open(full, "r", errors="replace") as f:
                content = f.read()
            # Truncate very large files
            if len(content) > 10000:
                content = content[:10000] + "\n... [truncated]"
            return content
        except Exception as e:
            return f"Error reading file: {e}"

    def write_file(self, path: str, content: str) -> str:
        full = self._safe_path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write(content)
        return f"Wrote {len(content)} bytes to {path}"

    def append_file(self, path: str, content: str) -> str:
        full = self._safe_path(path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "a") as f:
            f.write(content)
        return f"Appended {len(content)} bytes to {path}"

    def delete_file(self, path: str) -> str:
        full = self._safe_path(path)
        if not os.path.exists(full):
            return f"Error: File not found: {path}"
        os.remove(full)
        return f"Deleted {path}"

    def list_files(self, path: str = ".") -> List[str]:
        try:
            full = self._safe_path(path)
        except ValueError:
            return []
        if not os.path.exists(full):
            return []
        result = []
        for root, dirs, files in os.walk(full):
            dirs[:] = [d for d in sorted(dirs) if not d.startswith(".")]
            for fname in sorted(files):
                if fname.startswith("."):
                    continue
                fp = os.path.join(root, fname)
                rel = os.path.relpath(fp, self.root)
                result.append(rel)
        return result

    def file_tree(self) -> dict:
        def _build(path: str) -> dict:
            name = os.path.basename(path) or "workspace"
            if os.path.isfile(path):
                return {
                    "type": "file",
                    "name": name,
                    "size": os.path.getsize(path),
                    "path": os.path.relpath(path, self.root),
                }
            node = {"type": "dir", "name": name, "children": []}
            try:
                for item in sorted(os.listdir(path)):
                    if item.startswith("."):
                        continue
                    node["children"].append(_build(os.path.join(path, item)))
            except PermissionError:
                pass
            return node

        return _build(self.root)
