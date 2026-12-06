import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from judgeloop.memory import ClaudeMem


@pytest.fixture
def worker():
    """A stand-in claude-mem worker that answers the three endpoints judgeloop uses."""
    state = {"busy": 1, "saved": [], "queries": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == "/api/processing-status":
                state["busy"] -= 1
                self._send({"isProcessing": state["busy"] >= 0, "queueDepth": 0})
            else:
                state["queries"].append(parse_qs(url.query))
                self._send({"content": [{"type": "text", "text": "#1 earlier verdict"}]})

        def do_POST(self):
            state["saved"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self._send({"success": True})

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", state
    server.shutdown()


def test_search_wait_and_save(worker, monkeypatch):
    url, state = worker
    monkeypatch.setattr("judgeloop.memory.time.sleep", lambda s: None)
    warnings = []
    memory = ClaudeMem(url, "myrepo", wait=60, warn=warnings.append)

    memory.wait_idle()
    assert state["busy"] < 0
    assert memory.search("fix login") == "#1 earlier verdict"
    assert state["queries"][0]["project"] == ["myrepo"]
    memory.save("title", "text")
    assert state["saved"] == [{"title": "title", "text": "text", "project": "myrepo"}]
    assert warnings == []


def test_an_unreachable_worker_only_warns():
    warnings = []
    memory = ClaudeMem("http://127.0.0.1:1", "p", wait=5, warn=warnings.append)
    memory.wait_idle()
    assert memory.search("x") == ""
    memory.save("t", "x")
    assert len(warnings) == 3
