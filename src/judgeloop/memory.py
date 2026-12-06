"""Shared memory through a running claude-mem worker. Memory is optional: failures warn."""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable


class ClaudeMem:
    def __init__(self, url: str, project: str, wait: int, warn: Callable[[str], None]):
        self.url = url.rstrip("/")
        self.project = project
        self.wait = wait
        self.warn = warn

    def wait_idle(self) -> None:
        """Wait until claude-mem has stored what the worker just did, up to `wait` seconds."""
        deadline = time.monotonic() + self.wait
        while time.monotonic() < deadline:
            status = self._get("/api/processing-status")
            if status is None or (not status.get("isProcessing") and not status.get("queueDepth")):
                return
            time.sleep(2)
        self.warn(f"claude-mem still busy after {self.wait}s; judging with what is stored")

    def search(self, query: str) -> str:
        params = urllib.parse.urlencode({"query": query, "project": self.project, "limit": 20})
        result = self._get(f"/api/search?{params}")
        content = (result or {}).get("content") or []
        return "\n".join(part.get("text", "") for part in content if isinstance(part, dict))

    def save(self, title: str, text: str) -> None:
        body = {"title": title, "text": text, "project": self.project}
        self._request("/api/memory/save", json.dumps(body).encode())

    def _get(self, path: str) -> dict | None:
        return self._request(path, None)

    def _request(self, path: str, data: bytes | None) -> dict | None:
        request = urllib.request.Request(
            self.url + path, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read() or b"{}")
        except (OSError, ValueError) as error:
            self.warn(f"claude-mem {path.split('?')[0]} failed: {error}")
            return None
