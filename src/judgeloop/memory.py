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

    def recall(self) -> str:
        """The project's memory timeline, as claude-mem gives agents at session start."""
        query = urllib.parse.urlencode({"project": self.project})
        return self._request(f"/api/context/inject?{query}", None) or ""

    def save(self, title: str, text: str) -> None:
        body = {"title": title, "text": text, "project": self.project}
        self._request("/api/memory/save", json.dumps(body).encode())

    def absorb(self, marker: str) -> None:
        """Merge projects named after this run into the repo's project.

        claude-mem files a session under a project derived from its working directory, so
        sessions in the run's worktree land in a project such as "<repo>/<run-id>". Merging
        keeps one shared memory for the repo across agents and runs.
        """
        listing = self._get("/api/projects") or {}
        for project in listing.get("projects") or []:
            if marker in project and project != self.project:
                body = {"from": project, "into": self.project}
                self._request("/api/projects/merge", json.dumps(body).encode())

    def _get(self, path: str) -> dict | None:
        text = self._request(path, None)
        try:
            return json.loads(text) if text else None
        except ValueError:
            self.warn(f"claude-mem {path} returned no JSON")
            return None

    def _request(self, path: str, data: bytes | None) -> str | None:
        request = urllib.request.Request(
            self.url + path, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read().decode()
        except (OSError, ValueError) as error:
            self.warn(f"claude-mem {path.split('?')[0]} failed: {error}")
            return None
