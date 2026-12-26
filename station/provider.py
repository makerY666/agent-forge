"""可选联网扩展。只有 demo --live 会用到已配置的模型。"""
from labs.agent_builder.llm_client import OpenAICompatClient


class Planner:
    def __init__(self):
        # This course client counts the initial attempt in max_retries.
        self.client = OpenAICompatClient(max_retries=1)
        self.usage = {"model": self.client.model, "input_tokens": 0, "output_tokens": 0, "requests": 0, "usage_complete": True}

    def __call__(self, view):
        import json
        tools = []
        for name, explanation in [
            ("lookup", "尚未查过存档时，先查存档。"),
            ("repeat", "已查但无记录，并且允许复测且剩余额度为正。"),
            ("hold", "已查但未获复测授权或额度不足。")
        ]:
            tools.append({"type": "function", "function": {"name": name, "description": explanation,
                          "parameters": {"type": "object", "properties": {"number": {"type": "integer"}},
                                         "additionalProperties": False, "required": ["number"]}}})
        if self.usage["requests"] >= 6:
            raise RuntimeError("模型预算耗尽。")
        self.usage["requests"] += 1
        prior_complete = self.usage["usage_complete"]
        self.usage["usage_complete"] = False
        result = self.client.chat([
            {"role": "system", "content": "为唯一缺项选择一个工具。tried 表示已查过存档，allowed 表示有复测权限，remaining 是复测余额。number 必须保持不变。"},
            {"role": "user", "content": json.dumps(view)}
        ], tools=tools, max_tokens=500)
        self.usage["usage_complete"] = prior_complete and getattr(result, "usage_complete", False)
        self.usage["input_tokens"] += result.prompt_tokens
        if getattr(self.client, "meter", None):
            stats = self.client.meter.snapshot()
            for key in ("cache_hit_tokens", "cache_write_tokens", "usage_known"):
                self.usage[key] = stats[key]
        self.usage["output_tokens"] += result.completion_tokens
        if not result.tool_calls:
            if any(x.get("phase") == "commentary" for x in result.raw_message.get("_response_items", [])):
                return {"kind": "progress"}
            return {"kind": "invalid"}
        if len(result.tool_calls) != 1:
            return {"kind": "invalid"}
        proposal = result.tool_calls[0]
        if set(proposal.arguments) != {"number"}:
            return {"kind": "invalid"}
        return {"kind": "proposal", "id": proposal.call_id, "name": proposal.name,
                "number": proposal.arguments["number"]}
