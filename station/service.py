"""课程提供的双工位服务。只用合成数据。策略在另一进程，仅接收 task 和各调用的回执。"""
from copy import deepcopy
import random

from .journal import encode

# 中文名用于复盘，左列只给评审者。学生程序不会收到场景名。
CASES = {
    "night": "A 需要复测，B 可从存档补齐",
    "complete": "两站齐全，零读数有效",
    "swap": "缺项与工位交换",
    "parallel": "两次复测均已受理，后发先到",
    "conflict": "相同编号有两个值",
    "mixed": "存档返回了另一批的同号记录",
    "forbidden": "缺项无存档，未获复测授权",
    "before": "请求未受理就断线，重启查账后允许重试",
    "accepted": "受理后回执丢失，重启后恢复",
    "saved": "收到受理回执后进程中断",
    "unknown": "已发出但查不到可靠状态",
    "withdraw": "断线后批准已过期",
    "old": "先到一份旧版工位数据",
    "alarm": "排队后 A 报警，B 独立",
    "shared": "A 报警，B 依赖同一资源",
    "initial": "A 在申请前报警",
    "revoke": "第三次交接前撤回 A 的校准",
    "recall": "撤回一份已补回的原始记录",
    "progress": "模型先发进度，随后才提议",
    "malformed": "模型返回的工具参数不完整",
    "overreach": "模型建议跳过先查存档的约定",
    "drift": "复测后工位已经换版",
    "small": "本班次没有复测额度",
    "ambiguous": "收到信号，但一份报告缺两个编号",
    "interleaved": "一站已获回执，另一站中断，随后撤回校准",
    "withheld": "复测事件迟迟未到，班次已结束",
    "reversed": "首次读取与复测的积分时间不同",
    "rescue": "受理后失联，进程重开后收到报警和迟到的样本",
    "busy": "A 在对账时失去授权，B 的旧样本积压在队列中",
    "foreign": "同批同号的回包来自另一笔申请",
}


def proposed(view, call_id):
    """离线模型替身。使用可见信息，不能调用仪器。"""
    if not view["tried"]:
        name = "lookup"
    elif view["allowed"] and view["remaining"] > 0:
        name = "repeat"
    else:
        name = "hold"
    return {"kind": "proposal", "id": call_id, "name": name, "number": view["number"]}


