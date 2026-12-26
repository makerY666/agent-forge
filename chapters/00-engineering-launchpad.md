---
title: 工程起跑：读懂智能体里的 Python、模型接口与异步通信
part: 第一篇 · 零障碍起跑：工程底座、闭环思维与大模型引擎
subtitle: Python Essentials, uv, Responses vs Chat Completions, Pydantic v2, SSE Framing, and Asyncio
intro: 从一个容易被忽略的小问题出发。探测器读数为 0，和探测器没有返回读数，在程序里究竟该怎么区分？顺着一条读数从实验台走到屏幕的过程，讲清楚 Python 工程写法、模型接口、流式传输与异步并发。
tldr_pain: 已经会写 if、for 和函数了，打开智能体源码，为什么连第一条读数是怎么传进去的都很难看明白？
tldr_idea: 先用十来行 Python 处理一份模拟记录，再沿着这份记录追下去。每多遇到一个实际问题，就引入一种解决它的工具。
tldr_gain: 不用配置 API 密钥就能跑通第一个闭环，能看懂工具的输入输出，并能查明一次缺测究竟出在参数、传输还是等待环节。
lab: true
workbench: true
---

假设有个实验室请你们开发一款智能体，帮忙整理每天的采样记录。对方提供了一个函数 `read_counts()`，调用一次就会返回一个 Python 字典。你翻开他们给的接口说明，里面写着：“左右两路探测器分别记录一段时间内收到的脉冲数，字段名是 `left` 和 `right`。”

**从智能体开发者的角度，这句话已经足够我们写第一段程序了。** 你不需要知道探测器里面装着什么，也不用自己搭光路。实验团队负责说明每个字段代表什么、什么条件下才能比较两个数。我们负责让智能体按说明调用函数，读懂返回值，遇到信息不足的情况知道该怎么处理。

“探测器”“脉冲”听起来有点陌生？先把它们想成地铁站入口的计数器，进一个人，数字就加 1。假设两台计数器同时工作了 1 秒，左边的屏幕显示 100，右边的屏幕一片空白。你能说左边比右边多了 100 个人吗？

显然还不能。右边可能确实一个人都没进，也可能只是显示屏断了电。可要是你的程序碰巧写成 `row.get("right", 0)`，这两个完全不同的情况就会得到一模一样的答案。接下来，即便大模型把这份记录分析得再仔细，它也找不回那个已经被程序填掉的空格了。

这也解释了为什么一本讲智能体的书，会从 Python 程序怎样接收数据讲起。**模型能根据什么作判断，很大程度上取决于你交给它的记录还保留着多少事实。** 会用 `if`、`for`、`def` 和列表、字典，就可以跟着这个例子动手了。

:::tip 初读先抓住一条主线
如果你正迫不及待地想知道 Agent 是什么，先做 0.1 的离线实验，再运行 0.2 开头的 `reading.py`，就可以带着“为什么一次测试失败了，最后却显示通过”这个问题去读[第 01 章](01-what-is-agent.html)。

剩下的内容可以随用随查。源码里遇到 `@dataclass` 或 `with` 时回到 0.2，接入模型时读 0.3–0.4，想知道程序为何偶尔丢字、卡住或被限流时再读 0.5–0.8。章末的 `stage-02` 就是为这些问题准备的，两个实验都能离线完成。
:::

## 0.1 找到项目，开始第一次离线运行

### 从下载到看到第一条测试结果

