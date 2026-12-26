# -*- coding: utf-8 -*-
"""Agent Forge Local Workbench Server (Python 3.11+ standard library only).

Serves the static textbook PLUS local APIs for real OpenAI-compatible labs:
  GET  /api/status    - reports local Python version & whether env API key is set (NEVER leaks key!)
  POST /api/llm/chat  - local text probe using the same client as the labs
  POST /api/lab/run   - executes stage-01..stage-12 Python scripts with live or offline mode

Usage:
  python server.py [port]
"""

import importlib
import json
import mimetypes
import os
import pathlib
import sys
from urllib.parse import urlsplit, unquote
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict

ROOT = pathlib.Path(__file__).resolve().parent
LABS_DIR = ROOT / "labs"
if str(LABS_DIR) not in sys.path:
    sys.path.insert(0, str(LABS_DIR))

from agent_builder.llm_client import (  # noqa: E402
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    OpenAICompatClient,
    detect_live_config,
    reset_request_override,
    set_request_override,
)

STAGE_FILES = {
    "stage-01": "01_minimal_agent_loop.py",
    "stage-02": "02_async_resilient_client.py",
    "stage-03": "03_tool_gateway_aci.py",
    "stage-04": "04_mcp_a2a_skills.py",
    "stage-05": "05_state_machine_harness.py",
    "stage-06": "06_security_defense.py",
    "stage-07": "07_context_engineering.py",
    "stage-08": "08_hybrid_agentic_rag.py",
    "stage-09": "09_memory_governance.py",
    "stage-10": "10_planning_exploration.py",
    "stage-11": "11_async_multi_agent.py",
    "stage-12": "12_eval_and_mzi_agent.py",
}

mimetypes.add_type("application/javascript; charset=utf-8", ".js")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/svg+xml", ".svg")


def _load_stage_module(stage_id: str) -> Any:
    fname = STAGE_FILES.get(stage_id)
    if not fname:
        raise KeyError("Unknown stage_id: {}".format(stage_id))
    return importlib.import_module(fname[:-3])


def _run_stage_with_overrides(
    stage_id: str,
    mode: str,
    custom_prompt: str,
    api_key: str,
    base_url: str,
    model: str,
) -> Dict[str, Any]:
    mod = _load_stage_module(stage_id)
    live = True if mode == "live" else False
    token = None
    if live:
        token = set_request_override(
            api_key=api_key or None,
            base_url=base_url or None,
            model=model or None,
        )
    try:
        res = mod.run_demo(live=live, custom_prompt=(custom_prompt.strip() if custom_prompt else None))
        return res.to_dict()
    finally:
        if token is not None:
            reset_request_override(token)


class WorkbenchServer(ThreadingHTTPServer):
    # 浏览器同时请求章节、字体和图解，给多个页面的短连接留出等待位置。
    request_queue_size = 64


class WorkbenchHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        # Keep logs concise and never print headers/body that could contain keys
        sys.stderr.write("[server] %s - %s\n" % (self.address_string(), format % args))

    def _send_json(self, code: int, payload: Dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 2 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length).decode("utf-8", "replace")
        return json.loads(raw)

    def _local_request(self) -> bool:
        host = self.headers.get("Host", "").lower()
        port = self.server.server_port
        valid = {"{}:{}".format(h, port) for h in ("127.0.0.1", "localhost")}
        origin = self.headers.get("Origin")
        return host in valid and (not origin or origin == "http://" + host)

    def do_GET(self) -> None:
        if not self._local_request():
            self.send_error(403)
            return
        clean_path = self.path.split("?", 1)[0]
        if clean_path == "/api/status":
            env_key, env_base, env_model = detect_live_config()
            self._send_json(200, {
                "ok": True,
                "python": sys.version.split()[0],
                "env_key_configured": bool(env_key),
                "default_base_url": env_base if env_key else DEFAULT_BASE_URL,
                "default_model": env_model if env_key else DEFAULT_MODEL,
                "stages": sorted(STAGE_FILES.keys()),
            })
            return

        rel = "index.html" if clean_path in ("", "/") else clean_path.lstrip("/")
        try:
            target = (ROOT / unquote(rel)).resolve()
            parts = target.relative_to(ROOT).parts
            if (not parts or any(part.startswith(".") for part in parts) or
                    parts[0] not in {"index.html", "assets", "chapters", "labs", "labs_ecosystem",
                                     "practicum", "practicum.html", "loop.html", "station", "station.html",
                                     "README.md", "MAINTENANCE.md", "pyproject.toml"} or
                    target.suffix.lower() not in {".html", ".js", ".css", ".svg", ".png", ".md", ".py", ".toml",
                                                  ".woff", ".woff2", ".ttf", ".json", ".csv", ".txt", ".jsonl"}):
                self.send_error(404)
                return
        except Exception:
            self.send_error(400)
            return
        root_str = str(ROOT.resolve())
        target_str = str(target)
        inside_root = (target_str == root_str) or target_str.startswith(root_str + os.sep)
        if not inside_root or not target.is_file():
            self.send_error(404)
            return

        ctype, _ = mimetypes.guess_type(str(target))
        if not ctype:
            ctype = "application/octet-stream"
        if ctype.startswith("text/") or ctype == "application/javascript":
            ctype += "; charset=utf-8" if "charset" not in ctype else ""
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        clean_path = self.path.split("?", 1)[0]
        try:
            if not self._local_request() or self.headers.get_content_type() != "application/json":
                self._send_json(403, {"ok": False, "error": "需要同源的 JSON 请求。"})
                return
            body = self._read_json()
            if not isinstance(body, dict):
                raise ValueError
        except ValueError:
            self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return

        # A server credential belongs to the configured endpoint and model only.
        key, base, model = detect_live_config()
        if body.get("use_env_key") is not True:
            key = str(body.get("api_key") or "").strip()
            base = str(body.get("base_url") or DEFAULT_BASE_URL).strip().rstrip("/")
            model = str(body.get("model") or DEFAULT_MODEL).strip()
        if clean_path == "/api/llm/chat" or body.get("mode") == "live":
            try:
                addr = urlsplit(base)
                if not addr.hostname or addr.username or addr.password or addr.fragment or addr.query:
                    raise ValueError
                if addr.scheme != "https" and not (addr.scheme == "http" and addr.hostname in {"localhost", "127.0.0.1", "::1"}):
                    raise ValueError
            except ValueError:
                self._send_json(400, {"ok": False, "error": "请使用 HTTPS 服务地址或本机回环地址。"})
                return
            if not key:
                self._send_json(400, {"ok": False, "error": "未配置所选来源的密钥。"})
                return

        if clean_path == "/api/llm/chat":
            try:
                client = OpenAICompatClient(api_key=key, base_url=base, model=model)
                reply = client.chat(body.get("messages") or [], max_tokens=128)
                self._send_json(200, {"ok": True, "response": {"model": model, "text": reply.content},
                                      "usage": client.meter.snapshot()})
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": "模型请求失败，请核对地址、模型与账户权限。"
                                 + type(exc).__name__})
            return

        if clean_path == "/api/lab/run":
            stage_id = str(body.get("stage_id") or "")
            if stage_id not in STAGE_FILES:
                self._send_json(400, {"ok": False, "error": "未知实验阶段：" + stage_id})
                return
            mode = "live" if body.get("mode") == "live" else "offline"
            try:
                result = _run_stage_with_overrides(
                    stage_id=stage_id,
                    mode=mode,
                    custom_prompt=str(body.get("prompt") or ""),
                    api_key=key if mode == "live" else "",
                    base_url=base,
                    model=model,
                )
                self._send_json(200, {"ok": True, "result": result})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": "实验未完成（{}），请核对运行模式、模型与输入数据。".format(type(exc).__name__)})
            return

        self.send_error(404)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "3000"))
    server = WorkbenchServer(("127.0.0.1", port), WorkbenchHandler)
    env_key, _, _ = detect_live_config()
    print(
        "Agent Forge Workbench Server running at http://127.0.0.1:{}/ (env_key_configured={})".format(
            server.server_port, bool(env_key)
        ),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
