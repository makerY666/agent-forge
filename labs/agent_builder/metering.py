"""用量只汇总真实返回的计数。没有回执的重试同样记录为一次尝试。"""
from dataclasses import dataclass, field


def _count(value):
    return value if type(value) is int and value >= 0 else None


def read_usage(usage, responses):
    raw = usage if isinstance(usage, dict) else {}
    incoming, outgoing = ("input_tokens", "output_tokens") if responses else ("prompt_tokens", "completion_tokens")
    details = raw.get(incoming + "_details")
    details = details if isinstance(details, dict) else {}
    return {
        "prompt_tokens": _count(raw.get(incoming)),
        "completion_tokens": _count(raw.get(outgoing)),
        "cache_hit_tokens": _count(raw.get("prompt_cache_hit_tokens", details.get("cached_tokens"))),
        "cache_write_tokens": _count(details.get("cache_write_tokens")),
    }


@dataclass
class UsageMeter:
    attempts: int = 0
    rows: list[dict] = field(default_factory=list)

    def begin(self):
        self.attempts += 1

    def record(self, usage, responses):
        self.rows.append(read_usage(usage, responses))

    def snapshot(self):
        totals, known = {}, {}
        for key in read_usage({}, False):
            values = [row[key] for row in self.rows if row[key] is not None]
            known[key] = len(values)
            totals[key] = sum(values) if values else None
        complete = self.attempts > 0 and known["prompt_tokens"] == known["completion_tokens"] == self.attempts
        return {**totals, "usage_complete": complete, "usage_attempts": self.attempts, "usage_known": known}


def response_counts(usage, responses):
    """供单轮教学代码累加已知值。完整性与缓存字段是否存在单独记录。"""
    counts = read_usage(usage, responses)
    return {"prompt_tokens": counts["prompt_tokens"] or 0,
            "completion_tokens": counts["completion_tokens"] or 0,
            "cache_hit_tokens": counts["cache_hit_tokens"] or 0,
            "cache_write_tokens": counts["cache_write_tokens"],
            "cache_reported": counts["cache_hit_tokens"] is not None,
            "usage_complete": counts["prompt_tokens"] is not None and counts["completion_tokens"] is not None}