如果只想先看一次演示，可直接打开[第一章的实验台](01-what-is-agent.html#stage-01)，选择离线回放。网页展示的是预先记录的过程。下面几步会在你的电脑上真正执行 Python，便于修改和复测。

1. 打开[课程仓库](https://github.com/makerY666/agent-forge)，选择 **Code → Download ZIP**。解压到自己能找到的地方。一直点开到能**同时**看见 `index.html`、`server.py`、`labs` 和 `README.md` 的那层。这一层就叫项目根目录。可以先双击 `index.html` 离线阅读。
2. Windows 在这个文件夹空白处右击，选择“在终端中打开”。macOS 或 Linux 打开终端后输入 `cd `，留一个空格，拖入该文件夹再回车。终端是运行命令的窗口，如果看到 `>>>`，那是 Python 的交互环境，先输入 `exit()` 返回终端。
3. 逐行运行下列命令。`python -c` 后的引号里是一小段 Python，`sys.executable` 显示解释器位置，`Path.cwd()` 显示当前目录。先核对这两项，很多安装问题都能定位。

```bash
python --version
python -c "import sys, pathlib; print(sys.executable); print(pathlib.Path.cwd()); print(pathlib.Path('labs/01_minimal_agent_loop.py').is_file())"
python labs/01_minimal_agent_loop.py --offline
```

中间那条命令的最后一行应是 `True`，表示 Python 找到了文件。最后一条命令中的 `--offline` 让 A 轨按固定顺序提出动作，程序会在本地实际运行两份函数的测试。看到 `[Stage 01 PASS]` 时，留意 `versions_committed` 为 2、`verify_status` 为 `passed`、`status` 为 `DELIVERED`。一共提交了两版，最后一版通过了测试。第 01 章会带你查出第一版错在哪里。

| 屏幕上看到什么 | 先怎样检查 | 什么时候算修好 |
|---|---|---|
| 找不到 `python` | Windows 试 `py -3 --version`，macOS/Linux 试 `python3 --version`。若可用，把下文命令开头的 `python` 对应替换；否则从 [Python 官网](https://www.python.org/downloads/)安装受支持的 Python 3，重开终端。 | 能打印 Python 版本和解释器路径。新装建议选 3.11 或更高的受支持版本。 |
| `False` 或 `can't open file` | 检查是否在压缩包里，或多套了一层文件夹。重新从有 `server.py` 的目录打开终端。 | 文件检查返回 `True`。 |
| `SyntaxError` 且指向命令里的 `labs/` | 检查是否把终端命令粘进了 `>>>` 或 `.py` 文件。 | 在终端分行执行，不复制提示符。 |
| `ModuleNotFoundError` | 先看缺哪个模块。`agent_builder` 在本仓库的 `labs` 下，保留目录结构。若缺 `pydantic`、`httpx` 等第三方包，请按下方 B 轨启动。 | 用对应解释器重新运行，能找到模块。 |

已安装 Git 的读者也可以在想存放项目的目录执行下面两行，取代下载解压步骤。两种取代码的方法选一种即可。

```bash
git clone https://github.com/makerY666/agent-forge.git
cd agent-forge
```

### 为什么同一个实验，要给出两份 Python 实现？

你学过长除法以后，做实验时当然可以直接用计算器。但要是屏幕上突然出现一个奇怪的答案，懂得手算过程就有助于你判断到底是数输错了，还是单位没换对。这里的两份实现也是这个用意。

- **A 轨，标准库**。`labs/` 使用 Python 自带的模块，保留 Python 3.8 的语法兼容，适合读清楚每一步。已经完成上面的首次实验，就可以先去 0.2。若想在网页上运行本地实验，在根目录执行 `python server.py`，保留窗口，打开 [本地工作台](http://127.0.0.1:3000/)。结束按 Ctrl+C。端口被占用时先确认自己是否已开过同一工作台。
- **B 轨，开发工具包（SDK）**。`labs_ecosystem/` 用 Python 3.11+，对照学习 OpenAI Responses、Pydantic v2、httpx、MCP、LangGraph、Agents SDK、pytest 和 OpenTelemetry。先按 [uv 官方安装说明](https://docs.astral.sh/uv/getting-started/installation/)装好 `uv`。项目的 `pyproject.toml` 声明需要哪些包，`uv.lock` 记录解析出的版本，`uv sync` 创建项目独用的 `.venv` 并安装它们。初次下载依赖通常需要网络。以后用 `uv run`，能减少“包已安装却找不到”的问题。

```bash
uv --version
uv sync
uv run python -c "import sys; print(sys.executable)"
uv run python labs_ecosystem/01_openai_responses_agent.py --offline --case repair
uv run pytest -q
```

先把两次运行的结果放在一起看。A 轨的动作顺序事先写好了。B 轨离线时由一小段规则程序扮演模型，每次读完上一条工具回执才选择下一步。这里的 `repair` 先试直接套公式的版本，测试失败才换一版。你应该看到两次测试记录，最后一行包含 `[DELIVERED] steps=5`。我们在 1.6 节还会改变起点和验收结果，看两种程序有什么区别。

最后一条 `uv run pytest -q` 运行整个项目配置的自动测试。遇到失败时先记下测试名、错误类型、期望值和实际值，暂时不要改动测试的期望值。

:::warning 联网实验留到你了解每次调用的内容之后
联机会把请求发送给指定服务商，可能计费。先用离线示例，不要上传真实实验记录或他人资料。需要联网时先检查提供方、端点、模型、可用额度与工具权限，**只用一个提供方的凭据**，不要把密钥发送到陌生地址。模型返回的 Python 文本不能直接在个人电脑上执行。第一个实验只允许从本地预置的函数中选取候选。

密钥可以由受信的密钥管理器注入当前终端环境，如 `DEEPSEEK_API_KEY` 或 `OPENAI_API_KEY`。环境变量可能被子进程继承，不要打印、截图或写入源码。`.gitignore` 可忽略 `.env`、`*.key`、`.venv/` 和临时数据，但不会收回已经提交过的密钥。日志仅记录脱敏后的模型、耗时、输入和缓存用量、错误码。
:::

如果已由受信工具注入凭据，可用以下命令**只看变量是否存在**。不要把密钥值粘进这段代码。A 轨客户端同时读到两种凭据时优先选用 OpenAI。仅在确认费用和目标服务后，再用单个脚本的 `--live` 参数显式联网。整套联网运行会产生多次请求，首课无需尝试。

```bash
python -c "import os; print({k: bool(os.getenv(k)) for k in ['OPENAI_API_KEY','DEEPSEEK_API_KEY']})"
```

## 0.2 第一份读数与八种常见 Python 写法

### 先试一试，一行 `if` 怎样改变实验结论？

先看一条通道。我们把它每次传回的数放在名为 `counts` 的字段里，连续交给程序三份记录，依次填入 100、0，再故意漏填一次。你能不能只看输出，认出哪一份记录需要补查？

在自己的练习目录新建 UTF-8 文本文件 `reading.py`，确认文件名没有多出 `.txt`，粘贴下面的代码。用终端在该目录执行 `python reading.py`。后面的完整 Python 示例也可以各存成一个新文件。用到第三方包的示例保存在项目目录下，改用 `uv run python 文件名.py`。

```python
import json

def inspect_row(row):
    counts = row.get("counts")
    if counts is None:
        return "缺测，请检查连接"
    if type(counts) is not int or counts < 0:
        return "计数格式错误"
    return f"有效，收到 {counts} 个脉冲"

rows = json.loads('[{"counts":100},{"counts":0},{}]')
for row in rows:
    print(inspect_row(row))
```

先从程序的最后两行往回读。`for row in rows` 每次从列表里取出一条记录，交给 `inspect_row`。如果记录里找不到 `counts`，`row.get("counts")` 就会返回 Python 里专门表示“没有值”的 `None`。这时第一条 `return` 立即结束本次调用，把“缺测，请检查连接”交给外层的 `print`。这个 `return` 不会让整个循环结束，下一条记录还会照常处理。

这些记录又是从哪儿来的？最上面的 `import json` 把 Python 自带的 `json` 模块引入了当前文件。你可以把模块看作一组已经写好的函数和数据，其中 `json.loads` 负责把一串文本还原成这里的列表和字典。最后一条 `return` 里的 `f` 则告诉 Python，把花括号里的变量值填进字符串。

你可以先猜猜第二条和第三条分别会打印什么，再对照结果。

```text
有效，收到 100 个脉冲
有效，收到 0 个脉冲
缺测，请检查连接
```

把 `if counts is None:` 临时换成 `if not counts:` 再跑一遍。怎么连第二条也成了缺测？因为 Python 在条件判断中会把 0 和 `None` 都当作假。写成 `is None`，才能只把没有数值的那一条单独挑出来。

恢复原条件，再往引号中的 JSON 列表末尾追加 `{"counts":-1}` 和 `{"counts":true}`，记得用逗号分开，布尔值用小写。两条都应显示“计数格式错误”。最后恢复三条输入，留作后续对照。

:::example 把刚才学会的判断放进自己的实验助手
打开[实训手册](../practicum.html)中的第一题和 [student.py](../practicum/student.py)，找到 `quality(frame)`。这里的接口用 `a` 和 `b` 表示两路计数，`saturated` 表示“读数已经超过能可靠测量的范围”。把它想成只能显示三位数的计数器，即使屏幕停在 999，你也不知道实际来了多少人。假如报警和缺测同时出现，哪一个更应该先让人知道？

在仓库根目录运行 `python practicum/run.py --task 1` 看参考结果，写好自己的函数后，用 `python practicum/run.py --task 1 --student` 检查。哪一行没通过，就把那一条输入代回自己的 `if`，从上往下走一次。
:::

### 从一条记录到一批记录，怎样把熟悉的 for 循环读成一行？

假设我们已经检查过输入，留下三个整数和一个缺测标记。现在要把有效读数收集起来。先想想你自己会怎么写，然后试试下面三种写法。

```python
readings = [100, None, 0, 20]

valid = []
for x in readings:
    if x is not None:
        valid.append(x)
print(valid)  # [100, 0, 20]

same = [x for x in readings if x is not None]
print(same == valid)  # True

labels = ["缺测" if x is None else str(x) for x in readings]
print(labels)  # ['100', '缺测', '0', '20']
```

第二种写法叫**列表推导式**。第一眼看不习惯，就先找中间的 `for x in readings`，把它读成“依次取出每个 x”。再看末尾的 `if x is not None`，决定哪些能留下。最后回到最左边那个 `x`，它就是原来放在 `append(...)` 里的内容。试着把最左边的 `x` 换成 `x * 2`，你应该得到 `[200, 0, 40]`。

第三种写法里，`if` 怎么跑到 `for` 前面去了？这回我们想让读数和原来的行号一一对应，不能删掉中间一行。`"缺测" if x is None else str(x)` 是一整项，读作“如果没有数值就写‘缺测’，否则把这个数转成文字”。**放在末尾的条件决定留不留这一行，前面的条件表达式决定这一行填什么。** 第 03 章要遮住未来的词元，还得保留每一列。到时我们也会把 `if` 写在 `for` 前面，只改这一格的值。

### 生成器为什么能在数据还没到齐时先交出一个结果？

想象左右两路每隔一会儿就发来一条记录。若要一直等到整场采集结束，才能把攒好的列表交出去，屏幕就迟迟显示不了第一条读数。Python 可以让你每得到一条就先交出一条，这种按需产生结果的对象叫**生成器**。

```python
readings = [100, None, 0, 20]
stream = (x for x in readings if x is not None)
print(next(stream))           # 100
print(next(stream))           # 0，跳过 None，保留零
print(list(stream))           # [20]，取完剩下的项
print(next(stream, "读完了"))  # 读完了

# 同样的逻辑，展开成带有 yield 的函数
def valid_counts(rows):
    for x in rows:
        if x is not None:
            yield x

print(list(valid_counts(readings)))  # [100, 0, 20]
print(sum(x for x in readings if x is not None))  # 120
```

把方括号换成圆括号，就从一次生成完整列表改成了按需取值。每次调用 `next`，生成器都从上次停下的地方继续。`yield` 把当前值交出来，同时记住循环进行到了哪里；如果把它换成 `return`，第一次给出 100 后函数就结束了。

试着把连续两次 `print(list(stream))` 放在一起。第二次得到的是空列表，因为这一个生成器已经读完。想再读一遍，就像上面那样重新调用 `valid_counts(readings)`，得到新的生成器。最后一行把生成器直接交给 `sum`，它自己会逐个取数并累加，所以不需要再套一层 `list`。0.5 节会用 `yield` 把一条条收到的消息交给调用方。

### 读源码时再查的八个小例子

**1 · 字典取值、集合差集和解包。** 第 04 章的工具要检查漏填和多填。`.get` 查不到键时默认得到 `None`。必填的目标角不能擅自用 0 补上，零度也可能是一个真实动作。两个星号会把原来的键值逐项放进新字典，嵌套对象仍可能共享。

```python
args = {"device": "stage_a", "force": True}
required = {"device", "target_deg"}
print(required - set(args))      # {'target_deg'}，缺少的键
print(set(args) - required)      # {'force'}，本例不接受的键
receipt = {**args, "accepted": False}
print(args.get("target_deg"), receipt["accepted"])  # None False
```

**2 · 类型注解与函数对象。** 看见函数名后面长长的一串符号，先试着把它们读成一句话。`prompt: str` 表示“这里希望收到一段文字”，`-> Dict[str, Any]` 表示“交回一份字典，键是字符串，值可以有多种类型”。这些注解就像插座旁的规格标签，普通 Python 函数不会自动替你检查插头。0.4 会看到怎样把标签真的用起来。

```python
from typing import Any, Dict

def make_step(prompt: str, max_steps: int = 5) -> Dict[str, Any]:
    return {"prompt": prompt, "max_steps": max_steps}

factory = make_step
print(factory("检查读数"))  # {'prompt': '检查读数', 'max_steps': 5}
```

有一个小细节值得多看一眼。`factory = make_step` 后面没有括号，所以赋给 `factory` 的是函数本身。直到下一行写出 `factory("检查读数")` 时才真正调用它。0.5 的重试程序就要用到这种写法，因为它需要自己决定何时再调用一次。

在 3.11+ 示例中，`Dict[str, Any]` 常写作 `dict[str, Any]`，`List[str]` 写作 `list[str]`，`Optional[str]` 写作 `str | None`。最后一项表示允许传入空值，参数能否省略则取决于它有没有默认值。

**3 · 实例和类方法。** 假设有两台仪器都要记下自己已经测了几次。你只要设计一种计数器，再按同一张图纸造出两台，就不必为每台仪器重写一遍代码。`class Tracker` 是图纸，`a` 和 `b` 是造出来的两台计数器，`self.steps` 表示“我自己已经走了几步”。如果昨晚的记录还在，类方法 `from_snapshot` 还能从字典恢复一台计数器。这里的 `cls` 指向类本身。

```python
class Tracker:
    def __init__(self, steps: int = 0):
        self.steps = steps

    @classmethod
    def from_snapshot(cls, snap: dict) -> "Tracker":
        return cls(steps=snap.get("steps", 0))

a = Tracker()
b = Tracker.from_snapshot({"steps": 3})
b.steps += 1
print(a.steps, b.steps)  # 0 4
```

**4 · 装饰器和数据类。** 如果一个类只是用来保存任务编号和事件列表，手写许多行 `self.xxx = xxx` 确实有些重复。写在类上方的 `@dataclass` 就可以根据字段替你生成初始化方法。这种给已有类或函数附加处理的写法叫装饰器。第 05 章会用 `@mcp.tool()` 把一个普通函数登记成可调用的工具。

再看一个容易忽略的细节。`default_factory=list` 传入的是函数，每次新建实例时都会调用一次，因此两台仪器各有各的记录本。若普通函数把默认参数写成 `events=[]`，多个调用可能在同一本记录上接着写。数据类会拒绝这种列表默认值。

```python
from dataclasses import dataclass, field
from typing import List

@dataclass
class AgentState:
    task_id: str
    events: List[str] = field(default_factory=list)

a, b = AgentState("A"), AgentState("B")
a.events.append("开始")
print(a.events, b.events)  # ['开始'] []
```

**5 · 读错误栈，处理已知错误。** `Traceback` 末行通常告诉你是什么错误，再向上找自己写的文件和行号。`raise` 抛出异常，`except` 只接住列出的类型，`finally` 在正常结束或异常退出这段代码时做清理。布尔值在 Python 中属于整数的子类，不能把 `True` 当成角度 1。

```python
import math

def parse_angle(raw) -> float:
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("角度必须是数字")
    if not 0 <= raw <= 360 or not math.isfinite(raw):
        raise ValueError("角度须在 0 到 360 度之间")
    return float(raw)

try:
    print(parse_angle(True))
except ValueError as exc:
    print("请修正输入", exc)
finally:
    print("这一次检查已结束")
```

**6 · 文件与上下文管理器。** `with` 将进入和退出时要做的事配成一对。下面先创建临时目录，用 `/` 连接目录和文件名，读取刚写入的内容，离开缩进块时清理临时目录。实验原始记录需要持久保存，不能放在这个临时目录里。

```python
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "note.txt"
    p.write_text("左路 100", encoding="utf-8")
    print(p.read_text(encoding="utf-8"))
print(p.exists())  # False
```

**7 · 字符与字节。** `str` 保存文本，`bytes` 是一串 0 到 255 的整数。UTF-8 编码中 ASCII 字符占 1 字节，许多常用汉字占 3 字节，也有字符占 4 字节。只收到一个字节时未必能读出一个字符。

```python
raw = "能".encode("utf-8")
print(list(raw))                       # [232, 131, 189]
print(len(raw), raw.decode("utf-8"))   # 3 能
```

**8 · 在 Python 和 JSON 之间往返。** JSON 是跨程序交换数据的文本格式。对象的键和字符串用双引号，布尔值是 `true` 和 `false`，空值是 `null`，最后一项后不允许多一个逗号。列表、数字等也可以作为顶层值，解析成功后仍要检查结构。`dumps` 输出字符串，`loads` 读回 Python 对象。

```python
import json
payload = json.dumps({"ok": True, "err": None}, ensure_ascii=False, allow_nan=False)
print(payload)                     # {"ok": true, "err": null}
print(json.loads(payload)["ok"])   # True
```

## 0.3 一封寄给大模型的信：Chat Completions 与 Responses 怎样延续对话？

到目前为止，我们一直在同一台电脑上调用函数。可如果要调用的大模型运行在一千公里以外的服务器上，程序该怎么把手头的实验记录交给它呢？

你可以把一次 HTTP 请求想象成寄一封挂号信。**客户端**是寄信的程序，**服务端**是收信并处理请求的程序。信封上的 `Host` 和路径决定寄给谁、交到哪个窗口，`Authorization` 用来表明身份，`Content-Type` 说明信里的内容采用什么格式。真正要让模型处理的那条记录，就写在信纸上，也就是请求体里。

双方事先约好怎么寄、能问什么、回信怎样表示成功或错误，这套约定叫**应用程序编程接口（API）**。下面这封信采用 HTTP 的 `POST` 方法发送，省略了与本例无关的传输细节。尖括号里是占位符，字段按 [DeepSeek 官方入门示例](https://api-docs.deepseek.com/)核对（2026-12-26）。

```text
POST /v1/chat/completions HTTP/1.1
Host: api.deepseek.com
Authorization: Bearer <YOUR_API_KEY>
Content-Type: application/json

{
  "model": "deepseek-flash",
  "messages": [
    {"role": "system", "content": "请按记录回答，缺测时说明原因。"},
    {"role": "user", "content": "左路计数 100，右路缺测。可以算差值吗？"}
  ]
}
```

在这个例子里，`system` 写应用的规则，`user` 写用户的问题。回信里模型的回答或工具请求记在 `assistant` 名下，程序执行工具的结果则以 `tool` 身份送回去。模型会把这些文本切成一小段一小段的 `token`（词元），第 02 章会从这里出发计算概率。

现在想象你收到第一封回信，上面写着“请补查右路”。你查完以后，只给对方寄了三个字“断线了”。如果收信人每天接到一万封信，又没有上封信的记录，它怎么知道你说的是哪一路、哪一次采集？这就是多轮调用首先要解决的**上下文续接**问题。

| 对比项 | Chat Completions | Responses |
|---|---|---|
| 典型路径 | `/v1/chat/completions` | `/v1/responses` |
| 发送与读取 | 提交 `messages`，从 `choices[0].message` 读取 | 提交 `input`，分类型读取 `output` 数组里的消息、推理项与工具调用 |
| 延续对话 | 常见做法是客户端把需要的历史放在下一次请求中 | 可用 `previous_response_id` 引用可访问的前次响应，也可自行维护历史，在无状态模式传回所需条目 |
| 工具回传 | `role="tool"` 带对应的 `tool_call_id` | `function_call_output` 带对应的 `call_id` |
| 如何选 | 兼容网关较常见，但支持的字段因服务而异 | OpenAI 的推理与工具组合优先查看此接口；DeepSeek 也提供 Responses 接口 |

这里有两个很容易混淆的编号。假设第一封回信的编号是 `resp_17`，其中“查通道 2”这项工具请求的编号是 `c7`。第二轮中，`previous_response_id="resp_17"` 表示“接着哪封信往下谈”，`call_id="c7"` 则表示“这份结果回答的是信里的哪件事”。一封回信可能同时要求查两个通道，所以两种编号不能互相替代。

Chat 模式通常把相关的来信、回信和工具结果一起寄回。Responses 模式若可以引用前次响应，就只需追加工具结果，并按需重新提供本轮指令。无论采用哪一种，查到的“连接中断”都只说明这次没能取得读数，依然无法推出右路计数是 0。

![第二轮请求如何使用客户端保存的对话或服务端的响应编号](../assets/diagrams/00a-api-json-rpc.svg)

传输层的请求和应用保存的状态要分开看。即使服务端替你保存上下文，历史仍可能计入输入用量。若每轮新增 100 个 token，且始终读全历史，前三轮新增部分的累计输入量就是 100 + 200 + 300。第 08 章会把它推到任意轮数。缓存能改变实际价格和延迟，不能据此推断账单一定按平方增长。

接口会更新。OpenAI 的 GPT-6.2 Sol 和 Astra 都不接受把推理强度设为 `none`。工具能力要按具体模型和端点确认，不能从“兼容”两字推断。可查 [OpenAI 推理指南](https://developers.openai.com/api/docs/guides/reasoning)、[对话状态](https://developers.openai.com/api/docs/guides/conversation-state/)与 [DeepSeek Responses 指南](https://api-docs.deepseek.com/guides/responses_api/)。

## 0.4 从接口说明书到自动检查：JSON Schema 与 Pydantic

我们已经能把消息寄来寄去了。接着考虑一个更棘手的问题。你让模型给模拟旋转台选一个角度，它回复“转到 22.5°”。人读起来毫无困难，程序却要弄清楚，究竟是哪一台？要转到 22.5 度，还是在当前角度上再加 22.5 度？能不能把带度数符号的文字直接交给只接收数字的函数？

第 04 章会专门讨论怎样设计工具。这里先给模型和执行程序一份共同的参数说明书，叫 **JSON Schema**。例如 `{"device":"stage_a","target_deg":22.5}` 表示模拟台 A 的绝对目标角度。对照下面这份说明，你能不能找出哪一行规定了单位，哪一行负责拒绝超出范围的数字？

```json
{
  "type": "object",
  "properties": {
    "device": {"type": "string", "enum": ["stage_a", "stage_b"]},
    "target_deg": {"type": "number", "minimum": 0, "maximum": 360, "description": "模拟台的绝对角度，单位为度"}
  },
  "required": ["device", "target_deg"],
  "additionalProperties": false
}
```

从外到内读。`type` 规定整个参数是对象，`properties` 逐个定义字段，`required` 指定哪几个不能缺。`additionalProperties: false` 拒绝多余字段。`enum` 列出设备名称，`minimum` 和 `maximum` 给出含端点的范围。`description` 是人和模型都可阅读的说明，它本身不执行检查。这里的范围只属于模拟例子，真实仪器另有自己的限制。

在 B 轨里，Pydantic 能从类导出 Schema，也能在本地执行校验。`Literal` 列出允许的值，`StrictFloat` 拒绝布尔值和数字字符串，`ge`、`le` 分别是“大于等于”和“小于等于”。运行下面的程序，预测四行里有几行可以通过。

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictFloat, ValidationError

class MoveStageArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device: Literal["stage_a", "stage_b"]
    target_deg: StrictFloat = Field(ge=0, le=360, description="绝对角度，单位为度")

schema = MoveStageArgs.model_json_schema()
for value in [22.5, True, "22.5", 420]:
    try:
        obj = MoveStageArgs.model_validate({"device": "stage_a", "target_deg": value})
        print("通过", obj.target_deg)
    except ValidationError as exc:
        print("拒绝", value, exc.errors()[0]["type"])

# 再试一组。角度仍然合法，只多传一个 force 字段。
import json

args = {"device": "stage_a", "target_deg": 22.5, "force": True}
print(json.dumps(args))  # JSON 文本里会写成 "force": true
try:
    MoveStageArgs.model_validate(args)
except ValidationError as exc:
    error = exc.errors()[0]
    print(error["loc"], error["type"])  # ('force',) extra_forbidden
```

前四次只有第一行通过。第五次把角度恢复成合法的 22.5，另加一个 `force` 字段。注意在 **Python 字典**里写的是大写开头的 `True`。如果把它写成 `true`，解释器会把它当成变量名，通常会先报 `NameError`，连校验函数都还没调用。0.2 的 `json.loads` 括号里是加了引号的 **JSON 文本**，那里才写小写 `true`。从打印结果可以看出，`json.dumps` 已经替我们完成了转换。

这一次 `extra="forbid"` 拒绝的是多出来的字段。即使把 `force` 改成 `False`，结果也一样。删掉这个字段后，参数才合格。至于调用者有没有权限、设备是否可用、本次操作还有多少预算，还要等执行程序进一步检查。

:::tip 为何同一份 Schema 在不同端点表现不同
[OpenAI 结构化输出规范](https://developers.openai.com/api/docs/guides/structured-outputs)列出了严格模式可用的关键字，包含多种数值与长度约束，微调模型另有限制。目标端点确实缺少某个关键字时，才考虑输出一份兼容版本，同时保留本地完整校验。在描述里写数字只是提示。配套代码见 [Pydantic 网关](../labs_ecosystem/03_pydantic_gateway.py)。
:::

## 0.5 网络通信的两个常见难题：限流重试与 SSE 中文断帧

### 先判断要不要再试

假设你通过网络读一条历史记录，发出请求却没有收到回答。重读通常是安全的。但如果刚刚发出的是“转动 1 度”，断线有可能发生在设备已执行、回执还没送到的时刻。再发一遍就可能转了 2 度。**先区分只读请求与有副作用的请求**，后者需要独立的操作编号、状态查询与对账，详见第 04 章。

| HTTP 状态码 | 常见含义 | 只读客户端的第一步 |
|---|---|---|
| `200 OK` | 收到了成功响应 | 继续查内容、状态和业务结果。成功返回也可能带着工具失败信息。 |
| `400 / 422` | 参数或格式不符合接口 | 看错误字段，更正输入，停止原样重试。 |
| `401 / 403` | 身份未通过或资源拒绝访问 | 检查凭据、项目和访问范围，日志中不要出现密钥。 |
| `429` | 达到调用速率或其他配额 | 区分短期限流与额度耗尽。前者遵守服务端等待提示，后者先暂停。 |
| `500 / 502 / 503 / 504` | 服务或网关异常 | 只在允许重试、总时间与尝试次数仍充足时重试。 |

### 为什么退避要加随机量

想象一下，十位同学同时挤到食堂唯一的取餐窗口，师傅说“都等半分钟再来”。半分钟后，窗口会清静下来吗？如果大家都守时，十个人又会同时挤回来。哪怕师傅把等候时间一次次翻倍，只要大家都按同一张时间表行动，下一次仍会撞在一起。

这种大量请求同时恢复的现象叫**惊群效应**。当服务端没有指定重试时刻时，[Full Jitter（全抖动）](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/) 给出了一种简单办法。把“都等半秒”改成“各自在 0 到半秒之间随机挑一个等待时间”，再随着失败次数增加逐渐放宽这个区间。

从第 0 次失败开始，上限为 $c_i=\min(c_{\max},0.5\times 2^i)$ 秒。`uniform(0, cap)` 从这个区间取样。下面用固定的随机种子和模拟等待演示，以便复查。`max_attempts=3` 包含第一次请求，因此最多只会等待两次。

```python
import random
import time

def retry_read(fn, max_attempts=3, max_delay=15.0, pause=time.sleep):
    if max_attempts < 1 or max_delay < 0:
        raise ValueError("次数至少为 1，等待上限不能为负")
    for i in range(max_attempts):
        try:
            return fn()
        except TimeoutError:
            if i + 1 == max_attempts:
                raise
            cap = min(max_delay, 0.5 * 2**i)
            pause(random.uniform(0, cap))

results = iter([None, None, 100])
def read_one():
    value = next(results)
    if value is None:
        raise TimeoutError("模拟超时")
    return value

random.seed(7)
print("最后读到", retry_read(read_one, pause=print))
```

还记得 0.2 里从生成器逐个取值的 `next` 吗？这里的 `iter` 给列表配了一个能记住当前位置的迭代器，第一次调用 `read_one` 读到 `None`，第二次仍然是 `None`，第三次终于读到 100。我们把 `print` 当函数传给 `pause`，所以能直接看到前两次本应等待的秒数。把第三个值也改成 `None`，程序又会在哪里停止？

若服务端明确返回 `Retry-After`，其值可为秒数或 HTTP 日期。服务端要求等 60 秒，自己只剩 15 秒预算时，应返回延期，不能把 60 截短成 15 继续请求。详见 [RFC 9110](https://datatracker.ietf.org/doc/html/rfc9110#section-10.2.3)。

### 中文可能分两次到达，一条消息也可能有多行

流式响应允许服务器边生成边发送。有些端点采用 **SSE（Server-Sent Events）**，用一行行文本组织事件，空行结束一次事件。同一事件的多个 `data:` 行要以换行符拼在一起。只有确定该事件承载的是 JSON 时才进行 JSON 解析。

想象你在电话里听同学报一串数字。对方念到一半停下来换口气，你会等他把数字报完，哪会每听到一次停顿就把手里的半个数拿去计算？TCP 保证按顺序传送字节，应用每次读到的一块（`chunk`）却可以在任何位置停下。

0.2 里“能”的三个字节是十进制的 232、131、189，写成十六进制就是 `E8 83 BD`。若第一次只收到 `E8`，解码器需要等到 `83 BD` 到齐才能认出“能”。接下来还有第二种等待。即便每个字已经认全了，读到 `data: {"a":` 时还只有半个 JSON 对象，要等下一行 `data: 1}` 和空行到齐才能解析。

![同一个增量解码器处理拆开的 UTF-8 字符，随机退避分散重试时刻](../assets/diagrams/00b-sse-utf8-jitter.svg)

回想 0.2 的 `valid_counts`，每遇到一条有效读数就 `yield` 一次。这里也按同样的办法写生成器，只是要等到一整条消息到齐才交出去。`decoder` 暂存还缺字节的字符，`buf` 暂存尚未收齐的事件。末尾的列表推导式每收到一条完整消息就调用一次 `json.loads`。

这个例子处理 LF 与 CRLF 换行的 `data` 事件。完整客户端还需处理单独的 CR、事件类型、重连与结束语义。

```python
import codecs
import json

def iter_sse_data(chunks):
    decoder = codecs.getincrementaldecoder("utf-8")()
    buf = ""
    for chunk in chunks:
        buf = (buf + decoder.decode(chunk, final=False)).replace("\r\n", "\n")
        while "\n\n" in buf:
            frame, buf = buf.split("\n\n", 1)
            lines = []
            for line in frame.split("\n"):
                if line == "data":
                    lines.append("")
                elif line.startswith("data:"):
                    value = line[5:]
                    lines.append(value[1:] if value.startswith(" ") else value)
            if lines:
                yield "\n".join(lines)
    buf += decoder.decode(b"", final=True)
    if buf.strip():
        raise ValueError("事件没有以空行结束，暂不发布结果")

chunks = [b'data: {"word":"\xe8', b'\x83\xbd",\r', b'\ndata: "n":1}\r\n\r\n']
print([json.loads(s) for s in iter_sse_data(chunks)])  # [{'word': '能', 'n': 1}]
```

试着去掉最后两个字节。虽然剩下的 JSON 可能已经闭合，但这条事件缺少结束标志，示例会明确报错。另一些服务会发送 `[DONE]`，它是约定的结束信号，需先识别它再决定是否按 JSON 解析。参见 [SSE 标准](https://html.spec.whatwg.org/multipage/server-sent-events.html)。

## 0.6 一位服务员怎样照顾三桌客人？从等待时间理解 asyncio

有位同学问：“我这段 Python 程序明明只用了一个线程，怎么可能同时照看四台仪器？”先把四台仪器换成餐厅里的几桌客人，你会发现自己早就熟悉这种做法。

:::intuition 服务员什么时候可以离开第一桌？
假设三桌客人分别点菜，每道菜要等五分钟。服务员要是站在第一桌旁，等菜端上来才去下一桌点单，三桌就要等约十五分钟。可他完全可以把第一张单递给后厨，记下桌号，转身去接第二张单。哪桌先做好，就先给哪桌上菜。后厨能同时做三道菜时，三桌总共只需等约五分钟。

节省下来的十分钟从哪里来？菜依然炒了五分钟，省下的是服务员本来只能站着等的时间。若厨房只有一口锅，锅上的工作还得排队。同样，四台独立仪器可以同时采集，共用一台设备的四次操作却未必能一起执行。
:::

在 `asyncio` 里，安排谁先继续工作的机制叫**事件循环**。`async def` 定义一个可以暂停、以后再接着运行的函数，调用它得到一个协程对象。`create_task` 相当于把点菜单交出去，`await` 表示“这里需要等结果了”。结果尚未准备好时，事件循环便有机会处理别的任务。`asyncio.run` 为整个脚本启动并收尾这套机制。

| 运行方式 | 合适的任务 | 需要注意 |
|---|---|---|
| 多进程 `multiprocessing` | 大量纯 Python 计算 | 各进程有自己的内存，传大数组需要考虑复制与序列化。 |
| 多线程 `threading` | 等待同步驱动或其他阻塞式输入输出 | 共享数据需要保护。常规 CPython 构建的全局解释器锁会限制纯 Python 的并行执行，另有自由线程构建。 |
| 协程 `asyncio` | 并发等待多个网络读数 | 同一事件循环里 `time.sleep` 会挡住其他任务。用 `await asyncio.sleep` 让出执行机会。 |

Python 3.9+ 可用 `await asyncio.to_thread(fn, ...)` 把阻塞式读操作移到线程中。取消等待它的协程，未必会让底层驱动停止，尤其不能把这一动作当成设备急停。

[[widget:async-loop-sim]]

### 跟踪一次实际调度

下面限制同时在读的通道最多为两个。`async with sem` 进入时占一个位置，离开时释放。`wait_for` 在获得位置后才开始给单次读取计时。星号把多个任务拆成单个参数交给 `gather`。运行前猜一猜，最后打印的第一项是最先完成的任务，还是最先提交的任务？

```python
import asyncio

async def poll_sensor(name, delay_s, sem, fail=False):
    async with sem:
        async def read():
            await asyncio.sleep(delay_s)
            if fail:
                raise ConnectionResetError("连接中断")
            return 100

        try:
            value = await asyncio.wait_for(read(), timeout=0.25)
            return {"sensor": name, "ok": True, "counts": value}
        except (asyncio.TimeoutError, ConnectionResetError) as exc:
            return {"sensor": name, "ok": False, "error": type(exc).__name__}

async def main():
    sem = asyncio.Semaphore(2)
    jobs = [("A", 0.05, False), ("B", 0.08, True),
            ("C", 0.40, False), ("D", 0.04, False)]
    tasks = [asyncio.create_task(poll_sensor(n, d, sem, f)) for n, d, f in jobs]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    for item in results:
        print(item)

asyncio.run(main())
```

这里有一行比较长的列表推导式，做的仍然是 0.2 的“逐个取出，再把结果放进列表”。只是这次每项都是一个三元组，`n, d, f` 分别接住通道名、等待秒数和是否模拟故障。如果你更喜欢熟悉的循环，可以把 `tasks = [...]` 那一行换成下面的写法。注意仍要放在 `main` 的缩进里面。

```text
    tasks = []
    for name, delay_s, fail in jobs:
        task = asyncio.create_task(poll_sensor(name, delay_s, sem, fail))
        tasks.append(task)
```

这里每次都先把任务登记好，等四个任务都登记完再一起等。若把 `await poll_sensor(...)` 直接写进这个循环，每次都等一个通道返回才开始下一个，服务员就又站在第一桌旁边了。

假设调度开销可以忽略，沿时间轴走一遍，你会发现最慢的通道并没有拖住最后一个出发的通道。

| 时刻 | 刚发生的事 | 正占用两个位置的是谁 |
|---|---|---|
| 0 秒 | A、B 同时开始，C、D 等待 | A、B |
| 0.05 秒 | A 完成，C 取得空位，此刻才开始计它的超时 | C、B |
| 0.08 秒 | B 断线，D 取得空位 | C、D |
| 0.12 秒 | D 成功取得读数 | 只剩 C |
| 0.30 秒 | C 等了 0.25 秒后超时 | 全部释放 |

这就有意思了。明明 D 比 C 先结束，为什么程序还是先打印 C？因为 `gather` 会等大家交卷，再按提交任务时的名单顺序返回 A、B、C、D。要是想谁先交卷就先看谁，可把 `main` 里从 `results =` 到 `print(item)` 的三行换成下面两行，注意它们仍在函数内部。

```text
    for done in asyncio.as_completed(tasks):
        print(await done)
```

这次预期看到 A、B、D、C。实际时刻还取决于系统负载。C 的总耗时也提醒我们，单次读取的超时只管开始读以后的那一段。若要求整组采集限时完成，外层截止时间还要算上排队。

### 同伴报错时，谁还会继续

假如 B 断线了，你还想不想保留 A、C、D 的读数？要是四路属于独立的实验，当然希望能拿到几路算几路。要是四路必须配成一组才有分析价值，继续等待可能只会浪费时间。去掉子任务内部对异常的处理以后，下面几种写法的差异就会显现出来。这里按 [Python 文档](https://docs.python.org/3/library/asyncio-task.html)中的普通异常语义讨论。

| 写法 | 一个任务抛出异常时 |
|---|---|
| `gather(..., return_exceptions=True)` | 等待同伴完成，把异常对象和正常结果一起返回，调用者要逐项检查。 |
| `gather(...)` | 默认把首个异常传给等待者，其余任务不会因此自动取消。若主程序随即结束，事件循环的收尾仍可能取消它们。 |
| `TaskGroup`，Python 3.11+ | 通常会取消未完成的同伴，等待清理后把错误成组抛出。若想保留独立读数，可在各任务内部处理预期的单路错误。 |

以下脚本要求 **Python 3.11+**。`except*` 处理异常组里的相应错误。比较两行输出，先解释哪一个任务还有结果，再考虑四个通道应不应该放进同一个失败即取消的组里。

```python
import asyncio

async def fast_error():
    raise ConnectionResetError("B")

async def slow_value():
    await asyncio.sleep(0.02)
    return 100

async def compare():
    rows = await asyncio.gather(fast_error(), slow_value(), return_exceptions=True)
    print(type(rows[0]).__name__, rows[1])  # ConnectionResetError 100
    try:
        async with asyncio.TaskGroup() as group:
            slow = group.create_task(slow_value())
            group.create_task(fast_error())
    except* ConnectionResetError:
        print("慢任务被取消", slow.cancelled())  # 通常为 True

asyncio.run(compare())
```

### 服务端要求等 60 秒，程序只剩 15 秒，怎么办？

B 轨安装的 `httpx` 提供模拟传输。下面第一次响应要求等待 60 秒，客户端最多愿等 15 秒，因此应立即把“延期”返回给上层，调用次数保持 1。把 60 改成 0，第二次就能读到 100。这里仅处理秒数格式，其余格式保留给调用方；生产中还要处理日期、网络错误和总截止时间。

```python
import asyncio
import random
import httpx

async def fetch(client, url, attempts=3, max_wait=15):
    for i in range(attempts):
        response = await client.get(url)
        if response.status_code not in (429, 500, 502, 503, 504):
            response.raise_for_status()
            return response.json()
        if i + 1 == attempts:
            response.raise_for_status()
        hint = response.headers.get("Retry-After")
        if hint is None:
            delay = random.uniform(0, min(max_wait, 0.5 * 2**i))
        elif hint.isascii() and hint.isdigit() and int(hint) <= max_wait:
            delay = int(hint)
        else:
            return {"deferred": True, "retry_after": hint}
        await asyncio.sleep(delay)

async def demo():
    calls = []
    def reply(request):
        calls.append(request.url)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "60"})
        return httpx.Response(200, json={"counts": 100})
    async with httpx.AsyncClient(transport=httpx.MockTransport(reply)) as client:
        print(await fetch(client, "https://instrument.invalid/reading"), len(calls))

asyncio.run(demo())
```

## 0.7 谁先回来都能对上号：JSON-RPC 2.0

如果你刚在奶茶店买了两杯饮料，店员喊“做好了”，你一定会问一句“几号？”刚才的 `as_completed` 也给我们留下了同样的问题。两台仪器一前一后返回数字 100，你怎么知道第一条是哪一路的？

[JSON-RPC 2.0](https://www.jsonrpc.org/specification) 把这张取餐小票写进了消息。`id` 是请求编号，`method` 说明要调用哪个远程方法，`params` 装着这个方法需要的参数。下面用自定义的只读方法演示，第 05 章再看 MCP 和 A2A 的 JSON-RPC 绑定各自增加了哪些规则。

请求 42 包含通道号 1。

```json
{"jsonrpc":"2.0","id":42,"method":"read_channel","params":{"channel":1}}
```

服务器成功处理时返回 `result`，协议层调用失败时改用 `error`。通知消息可以没有 `id`，此时不等回复。

```json
{"jsonrpc":"2.0","id":42,"result":{"counts":100}}
```

假如第二个请求的编号是 43，调用者忘了写通道号，可能先收到下面这份回复。错误码 `-32602` 表示传入的参数不符合方法要求。不要把这条错误当成通道 1 的读数，也不要用数字 0 代替它。

```json
{"jsonrpc":"2.0","id":43,"error":{"code":-32602,"message":"缺少 channel"}}
```

编号说明回复属于哪次请求。重试会不会重复执行一项物理动作，需要第 04 章的幂等保护另行保证。

## 0.8 动手实战：在 stage-02 里找出两个“应该发生”的错误

现在我们可以把前面分开练习的几件事合到一起了。如果你已经在第 01 章完成了 `stage-01`，回到根目录运行下面的命令。先别急着找绿色的通过标志，试着回答，四路采集有两路失败，为什么这次实验依然可能通过？

```bash
python labs/02_async_resilient_client.py --offline
```

这道题考查的是故障发生时程序怎样处理它。四个通道中，一个故意断线，一个故意超时。能识别这两个错误，又完整保留另外两路的数据，恰好说明异常隔离起了作用。再看被拆开的“智能体”三个字是否恢复，找出第二次请求的缓存用量。离线回放里的 token 和延迟只是示例记录，不能据此报告真实服务速度或命中率。

对照 [A 轨标准库实现](../labs/02_async_resilient_client.py)和 [B 轨 httpx 实现](../labs_ecosystem/02_httpx_async_client.py)，各找出负责限流、超时与错误处理的代码。尝试让一个慢通道变快，先预测成功数会怎么变，再用 0.6 的独立脚本检验，别修改课程的通过条件。

[[workbench:stage-02]]

## 思考练习

<details><summary>思考练习 1（并发）若去掉单路异常捕获，分别使用默认 gather、收集异常的 gather 和 TaskGroup，其他读数会怎样？只限制并发数能防止永久等待吗？</summary>

默认 `gather` 传播首个异常，拿不到整组返回值，但已完成的任务仍可经保存的任务对象读取。收集异常的写法等各项完成后按原顺序返回。`TaskGroup` 遇到普通未处理异常通常取消其他未完成任务并等待清理。若各路是独立采样，可把预期的读数错误就地转成结构化结果。若必须整组同时有效，任一路失败时停止整组可能更合适。

`Semaphore(2)` 只限制在途数。两个永不返回的任务占满位置后，后面的任务都要等。因此还需要单次读取超时、整组截止时间和取消后的资源清理。

</details>

<details><summary>思考练习 2（退避）10 个客户端同时收到限流。忽略网络耗时，第一次等待上限是 0.5 秒，每轮翻倍。前三次重试的时间分别是多少？</summary>

无随机量时，三次等待依次为 0.5、1、2 秒。相对起点的到达时刻为 0.5、1.5、3.5 秒，10 个客户端仍然同步。

全抖动时，三次等待分别在 0–0.5、0–1、0–2 秒内均匀取样。相对起点的累计到达范围是 0–0.5、0–1.5、0–3.5 秒。第二次起累计时间通常不再均匀分布。其期望依次为 0.25、0.75、1.75 秒。随机化有助于错峰，但不能保证不会再次限流。

</details>

<details><summary>思考练习 3（分帧）为什么长中文回答偶尔报 UnicodeDecodeError，按行读取又偶尔报 JSONDecodeError？写出正确的处理顺序。</summary>

一次读取可能只收到汉字的前几个字节。先用同一个 UTF-8 增量解码器跨块处理，再积累文本到完整的 SSE 事件边界。将同一事件里的多行 `data` 用换行符连接，识别结束标记后再按事件约定解析 JSON。一个网络块可能含多个事件，也可能只有半个字。把示例中所有字节切成每块一个字节，结果仍应相同。

</details>

:::summary 本章自查
- 不看笔记，能从项目根目录运行一次离线实验，解释零、缺测和异常的区别。
- 可以指明谁保存对话历史、谁执行参数校验、谁有权决定请求是否重试。
- 能沿着 A、B、C、D 的时间线解释“完成顺序”和“返回列表顺序”的差别。
:::

延伸阅读：[uv 安装指南](https://docs.astral.sh/uv/getting-started/installation/)、[Python 教程](https://docs.python.org/zh-cn/3/tutorial/)、[Pydantic v2](https://docs.pydantic.dev/latest/)、[HTTPX 模拟传输](https://www.python-httpx.org/advanced/transports/#mock-transports)。
