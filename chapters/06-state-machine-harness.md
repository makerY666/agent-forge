---
title: 显式状态机与 Harness：怎样让智能体跑了几十轮还能接着做？
part: 第二篇 · 智能体骨架：工具、协议、状态机与安全
subtitle: Versioned Receipts, Atomic Checkpoints, Event Sourcing and Durable Execution
intro: 上一版的程序测过了，刚改完的这一版呢？写一个会识别过期验收结果的程序。让它在申请发出后退出，再重启，检查是否多做了一次实验。
tldr_pain: 任务做了四十分钟，电脑突然重启。前面哪几步已经完成，最后那条指令到底有没有执行？
tldr_idea: 给实验留一张随时更新的进度表，把测试结果和当时的程序、考题一起保存下来。重启时先查证据，尤其是可能已经做过的动作。
tldr_gain: 能拦住一张过期回执，亲自观察修改与复测的先后次序，并在两个独立进程之间恢复一次模拟实验。
lab: true
workbench: true
---

## 6.1 聊天记录里明明写着 PASS，为什么还不能交？

假设你和四位同学轮流维护第 04 章的转台程序。晚饭后轮到你接班，打开群聊，三百条未读消息。往上翻了好一会儿，终于找到一张截图，上面清清楚楚写着 `PASS 12/12`。你刚想提交，旁边的同学叫住了你。“等等，这是改角度单位之前测的，还是改完以后测的？”

这就麻烦了。让我们把这几百条消息压缩成三个回合，看看智能体为什么也会犯同样的错。

:::example 第一版通过了，第二版呢？
**第 4 轮**，验证器给第一版跑了 12 个测试，全部通过，成绩是真的。

**第 14 轮**，你想让转台也能接受弧度输入，智能体改了换算函数，保存为第二版。

**第 15 轮**，你问“改好了吗？”智能体从历史里找到了那条 `PASS 12/12`，答“已改好，12 项测试全部通过”。

问题出在哪儿？让它把聊天记录背得更熟，也找不到第二版的测试结果，因为压根没测过。**“测过”得跟着“测的哪一版”一起记。**
:::

第一次写智能体时，把用户需求、工具结果和报错都追加到一个 `messages` 列表里很自然。任务一长，想从聊天里随时找出有效结果，就和看群聊接班一样费劲。想象桌边还有一张随时更新的值班表，你会在上面留哪几栏？

| 情况 | 只看对话容易漏掉什么 | 要单独记录什么 |
| :--- | :--- | :--- |
| 新旧版本混用 | 最后一条成功消息可能属于上一版 | 候选版本、产物内容标识、测试集内容标识 |
| 任务做了四十分钟突然退出 | 内存里的进度随进程消失 | 最近一次完整检查点、待处理操作及其编号 |
| 修好 B 后改坏 A | 两项测试曾经分别成功，未必在同一版一起通过 | 每项必测项对应的版本与结果，或该版完整套件的总结果 |

### 从三个 Python 变量开始

先写下当前版本、上次测试的版本、上次是否通过。只用三项信息，就够我们回答刚才那个问题了。这些决定下一步所需的信息叫作**状态**。每发生一件事，比如提交新版或收到结果，就按事先写好的规则更新表格。把“现在是什么状态、发生了什么、接下来变成什么状态”规定清楚，就得到一个**状态机**。

这个状态机放在第 01 章的 Harness 里，也就是负责运行智能体、分派工具和验收结果的那段程序里。请在运行下面四行代码之前想一想，最后一行会打印什么？

```python 可单独运行
version, tested_version, passed = 1, 1, True
print(version == tested_version and passed)
version += 1
print(version == tested_version and passed)
```

先输出 `True`，再输出 `False`。第二次打印时，`passed` 仍然是 `True`。可它说的是第一版，手里的程序已经是第二版了。稍后的完整程序还会在提交新版本时主动清空有效回执，让界面也显示“未验证”。

