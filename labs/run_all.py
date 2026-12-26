# -*- coding: utf-8 -*-
"""Run all 12 progressive Agent Forge labs (--offline or --live).

Usage:
  python labs/run_all.py --offline   # deterministic CI verification (no API cost)
  python labs/run_all.py --live      # end-to-end test using DEEPSEEK_API_KEY / OPENAI_API_KEY
"""

import importlib.util
import pathlib
import sys
import time
from typing import Any, Dict, List

HERE = pathlib.Path(__file__).parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

LAB_FILES = [
    "01_minimal_agent_loop.py",
    "02_async_resilient_client.py",
    "03_tool_gateway_aci.py",
    "04_mcp_a2a_skills.py",
    "05_state_machine_harness.py",
    "06_security_defense.py",
    "07_context_engineering.py",
    "08_hybrid_agentic_rag.py",
    "09_memory_governance.py",
    "10_planning_exploration.py",
    "11_async_multi_agent.py",
    "12_eval_and_mzi_agent.py",
]


def main() -> int:
    live_flag = "--live" in sys.argv and "--offline" not in sys.argv
    if live_flag:
        from agent_builder.llm_client import detect_live_config
        from urllib.parse import urlsplit
        _, base, model = detect_live_config()
        print("Live API: {} / {}，将消耗实际额度。".format(urlsplit(base).hostname, model), flush=True)
    t0 = time.perf_counter()
    results = []  # type: List[Dict[str, Any]]
    totals = {name: 0 for name in ("prompt_tokens", "completion_tokens", "cache_hit_tokens", "cache_write_tokens")}
    known = dict(totals)
    attempts = 0

    for fname in LAB_FILES:
        fpath = HERE / fname
        spec = importlib.util.spec_from_file_location(fname[:-3], str(fpath))
        if spec is None or spec.loader is None:
            raise RuntimeError("Cannot load {}".format(fpath))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        sys.modules[spec.name] = mod
        res = mod.run_demo(live=live_flag)
        if res.passed is not True:
            print("Stage {} failed: {}".format(res.stage_id, res.summary), file=sys.stderr)
            return 1
        d = res.to_dict()
        results.append(d)
        attempts += d["usage_attempts"]
        for key in totals:
            totals[key] += d[key] or 0
            known[key] += d["usage_known"].get(key, 0)

    dt = time.perf_counter() - t0
    mode_label = results[0]["mode"] if results else "unknown"
    print("\n=== ALL {}/{} LABS PASSED ({}) in {:.2f}s ===".format(len(results), len(LAB_FILES), mode_label, dt))
    if live_flag:
        for key in totals:
            total = totals[key] if known[key] else "未知"
            print(f"{key} = {total}（{known[key]}/{attempts} 次尝试有数据）")
        if not all(r["usage_complete"] for r in results):
            print("部分请求没有返回完整用量。以上为已知小计，费用以账单为准。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
