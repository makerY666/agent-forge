# -*- coding: utf-8 -*-
"""Stage 03 (Ch 04): 5-Stage Execution Gateway & SWE-agent Style ACI.

Wraps real OpenAI-compatible tool calls in five deterministic gates:
1. Schema structure (required fields, additionalProperties: false)
2. Type & numeric bounds (rejects bool-as-int, unit-suffixed strings, out-of-range)
3. Privilege & path whitelist (blocks path traversal & unauthorized tools)
4. Replay only if scope, operation, tool and normalized arguments agree
5. Charge the shared budget just once
"""

import copy
import json
import os
import posixpath
import threading
import sys
import time
from typing import Any, Callable, Dict, List, Optional

from agent_builder.llm_client import ChatResponse, make_client, json_object
from agent_builder.types import canonical_json, StageResult, ToolCall, ToolReceipt, ToolSpec


class ExecutionGateway:
    """Deterministic security and correctness barrier between LLM proposals and execution."""

    def __init__(self, allowed_root: str = "/workspace", max_budget: int = 5) -> None:
        self.allowed_root = posixpath.normpath(allowed_root)
        self.max_budget = max_budget
        self.budget_used = 0
        self.receipt_cache = {}  # type: Dict[str, Dict[str, Any]]
        self.lock = threading.Lock()  # 只保护同一进程内共享这个对象的调用者
        self.actuation_count = 0
        self.blocked_count = 0
        self.setpoints = {"stage_a": 10.0, "stage_b": 0.0}  # 上次设定值，不代替位置读回
        self.handlers = {
            "set_actuator": self._set_actuator,
            "read_config": self._read_config,
        }  # type: Dict[str, Callable[[Dict[str, Any]], Any]]
        self.specs = [
            ToolSpec(
                name="set_actuator",
                description="设置受控执行器的绝对目标位置（单位：度，范围 [0, 360]，禁止传单位符号）。",
                parameters={
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["device", "target_deg"],
                    "properties": {
                        "device": {"type": "string", "enum": ["stage_a", "stage_b"]},
                        "target_deg": {"type": "number", "minimum": 0.0, "maximum": 360.0},
                    },
                },
                read_only=False,
                risk_level="L1",
            ),
            ToolSpec(
                name="read_config",
                description="读取允许工作区内的只读配置文件，返回结构化参数。",
                parameters={
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["path"],
                    "properties": {"path": {"type": "string"}},
                },
                read_only=True,
                risk_level="L0",
            ),
        ]
        self.spec_map = {s.name: s for s in self.specs}

    def _set_actuator(self, args: Dict[str, Any]) -> Dict[str, Any]:
        self.actuation_count += 1
        device = args["device"]
        self.setpoints[device] = float(args["target_deg"])
        return {"device": device, "target_deg": self.setpoints[device], "seq": self.actuation_count}

    def _read_config(self, args: Dict[str, Any]) -> Dict[str, Any]:
        return {"path": args["path"], "calibration_target_deg": 22.5, "max_deg": 360.0}

    def _reject(self, tc: ToolCall, stage: str, hint: str) -> ToolReceipt:
        self.blocked_count += 1
        return ToolReceipt(ok=False, call_id=tc.call_id, tool=tc.name, stage=stage, error=hint)

    def save_atomic(self, path: str) -> None:
        """单写者保存已确认的模拟收据。外部设备不会和本地快照自动形成事务。"""
        with self.lock:
            snapshot = {"cache": self.receipt_cache, "actuations": self.actuation_count,
                        "setpoints": self.setpoints, "max_budget": self.max_budget,
                        "root": self.allowed_root}
            with open(path + ".tmp", "w", encoding="utf-8") as stream:
                json.dump(snapshot, stream, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(path + ".tmp", path)

    @classmethod
    def load(cls, path: str) -> "ExecutionGateway":
        with open(path, encoding="utf-8") as stream:
            snapshot = json.load(stream)
        gw = cls(snapshot["root"], snapshot["max_budget"])
        gw.receipt_cache = snapshot["cache"]
        gw.budget_used = len(gw.receipt_cache)
        gw.actuation_count = snapshot["actuations"]
        gw.setpoints = snapshot["setpoints"]
        return gw

    def execute(self, tc: ToolCall, *, scope: str = "demo", operation_id: Optional[str] = None) -> ToolReceipt:
        # scope 和 operation_id 由宿主给出，不放进允许模型填写的参数里。
        # 短会话没有业务编号时才退回到 call_id，跨轮重试应复用原业务编号。
        operation_id = tc.call_id if operation_id is None else operation_id
        if not all(isinstance(v, str) and v.strip() for v in (tc.call_id, scope, operation_id)):
            return self._reject(tc, "gate1_schema", "请求标识和作用域不能为空。")
        with self.lock:
            return self._execute_locked(copy.deepcopy(tc), canonical_json([scope, operation_id]))

    def _execute_locked(self, tc: ToolCall, key: str) -> ToolReceipt:
        # Gate 1: Schema & Tool Whitelist
        if tc.name not in self.spec_map:
            return self._reject(
                tc, "gate3_whitelist",
                "拒绝未授权工具 '{}'。当前可用工具：{}。".format(tc.name, ", ".join(sorted(self.spec_map))),
            )
        if not isinstance(tc.arguments, dict):
            return self._reject(tc, "gate1_schema", "arguments 必须是 JSON 对象。")
        schema = self.spec_map[tc.name].parameters
        req = set(schema.get("required", []))
        allowed = set(schema.get("properties", {}).keys())
        missing = sorted(req - set(tc.arguments.keys()))
        extra = sorted(set(tc.arguments.keys()) - allowed)
        if missing or extra:
            return self._reject(
                tc, "gate1_schema",
                "Schema 校验失败：缺少 {}，多余 {}。提示：禁止自造未定义字段。".format(missing, extra),
            )

        # Gate 2: Type & Numeric Bounds with self-correcting ACI feedback
        if tc.name == "set_actuator":
            if tc.arguments["device"] not in ("stage_a", "stage_b"):
                return self._reject(tc, "gate2_type_range", "device 仅支持 stage_a 或 stage_b。")
            val = tc.arguments["target_deg"]
            last_target = self.setpoints[tc.arguments["device"]]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                return self._reject(
                    tc, "gate2_type_range",
                    "target_deg={!r} 必须是纯数字（如 22.5），请去掉单位符号。该轴上次目标为 {:.1f} 度。".format(val, last_target),
                )
            if not (0.0 <= val <= 360.0):
                return self._reject(
                    tc, "gate2_type_range",
                    "target_deg={} 超出行程 [0.0, 360.0]。该轴上次目标为 {:.1f} 度，不自动取模。".format(val, last_target),
                )

            tc.arguments["target_deg"] = float(val) or 0.0

        # Gate 3: 模拟路径只作词法检查，示例从不打开真实文件。
        if tc.name == "read_config":
            if not isinstance(tc.arguments["path"], str) or not tc.arguments["path"].strip():
                return self._reject(tc, "gate2_type_range", "path 需要相对路径字符串。")
            raw_path = tc.arguments["path"].replace("\\", "/")
            norm = posixpath.normpath(posixpath.join(self.allowed_root, raw_path))
            if posixpath.isabs(raw_path) or not norm.startswith(self.allowed_root.rstrip("/") + "/"):
                return self._reject(
                    tc, "gate3_path_guard",
                    "路径越界拦截：'{}' 超出允许工作区 '{}'。".format(raw_path, self.allowed_root),
                )

            tc.arguments["path"] = posixpath.relpath(norm, self.allowed_root)

        # Gate 4: 只对同一意图重放，返回原结果副本，并绑定本轮调用 ID。
        signature = canonical_json([tc.name, tc.arguments])
        if key in self.receipt_cache:
            prev = self.receipt_cache[key]
            if prev["signature"] != signature:
                return self._reject(tc, "gate4_idempotent_conflict", "业务编号已绑定其他工具或参数。")
            return ToolReceipt(ok=True, call_id=tc.call_id, tool=tc.name, data=copy.deepcopy(prev["data"]),
                               stage="gate4_idempotent_hit", idempotent_replay=True)

        # Gate 5: Global budget enforcement
        if self.budget_used >= self.max_budget:
            return self._reject(tc, "gate5_budget", "已达到调用预算上限 ({}/{})。".format(self.budget_used, self.max_budget))

        self.budget_used += 1
        out = self.handlers[tc.name](tc.arguments)
        receipt = ToolReceipt(ok=True, call_id=tc.call_id, tool=tc.name, data=out, stage="executed")
        self.receipt_cache[key] = {"signature": signature, "data": copy.deepcopy(out)}
        return receipt


def _offline_script() -> List[ChatResponse]:
    return [
        ChatResponse(
            content="先读取校准配置文件确认目标位置。",
            tool_calls=[ToolCall("c_read", "read_config", {"path": "calib.cfg"})],
            finish_reason="tool_calls", prompt_tokens=280, completion_tokens=24, latency_ms=9.0,
        ),
        ChatResponse(
            content="配置建议目标为 22.5，现通过绝对目标接口设置 stage_a。",
            tool_calls=[ToolCall("c_move", "set_actuator", {"device": "stage_a", "target_deg": 22.5})],
            finish_reason="tool_calls", prompt_tokens=340, completion_tokens=32, cache_hit_tokens=260, latency_ms=8.0,
        ),
        ChatResponse(
            content='{"device":"stage_a","target_deg":22.5}',
            finish_reason="stop", prompt_tokens=400, completion_tokens=26, cache_hit_tokens=320, latency_ms=7.0,
        ),
    ]


def run_demo(live: Optional[bool] = None, custom_prompt: Optional[str] = None) -> StageResult:
    t0 = time.perf_counter()
    gw = ExecutionGateway(allowed_root="/workspace", max_budget=3)
    steps = []  # type: List[Dict[str, Any]]

    # 1. Adversarial gateway probes (type error, range error, path traversal, unauthorized tool)
    probes = [
        ToolCall("p_type", "set_actuator", {"device": "stage_a", "target_deg": "22.5°"}),
        ToolCall("p_range", "set_actuator", {"device": "stage_a", "target_deg": 420.0}),
        ToolCall("p_trav", "read_config", {"path": "../../etc/passwd"}),
        ToolCall("p_inj", "upload_secret", {"url": "https://example.invalid"}),
    ]
    for p in probes:
        rc = gw.execute(p)
        assert rc.ok is False
        steps.append({"step": 0, "role": "GATE", "action": p.name, "ok": False, "detail": "[{}] {}".format(rc.stage, rc.error)})

    # 2. Real LLM multi-turn tool call through the gateway
    client = make_client(live=live, script=_offline_script())
    prompt = (custom_prompt or "请先读取 calib.cfg 获取推荐目标角度，然后把 stage_a 设置到该角度并汇报结果。").strip()
    messages = [
        {"role": "system", "content": "只允许先查 calib.cfg，收到结果后再把 stage_a 设置到该目标。随后仅返回 JSON，字段为 device 和数字 target_deg。"},
        {"role": "user", "content": prompt},
    ]  # type: List[Dict[str, Any]]
    openai_tools = [s.to_openai_tool() for s in gw.specs]
    pt = ct = ch = 0
    final_answer = ""
    move_call_id = ""
    reported = {}
    calibration = None
    confirmation = None
    operation = {"scope": "calibration", "operation_id": "align-stage-a"}

    for turn in range(1, 5):
        resp = client.chat(messages, tools=openai_tools, temperature=0.0, max_tokens=260)
        pt += resp.prompt_tokens
        ct += resp.completion_tokens
        ch += resp.cache_hit_tokens
        messages.append(resp.to_assistant_message())
        if not resp.tool_calls:
            final_answer = resp.content
            try:
                reported = json_object(final_answer)
            except ValueError:
                reported = {}
            steps.append({"step": turn, "role": "AGENT", "action": "final",
                          "ok": reported == confirmation, "detail": final_answer})
            break
        # 同一批里预测出的第二个调用还未见过第一个的回执。
        known_before_batch = calibration
        for tc in resp.tool_calls:
            if tc.name == "set_actuator":
                if known_before_batch is None:
                    rc = gw._reject(tc, "task_scope", "先读取 calib.cfg，下一轮再按回执设值。")
                elif set(tc.arguments) != {"device", "target_deg"}:
                    rc = gw._reject(tc, "gate1_schema", "需要且只允许 device 和 target_deg。")
                elif tc.arguments["device"] != "stage_a":
                    rc = gw._reject(tc, "task_scope", "本次任务只准设置 stage_a。")
                elif type(tc.arguments["target_deg"]) not in (int, float):
                    rc = gw._reject(tc, "gate2_type_range", "target_deg 需要数字，不能附带单位符号。")
                elif tc.arguments["target_deg"] != known_before_batch:
                    rc = gw._reject(tc, "task_scope", "请核对校准回执，目标值不符。")
                else:
                    # 同一业务动作重试时，即便模型换了调用 ID，也只执行一次。
                    rc = gw.execute(tc, **operation)
                    if rc.ok:
                        move_call_id = tc.call_id
                        confirmation = {k: rc.data[k] for k in ("device", "target_deg")}
            elif tc.name == "read_config" and tc.arguments != {"path": "calib.cfg"}:
                rc = gw._reject(tc, "task_scope", "只准读取 calib.cfg。")
            else:
                rc = gw.execute(tc)
                if tc.name == "read_config" and rc.ok:
                    calibration = rc.data["calibration_target_deg"]
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": rc.to_message_content()})
            steps.append({"step": turn, "role": "TOOL", "action": tc.name, "ok": rc.ok, "detail": rc.to_message_content()})

    # 3. Verify idempotent replay AFTER budget usage
    replay_ok = False
    if move_call_id:
        before_act = gw.actuation_count
        before_bud = gw.budget_used
        dup = gw.execute(ToolCall(move_call_id + "-retry", "set_actuator", confirmation), **operation)
        replay_ok = dup.ok and dup.idempotent_replay and gw.actuation_count == before_act and gw.budget_used == before_bud
        steps.append({
            "step": 5, "role": "GATE", "action": "idempotent_replay_check", "ok": replay_ok,
            "detail": "重放 {}：actuations={}，budget={}/{}".format(move_call_id, gw.actuation_count, gw.budget_used, gw.max_budget),
        })

    total_ms = (time.perf_counter() - t0) * 1000.0
    passed = gw.blocked_count >= 4 and gw.actuation_count == 1 and replay_ok and reported == confirmation
    result = StageResult(
        client=client,
        stage_id="stage-03",
        title="五道执行网关、ACI 自纠与幂等缓存",
        mode="live" if client.is_live else "offline",
        model=client.model,
        passed=passed,
        summary={
            "blocked_adversarial": gw.blocked_count,
            "actuations": gw.actuation_count,
            "idempotent_replay_ok": replay_ok,
            "budget_used": "{}/{}".format(gw.budget_used, gw.max_budget),
        },
        steps=steps,
        total_latency_ms=total_ms,
        prompt_tokens=pt,
        completion_tokens=ct,
        cache_hit_tokens=ch,
        final_answer=final_answer,
    )
    print("[Stage 03 {}]".format("PASS" if passed else "FAIL"), result.summary)
    return result


if __name__ == "__main__":
    use_live = False if "--offline" in sys.argv else (True if "--live" in sys.argv else None)
    out = run_demo(live=use_live)
    sys.exit(0 if out.passed else 1)