![从提交到验证的状态转换。修改后重新进入待验证，只有当前版本全部通过才允许交付。](../assets/diagrams/06-state-machine.svg)

:::intuition 两条独立的状态轴
任务可以处于 `RUNNING`（进行中）、`DELIVERED`（已交付）或 `ABORTED`（已中止）。在进行中，当前候选还可以是 `unknown`（证据不足）、`failed`（有明确失败）或 `passed`（必测项都通过）。所以 `RUNNING + passed` 是合理组合，可能还在等人批准。`DELIVERED + unknown` 则说明状态不一致，要停止后续动作并查找原因。
:::

## 6.2 两个指纹，怎样把成绩和考卷对上号？

先在步进器里走到第一版测试结束。你会看到编译和测试分开记了成绩。暂时停在这里，假如下一步只改了一行程序，那条绿色的编译记录还算数吗？点到提交第二版的那一帧，看它怎样变化。能说清这个变化，再看长程序就轻松多了。

[[widget:state-machine]]

**不变量**指每次操作前后都应成立的条件。比如从交付结果倒推，至少应满足

**已经交付 → 当前版本的验收记录有效，并且所有必测项都已通过。**

箭头只朝右。即便右侧成立，仍可能缺少审批、复测或发布权限。在 Python 里，可以把每项要求写成一个布尔值，再用 `and` 连接。

### 只记版本号，够不够？

你收到一份叫 `report.json` 的报告，第二天同学在原文件上改了几个数字，文件名却没变。甚至连封面上的“第二版”都忘了改。怎么让程序自己发现这一点？

第一个办法是把两份文件逐字比对。文件多了，我们也可以给内容算一个固定长度的摘要，习惯上叫它**指纹**。Python 标准库的 `hashlib.sha256` 能把一段字节变成这样的摘要。`encode("utf-8")` 将字符串转成字节，`hexdigest()` 再把摘要写成 64 个十六进制字符。可以在日志里只显示开头几位，实际核对要使用完整结果。

:::intuition 答卷没换，考卷却换了
你交的程序在 12 道题里错了 1 道。有人拿掉那道题，重新跑一遍，11 道全对。程序一字没改，指纹自然也没变。你愿意让它凭这张成绩单获得满分吗？

这就是要保留**两个**指纹的理由。一个跟着答卷走，叫 `artifact_hash`。另一个跟着考卷走，叫 `test_suite_hash`。前者管“测了哪份程序”，后者管“究竟用什么标准测的”。
:::

| 回执字段 | 用来排除什么错误 |
| :--- | :--- |
| `task_id` 与 `version` | 另一项任务的报告，或同样内容在另一轮测试中产生的旧报告 |
| `artifact_hash` | 文件名相同，实际测过的代码、数据或配置已变化 |
| `test_suite_hash` | 程序相同，验收者实际运行的断言或测试数据变了 |
| 检查结果与来源 | 必测项没跑完，或只是模型声称已通过 |

受信验证器必须对**实际拿来验证的内容**计算两个指纹。把模型自报的哈希照抄到日志里并没有完成校验。指纹也不能证明谁发来了消息。验证器应由宿主单独调用，输入来自受控的只读版本，返回路径与模型文本隔开。若允许任意写测试文件，就有可能在修程序时顺便把考题改容易。第 16 章会讨论这种奖励与目标偏离的现象。

### 可运行示例 · 先让旧回执迟到，再试一次交付

我们拿一道除法题练习。两版程序只在一个地方有区别，第一版直接做除法，第二版在分母为零时按这道题的约定返回 0。记得第 01 章里两路计数都为零的情形吗？实际测量遇到这种情况，往往要标记“无法计算”，所以要先看题目究竟要求什么，再选测试用例。

### 为什么这次没有写 `__init__`？

