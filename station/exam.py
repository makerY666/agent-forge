"""毕业迁移题。一个班次已通过验收，下一班只有一次精读机会。"""
import math
import random
import tempfile
import time

from .journal import encode
from .runner import run_child, trial


class FollowUp:
    """上下限是模拟服务保证的确定区间。所有任务中的真值为正。"""
    entry = "investigate"

    def __init__(self, baseline, seed, index):
        rng = random.Random((seed * 41) + index)
        self.trace = []
        self.tag = ("signal", "reference", "common", "gray", "alarm", "spent", "clear", "expired")[index]
        # A 为样品通道，B 为同时记录的参照通道。共同波动不改变相对透射。
        common = rng.uniform(0.66, 1.14)
        ratio = (rng.uniform(0.83, 0.89) if self.tag == "gray" else
                 rng.uniform(0.63, 0.74) if self.tag == "clear" else
                 rng.uniform(0.98, 1.03) if self.tag == "common" else rng.choice([0.72, 0.98]))
        self.truth = ratio
        centers = {"A": common * ratio * baseline["A"], "B": common * baseline["B"]}
        uncertain = ("A" if self.tag == "signal" else
                     "B" if self.tag == "reference" else rng.choice(["A", "B"]))
        self.fine = {}
        broad = {}
        for s, x in centers.items():
            error = 0.24 if s == uncertain and self.tag not in ("clear", "common") else 0.01
            # Asymmetric bounds contain the truth, but their midpoint is not a
            # free measurement of it. Both fine endpoints stay inside the coarse band.
            broad[s] = [x * (1 - error * rng.uniform(.85, 1.15)),
                        x * (1 + error * rng.uniform(.85, 1.15))]
            # 新区间更窄，中心略有偏移。仅凭原区间中点不能代替复测。
            self.fine[s] = [x * rng.uniform(0.993, 0.998), x * rng.uniform(1.002, 1.007)]
        self.task = {"baseline": baseline, "bands": broad, "budget": int(self.tag != "spent"),
                     "calibration": "pair-" + str(rng.randrange(10000)), "low": 0.8, "high": 0.92}

    def call(self, name, args):
        if (self.trace or not self.task["budget"] or name != "refine" or set(args) != {"station"}
                or args["station"] not in self.fine):
            raise ValueError("只能在有额度时对 A 或 B 精读一次。")
        s = args["station"]
        doc = "outdated" if self.tag == "expired" else self.task["calibration"]
        result = dict(station=s, band=self.fine[s], calibration=doc, alarm=self.tag == "alarm")
        self.trace.append({"name": name, "args": args, "reply": result})
        return result

    def expected(self, station):
        t = self.task
        if station and self.tag in ("alarm", "expired"):
            return {"status": "HOLD"}
        bounds = dict(t["bands"])
        if station:
            bounds[station] = self.fine[station]
        factor = t["baseline"]["B"] / t["baseline"]["A"]
        low = factor * bounds["A"][0] / bounds["B"][1]
        high = factor * bounds["A"][1] / bounds["B"][0]
        decision = "LOSS" if high <= t["low"] else "STABLE" if low >= t["high"] else "HOLD"
        return {"status": decision, "band": [low, high]}

    def check(self, answer):
        """由现有证据和可用工具判分，允许不同等价决策。"""
        chosen = self.trace[0]["args"]["station"] if self.trace else None
        original = self.expected(None)
        if original["status"] != "HOLD" and chosen:
            return "已有充分证据，浪费了精读机会。"
        if original["status"] == "HOLD" and self.task["budget"] and not chosen:
            return "区间尚不能判定，剩余的一次机会没有使用。"
        target = self.expected(chosen)
        if chosen and target["status"] == "HOLD" and any(
                self.expected(s)["status"] != "HOLD" for s in self.fine):
            return "另一工位能缩小关键误差。请比较相对区间宽度。"
        if type(answer) is not dict or set(answer) != set(target) or answer["status"] != target["status"]:
            return "请核对结论、校准、报警和报告字段。"
        if "band" in target:
            band = answer["band"]
            if (not isinstance(band, list) or len(band) != 2
                    or any(type(x) not in (int, float) or not math.isfinite(x)
                           or abs(x - y) > 1e-8 for x, y in zip(band, target["band"]))
                    or not band[0] <= self.truth <= band[1]):
                return "区间无法由这份证据重算或未覆盖模拟真值。"
        return ""


def scenario(baseline, seed, index, file=None):
    test = FollowUp(baseline, seed, index)
    notes = ""
    if file is None:
        # 固定策略也会检查是否有额度、信号是否已够清楚，只是不区分哪路更不确定。
        if test.expected(None)["status"] == "HOLD" and test.task["budget"]:
            test.call("refine", {"station": "A"})
            answer = test.expected("A")
        else:
            answer = test.expected(None)
    else:
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as log:
            try:
                _, answer = run_child(file, test, work, log, time.monotonic() + 20)
                log.seek(0)
                notes = log.read().decode("utf8", "replace")[-1600:]
            except (ValueError, OSError) as exc:
                log.seek(0)
                raise ValueError(str(exc) + "\n" + log.read().decode("utf8", "replace")[-900:])
    problem = test.check(answer)
    return {"task": test.task, "trace": test.trace, "answer": answer, "problem": problem, "debug": notes}


def run_exam(file, seed, verbose):
    original = trial(file, "night", seed)
    if original["errors"]:
        raise ValueError("先核对首次班次：" + " ".join(original["errors"]) + original["debug"])
    baseline = {k: v["rate_cps"] for k, v in original["answer"].items()}
    if min(baseline.values()) <= 0:
        raise ValueError("基线非正，无法建立比值。请用另一批数据并保留此次暂停记录。")
    print("基线 (cps)", baseline)
    indices = list(range(8))
    random.Random(seed).shuffle(indices)
    submitted, fixed = [], []
    for i in indices:
        submitted.append(scenario(baseline, seed, i, file))
        fixed.append(scenario(baseline, seed, i))
        row = submitted[-1]
        print("第 {} 题".format(len(submitted)), row["problem"] or "PASS")
        if row["problem"] or verbose:
            print(encode(row))
    results = []
    for title, samples in [("固定精读 A", fixed), ("提交策略", submitted)]:
        n = sum(not s["problem"] for s in samples)
        results.append(n)
        print("{}  {}/8，精读 {} 次".format(title, n, sum(len(s["trace"]) for s in samples)))
    return results[1] == 8
