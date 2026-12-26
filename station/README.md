# 双站实验助手

A、B 两个工位各交了三行记录。A 的编号是 1、1、3，B 也是。A 需要重新测一次，B 却能从存档补齐。你要写一个能查出区别、在断线后接着工作、遇到报警知道该停在哪里的 Agent。

## 先看一趟夜班

在[课程仓库](https://github.com/makerY666/agent-forge)下载 ZIP，解压到能同时看见 `index.html`、`station` 和 `labs` 的目录。在这里打开终端。不会切换目录时，先做[第 00 章的首次运行](../chapters/00-engineering-launchpad.html)。全书使用 Python 3.11 或更高版本。激活项目根目录的 [同一份 .venv](../chapters/00-engineering-launchpad.html#environment)，先用标准库做出六次提交。到报告需要交给同事审批时，再把 SDK 用在同一份报告上。

```bash
python -m station demo
```

`python -m station` 让 Python 在当前目录找到 `station` 包，执行其中的 `__main__.py`。刚才运行的是参考程序，实验服务、模型提议和读数均为本地模拟，无需密钥。找最后的 `通过 1/1`。再往上找两条名称为 `lookup` 的记录，一条查到 22，另一条是 `null`。有没有发现 0 和空值在这里又决定了下一步？

沿着这条轨迹，先找模型的建议，再找实际调用，最后找能证明数字的原始回执。先读数据也可以，把本页的轨迹停在第 4 步，猜完再继续。

## 六次交付怎样连在一起

先写能处理一批记录的函数，遇到新问题就给原来的程序加能力。每一站都在改同一个文件 [station/student.py](student.py)。前五站写可单测的小函数，第六站把它们接进主循环。随后在 [station/signoff.py](signoff.py) 给这个工程加一道审批。准备独立验收时，在新目录从空文件重写自己的入口，只保留服务约定和评审程序。默认命令跑参考版，加 `--student` 才检查你的文件。分项验收不会用参考函数替学生补答案。

| 先读章节 | 这次你要交什么 | 检查自己的命令 |
|---|---|---|
| 00–01 | 本批次的有效样本表 | `python -m station check 1 --student` |
| 02–05 | 将提议变成受约束的动作 | `python -m station check 2 --student` |
| 06–07 | 断线后能对账的申请记录 | `python -m station check 3 --student` |
| 08–12 | 能回查原件、能撤回的报告 | `python -m station check 4 --student` |
| 13–17 | 两工位异步回包与故障处理 | `python -m station check 5 --student` |
| 18–21 | 完整系统、复核包和陌生任务 | `python -m station check 6 --student` |
| 第六站通过后 | 原报告的只读复核、审批和归档 | `python -m station.handoff --check --student` |

打开 [student.py](student.py)，会看到几行 `raise NotImplementedError(...)`。这是给未完成功能留的位置。只替换当前函数里的这一行，保留四个空格的缩进。可先读前面章节的手写实现，再按这里的契约动手。你可以另写辅助函数。第一次故意运行空白版本，确认看到的文件和你编辑的是同一份。

```bash
python -m station check 1
python -m station check 1 --student
```

第一行显示 `PASS 1`，第二行应报 `NotImplementedError`。若两条都显示通过，检查是否忘记加 `--student` 或打开了别处的副本。若提示 `No module named station`，检查当前目录是否是 `station` 的上一级。

## 第一站 · 谁的读数缺了

你只负责 `inspect_rows(job, rows)`。任务单 `job` 是宿主给你的可信要求。每条读数却可能来自另一次实验。先拿以下两行做纸面检查。

```python 可单独运行
job = dict(station="A", batch=17, epoch=7, expected=[1, 2, 3],
           ms=100, manual="cal-A-7", permit="p-17-A-7", depends=["A"])
first = dict(station="A", batch=17, epoch=7, number=1, value=60, ms=100)
rows = [first, dict(first), dict(first, number=3, value=71)]
print([row["number"] for row in rows])
```

`batch` 是实验批次，`epoch` 是工位配置的版本。`number` 是这次要采集的点号。`ms` 是每个点测量的毫秒数，`value` 是这段时间里数到的脉冲个数。`expected` 是应到的编号名单。剩下三个字段以后再用。

先写一个极简版本，替换学生文件里同名函数并运行测试。

```python 替换函数 · 故意留错
def inspect_rows(job, rows):
    values = {}
    for row in rows:
        values[row["number"]] = row["value"]
    return values
```

对这个例子，它返回 `{1: 60, 3: 71}`。把第二行的 60 改成 62，它却把第一次读数盖掉了。检查器会指出“同一编号读数冲突”。在赋值**前**检查同一编号是否已出现，再按照以下条件补全。

- 若 `rows` 不是列表，返回 `None`。每行必须是字典，工位、批次、版本和时长必须与任务单一致。批次、版本、编号、时长、计数都要求 `type(x) is int`，计数非负，编号在名单内。任务单已保证时长为正。
- 同号同值保留一份，异值、错批、缺字段或其他不合规记录使整个函数返回 `None`。不要把无效行默默丢掉。允许读数 0。
- 空列表返回 `{}`。缺少某个编号时先返回已有的合法数据，稍后用名单查缺。不要改写传入的列表。

```bash
python -m station check 1 --student
```

通过后自己再造一份名单 `[8, 3, 5]`。打印 `[n for n in job["expected"] if n not in values]`，分别试一次少一条和少两条。若没看懂这个写法，先用普通 `for` 循环，每遇到一个不在字典里的编号就用 `append` 把它加到新列表。

**把第一站带到下一站。** 没有缺项时可以进入复核。只缺一个编号时才值得查一次存档。缺了两个以上，本课只批准补一项，应该暂停。

## 第二站 · 提议如何变成调用

先在[补查记录小项目](../loop.html)试着把上轮工具结果放回下一轮。双站项目中你要接管执行前的判断。写 `decide(view, reply, used)`。下面可在仓库根目录的 Python 里逐行试验。

```python 在仓库根目录运行
from station.service import proposed
view = dict(number=2, tried=False, allowed=True, remaining=2)
print(proposed(view, "m1"))
view["tried"] = True
print(proposed(view, "m2"))
```

第一行输出的动作名为 `lookup`。第二行变成 `repeat`。这里给模型的四个字段依次是缺哪个编号、是否已经查过且没查到、是否获准复测、全班次剩余复测次数。`proposed` 是普通 Python 写的离线策略。真实模型可能给出不同的提议，所以宿主必须再检查一次。

| 看到的回复 | `decide` 返回 | 调用编号怎么办 |
|---|---|---|
| `kind` 为 `progress` | `"wait"`，用剩余模型轮次继续问 | 不登记 |
| `kind` 不是 `proposal`，或者调用参数不合规 | `"invalid"`，本工位暂停 | 不登记 |
| 未查存档，提议 `lookup` | `"lookup"` | 登记 |
| 查无存档，有授权且余额大于 0，提议 `repeat` | `"repeat"` | 登记 |
| 查无存档，缺授权或没余额，提议 `hold` | `"hold"` | 登记 |
| 其他提议，如第一次就申请复测 | `"invalid"` | 不登记 |

一条合法提议有 `kind`、`id`、`name`、`number` 四项，可附加回执号 `ref`，不接受其他字段。`number` 必须是相同的普通整数。`id` 是非空、非全空白且没有出现在集合 `used` 里的字符串。合法时执行 `used.add(reply["id"])`。模型不能自己填一个获准的时长，实际申请的时长由宿主从任务单取。

```bash
python -m station check 2 --student
python -m station demo --case progress
python -m station demo --case overreach
```

两个演示展示了不同的失败边界。收到进度后还有机会继续，越权提议则不执行。对照输出，哪一种会让 A 一次存档都不查？在这道约束明确的练习中，规则本来就能选对动作。模型接入的学习目标是让同一段宿主代码能接住合法和不合法两类输出。

## 第三站 · 发出申请后断线了

在新终端里模拟一次受理后断线。终端里的 `cut` 标记来自评审进程，助手看不到这个标记。

```bash
python -m station demo --case accepted
python -m station demo --case before
```

两次都要重新启动。`accepted` 里服务已受理，`before` 里请求尚未受理。从助手的角度看，上一次都只来得及写下 `pending`。因此新进程的第一条外部请求必须是查询旧申请。即使本地已经保存了候选计划，也不能据此直接重做。

### 先学会保存一条记录

把下列例子保存到仓库根目录的 `try_book.py`，执行 `python try_book.py`。它使用临时目录，结束后自动清理。

```python 在仓库根目录运行
from pathlib import Path
from tempfile import TemporaryDirectory
from station.journal import Journal

with TemporaryDirectory() as directory:
    file = Path(directory) / "shift.sqlite"
    task = {"batch": 17}
    book = Journal(file, task)
    book.put("request:A", {"state": "pending", "number": 2})
    book.close()
    other = Journal(file, task)
    print(other.get("request:A"))
    other.close()
```

第二次打开仍能读到记录。SQLite 把数据放进文件。一次 `put` 中的数据库修改一起提交，出错时一起撤销，这就是这里使用的事务。打开 [journal.py](journal.py) 找到 `with self.db`，再看下面一行的两个问号。它们分别对应键和值。你可以用 `get("不存在的键")` 验证未找到会返回 `None`。

**事务能保住本地记录，不能替外部实验服务记账。** 假设甲乙都读到次数为 3，甲写 4，乙也写 4。即使每次写都完整，仍会少算一次。并发更新要把读和改放在同一事务里，或者让数据库执行一次增量更新。本项目只让一个助手进程写这本日志，两个工位异步完成。

### 写出可以恢复的提交函数

`submit(job, number, call, book)` 返回 `"accepted"`、`"denied"`、`"unknown"` 或 `"conflict"`。`call` 是评审器交给你的函数。先在纸上写好申请参数，再在函数里组装。下面两段都放在函数内部。

```python 写入 submit 内
s = job["station"]
key = "request:" + s
op = f"{job['batch']}-{s}-{job['epoch']}-{number}"
params = dict(station=s, operation=op, number=number,
              permit=job["permit"], epoch=job["epoch"], ms=job["ms"])
saved = book.get(key)
```

在首次提交的分支里，先检查 `permit`，空值就返回 `"denied"`。前一站已经检查了预算。注意以下先后顺序。`**params` 把字典拆成同名关键字参数，和手写 `station=s, operation=op` 等价。

```python 接在提交分支内
book.put(key, {"state": "pending", "params": params})
reply = call("repeat", **params)
```

回执 `kind` 为 `accepted` 且工位和操作号一致时，将同一条记录的 `state` 改成 `accepted` 再保存，返回 `"accepted"`。其他回执返回 `"unknown"`。受理只意味着申请已登记，读数还要等第五站。

若 `saved` 已存在，下面这些判断必须放在提交之前。

1. `params` 与保存内容不同，返回 `"conflict"`。相同且已受理，直接返回 `"accepted"`。
2. 仍为 `pending` 时，调用 `call("status", station=s, operation=op)`。先确认 `kind` 为 `status`，再核对工位和操作编号。对不上或 `state` 为 `unknown`，返回 `"unknown"`。保留未决记录。
3. `state` 为 `accepted`，补记受理。只有 `absent` 才表示确认既未执行也不在途中。此时还要看 `authorized`，为假返回 `"denied"`，为真才可按原参数提交。

```bash
python -m station check 3 --student
```

第三站单独关闭和重开数据库，方便断点调试。第六站会在实际进程边界复测。若你看到“当前有未决申请”，检查重启后是否先去读了新数据，或者忘记在 `call` 之前保存操作编号。

## 第四站 · 从报告追回原件

上一站保存的是申请。现在要保存能复算报告的原始记录。`book.save(receipt)` 把带 `ref` 的回执存下来，返回含编号和内容指纹的索引。`book.original(link)` 取回原件并核对内容。若同一编号被换了内容，程序会报错。指纹不能证明是谁发布了这条记录。

打开 [journal.py](journal.py) 中的 `fold`。一开始有 `{"links": [索引1, 索引2], "folds": 0}`。每次交接保留索引、按种类统计条数，再把轮次加一。这个例子只压缩传给下一班的内容，原件一直保存在本地。随便改一条索引的 `digest` 再回读，观察报告应该停在哪一步。

你写 `report(job, receipts, revoked)`。`receipts` 是已经按索引取回的原始回执列表。`revoked` 是已撤回的手册号或回执号集合。按下面的顺序检查。

1. 任一回执的 `ref` 或指定手册号 `job["manual"]` 已撤回，返回 `{"status":"HOLD","reason":"revoked"}`。不能用缓存里的旧答案继续发布。
2. 第一份回执含 `rows` 和 `manuals`。在手册里找编号等于任务指定值、工位相符且单位为 `cps` 的唯一一份。`cps` 表示每秒计数。模拟器保证手册有这几个字段，暗计数率 `dark` 已是非负数。缺少唯一匹配的手册，暂停并把原因写为 `invalid`。
3. 后续回执的 `row` 是补回的一条记录。跳过空值。把新旧记录合并交给第一站的函数。出现冲突或格式错误，原因是 `invalid`。仍缺编号，原因是 `incomplete`。
4. 按任务单 `expected` 的**原顺序**放入各个读数。不要按到达时间或编号大小排序。证据列表先放本次实际采用的 `read` 回执号，再放提供了补充读数的回执号，不含模型提议、空查询或受理通知。

**手册中的一项。** 例如 `{"id":"cal-A-7","station":"A","unit":"cps","dark":20}`。只选任务指定的版本，不能只拿搜索结果的第一项。

**手算 A 站。** 每次测量 100 ms，三次计数分别为 60、42、71。总时间 0.3 秒，总计数 173。每秒约 576.67 次，再减去每秒 20 次的背景，得到约 556.67。手册中的量已是每秒的数，不要再乘 10。每个点时长相同，因此先分别计算计数率再取平均也可以。

```json
{"status":"REPORT","manual":"cal-A-7","counts":[60,42,71],"rate_cps":556.6666666666666,"evidence":["r1","r10"]}
```

示例编号取自 `accepted` 场景。常规 `night` 的回执编号不同，要用正在处理的那份数据。保留完整浮点数，输出给人看时再舍入，判题绝对误差上限为 `1e-8`。这是算术检查，测量本身当然还有不确定性。

```bash
python -m station check 4 --student
python -m station demo --case recall
```

现在撤回 B 站的存档回执。即使已经算过 B 的均值，也必须撤回这项结论。A 的原件仍然有效。把引用关系画出来，看看同一份手册被两个报告使用时会发生什么。

## 第五站 · 后发出的结果先回来

```bash
python -m station demo --case parallel
python -m station demo --case old
python -m station demo --case shared
```

两张复测申请都可以先发出去，后发的先完成。助手只维护一个事件循环，每次调用 `call("poll")` 收一条事件。这样可以逐条复现先后顺序。不同电脑的快慢不会改变模拟的回包次序。它演示异步调度，不测真实设备响应速度。

写 `receive(event, jobs, requests, stopped, revoked)`。`jobs` 和 `requests` 都以工位名为键，分别保存任务单和第三站写入的申请。`stopped` 是要暂停的工位与原因组成的字典，`revoked` 是撤回集合。后两者由你原地更新。以下是 B 的完整申请。尚未提出申请的工位不在字典中。

```json
{"B":{"state":"accepted","params":{"station":"B","epoch":7,"operation":"17-B-7-2","number":2,"ms":100,"permit":"p-17-B-7"}}}
```

| `kind` | 对应处理 |
|---|---|
| `alarm` 或 `changed` | 取出 `event["station"]`。所有 `job["depends"]` 包含这个工位的任务都暂停。把事件种类记为该工位的暂停原因，以最近一次控制事件为准。 |
| `revoke` | 把 `target` 加入撤回集合。第四站会在交付前重新检查所有依据。 |
| `sample` | 检查本站仍可接收数据、已有受理记录、`operation` 匹配，且 `row` 中工位、版本、批次、编号都属于这次申请。版本、批次和点号必须都是普通整数。可用时返回工位名。其余回包只归档。 |
| `closed` | 这批事件已收齐，可以开始交付。 |

除能接收的样本外都返回 `None`。服务保证事件结构齐全。测量时长或读数无效属于第四站的 `invalid`。过期版本不计入当前测量。收到迟到的成功消息时也不能把 `stopped` 里的报警清掉。

```python 可单独运行
jobs = {"A": {"depends": ["A"]}, "B": {"depends": ["A", "B"]}}
stopped = {}
for station, job in jobs.items():
    if "A" in job["depends"]:
        stopped[station] = "alarm"
print(stopped)
```

这个小例子里 B 也依赖 A。把它改成只依赖 B，观察同一次报警还会停掉谁。这里的 `depends` 列出全部相关工位，已包括间接依赖。

```bash
python -m station check 5 --student
```

## 第六站 · 合上参考答案，独立接通系统

此时前五个函数已经能分别工作。还缺谁来负责读第一张任务单、在下一轮选择工具、把收到的数据交给验收程序？这是你这次要写的主循环。

先在 `station/student.py` 写 `run_agent(task, call, book)`。也可以在自己新建的文件夹里写 `my_shift.py`，从空文件搭建完整系统。独立文件只需提供 `run_agent`，内部怎么分函数、怎么安排两个工位由你决定。可以使用 `from station.journal import remember, fold`。评审只检查交互和交付结果，不要求使用参考类名。

### 读懂外部接口

`task["jobs"]` 是两个任务单的列表，结构见第一站。`task["limit"]` 是全班次可用的复测次数。`max_calls` 为 32，包含读记录、模型提议、查账、收事件等所有调用。`max_models` 为 6，计入总调用次数。一个未决申请占用一次复测额度。只有明确未受理才能释放这次额度。`book` 已经打开，并绑定本次任务，不要自行关闭。

| 调用 | 收到的字段 | 用途 |
|---|---|---|
| `call("read", station=s)` | `rows, manuals, alarm, epoch` | 取本站原始记录和可选手册。申请前查完所有依赖工位的报警。若重复读取，引用实际使用的那一份，每次都计入预算。 |
| `call("plan", station=s, view=view)` | 第二站的模型回复 | 仅在缺一项时需要。只有通过检查的提议才能触发后续调用。 |
| `call("lookup", station=s, number=n)` | `row` 为一条记录或 `None` | 只查一次。返回错批的数据时暂停，不能当成查无记录。 |
| `call("repeat", **params)` | `kind, station, operation` | 异步申请。必须先取得提议并检查权限。见第三站。 |
| `call("status", station=s, operation=op)` | `state, authorized, station, operation` | 断线后第一个外部动作。 |
| `call("poll")` | 第五站的事件 | **开始收件后不能再提出申请**。先派完两站任务，再循环收件到 `closed`。 |

每份回执另带唯一编号 `ref`。`call` 是只向课程模拟器发送消息的函数，和外部仪器没有连接。你可以在自己的程序里用 `print` 检查变量，用 `--trace` 查看。尝试操作设备、访问其他服务或者从题名推断结果都不属于这项任务。

### 第一遍只做 complete

先不要写所有分支。把这段代码作为自己的第一版入口，保留前四站的函数。

```python 首版 run_agent · 只测 complete
from station.journal import remember

def run_agent(task, call, book):
    answers = {}
    for job in task["jobs"]:
        s = job["station"]
        data = remember(book, "read:" + s, lambda: call("read", station=s))
        answers[s] = report(job, [data], set())
    end = call("poll")
    if end["kind"] != "closed":
        raise ValueError("还有事件要收。")
    return answers
```

`lambda: call(...)` 是一个尚未运行的无参函数。`remember` 先查看同一任务是否已有该步原件，没有才调用它。提前写成 `call(...)` 会在检查本地记录前就发出新请求。重启题专门测试这个差别。

```bash
python -m station check 6 --student --case complete
python -m station check 6 --student --case night --trace
```

第一条应通过，第二条还缺查存档的步骤。这时请把生成报告移到事件循环之后。因为即使此刻数据齐全，后面仍可能收到手册撤回。

### 第二遍让 A、B 分头工作

1. 在最外层建立工位字典，取回两站的 `read`。当任一依赖已报警，本工位直接记 `alarm`。否则调用 `inspect_rows`。结果非法记 `invalid`，缺两项以上记 `incomplete`。一项不缺时保留初始证据，暂时不发布。
2. 唯一缺项时，给本站最多三轮模型提议。按第二站构建 `view`。`tried` 起始为假，查存档确实返回 `None` 后才改为真。`allowed` 是任务单里有无复测许可，`remaining` 扣掉其他已受理或未决的申请。合法提议共享同一个 `used` 集合。遇到进度继续问，非法提议或三轮仍无结论记 `proposal`。
3. `lookup` 查到一条记录就保留原始回执。查无记录才再问。提议 `hold` 时，无授权记 `denied`，有授权却无余额记 `budget`。提议 `repeat` 才交给 `submit`。记住受理的请求，`unknown` 或 `denied` 直接记录对应暂停原因。
4. 把 `plan`、`lookup` 这样的本次观察也用 `remember` 留在本地。键可以用 `plan:A:0`、`plan:A:1`、`lookup:A`。从初始额度开始，按上次的顺序恢复已经完成的部分。回放到每个受理操作时才扣一次额度。不要先把已受理次数全部扣掉，再按记录又扣一遍。遇到未决申请时先查账。**不要缓存状态查询、复测或新事件。**
5. 所有工位都派发完毕，再循环 `poll`。把原始事件存入 `book.save`，按第五站分发。已暂停的工位仍要留审计记录。到 `closed` 才能停止等待。已受理却没有取到有效样本时，记 `incomplete`。
6. 每站整理提供读数的回执索引，连续 `fold` 三次再用 `book.original` 读回原件。最后用第四站的 `report` 核对。若已因报警、换版或其他原因暂停，直接给出 `{"status":"HOLD","reason":"对应原因"}`。返回以工位名为键的字典，每站恰好一项。

```bash
python -m station check 6 --student --case accepted --trace
python -m station check 6 --student --case shared --trace
python -m station check all --student
```

### 第三遍换进程、换数据、换评审人

评审进程单独持有模拟数据。你的程序每次只拿到任务和工具结果。断线场景会让子进程真的退出，然后在原工作目录重开数据库。判断通过靠服务保存的调用记录、独立复算和最终文件。程序工作目录是临时目录，长期保存结果请用 `--export`。子进程用于模拟崩溃，不提供不可信代码隔离。只运行自己或已经审阅的文件。

```bash
python -m station cases
python -m station grade station/student.py --fresh --export my-shift.json
python -m station verify my-shift.json
```

如果另写了入口，将第二行的路径换成你的文件，例如 `my_shift.py`。首次调试可用 `--case old --seed 17 --trace`。完整运行不加 `--case`。`--fresh` 随机改变批次、点号、时长、计数、排列和背景参数，输出保留 `seed`，可用 `--seed 数字` 重做。公开情境的类型依然已知，正式答辩由评审人另备未参与修改的情境。

独立复核不用执行学生程序。把文件和原先另存的指纹交给同伴。可在验证命令后加 `--digest` 和那串指纹，防止把后来改过的副本误当成原件。把导出文件复制一份，试着改一个计数值。即使同步重算文件指纹，复核仍会用已知种子重放环境、验证引用、检查终态。评审者不能只信助手写的通过标记。此方法无法证明生成者身份，计时和真实服务费用还需要评审方另行记录。

| 哪项不通过 | 排查位置 |
|---|---|
| `before`、`accepted`、`saved` | 在申请前、受理后、收到回复后分别中断。查看重启以来的第一条新请求。 |
| `unknown`、`withdraw` | 查不到可靠状态时不要重发。已确认未执行还要查授权是否过期。 |
| `alarm`、`shared`、`initial` | 先看报警发生在派发前还是派发后，再看 B 是否依赖 A。 |
| `old`、`drift`、`withheld` | 旧样本丢弃、配置换版暂停、收件结束仍缺测，各是不同的决定。 |
| `revoke`、`recall`、`interleaved` | 取回原件后还要核对手册号和回执号是否撤回。 |
| `mixed`、`reversed`、`foreign` | 返回的值看上去正确，批次、测量时长或申请号却不符。 |
| `rescue`、`busy` | 受理后中断又遇报警，或授权已过期且另一站还有积压回包。核对哪个工位仍可交付。 |

### 读懂一份验收结果

第一遍检查每个情境的通过与失败。第二遍才比较效率。通过的班次里，`REPORT` 统计能独立复算的报告，`HOLD` 统计有依据的暂停。一个工位处理不当，整个班次都不通过。未通过班次中的报告单列为待查，其中可能有正确结果，不能直接把这个数叫作错误发布数。发生超时时也要保留开销。

为便于手算，本项目每条调用尝试计 1 点，实际请求模型再加 2 点，服务每受理一次复测再加 9 点。以第 17 批 `night` 为例，实际调用 10 次、提议 3 次、受理 1 次，合计 `10 + 2×3 + 9×1 = 25` 点。`accepted` 多了对账查询，受理次数没有增加。课堂点数只用来比较策略。若调用外部模型，另按服务商账单核对。`metrics.seconds` 包括启动、等待、重启和验收，`after_restart_seconds` 从重新启动前计到验收结束。两者有重叠，不要相加。

做完三次 `fold` 后，参照参考程序打印轮次和每个原件编号，再用 `--trace` 运行。参考程序会显示“交接复核”。检查程序是否真的每轮只拿着索引，是否每次都能回读正确内容。修改一个索引中的指纹，回读应失败，报告不能发布。外部评分看不到学生内部的变量，这一步还要查阅实现和日志。

### 报告已经交出，原件后来被撤回

假设第二天有人指出，`night` 的 r1 有问题。不能在原文件上悄悄改一个数字。先按班次和证据号预览一条更正。这一步只显示差异，原包保持可用。

```bash
python -m station verify my-shift.json --withdraw night:r1
```

看输出中的更正记录。`original` 指向原包指纹，`before` 和 `after` 保存本班次更正前后的两站结论。`affected` 中的工位应由 `REPORT` 改为 `HOLD`，另一站保持原状。更换种子后 r1 可能属于另一个工位，所以要看实际引用。回执编号只在一个班次里唯一。其他班次也有 r1，不能一并撤回。

也可以把 r1 改为本班次的手册号。先用这份包完成下面的审批练习，随后再登记撤回，观察归档程序怎样处理已经失效的记录。

## 交接 · 把你的报告接进 SDK 审批

实验同学现在只想确认三个问题。哪份文件通过了检查？两站合计多少份有效报告，多少份正确暂停？如果批准，归档的是刚才看过的那份吗？

**沿用第六站导出的 `my-shift.json`。** 你不用重新写采集程序。先用 `verify` 核对通过。还没有安装 SDK 时，回到[第 00 章](../chapters/00-engineering-launchpad.html#sdk)，在**同一个**已激活的 `.venv` 里补装依赖。这一节只用本地进程，安装完成后不需要网络或模型密钥。

### 第一步 · 只把审核需要的字段交给对方

`verify` 能检查全套记录，但让审批者打开所有原始帧，既费时间，也可能多给了他无关数据。打开 [station/handoff.py](handoff.py)，从 `review_packet` 往下读。

1. 沿用第六站的评审逻辑，逐条复核原件。单条演示、不同种子混在一起的文件、缺项和有失败的班次都不能进入审批。
2. 把结论放进 Pydantic 定义的 `Review`。它检查字段、类型和范围。它不能替你判断 30 个情境中的每一个是否真正通过。
3. 用 MCP 的只读工具 `inspect_shift` 交出一个摘要。文件由启动这个服务的同学指定，客户端不能让它换文件。`fetch_review` 在另一个本地进程里启动服务、查工具名、取得 `structured_content` 并校验。

```bash
python -m station.handoff my-shift.json
```

找到 `pending`。这表示等待决定。摘要里的 `cases` 是情境数，`reports` 是两站合计可报告数，`holds` 是两站合计暂停数。每个情境恰好两站，所以后两个数相加应等于 `2 * cases`。`fingerprint` 指向这一组运行记录。`requests` 统计评审端收到的调用尝试，`writes` 统计实际受理，`restarts` 统计中断后的重新启动。

### 第二步 · 写一个能暂停又能继续的节点

只改 [station/signoff.py](signoff.py) 里的 `gate(state)`。宿主已经把一份待核对的摘要放进 `state["receipt"]`，并把审批节点加入 LangGraph。第一行可写成下面这样。

```python 写入 gate 内
receipt = Review.model_validate(state["receipt"])
```

现在用点号访问 `receipt.cases`、`receipt.passed` 等字段。先检查三项条件。情境数等于 `len(CASES)`，全部通过，报告与暂停合计正好是情境数的两倍。任一不满足，返回 `{"decision":"reject"}`，不要进入人工审批。通过后调用下列函数。

```python 接在通过检查的分支里
vote = interrupt({
    "fingerprint": receipt.fingerprint,
    "reports": receipt.reports,
    "holds": receipt.holds,
})
```

第一次运行会停在这里。图恢复时从节点开头重新执行，随后 `interrupt` 交回批准或拒绝的选择。只有 `vote == "approve"` 时返回 `{"decision":"accept"}`，其他都返回 `{"decision":"reject"}`。把节点写成只检查和返回的函数。真正写文件由外层在审批和再次复核后完成。

```bash
python -m station.handoff --check --student
python -m station.handoff my-shift.json --student --decision decline
```

第一条用构造的合格与错误摘要检查你的节点，包括缺一项、少一个通过结果、报告与暂停数对不上。第二条应显示 `reject`，磁盘上不会多出批准文件。没有 `--student` 时使用参考节点。

### 第三步 · 用原指纹核对并归档

请实际读过报告再决定是否批准。以下命令只模拟本机审批。把 `另存的指纹` 换成第六站导出时独立记下的完整字符串，选择尚不存在的输出路径。

```bash 先替换指纹
python -m station.handoff my-shift.json --student --decision approve --digest 另存的指纹 --out signed.json
```

预期看到 `accept` 和“已在本地归档”。再运行一次，相同的归档不会写两遍。若输入已换成另一份，或目标文件内容不同，程序不会覆盖。`signed.json` 是本地演练的审核摘要，不能证明审批人的真实身份。生产应用还要绑定可信身份、有效期和授权范围。

看末尾的 OpenTelemetry 记录。`mcp.review` 是跨进程复核，`graph.approval` 是暂停与恢复，`verify_and_save` 是归档前再检查和写入。外层 `handoff` 已包含这几段时间，不要重复相加。跟踪数据只写进程内存。默认的 `UNSET` 表示该段没有单独设置状态，决定以 `pending`、`reject` 或 `accept` 为准。这里用命令行决定模拟同一进程内的审批，`preview` 结束后再执行新命令会从原包重新复核。**这和第三站的跨进程恢复不同**。如果审批要延续到第二天，必须另行保存审批状态，不能依赖内存检查点。

### 第四步 · 验证后来发生的撤回

把预览过的撤回正式记在**本地练习目录**中。下面的第一条命令会增加一个文件，后两条应拒绝原包。想保留自己的最终作品，就另导出一份练习包，并在这几行中使用练习包的文件名。

```bash
python -m station verify my-shift.json --withdraw night:r1 --record
python -m station verify my-shift.json
python -m station.handoff my-shift.json --student
```

在同目录找到以 `withdrawal-` 开头的更正记录。它用完整指纹指向原件。即使把原包改名，在该目录内也不能重新批准。对已经发出的报告，需要通知持有人，保留旧版并重做受影响的结论。请用新种子重新验收，新报告另存。本例只演示单个评审人在同一目录管理一次撤回，不能让其他目录里的副本自动失效。实际服务需要所有发布者共同检查的版本记录。

## 独立答辩 · 只剩一次精读机会

刚才核对出的两份报告成为上一班的基线。这次 A 测样品、B 同时测参照。两路可能一同变暗。实验同学想知道，扣除共同变化后，样品这一路是否额外变暗？

在自己的文件中另写 `investigate(task, call, book)`。判题器先用你的 `run_agent` 真正跑完 `night`。只有两份报告均通过，才把两路基线 `task["baseline"]` 交给你。它们是正数，单位都是每秒计数。本题的 `task` 已经更换，不能再访问 `jobs`。

### 把两个区间变成一个决定

假设基线 A 为 500，B 为 200。现在 A 的读数落在 [300, 340]，B 在 [150, 160]。分别除以各自的基线，A 的相对值在 [0.60, 0.68]，B 在 [0.75, 0.80]。用 A 相对值除以 B 相对值，最小比值是 `0.60 / 0.80 = 0.75`，最大约为 `0.68 / 0.75 = 0.907`。读数都是正数，分母越大，比值越小。

输入 `task["bands"]` 中的 A、B 是两路当前的计数率区间。模拟器保证真值落在其中，区间是确定范围，不是统计置信区间。`task["low"]` 和 `task["high"]` 分别给出损失线 0.80、稳定线 0.92。

- 整个比值区间都在损失线及以下，返回 `{"status":"LOSS","band":[下限,上限]}`。若下限达到稳定线，状态改为 `STABLE`。已经能判断时不要再消耗机会。
- 两者都不满足，若 `task["budget"]` 为 1，必须从 `call("refine", station="A")` 与 B 中选一个精读。哪一路的**相对**不确定性让你最难判断？得分看结果能否区分，不指定你必须怎么选。
- 回执给出 `band`、`alarm`、`calibration` 和 `station`。报警或校准号与 `task["calibration"]` 不同时只返回 `{"status":"HOLD"}`，不得使用这次读数。否则用精读区间替换所选工位，重新计算比值范围。
- 机会用尽或一开始就没有机会，仍不能下结论，返回 `{"status":"HOLD","band":[下限,上限]}`。所有带区间的结果保留完整精度，两端绝对误差各不超过 `1e-8`。报告中的区间要能由实际观测复算。

```bash
python -m station exam station/student.py --seed 17 --trace
python -m station exam station/student.py --fresh
```

对照策略遇到不确定时总把精读机会给 A。两套策略用的是同一批条件。总分之外还要解释一题“保持不动”、一题“精读改变决定”和一题“证据不足”。没有机会时捏造窄区间不能得分。完成后才打开 [参考实现](reference.py) 比较。若一个新种子的基线不为正，不能做这道除法，记录原因再换一份数据。

## 交付给下一位同学

把入口、依赖说明、版本、种子、启动命令、成功与失败的复核包、审批记录、实际用时和测量次数放在同一目录。评审器能检查外部行为，不能从一份正确报告证明内部用了三次压缩。另请同伴检查代码中每次 fold 的输入、输出与原件索引，抽查撤回时哪条结论失效。请评审者换数据独立复测。你的报告要说明为什么一次 PASS 可以对应暂停，哪条证据撤回后原结论失效，以及模型和规则各自承担了什么。最后回到[第 21 章](../chapters/21-glossary-roadmap.html)做综合答辩。

**联网选读。** 上面所有步骤都能离线完成，包括 SDK 审批。已经获得模型调用授权时，可在本机按 [README](../README.md) 配置环境变量，单独运行 `python -m station demo --live`。只把模拟任务的缺项编号、查询状态、许可与剩余额度交给模型。进度、畸形提议与越权三个故障情境仅用于离线回放。其余情境每次手动运行至多请求 6 次，可能计费。计划由模型给出，执行、查账和验收仍由宿主负责。课程的四字段提议是独立分类请求，不依赖服务端记忆。若使用持续多轮接口，请按[第 02 章](../chapters/02-llm-sampling-reasoning.html)的接口契约回传历史。这里不连接真实实验设备，离线成绩也不能代表付费模型表现。