第 04 章里，我们自己写 `__init__`，给每本账簿填上初值。现在每项任务都要记住任务号、版本、日志和验证结果，光是写初值就要好几行。Python 为这种专门保存数据的类准备了 `@dataclass`。先把它和手写版并排比一比。

```python 可单独运行
from dataclasses import dataclass, field

class WrittenByHand:
    def __init__(self, task_id):
        self.task_id = task_id
        self.version = 0
        self.events = []

@dataclass
class TaskCard:
    task_id: str
    version: int = 0
    events: list = field(default_factory=list)

a = WrittenByHand("A")
b = TaskCard("B")
c = TaskCard("C")
b.events.append("已提交")
print(a.events, b.events, c.events)
```

运行得到 `[] ['已提交'] []`。就初始化而言，`TaskCard("B")` 和手写版一样，先收下任务号、把版本号设成 0，再建一份空列表。上一章的装饰器用法在这里又出现了，`@dataclass` 相当于先定义类，再写 `TaskCard = dataclass(TaskCard)`。它会按字段信息替我们生成初始化等方法。

`default_factory=list` 里的 `list` 后面为什么没有括号？因为我们要把“怎样造一本新日志”交给 Python，每创建一个对象就调用一次 `list()`。如果几项任务共用一份可变列表，B 的提交就会莫名其妙出现在 C 的日志里。

### 顺着一次提交读代码

下面这段程序从最下方的 `job = Task(...)` 往上找，比从头逐行读容易。调用 `commit` 时看版本怎么改，调用 `verify` 时看程序到底测了哪两个输入，调用 `receive` 时看回执能否对上。最后才问 `deliver` 能不能交付。

```python 可单独运行
import hashlib
import json
from dataclasses import dataclass, field

CASES = ((6, 2, 3.0), (5, 0, 0.0))
# 两份候选配置相差一个开关。guard_zero 表示要不要先检查分母。
POLICIES = {"raw": {"guard_zero": False}, "guarded": {"guard_zero": True}}

def fingerprint(value):
    raw = json.dumps(value, sort_keys=True, allow_nan=False,
                     separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()

def verifier(task_id, version, policy, cases):
    verdict = "passed"
    for a, b, expected in cases:
        try:
            if policy["guard_zero"] and b == 0:
                value = 0.0
            else:
                value = a / b
        except ZeroDivisionError:
            verdict = "failed"
            break
        if value != expected:
            verdict = "failed"
            break
    return (task_id, version, fingerprint(policy), fingerprint(cases), verdict)

@dataclass
class Task:
    task_id: str
    suite: str
    status: str = "RUNNING"
    version: int = 0
    name: str = ""
    artifact: str = ""
    result: str = "unknown"
    events: list = field(default_factory=list)
    limit: int = 3

    def commit(self, name):
        if self.status != "RUNNING" or name not in POLICIES:
            return "REJECT"
        if self.version >= self.limit:
            self.status = "ABORTED"
            self.events.append(("budget", self.version))
            return "ABORTED"
        self.version += 1
        self.name = name
        self.artifact = fingerprint(POLICIES[name])
        self.result = "unknown"
        self.events.append(("commit", self.version, self.artifact))
        return "COMMITTED"

    def verify(self):
        if self.status != "RUNNING" or not self.name:
            raise ValueError("没有可测试的候选")
        return verifier(self.task_id, self.version, POLICIES[self.name], CASES)

    def matches_inputs(self):
        return (self.name in POLICIES and
                fingerprint(POLICIES[self.name]) == self.artifact and
                fingerprint(CASES) == self.suite)

    def receive(self, receipt):
        # 仅供宿主接收独立验证器的返回值，不注册成模型工具。
        if self.status != "RUNNING" or not self.matches_inputs():
            return "REJECT"
        if not isinstance(receipt, tuple) or len(receipt) != 5:
            return "REJECT"
        expected = (self.task_id, self.version, self.artifact, self.suite)
        if receipt[:4] != expected or receipt[4] not in ("passed", "failed"):
            return "REJECT"
        self.result = receipt[4]
        self.events.append(("verified", self.version, self.result))
        return self.result

    def deliver(self):
        if self.status != "RUNNING" or self.result != "passed" or not self.matches_inputs():
            return "DENIED"
        self.status = "DELIVERED"
        self.events.append(("delivered", self.version))
        return self.status

job = Task("division-07", fingerprint(CASES))
job.commit("raw")
old = job.verify()
print(job.receive(old), job.deliver())
job.commit("guarded")
print(job.result, job.receive(old), job.deliver())
print(job.receive(job.verify()), job.deliver())
print(job.commit("raw"), job.status, job.version)
```