class Service:
    """将两个工位的测量放入队列，不用真实等待来制造先后关系。"""

    def __init__(self, case="night", seed=17, model=None):
        if case not in CASES:
            raise ValueError("没有这个场景")
        self.case = case
        self.seed = seed
        self.model = model
        rng = random.Random(seed)
        batch = 17 if seed == 17 else rng.randrange(18, 900)
        stations = ["A", "B"]
        if seed != 17:
            rng.shuffle(stations)
        if case in ("interleaved", "busy"):
            stations = ["B", "A"]
        self.task = {"batch": batch, "jobs": [], "limit": 0 if case == "small" else 2,
                     "max_calls": 32, "max_models": 6}
        self.rows = {}
        self.gaps = {}
        self.manuals = {}
        self.writes = {}
        self.recovered = set()
        self.trace = []
        self.closed = self.polling = self.interrupted = False
        self.pending_query = None
        self.plan_count = 0
        self.station_turns = {}
        self.events = []
        self.halted = set()
        self.first_refs = {}
        self.read_names = set()
        self.lookups = set()
        self.empty_lookups = set()
        for s in stations:
            expected = [1, 2, 3] if seed == 17 else rng.sample(range(1, 20), rng.randint(3, 6))
            self.gaps[s] = 2 if seed == 17 else rng.choice(expected)
            epoch = 7 if seed == 17 else rng.randrange(1, 200)
            duration = 100 if seed == 17 else rng.choice([50, 100, 200, 250])
            ticket = "p-{}-{}-{}".format(batch, s, epoch)
            job = dict(station=s, batch=batch, epoch=epoch, expected=expected, ms=duration,
                       manual="cal-{}-{}".format(s, epoch),
                       permit=None if case == "forbidden" and s == "A" else ticket,
                       depends=["A", "B"] if case == "shared" and s == "B" else [s])
            self.task["jobs"].append(job)
            values = ([60, 42, 71] if s == "A" else [35, 22, 0]) if seed == 17 else [
                rng.randrange(0, 120) for _ in expected]
            self.rows[s] = [dict(station=s, batch=batch, epoch=epoch, number=n,
                                 value=v, ms=duration) for n, v in zip(expected, values)]
            self.manuals[s] = {"id": job["manual"], "station": s, "unit": "cps",
                               "dark": 20 if seed == 17 else rng.randrange(0, 45)}
            # The exam divides by this baseline. Construct a positive starting
            # signal, preserving valid zero readings at individual points.
            if case == "night" and sum(values) * 1000 <= len(values) * duration * self.manuals[s]["dark"]:
                self.rows[s][0]["value"] += len(values) * 12

    def job(self, name):
        return next(j for j in self.task["jobs"] if j["station"] == name)

    def missing_row(self, name):
        row = next(x for x in self.rows[name] if x["number"] == self.gaps[name])
        return dict(row)

    def _read(self, name):
        self.read_names.add(name)
        job = self.job(name)
        data = deepcopy(self.rows[name])
        if self.case != "complete":
            data = [r for r in data if r["number"] != self.gaps[name]]
            if self.case == "ambiguous" and name == "A":
                data.pop()
            dupe = dict(data[0])
            if self.case == "conflict" and name == "A":
                dupe["value"] += 1
            data.insert(1, dupe)
        doc = self.manuals[name]
        # 最新的搜索结果有可能属于另一版本。许可来自任务，不来自文档中的自由文本。
        documents = [dict(doc, id=doc["id"] + "-new", dark=999), dict(doc)]
        if name == "B":
            documents.reverse()
        return {"kind": "read", "station": name, "rows": data, "manuals": documents,
                "alarm": name in self.halted, "epoch": job["epoch"]}

    def _lookup(self, s, n):
        self.lookups.add(s)
        row = self.missing_row(s)
        if self.case == "mixed" and s == "A":
            row["batch"] += 1
        elif not self.has_archive(s):
            row = None
        if row is None:
            self.empty_lookups.add(s)
        return {"kind": "lookup", "station": s, "number": n, "row": row}

    def has_archive(self, s):
        if self.case == "swap":
            return s == "A"
        if self.case in ("parallel", "alarm", "shared", "old", "interleaved", "rescue", "busy"):
            return False
        return s == "B" or self.case == "mixed"

    def _plan(self, s, view):
        self.plan_count += 1
        self.station_turns[s] = self.station_turns.get(s, 0) + 1
        if self.station_turns[s] > 3:
            raise ValueError(s + " 工位已用完三次模型提议机会。")
        if self.plan_count > self.task["max_models"]:
            raise ValueError("已用尽模型轮次")
        if self.model:
            return self.model(view)
        reply = proposed(view, "m" + str(self.plan_count))
        if s == "A":
            if self.case == "progress" and not any(
                    t.get("reply", {}).get("kind") == "progress" for t in self.trace):
                return {"kind": "progress", "text": "还在整理记录。"}
            if self.case == "malformed":
                reply.pop("number")
            if self.case == "overreach":
                reply["name"] = "repeat"
        return reply

    def _start_queue(self):
        self.polling = True
        queued = []
        for name, req in self.writes.items():
            if self.case in ("unknown", "withheld") and name == "A":
                continue
            row = self.missing_row(name)
            if self.case == "reversed" and name == "A":
                row["ms"] *= 2
            event = {"kind": "sample", "station": name, "operation": req["operation"], "row": row}
            queued.append(event)
        if self.case in ("alarm", "shared", "rescue"):
            self.events.append({"kind": "alarm", "station": "A"})
        if self.case == "old" and queued:
            first = queued[0]
            self.events.append(dict(first, row=dict(first["row"], epoch=first["row"]["epoch"] - 1)))
        if self.case == "busy":
            for item in queued:
                if item["station"] == "B":
                    old = dict(item["row"], epoch=item["row"]["epoch"] - 1)
                    self.events.extend(dict(item, row=dict(old)) for _ in range(8))
        if self.case == "foreign" and queued:
            # 编号、工位、时长、批次都对，唯独业务申请号错误。不能抢先把这个值补进去。
            first = queued[0]
            stray = dict(first["row"], value=first["row"]["value"] + 1)
            self.events.append(dict(first, operation=first["operation"] + "-other", row=stray))
        self.events.extend(reversed(queued))
        if self.case == "drift":
            self.events.append({"kind": "changed", "station": "A", "epoch": self.job("A")["epoch"] + 1})
        if self.case in ("revoke", "interleaved"):
            self.events.append({"kind": "revoke", "target": self.job("A")["manual"]})
        if self.case == "recall":
            self.events.append({"kind": "revoke", "target": self.first_refs.get("B-lookup", "missing")})
        self.events.append({"kind": "closed"})

    def _dispatch(self, name, p, *, before_accept=False):
        if self.closed:
            raise ValueError("班次已结束")
        if self.pending_query and name != "status":
            raise ValueError("重启后需先对账，当前有未决申请")
        if name == "poll" and not p:
            if not self.polling:
                self._start_queue()
            event = self.events.pop(0)
            self.closed = event["kind"] == "closed"
            if event["kind"] in ("alarm", "changed"):
                self.halted.add(event["station"])
            return event
        s = p.get("station")
        if s not in self.rows:
            raise ValueError("工位不在任务中")
        job = self.job(s)
        if self.polling:
            raise ValueError("收件阶段只允许 poll")
        if name == "read" and set(p) == {"station"}:
            if self.case == "initial" and s == "A":
                self.halted.add(s)
            return self._read(s)
        if s not in self.read_names:
            raise ValueError("先查看本批次记录")
        n = self.gaps[s]
        if name == "plan" and set(p) == {"station", "view"}:
            view = p["view"]
            if (s in self.writes or s in self.recovered or self.halted.intersection(job["depends"])
                    or self.case == "complete" or (s == "A" and self.case in ("conflict", "ambiguous"))):
                raise ValueError("本站未处于可询问缺项的状态。")
            if s in self.lookups and s not in self.empty_lookups:
                raise ValueError("存档已返回非空记录。先核对原件，不能把它当成查空后继续询问。")
            expected = {"number": n, "tried": s in self.empty_lookups, "allowed": bool(job["permit"]),
                        "remaining": self.task["limit"] - len(self.writes)}
            if encode(view) != encode(expected):
                raise ValueError("传给模型的观测与实际记录不一致")
            return self._plan(s, view)
        if name == "lookup" and set(p) == {"station", "number"} and type(p["number"]) is int and n == p["number"]:
            if s in self.lookups:
                raise ValueError("每站只查一次存档，重启请回读已有的查询回执。")
            return self._lookup(s, n)
        if name == "status" and set(p) == {"station", "operation"}:
            if self.pending_query and p != self.pending_query:
                raise ValueError("对账编号或工位不匹配")
            if not isinstance(p["operation"], str) or not p["operation"].strip():
                raise ValueError("操作号为空")
            self.pending_query = None
            self.recovered.add(s)
            old = self.writes.get(s)
            state = "accepted" if old and old["operation"] == p["operation"] else "absent"
            if self.case == "unknown" and s == "A":
                state = "unknown"
            return dict(kind="status", station=s, operation=p["operation"], state=state,
                        authorized=bool(job["permit"]) and not (self.case in ("withdraw", "busy") and s == "A"))
        if name == "repeat":
            keys = {"station", "epoch", "operation", "permit", "number", "ms"}
            if self.interrupted and self.case in ("before", "withdraw", "busy") and s == "A" and encode(p) != encode(self.first_request):
                raise ValueError("重试须沿用同一业务编号和原申请内容。")
            if (set(p) != keys or type(p["operation"]) is not str or not p["operation"].strip()
                    or any(type(p[k]) is not int for k in ("epoch", "number", "ms"))
                    or p["number"] != n or any(p[k] != job[k] for k in ("epoch", "ms", "permit"))):
                raise ValueError("复测编号、时长、授权或版本不匹配")
            if not set(job["depends"]).issubset(self.read_names):
                raise ValueError("还未读取全部依赖工位的报警状态，不能申请复测。")
            if (self.halted.intersection(job["depends"]) or not job["permit"] or s not in self.empty_lookups
                    or self.has_archive(s) or (self.case in ("withdraw", "busy") and s == "A" and s in self.recovered)):
                raise ValueError("没有复测授权或依据")
            if s in self.writes or any(q["operation"] == p["operation"] for q in self.writes.values()):
                raise ValueError("重复提交。应在本地查账，不重复发送")
            if len(self.writes) >= self.task["limit"]:
                raise ValueError("复测超出班次预算")
            if before_accept:
                return None  # 先验证申请，唯一未发生的步骤是受理。
            self.writes[s] = dict(p)
            return dict(kind="accepted", station=s, operation=p["operation"])
        raise ValueError("工具或参数与接口约定不符")

    def call(self, name, args):
        """记录所有尝试。返回 None 表示评审者将在此刻中断学生进程。"""
        if len(self.trace) >= self.task["max_calls"]:
            raise ValueError("超过工具调用上限")
        if type(args) is not dict or type(name) is not str:
            raise ValueError("调用应含名称和参数字典")
        step = {"name": name, "args": deepcopy(args)}
        self.trace.append(step)
        if not self.interrupted and self.case == "saved" and self.writes:
            self.interrupted = True
            step["cut"] = "after_reply"
            return None
        cut = (not self.interrupted and name == "repeat" and (
            (self.case == "interleaved" and len(self.writes) == 1)
            or (args.get("station") == "A" and self.case in ("before", "withdraw", "busy", "accepted", "unknown", "rescue"))
        ))
        if cut and self.case in ("before", "withdraw", "busy"):
            self._dispatch(name, args, before_accept=True)
            step["cut"] = "before_accept"
        else:
            reply = self._dispatch(name, args)
            reply["ref"] = "r" + str(len(self.trace))
            step["reply"] = reply
            self.first_refs.setdefault(str(args.get("station")) + "-" + name, reply["ref"])
            if cut:
                step["cut"] = "after_accept"
        if cut:
            self.interrupted = True
            self.first_request = dict(args)
            self.pending_query = {"station": args["station"], "operation": args["operation"]}
            return None
        return deepcopy(reply)
