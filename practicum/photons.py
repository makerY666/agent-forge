"""时间标签练习。所有时间单位均为 ns，所有数据均为合成。"""
import json
import math
from bisect import bisect_left
from pathlib import Path
import random


def generate(kind, seed, blocks=24, pulses=200):
    """合成脉冲触发的检测记录。控制的是点击概率，不是量子态本身。"""
    rng = random.Random(seed)
    batches = []
    for block in range(blocks):
        triggers, a, b = [], [], []
        for i in range(pulses):
            h = (block * pulses + i) * 100 + 10
            triggers.append(h)
            if kind == "split":
                # P(A)=P(B)=0.22，同时出现的概率仅为 0.010。
                u = rng.random()
                hit_a, hit_b = u < 0.22, (u < 0.01 or 0.22 <= u < 0.43)
            elif kind == "independent":
                hit_a, hit_b = rng.random() < 0.22, rng.random() < 0.22
            elif kind == "dark":
                hit_a, hit_b = False, False
            else:
                raise ValueError("未知数据类型")
            for times, delay, hit in ((a, 7, hit_a), (b, 12, hit_b)):
                if hit:
                    times.append(h + delay + rng.choice((-1, 0, 1)))
                # 每隔 100 ns 独立叠加均匀噪声，暗场沿用相同分布。
                if rng.random() < 0.08:
                    times.append(h - 10 + rng.randrange(100))
        batches.append({"H": triggers, "A": sorted(a), "B": sorted(b)})
    return batches


def write_samples():
    out = Path(__file__).resolve().parent / "data" / "tags.jsonl"
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        for i, kind in enumerate(("split", "independent", "dark")):
            for block in generate(kind, seed=20261226 + i):
                handle.write(json.dumps(dict(block, kind=kind), separators=(",", ":")) + "\n")


def read_samples():
    result = {"split": [], "independent": [], "dark": []}
    data = Path(__file__).resolve().parent / "data" / "tags.jsonl"
    with data.open(encoding="utf-8") as handle:
        for line in handle:
            block = json.loads(line)
            kind = block.pop("kind")
            result[kind].append(block)
    return result


def count_each(api, blocks, shift=0):
    counts = []
    previous_h = None
    for row in blocks:
        for key in ("H", "A", "B"):
            if any(type(t) is not int for t in row[key]):
                raise ValueError("时间必须是整数纳秒")
        for h in row["H"]:
            if previous_h is not None and h - previous_h < 100:
                raise ValueError("触发过密、乱序或跨块重复，不符合本练习假设")
            previous_h = h
        candidate = api.coincidences(list(row["H"]), list(row["A"]), list(row["B"]), shift)
        # 用排序后的窗口边界独立复算每个采集块，防止不同块的错误相互抵消。
        clicks = []
        for k, delay in (("A", 7), ("B", 12)):
            times = sorted(row[k])
            clicks.append({h for h in row["H"]
                           if bisect_left(times, h + delay + shift - 2)
                           < bisect_left(times, h + delay + shift + 2)})
        expected = (len(row["H"]), len(clicks[0]), len(clicks[1]), len(clicks[0] & clicks[1]))
        if (type(candidate) is not tuple or any(type(x) is not int for x in candidate)
                or candidate != expected):
            raise ValueError("符合计数与原始时间标签不一致，须返回四个整数的元组")
        counts.append(candidate)
    return counts


def totals(rows):
    return tuple(sum(row[i] for row in rows) for i in range(4))


def checked_g2(api, counts):
    h, ha, hb, hab = counts
    value = api.g2(counts)
    if not ha or not hb:
        if value is not None:
            raise ValueError("符合分母为空时须返回 None")
        return None
    if (type(value) not in (int, float) or not math.isfinite(value)
            or not math.isclose(value, h * hab / (ha * hb), abs_tol=1e-8)):
        raise ValueError("关联估计与原始计数不符或数值无效")
    return value


def interval(api, counts, draws=1000, seed=17):
    """按块有放回抽样，一次重采样仍保留每个块内的四个计数的对应关系。"""
    rng = random.Random(seed)
    estimates = []
    for _ in range(draws):
        selected = [rng.choice(counts) for _ in counts]
        value = checked_g2(api, totals(selected))
        if value is None:
            return None
        estimates.append(value)
    estimates.sort()
    return [estimates[int(0.025 * draws)], estimates[int(0.975 * draws)]]


def analyze(api, blocks, dark_blocks):
    # 没有触发的空块不提供独立观测，不能计入最少块数，也不能参与抽样。
    blocks = [row for row in blocks if row["H"]]
    dark_blocks = [row for row in dark_blocks if row["H"]]
    counts = count_each(api, blocks)
    main = totals(counts)
    side = totals(count_each(api, blocks, shift=25))
    dark = totals(count_each(api, dark_blocks))
    h, ha, hb, hab = main
    result = {"main": main, "side": side, "dark": dark, "raw": checked_g2(api, main),
              "ci95": None, "decision": "INSUFFICIENT"}
    # 以下为练习预先选定的保守规则，不是仪器标准或单光子判定门槛。
    if len(counts) < 10 or len(dark_blocks) < 10 or not h or not dark[0]:
        return result
    if min(ha, hb) < 40 or hab < 10:
        return result
    for i in (1, 2):
        background = max(side[i] / h, dark[i] / dark[0])
        if main[i] / h <= 5 * background:
            return result
    ci = interval(api, counts)
    if ci is not None:
        result["ci95"] = ci
        result["decision"] = "BELOW_ONE" if ci[1] < 1 else "NOT_ESTABLISHED"
    return result


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="可选：重新生成实验的合成时间标签")
    parser.add_argument("--regenerate", action="store_true", help="覆盖 data/tags.jsonl")
    if parser.parse_args().regenerate:
        write_samples()
    else:
        parser.print_help()