```text
failed DENIED
unknown REJECT DENIED
passed DELIVERED
REJECT DELIVERED 2
```

第二行最值得停一下。`unknown` 表示第二版刚交上来，还没测。`REJECT` 说的是第一版那张迟到的回执被退回。`DENIED` 说的是当前交付申请也没通过。三者连起来看，**旧版失败，不等于新版也失败。旧版通过，同样不能算新版通过。**

现在把 `limit` 改成 1。第二次提交时程序就会中止，此时若继续调用 `verify`，会抛出“没有可测试的候选”。想想你该在哪一行判断返回值，才能让程序在中止后停下来。再把上限改回去，在验证与交付之间换掉 `CASES` 里的测试，看看 `matches_inputs()` 如何阻止旧报告继续使用。不要把更改后的测试重新指定为可信基线。

本例的产物是算法配置，验证器本身固定。真实项目还要把验证程序版本、依赖、校准、原始数据和必要的环境信息纳入清单。多文件产物可以先对每份文件算指纹，再按稳定的相对路径顺序汇总。一个文件的字节相同，不能说明两次实验的温度和仪器标定相同。

### 程序突然退出，怎样从上次停下的地方接着做？

假设第一版的值班表已经存好了。你要把第二版写进去，用 `open(path, "w")` 打开文件，慢慢写入 JSON。不巧的是，刚写到 `{"version": 2`，程序就退出了。“第二版没写完，大不了退回第一版嘛。”可用 `"w"` 打开文件的第一步，恰恰就是把旧内容清空。

