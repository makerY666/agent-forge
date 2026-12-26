"""Exercise the local HTTP entry point without model traffic or personal credentials."""
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from unittest.mock import patch
import json
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import server


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setattr(server, "detect_live_config",
                        lambda: ("example-secret", "https://lab.example/v1", "local-test"))
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.WorkbenchHandler) as httpd:
        thread = Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        def request(url, body=None):
            conn = HTTPConnection("127.0.0.1", httpd.server_port, timeout=10)
            try:
                conn.request("POST" if body else "GET", url,
                             json.dumps(body).encode() if body else None,
                             {"Content-Type":"application/json"})
                response = conn.getresponse()
                return response.status, response.read()
            finally:
                conn.close()
        try:
            yield request
        finally:
            httpd.shutdown()
            thread.join()


def test_handbook_and_offline_workbench(local):
    for path in ("/", "/practicum.html", "/practicum/data/tags.jsonl", "/assets/course.js",
                 "/labs/agent_builder/candidates.py"):
        assert local(path)[0] == 200
    status, raw = local("/api/status")
    assert status == 200 and b"example-secret" not in raw
    assert json.loads(raw)["default_model"] == "local-test"
    for stage in server.STAGE_FILES:
        status, raw = local("/api/lab/run", {"stage_id":stage, "mode":"offline"})
        result = json.loads(raw)
        assert status == 200 and result["result"]["passed"], (stage, raw[:240])
        assert result["result"]["mode"] == "offline"


def test_endpoint_and_model_cannot_change_with_server_credential(local):
    with patch.object(server, "_run_stage_with_overrides", return_value={"passed":True}) as execute:
        status, raw = local("/api/lab/run", {
            "stage_id":"stage-01", "mode":"live", "use_env_key":True,
            "base_url":"https://other.example/v1", "model":"unselected"
        })
        assert status == 200 and b"example-secret" not in raw
        assert execute.call_args.kwargs["base_url"] == "https://lab.example/v1"
        assert execute.call_args.kwargs["model"] == "local-test"
        assert execute.call_args.kwargs["api_key"] == "example-secret"
        assert local("/api/lab/run", {"stage_id":"stage-01","mode":"live"})[0] == 400
        assert execute.call_count == 1
