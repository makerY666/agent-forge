# -*- coding: utf-8 -*-
"""Agent Forge Local Workbench Server (Python 3.8+ standard library only).

Serves the static textbook PLUS local APIs for real OpenAI-compatible labs:
  GET  /api/status    - reports local Python version & whether env API key is set (NEVER leaks key!)
  POST /api/llm/chat  - CORS-free proxy to any OpenAI-compatible /chat/completions endpoint
  POST /api/lab/run   - executes stage-01..stage-12 Python scripts with live or offline mode

Usage:
  python server.py [port]
"""

import importlib.util
import json
import mimetypes
import os
import pathlib
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
LABS_DIR = ROOT / "labs"
if str(LABS_DIR) not in sys.path:
    sys.path.insert(0, str(LABS_DIR))

from agent_builder.llm_client import DEFAULT_BASE_URL, DEFAULT_MODEL, _is_reasoning_model, detect_live_config  # noqa: E402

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
    fpath = LABS_DIR / fname
    spec = importlib.util.spec_from_file_location("af_dyn_" + fname[:-3], str(fpath))
    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load {}".format(fpath))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_ENV_LOCK = threading.Lock()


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
    keys_to_patch = ("OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL", "DEEPSEEK_MODEL")
    with _ENV_LOCK:
        backup = {k: os.environ.get(k) for k in keys_to_patch}
        try:
            if live:
                if api_key:
                    os.environ["OPENAI_API_KEY"] = api_key
                    os.environ["OPENAI_BASE_URL"] = (base_url or DEFAULT_BASE_URL).rstrip("/")
                    os.environ["OPENAI_MODEL"] = model or DEFAULT_MODEL
                else:
                    if base_url:
                        os.environ["OPENAI_BASE_URL"] = base_url.rstrip("/")
                        os.environ["DEEPSEEK_BASE_URL"] = base_url.rstrip("/")
                    if model:
                        os.environ["OPENAI_MODEL"] = model
                        os.environ["DEEPSEEK_MODEL"] = model
            res = mod.run_demo(live=live, custom_prompt=(custom_prompt.strip() if custom_prompt else None))
            return res.to_dict()
        finally:
            for k, v in backup.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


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

    def do_GET(self) -> None:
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
            target = (ROOT / rel).resolve()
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
            body = self._read_json()
        except json.JSONDecodeError:
            self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
            return

        if clean_path == "/api/llm/chat":
            env_key, env_base, env_model = detect_live_config()
            api_key = str(body.get("api_key") or "").strip()
            use_env = bool(body.get("use_env_key"))
            if not api_key and use_env:
                api_key = env_key or ""
            if not api_key:
                self._send_json(400, {"ok": False, "error": "缺少 API Key：请在弹窗填入或启用本地环境变量。"})
                return
            base_url = str(body.get("base_url") or (env_base if use_env else DEFAULT_BASE_URL)).rstrip("/")
            endpoint = base_url if base_url.endswith("/chat/completions") else base_url + "/chat/completions"
            model_name = str(body.get("model") or (env_model if use_env else DEFAULT_MODEL))
            max_tok = min(4096, int(body.get("max_tokens", body.get("max_completion_tokens", 500))))
            fwd = {
                "model": model_name,
                "messages": body.get("messages") or [],
            }  # type: Dict[str, Any]
            if _is_reasoning_model(model_name):
                fwd["max_completion_tokens"] = max(2048, max_tok)
            else:
                fwd["temperature"] = float(body.get("temperature", 0.1))
                fwd["max_tokens"] = max_tok
            if body.get("tools"):
                fwd["tools"] = body["tools"]
            if body.get("response_format"):
                fwd["response_format"] = body["response_format"]
            req = urllib.request.Request(
                endpoint,
                data=json.dumps(fwd, ensure_ascii=False).encode("utf-8"),
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + api_key,
                    "User-Agent": "AgentForge/2.0",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=45.0) as resp:
                    resp_json = json.loads(resp.read().decode("utf-8"))
                self._send_json(200, {"ok": True, "response": resp_json})
            except urllib.error.HTTPError as exc:
                msg = ""
                try:
                    msg = exc.read().decode("utf-8", "replace")[:320]
                except Exception:
                    pass
                self._send_json(exc.code, {"ok": False, "error": "HTTP {}: {}".format(exc.code, msg)})
            except Exception as exc:
                self._send_json(502, {"ok": False, "error": str(exc)})
            return

        if clean_path == "/api/lab/run":
            stage_id = str(body.get("stage_id") or "")
            if stage_id not in STAGE_FILES:
                self._send_json(400, {"ok": False, "error": "未知实验阶段：" + stage_id})
                return
            mode = "live" if body.get("mode") == "live" else "offline"
            use_env = bool(body.get("use_env_key"))
            api_key = str(body.get("api_key") or "").strip()
            env_key, _, _ = detect_live_config()
            if mode == "live" and not api_key and not (use_env and env_key):
                self._send_json(400, {"ok": False, "error": "真实运行模式需要 API Key（可在弹窗填写或启动前设置环境变量 DEEPSEEK_API_KEY）。"})
                return
            try:
                result = _run_stage_with_overrides(
                    stage_id=stage_id,
                    mode=mode,
                    custom_prompt=str(body.get("prompt") or ""),
                    api_key=api_key,
                    base_url=str(body.get("base_url") or ""),
                    model=str(body.get("model") or ""),
                )
                self._send_json(200, {"ok": True, "result": result})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": "{}: {}".format(type(exc).__name__, exc), "trace": traceback.format_exc()[-600:]})
            return

        self.send_error(404)


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", "3000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), WorkbenchHandler)
    env_key, _, _ = detect_live_config()
    print(
        "Agent Forge Workbench Server running at http://127.0.0.1:{}/ (env_key_configured={})".format(
            port, bool(env_key)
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