想象你在一块黑板上更新值班表。直接写入相当于先擦干净旧表再重写。更稳妥的做法是先在旁边一张纸上抄好新表，确认写完，再把旧表整体换下来。程序里这张可用来恢复进度的表叫**检查点**。写到同目录的临时文件后，`flush` 把 Python 缓冲里的内容交给系统，`os.fsync` 要求系统同步文件，最后 `os.replace` 将新文件替换到原路径。只要替换成功，其他读者就不需要面对一张只写了一半的新表。[Python 文件接口](https://docs.python.org/3/library/os.html#os.replace)

将下面一段单独保存为 `resume_demo.py`。第一次启动时它创建演示专用目录，若目录已存在就停止。这次我们让模拟服务登记一次动作，调用程序还没来得及记录成功就退出。第二个进程只能读回确认，不能自动重发。

```python 按下方命令运行 · resume_demo.py
from pathlib import Path
from tempfile import NamedTemporaryFile
import json
import os
import sys

def save(path, record):
    with NamedTemporaryFile("w", dir=path.parent, encoding="utf-8",
                            delete=False) as f:
        temp = f.name
        json.dump(record, f, allow_nan=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)

def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

folder = Path("resume-demo-07")
state, device = folder / "state.json", folder / "device.json"
op = {"operation_id": "align-17", "target_deg": 22.5}
mode = sys.argv[1] if len(sys.argv) == 2 else ""
if mode == "start":
    folder.mkdir(exist_ok=False)
    save(state, {"status": "PENDING", "op": op})
    save(device, {"done": op, "writes": 1})
    print("PENDING", load(device)["writes"])
    # 模拟程序在更新本地回执前退出。
elif mode == "resume":
    snapshot = load(state)
    evidence = load(device) if device.exists() else {}
    if (snapshot.get("status") in ("PENDING", "DONE")
            and snapshot.get("op") == op and evidence.get("done") == op
            and evidence.get("writes") == 1):
        save(state, {"status": "DONE", "op": op})
        print("DONE", evidence["writes"])
    else:
        print("UNKNOWN")
else:
    print("请使用 start 或 resume")
```

```bash
python resume_demo.py start
python resume_demo.py resume
python resume_demo.py resume
```

三行输出依次是 `PENDING 1`、`DONE 1`、`DONE 1`。先别看前面的单词，只看最后的 1。程序一共启动了三次，模拟设备却只登记了一次动作。第二个进程查到设备已经办完，所以它补写的是本地回执。第三个进程再查，仍然没有理由重做。

换一个新实验目录，第一次运行后将**演示目录内**的 `device.json` 暂时改名。第二步应输出 `UNKNOWN`。这次设备可能已经动过，主程序只是查不到记录，不能把“查不到”当成“没做过”。真正的设备侧记录需要受信查询接口。若文件损坏无法解析，本例会抛异常，仍不能据此从头重做。遇到 `FileExistsError` 时，换个新目录名，保留原记录供对照。

:::warning 原子替换、持久化和并发是三个问题
成功的原子替换可以让读者在新旧文件之间切换，不能代替多个文件的一致提交。临时文件要在同一文件系统。突然断电时的持久性还受文件系统与存储设备影响，在支持的系统中还需要同步父目录。Windows 上若目标文件的共享方式不允许替换，应报告保存失败，不能先删目标文件。需要跨进程事务时，应使用合适的数据库或持久存储。
:::

### 为什么新文件完好，计数仍然少了一次

| 时刻 | 协程 A | 协程 B | 磁盘计数 |
| :--- | :--- | :--- | :--- |
| 1 | 读到 3 | 尚未开始 | 3 |
| 2 | 计算 3 + 1 | 也读到 3 | 3 |
| 3 | 原子替换为 4 | 计算 3 + 1 | 4 |
| 4 | 已结束 | 原子替换为 4 | 4，期望为 5 |

这叫**丢失更新**。可以让一个协程负责所有写入，其他协程把事件送入队列，称为单写者。也可以用锁保护整个读、改、写过程。多个进程不能依靠各自的内存锁，需要跨进程协调。数据库中的一种乐观并发控制方法是只更新自己最初看到的版本。

```sql
UPDATE jobs
SET steps_used = steps_used + 1, version = version + 1
WHERE task_id = :task AND version = :expected AND steps_used < max_steps
```

若两个进程都持有版本 7，先成功的更新把版本推进到 8。后一个更新影响零行，必须重新读取并检查任务是否存在、预算是否已尽、操作是否已完成。不要不加判断地重复外部动作。

### 用两个数据库连接复现一次计数丢失

在[双站项目第三站](../station.html#step-3)里，我们只让一个助手写台账。现在故意让两个写者先读到同一个旧数，看看完整的两次写入为什么只产生了一次增加。为了固定先后关系，下面用同一程序里的两个数据库连接代表两个进程。

```python 可单独运行
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

with TemporaryDirectory() as folder:
    file = Path(folder) / "demo.db"
    a = sqlite3.connect(file)
    b = sqlite3.connect(file)
    def read(db):
        return db.execute("SELECT n FROM counter").fetchone()[0]

    try:
        with a:
            a.execute("CREATE TABLE counter (n INTEGER)")
            a.execute("INSERT INTO counter VALUES (3)")
        x, y = read(a), read(b)
        for db, old in [(a, x), (b, y)]:
            with db:
                db.execute("UPDATE counter SET n=?", (old + 1,))
        print(read(a))  # 4
        with a:
            a.execute("UPDATE counter SET n=3")
        for db in [a, b]:
            with db:
                db.execute("UPDATE counter SET n=n+1")
        print(read(a))  # 5
    finally:
        a.close()
        b.close()
```

`SELECT` 取值，`UPDATE` 修改。第一轮两个写者都拿保存的旧值计算，后一次覆盖了前一次。第二轮让数据库在更新时用当前值加一。若要限制总次数，可在同一条更新里加条件 `WHERE n < 5`，再检查返回游标的 `rowcount`。最后一步改完台账，仍需查询外部服务是否真的执行。

## 6.3 进阶回读 · 换成开源框架，刚才这些事谁来管？

如果你已经能解释过期回执为什么被拒绝、重启两次为什么只登记了一次动作，就可以先做 6.4。等准备给自己的程序加审批挂起或者后台任务时，再来比较这里的四种做法。比较时想一想，明天换一台机器接班，它凭什么知道下一步该做什么？

### 图与检查点 · LangGraph

先从刚才那张状态表画出两条箭头。测试没过，回去修改。测试通过，交给审批。图中的每个办事点叫**节点**，节点拿到当前状态，只把改动的字段交回去。根据测试结果选择走哪一条箭头，这条箭头就叫**条件边**。

现在让两位同学同时检查程序。甲交回一份编译记录，乙交回一份测试记录。若两人都直接覆盖 `audit_log`，最后只剩下一个人的成绩。所以还要规定“两份更新碰到一起怎么办”。负责合并的函数叫**归约函数**（Reducer）。例子里的 `operator.add(a, b)` 就是 `a + b`。若 `a` 和 `b` 都是列表，结果就是把两份记录接起来。

```python 可单独运行
import operator
from typing import Annotated, Literal, TypedDict

class State(TypedDict):
    candidate_hash: str
    verify_status: Literal["unknown", "failed", "passed"]
    attempt: int
    audit_log: Annotated[list, operator.add]

def route(state: State) -> str:
    if state["verify_status"] == "passed":
        return "approval"
    if state["attempt"] >= 3:
        return "abort"
    return "revise"

s = State(candidate_hash="v2", verify_status="failed", attempt=2, audit_log=[])
print(route(s))
print(operator.add(["提交"], ["复测"]))
```

用 Python 3.11 运行会得到 `revise` 和 `['提交', '复测']`。`TypedDict` 描述字典的预期形状，单靠它不会在运行时自动验证输入。`Annotated` 让框架读到附加说明，`operator.add` 在这里拼接列表。重复消息仍要去重，不能凭列表长度判断通过。

LangGraph 把可同批执行的节点安排到一个超级步（super-step）。配置检查点存储后，运行时可以在步骤边界记录状态。`thread_id` 标识要继续的执行历史。`InMemorySaver` 只在当前进程内有效。跨进程恢复须选 SQLite、PostgreSQL 等持久后端并复用相同存储。历史检查点也可以用于分叉调试，回到旧数据不会倒转现实世界的动作。[持久化说明](https://docs.langchain.com/oss/python/langgraph/persistence)

:::example 断点前多写的一行代码
若节点先发送报告，再调用 `interrupt()` 等审批，恢复时该节点从头执行，可能再发一份。把审批放在前面，获准后在独立的可对账步骤里发送。恢复时还要比较审批绑定的目标、数据版本、权限与有效期。即便拆成两个节点，也要处理“发送成功、检查点没提交”的时间差。[中断与恢复语义](https://docs.langchain.com/oss/python/langgraph/interrupts)
:::

### 事件记录与执行环境 · OpenHands

快照回答“现在是什么状态”，事件日志回答“怎样走到这里”。下面是教学用事件数组，`cause` 指向前一事件的编号。第 15 条观察来自第 14 条动作。

```json
[
  {"id":14,"source":"agent","cause":13,"action":"run_tests","version":2},
  {"id":15,"source":"runtime","cause":14,"observation":"failed","version":2}
]
```

若所有状态变化都能由按序事件重新算出，就可以从起点或检查点重建状态，称为**事件溯源**。重放记录时只读原有结果，不要重新调用设备。传统 OpenHands 的 EventStream 适合理解动作与观测如何分发。当前 V1 的 [LocalConversation](https://github.com/OpenHands/software-agent-sdk/blob/main/openhands-sdk/openhands/sdk/conversation/impl/local_conversation.py) 也直接调用智能体步骤。日志与组件间函数调用可以共存。日志本身不会提供执行隔离，是否在容器中运行还取决于配置。

### 把循环交给 SDK

OpenAI Agents SDK 提供交接和护栏，Claude Agent SDK 提供文件、终端等环境里的工具循环，Pydantic AI 可把类型化依赖传给工具。选框架前先列一张表，写清消息由谁保存、验收由谁执行、程序退出后哪些状态还在。第 17 章会沿源码验证这些问题。并行输入护栏可能在工具已经运行后才发现问题，需要事前授权的动作应在执行前阻塞检查。[护栏运行方式](https://openai.github.io/openai-agents-python/guardrails/)

### 长时执行与工作流重放

Temporal、Restate、DBOS 等运行时提供不同的持久化机制。以 Temporal 为例，工作流决定次序，Activity 承担访问外部服务的操作。工作流重放时复用已记录的完成结果。未记录完成的 Activity 仍有可能重试，所以它需要幂等或对账能力。[Activity 定义](https://docs.temporal.io/activity-definition)

若工作流在 11:59 根据本机时钟选择 A，重放发生在 12:01，直接再读当前时间就可能选 B，导致历史与新命令不一致。工作流应使用框架提供的可重放时间或随机数接口，把网络调用等外部变化放进活动。具体规则见[工作流确定性约束](https://docs.temporal.io/workflow-definition)。

| 你遇到的问题 | 优先考虑 | 还要亲自验证 |
| :--- | :--- | :--- |
| 一个脚本要记录提交、测试、交付 | 小型状态机或 SDK 循环 | 当前版本和完整测试绑定、交付后不可改 |
| 多分支审批跨夜恢复 | 状态图与持久检查点 | 恢复前重查权限，重放不重复动作 |
| 多个服务异步汇报 | 事件日志与单写者 | 去重、排序、过期结果及原始证据 |
| 多台机器接力运行数天 | 持久化工作流 | 外部动作对账、重试边界与可重放代码 |

## 6.4 动手实验 05 · 让智能体交出一份经得起复查的结果

先用[状态机](../labs/05_state_machine_harness.py)检验版本切换。接着加一条要求，提交前必须暂停等审批。用 [LangGraph](../labs_ecosystem/05_langgraph_state_machine.py)实现这个新分支。

```bash
python labs/05_state_machine_harness.py --offline
python labs_ecosystem/05_langgraph_state_machine.py
```

第一条命令会检查候选、测试集和回执。第二条命令演示同一进程里的挂起和恢复。找到最后一次 `resume_approval`，把 `"approve"` 改成 `"decline"`，预测能否交付。再只改测试集指纹的一位，看 `INVALID_APPROVAL` 和 `REJECTED_BY_HUMAN` 有什么区别。连续三次验证失败会停在 `FAILED_VERIFICATION`，不发出审批请求。示例内预设的决定只是演练，真正的审批要由有权限的人作出并记录。跨进程对账请另外运行 §6.2 的两个进程实验。

[[workbench:stage-05]]

### 对照源码查一份验收报告

两个例子都只选择[已审查的固定候选](../labs/agent_builder/candidates.py)。找到 `raw` 和 `guarded`，在纸上计算 `6/2` 和分母为零这两个输入各会发生什么。再沿以下顺序查状态机的代码。

1. `commit_patch` 提交的是候选编号，宿主取回对应的固定实现。检查重置 `verify_status` 的那一行。
2. `verify_current` 调用宿主的验收程序。找出待测源码和测试集指纹的产生位置，以及谁能写入 `passed`。
3. 旧候选的通过回执必须在任务仍可修改时就被拒绝。若等任务结束后再测试拒绝，只能证明终态锁生效，不能单独证明过期检查生效。
4. `try_deliver` 成功后保存并重新载入。核对 `status=DELIVERED`、`verify_status=passed`、`stale_receipt_blocked=True`。若其中任意一项不一致，就不能将摘要当作验收报告。

正文额外演示了在回执中绑定任务编号与版本号。内容完全相同但测试环境已经改变时，不能仅依赖相同代码指纹。可进一步给实验类加一个 `environment_id`，令温度校准批次改变后，原报告失效。

**独立练习**　把 `division-07` 换成校准报告任务。将校准版本、测量时长和原始读数纳入产物，将允许误差和必测通道纳入考卷。更换任意一项，旧回执都不能用于交付。把同一条已确认的动作重放两次，应仍只有一次动作记录。

:::tip 换到自己的实验助手里试试
在[编程手册任务 06](../practicum.html#task-6)中，轮到你写 `recover(saved, device)`。把两次实验的记录翻出来，对照“设备确认已做”“设备确认未做”“设备无法确认”三种答复。哪一次能恢复结果，哪一次允许重试，哪一次只能暂停？写完运行 `python practicum/run.py --task 6 --student`。如果只看本地的 `pending`，这三种情况将无法区分。
:::

## 思考练习

<details><summary>思考练习 1 · 候选 C 在套件 T1 上通过，次日只换成多一个用例的 T2。要区分 T1 和 T2，加查哪一项就能识别旧成绩？要判定可交付，还要核对什么？写出一正一反两个测试。</summary>

候选相同时，比较测试套件的完整指纹就能发现 T1 已过期。一般情况下还要匹配候选指纹、运行版本、验证器来源和通过状态。指纹应从实际文件重算，不能由候选程序自行指定。

固定 C 和当前套件 T2。送入真实的 C/T1 通过回执，申请应被拒。改送可信验证器对 C/T2 的通过回执，才允许进入交付审批。

</details>

<details><summary>思考练习 2 · 初值为 3。甲、乙都先读，甲写回加一后的数，乙才写回加一后的数。最后是多少？只保证两份临时文件名不同，问题会消失吗？</summary>

最终为 4，预期为 5。唯一文件名保证临时文件不互相覆盖，两个写者仍可能同时从 3 算到 4。要把读、改、写纳入同一个受保护的操作，或使用带版本条件的数据库更新，并检查实际更新行数。测试时把两个写者安排在同一时间读取旧版本，汇合后再写，核对最终计数和日志编号。

</details>

<details><summary>思考练习 3 · 同一申请有三次独立的断电演练。甲在发出前断电，乙已被服务受理但本机没记下回执，丙已把成功回执落盘。权限、版本和余额仍有效，服务能确认受理与在途状态。恢复后各新增几次提交？</summary>

甲查询后确认未执行且无在途请求，沿原编号提交 1 次。乙补回已受理记录，若结果未出就继续查状态，新增 0 次。丙校验任务与回执，新增 0 次。

对账查询本身也有成本，这里的数字只统计提交。若查询失联，甲乙都应暂停，不能从本地没有回执推出对方从没受理。

</details>

:::summary 本章核心回顾
状态机决定允许发生什么，回执说明哪份产物通过了哪些检查，快照与日志帮助恢复。原子替换避免半写，单写者避免丢失更新，外部动作还需要独立对账。下一章检查谁有权产生和使用这些证据。
:::

延伸阅读见 [OpenHands 论文](https://arxiv.org/abs/2407.16741)、[LangGraph 持久化](https://docs.langchain.com/oss/python/langgraph/persistence)与 [Temporal 工作流定义](https://docs.temporal.io/workflow-definition)。
