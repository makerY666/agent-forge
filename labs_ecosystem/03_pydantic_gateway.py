"""主流生态对照 S03：使用 Pydantic v2 构建强类型 ACI 工具契约与五道确定性执行网关。

安装与运行：
    uv sync
    uv run python labs_ecosystem/03_pydantic_gateway.py

核心亮点（对照 labs/03_tool_gateway_aci.py）：
- 用 Pydantic v2 StrictFloat / Literal / Field(ge, le) / ConfigDict(extra='forbid') 一体化完成 Schema 导出与运行期强校验
- 天然拒绝 Python bool 冒充数字（StrictFloat 拒绝 True）与带单位字符串（"22.5°"）
- 严格遵守执行顺序：Gate 1 Schema -> Gate 2 类型/物理界 -> Gate 3 路径/权限 -> Gate 4 幂等缓存 -> Gate 5 预算扣减
"""

from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat, ValidationError


_UNSUPPORTED_STRICT_KEYS = (
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "multipleOf",
    "pattern",
    "format",
    "minItems",
    "maxItems",
)


def sanitize_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """剥离 OpenAI strict=True 不支持的范围/长度关键字并写入 description，同时保留本地 Pydantic 强校验。"""
    cleaned = copy.deepcopy(schema)

    def _walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                _walk(item)
            return
        if not isinstance(node, dict):
            return

        extracted: list[str] = []
        for key in _UNSUPPORTED_STRICT_KEYS:
            if key in node:
                val = node.pop(key)
                extracted.append(f"{key}={val}")
        if extracted:
            hint = ", ".join(extracted)
            desc = str(node.get("description") or "").strip()
            node["description"] = f"{desc}（约束：{hint}）" if desc else f"约束：{hint}"

        if node.get("type") == "object" or "properties" in node:
            props = node.get("properties")
            if isinstance(props, dict):
                node["additionalProperties"] = False
                node["required"] = list(props.keys())
                for prop_schema in props.values():
                    _walk(prop_schema)
            else:
                node.setdefault("additionalProperties", False)

        for compound_key in ("items", "prefixItems", "anyOf", "allOf", "oneOf"):
            if compound_key in node:
                _walk(node[compound_key])
        for defs_key in ("$defs", "definitions"):
            defs = node.get(defs_key)
            if isinstance(defs, dict):
                for def_schema in defs.values():
                    _walk(def_schema)

    _walk(cleaned)
    return cleaned


class SetActuatorArgs(BaseModel):
    """光学/测控执行器的绝对目标位置契约（拒绝相对增量与静默取模）。"""

    model_config = ConfigDict(extra="forbid")
    device: Literal["stage_a", "stage_b"] = Field(description="执行器唯一编号")
    target_deg: StrictFloat = Field(ge=0.0, le=360.0, description="绝对目标角度（纯浮点数，不含 ° 符号）")


class ReadConfigArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str = Field(min_length=1, description="位于允许工作区内的相对配置文件路径")


class PydanticExecutionGateway:
    def __init__(self, allowed_root: Path, max_budget: int = 3) -> None:
        self.allowed_root = allowed_root.resolve()
        self.max_budget = max_budget
        self.budget_used = 0
        self.receipt_cache: dict[str, dict[str, Any]] = {}
        self.current_deg = {"stage_a": 10.0, "stage_b": 0.0}

    def export_openai_tools(self) -> list[dict[str, Any]]:
        """把 Pydantic 模型清洗并导出为兼容 strict=True 的 OpenAI / DeepSeek 原生 Tool Schema。"""
        return [
            {
                "type": "function",
                "function": {
                    "name": "set_actuator",
                    "description": "将受控执行器设置到绝对目标角度 [0.0, 360.0]。",
                    "strict": True,
                    "parameters": sanitize_strict_schema(SetActuatorArgs.model_json_schema()),
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "read_config",
                    "description": "只读获取工作区内的仪器校准配置文件。",
                    "strict": True,
                    "parameters": sanitize_strict_schema(ReadConfigArgs.model_json_schema()),
                },
            },
        ]

    def dispatch(self, call_id: str, tool_name: str, raw_args: dict[str, Any]) -> dict[str, Any]:
        # Gate 1 + Gate 2: Pydantic v2 统一完成白名单字段、严格类型与数值边界校验
        if tool_name == "set_actuator":
            try:
                args = SetActuatorArgs.model_validate(raw_args)
            except ValidationError as exc:
                return {
                    "ok": False,
                    "stage": "gate1_2_pydantic",
                    "error": f"参数契约校验失败：{exc.errors()[0]['msg']}。提示：target_deg 须为 [0, 360] 纯浮点数，当前位置 {self.current_deg}。",
                }
        elif tool_name == "read_config":
            try:
                args = ReadConfigArgs.model_validate(raw_args)
            except ValidationError as exc:
                return {"ok": False, "stage": "gate1_2_pydantic", "error": str(exc.errors()[0]["msg"])}
            # Gate 3: 使用 realpath/resolve + is_relative_to 彻底封堵 ../ 路径穿越与软链接逃逸
            target = (self.allowed_root / args.path).resolve()
            if not target.is_relative_to(self.allowed_root):
                return {"ok": False, "stage": "gate3_path_guard", "error": f"越权路径拦截：{args.path}"}
        else:
            return {"ok": False, "stage": "gate1_whitelist", "error": f"未授权工具：{tool_name}"}

        # Gate 4（先于预算门）: 幂等 call_id 缓存命中，防止网络重传重复驱动执行器或重复扣费
        if call_id in self.receipt_cache:
            prev = self.receipt_cache[call_id]
            if prev["tool"] != tool_name:
                return {"ok": False, "stage": "gate4_idempotent_conflict", "error": "call_id 与工具名不匹配"}
            return {**prev, "replayed": True}

        # Gate 5: 全局调用预算门
        if self.budget_used >= self.max_budget:
            return {"ok": False, "stage": "gate5_budget", "error": f"超出调用预算上限 ({self.max_budget})"}

        self.budget_used += 1
        if isinstance(args, SetActuatorArgs):
            self.current_deg[args.device] = args.target_deg
            data = {"device": args.device, "target_deg": args.target_deg}
        else:
            data = {"path": args.path, "recommended_deg": 22.5}

        receipt = {"ok": True, "call_id": call_id, "tool": tool_name, "data": data}
        self.receipt_cache[call_id] = receipt
        return receipt


if __name__ == "__main__":
    gw = PydanticExecutionGateway(Path(os.getcwd()) / "workspace_demo", max_budget=2)
    print("1. 拦截带单位字符串：", gw.dispatch("c1", "set_actuator", {"device": "stage_a", "target_deg": "22.5°"}))
    print("2. 拦截 bool 冒充数字：", gw.dispatch("c2", "set_actuator", {"device": "stage_a", "target_deg": True}))
    print("3. 拦截路径穿越：", gw.dispatch("c3", "read_config", {"path": "../workspace_demo_secret/key.txt"}))
    print("4. 合法执行：", gw.dispatch("c4", "set_actuator", {"device": "stage_a", "target_deg": 22.5}))
    print("5. 幂等重放（不重复扣预算）：", gw.dispatch("c4", "set_actuator", {"device": "stage_a", "target_deg": 22.5}))
