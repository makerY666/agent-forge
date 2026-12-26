---
title: 从第一条读数到模型接口与异步通信
part: 第一篇 · 入门：Python、智能体循环与模型原理
subtitle: Python Essentials, uv, Responses vs Chat Completions, Pydantic v2, SSE Framing, and Asyncio
intro: 右路读数为 0，和右路没有返回读数，程序能分清吗？先在本机重现一次报错，再让助手自己发现问题。
tldr_pain: 已经会写 if、for 和函数了，打开智能体源码，为什么连第一条读数是怎么传进去的都很难看明白？
tldr_idea: 先用十来行 Python 处理一份模拟记录，再沿着这份记录追下去。每多遇到一个实际问题，就引入一种解决它的工具。
tldr_gain: 不用配置 API 密钥就能跑通第一个闭环，能看懂工具的输入输出，并能查明一次缺测究竟出在参数、传输还是等待环节。
lab: true
workbench: true
---

实验室提供了一个函数 `read_counts()`，每秒返回一次左右两路的计数。左路 `left` 是 100，右路 `right` 没有返回。能说左边比右边多了 100 吗？

想想地铁站的两台计数器。右侧显示 0，说明这一秒无人通过。右侧屏幕没有亮，可能只是断电了。若程序用 `row.get("right", 0)` 读取数据，两种情况都会得到 0。接下来就算换一个更强的模型，它也无从判断屏幕上原来有没有数字。

**这个区别贯穿整本书。** 你会逐步接手[双站实验助手](../station.html)。第一站只要用字典保存读数，最后要让程序在断线、报警和记录撤回后，依然能说清哪份报告值得信任。会写函数、循环、列表和字典就可以开始。矩阵、求导与统计会在第一次用到时补上。

:::tip 初读先抓住一条主线
先做 0.1 的离线实验，再运行 0.2 开头的 `reading.py`，就可以带着“为什么一次测试失败了，最后却显示通过”这个问题去读[第 01 章](01-what-is-agent.html)。

第 01 章先手写最小循环，读完 02–03 章再从 [0.3](#model-io) 接着做。到那时你会知道，模型交回来的一串字节可能是普通回答、工具请求，甚至只是半句话。后半章会教你区分它们，用实验 02 检查网络中断和超时。源码里遇到 `@dataclass` 或 `with`，可随时回到 0.2 查例子。
:::

## 0.1 找到项目，开始第一次离线运行

### 从下载到看到第一条测试结果

如果只想先看一次演示，可直接打开[第 01 章的实验台](01-what-is-agent.html#stage-01)，选择离线回放。网页展示的是预先记录的过程。下面几步会在你的电脑上真正执行 Python，便于修改和复测。

1. 打开[课程仓库](https://github.com/makerY666/agent-forge)，选择 **Code → Download ZIP**。解压到自己能找到的地方。一直点开到能**同时**看见 `index.html`、`server.py`、`labs` 和 `README.md` 的那层。这一层就叫项目根目录。可以先双击 `index.html` 离线阅读。
2. Windows 在这个文件夹空白处右击，选择“在终端中打开”。macOS 或 Linux 打开终端后输入 `cd `，留一个空格，拖入该文件夹再回车。终端是运行命令的窗口，如果看到 `>>>`，那是 Python 的交互环境，先输入 `exit()` 返回终端。

### 全书共用一个 Python 环境

**标准库和 SDK 都用 Python 3.11 或更高版本。** 项目根目录里只要一份 `.venv`。这是这门课的 Python 解释器和依赖目录。新建环境只做一次，以后每次新开终端，在项目根目录重新激活它。先学标准库不用安装第三方包。

**先检查版本。** 根据操作系统运行一条命令。已激活本项目环境的读者，用 `python --version` 核对后就可以跳到下面的运行步骤。

```powershell Windows
py -3 --version
```

```bash macOS 或 Linux
python3 --version
```

**确认版本至少为 3.11 再创建环境。** 在同一个终端里执行对应的命令。如果项目里已有可用的 `.venv`，跳过创建，直接激活。

```powershell Windows
py -3 -m venv .venv
```

```bash macOS 或 Linux
python3 -m venv .venv
```

如果 Windows 没有 `py`，但执行 `python --version` 确认版本至少为 3.11，可以用 `python -m venv .venv`。若版本过低或没有 Python，从 [Python 官网](https://www.python.org/downloads/)安装受支持的版本。使用 Linux 发行版时，按系统提示补齐对应的 venv 组件。

**进入同一个环境。** 按使用的终端选一行即可。激活只是让这扇终端窗口优先使用项目里的解释器。

| 终端 | 每次打开后执行 |
|---|---|
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| Windows 命令提示符 | `.venv\Scripts\activate.bat` |
| macOS 或 Linux 的 bash、zsh | `source .venv/bin/activate` |

如果 PowerShell 提示脚本不能运行，可以在本目录打开“命令提示符”使用第二行。也可以不激活，直接用 `.\.venv\Scripts\python.exe` 或 `.venv/bin/python` 代替下文的 `python`。在编辑器里将解释器选择为同一个文件。参见 [Python 虚拟环境说明](https://docs.python.org/3/library/venv.html)。

现在运行下列三行。`python -c` 后面是直接交给解释器的一小段代码。看 `sys.executable` 指向的文件是否在当前项目的 `.venv` 中，再确认当前目录与实验脚本。

```bash
python --version
python -c "import sys, pathlib; print(sys.executable); print(pathlib.Path.cwd()); print(pathlib.Path('labs/01_minimal_agent_loop.py').is_file())"
python labs/01_minimal_agent_loop.py --offline
```

中间那条命令的最后一行应是 `True`，表示 Python 找到了文件。最后一条命令用的是第一个标准库示例，选项 `--offline` 让它按固定顺序提出动作。程序会在本地实际运行两份函数的测试。

看到 `[Stage 01 PASS]` 时，留意 `versions_committed` 为 2、`verify_status` 为 `passed`、`status` 为 `DELIVERED`。一共提交了两版，最后一版通过了测试。第 01 章会带你查出第一版错在哪里。

| 屏幕上看到什么 | 先怎样检查 | 什么时候算修好 |
|---|---|---|
| 版本低于 3.11，或解释器指向其他目录 | 在项目根目录重新激活 `.venv`，编辑器里也选同一解释器。 | `python --version` 至少为 3.11，路径指向本项目 `.venv`。 |
| `False` 或 `can't open file` | 检查是否在压缩包里，或多套了一层文件夹。重新从有 `server.py` 的目录打开终端。 | 文件检查返回 `True`。 |
| `SyntaxError` 且指向命令里的 `labs/` | 检查是否把终端命令粘进了 `>>>` 或 `.py` 文件。 | 在终端分行执行，不复制提示符。 |
| `ModuleNotFoundError` | 先看缺哪个模块。`agent_builder` 在本仓库的 `labs` 下，保留目录结构。若缺 `pydantic`、`httpx` 等第三方包，按下方 SDK 步骤给当前环境补装依赖。 | 用对应解释器重新运行，能找到模块。 |

已安装 Git 的读者也可以在想存放项目的目录执行下面两行，取代下载解压步骤。两种取代码的方法选一种即可。

```bash
git clone https://github.com/makerY666/agent-forge.git
cd agent-forge
```

:::optional 第二遍 · 安装 SDK、打开实验台与配置模型
### 在原环境里增加 SDK 依赖

实验 01 也记作 S01。先在 0.2 用字典检查一条记录，再到第 01 章写出最小循环。等需要检查多个接口、处理错误或等待审批，再给同一个项目接入开发工具包（SDK）。读完实验原理，只需补上新机制，不必再写一遍原来的循环。

- **先跑通最小程序。** 基础实验、工具循环和双站采集都可以用标准库完成。运行 `python server.py`，保留窗口，打开[本地实验台](http://127.0.0.1:3000/)。结束按 Ctrl+C。
- **再解决工程问题。** 当字段变多、人工判断容易漏项时，在 0.4 用 Pydantic 保持参数表和验证逻辑一致，接着在第 05 章把工具交给另一个进程调用。按 [uv 官方说明](https://docs.astral.sh/uv/getting-started/installation/)安装依赖管理工具。在已经激活的同一个 `.venv` 中运行下列命令。`pyproject.toml` 声明依赖，`uv.lock` 固定版本。初次安装可能需要网络。

如果终端提示找不到 `uv`，先重新打开终端并激活原来的环境。仍找不到时，确认 `python` 指向项目里的解释器，再用 `python -m pip install uv` 将工具装到这里。若同时提示 `No module named pip`，在已激活的项目环境里运行 `python -m ensurepip --upgrade`，再重试安装命令。无需重新创建环境。[Python 的 ensurepip](https://docs.python.org/3.11/library/ensurepip.html)和 [uv 的安装方式](https://docs.astral.sh/uv/getting-started/installation/)

先核对打印的路径。若它不指向项目的 `.venv`，先重新激活，别把依赖装进别的环境。`uv sync --locked --active --inexact` 依据锁文件给当前项目环境补齐依赖，保留无关的额外包。安装前后的解释器路径应相同。之后每个阶段都仍用 `python` 启动。

```bash
uv --version
python -c "import sys; print(sys.executable)"
```

看到正确路径后再运行下面三行。

```bash
uv sync --locked --active --inexact
python -c "import sys; print(sys.executable)"
python -c "import pydantic, httpx; print(pydantic.__version__)"
```

最后一行能打印出 Pydantic 的版本，就回到 [0.4 的参数检查](#schema)试用它。想核对安装结果，还可以在根目录运行 `python -m pytest -q`。这会运行全书的测试。遇到失败时先记下测试名、错误类型、期望值和实际值，暂时不要改动测试的期望值。

:::warning 联网实验留到你了解每次调用的内容之后
联机会把请求发送给指定服务商，可能计费。先用离线示例，不要上传真实实验记录或他人资料。需要联网时先检查提供方、端点、模型、可用额度与工具权限，**只用一个提供方的凭据**，不要把密钥发送到陌生地址。模型返回的 Python 文本不能直接在个人电脑上执行。第一个实验只允许从本地预置的函数中选取候选。

密钥可以由受信的密钥管理器注入当前终端环境，如 `DEEPSEEK_API_KEY` 或 `OPENAI_API_KEY`。环境变量可能被子进程继承，不要打印、截图或写入源码。`.gitignore` 可忽略 `.env`、`*.key`、`.venv/` 和临时数据，但不会收回已经提交过的密钥。日志仅记录脱敏后的模型、耗时、输入和缓存用量、错误码。
:::

如果已由受信工具注入凭据，可用以下命令**只看变量是否存在**。不要把密钥值粘进这段代码。课程客户端同时读到两种凭据时优先选用 OpenAI。仅在确认费用和目标服务后，再用单个脚本的 `--live` 参数显式联网。整套联网运行会产生多次请求，首课无需尝试。

```bash
python -c "import os; print({k: bool(os.getenv(k)) for k in ['OPENAI_API_KEY','DEEPSEEK_API_KEY']})"
```

:::endoptional

## 0.2 第一份读数与八种常见 Python 写法

### 先试一试，一行 `if` 怎样改变实验结论？

先看一条通道。我们把它每次传回的数放在名为 `counts` 的字段里，连续交给程序三份记录，依次填入 100、0，再故意漏填一次。你能不能只看输出，认出哪一份记录需要补查？

在项目根目录新建 UTF-8 文本文件 `reading.py`，确认文件名没有多出 `.txt`，粘贴下面的代码。用终端在该目录执行 `python reading.py`。后面的完整 Python 示例也可以各存成一个新文件。用到第三方包时，先按 0.1 的 SDK 步骤在当前环境补齐依赖，仍运行 `python 文件名.py`。

```python 可单独运行 · reading.py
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

### 读懂第一条报错，再修好它

在 `reading.py` 的 `inspect_row` 里，把 `counts = row.get("counts")` 暂时改成 `counts = row["counts"]`。运行到第三行数据时，会出现 `KeyError: 'counts'`。

1. **先读报错的最后一行。** `KeyError` 表示按键查字典时没找到，后面是缺少的键名。
2. **往上找自己的文件和行号。** 找到包含 `row["counts"]` 的那行，在它上面加一行同样缩进的 `print("收到", row)`。第三次输出的空字典解释了报错。若用编辑器调试，也可以在这一行左侧设断点，运行到这里查看 `row`。
3. **修复后留下检查。** 恢复 `row.get("counts")`，去掉调试打印。在文件末尾顶格补下面两行。正常运行时断言不输出文字。若把判断又改成 `if not counts`，第二行会替你抓到回归。

```python 接在 reading.py 末尾
assert inspect_row({}).startswith("缺测")
assert inspect_row({"counts": 0}).startswith("有效")
```

:::example 第一次提交代码
打开 [双站实验助手第一站](../station.html#step-1)。主项目始终改 `station/student.py`。今天先把“同号同值去重，同号异值暂停”写出来，读完第 01 章再补齐所有字段。

想单练一帧数据，去[编程手册任务 01](../practicum.html#task-1)写 `practicum/student.py` 中的 `quality`。它多了一个 `saturated` 字段。即使数码屏上写着 999，如果已经饱和，真实值可能更高。报警和缺测同时出现时，先暂停，再查缺项。
:::

**第一遍可以在此停下。** 保存 `reading.py`，前往[第 01 章](01-what-is-agent.html)。等需要看懂项目代码，再从下面的列表推导式继续。

### 从一条记录到一批记录，怎样把熟悉的 for 循环读成一行？

假设我们已经检查过输入，留下三个整数和一个缺测标记。现在要把有效读数收集起来。先想想你自己会怎么写，然后试试下面三种写法。

```python 可单独运行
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

```python 可单独运行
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

```python 可单独运行
args = {"device": "stage_a", "force": True}
required = {"device", "target_deg"}
print(required - set(args))      # {'target_deg'}，缺少的键
print(set(args) - required)      # {'force'}，本例不接受的键
receipt = {**args, "accepted": False}
print(args.get("target_deg"), receipt["accepted"])  # None False
```

**2 · 类型注解与函数对象。** 看见函数名后面长长的一串符号，先试着把它们读成一句话。`prompt: str` 表示“这里希望收到一段文字”，`-> Dict[str, Any]` 表示“交回一份字典，键是字符串，值可以有多种类型”。这些注解就像插座旁的规格标签，普通 Python 函数不会自动替你检查插头。0.4 会看到怎样把标签真的用起来。

```python 可单独运行
from typing import Any, Dict

def make_step(prompt: str, max_steps: int = 5) -> Dict[str, Any]:
    return {"prompt": prompt, "max_steps": max_steps}

factory = make_step
print(factory("检查读数"))  # {'prompt': '检查读数', 'max_steps': 5}
```

有一个小细节值得多看一眼。`factory = make_step` 后面没有括号，所以赋给 `factory` 的是函数本身。直到下一行写出 `factory("检查读数")` 时才真正调用它。0.5 的重试程序就要用到这种写法，因为它需要自己决定何时再调用一次。

在本书示例里，`Dict[str, Any]` 常写作 `dict[str, Any]`，`List[str]` 写作 `list[str]`，`Optional[str]` 写作 `str | None`。最后一项表示允许传入空值，参数能否省略则取决于它有没有默认值。

**3 · 实例和类方法。** 假设有两台仪器都要记下自己已经测了几次。你只要设计一种计数器，再按同一张图纸造出两台，就不必为每台仪器重写一遍代码。`class Tracker` 是图纸，`a` 和 `b` 是造出来的两台计数器，`self.steps` 表示“我自己已经走了几步”。如果昨晚的记录还在，类方法 `from_snapshot` 还能从字典恢复一台计数器。这里的 `cls` 指向类本身。

```python 可单独运行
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

```python 可单独运行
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

```python 可单独运行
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

```python 可单独运行
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "note.txt"
    p.write_text("左路 100", encoding="utf-8")
    print(p.read_text(encoding="utf-8"))
print(p.exists())  # False
```

**7 · 字符与字节。** `str` 保存文本，`bytes` 是一串 0 到 255 的整数。UTF-8 编码中 ASCII 字符占 1 字节，许多常用汉字占 3 字节，也有字符占 4 字节。只收到一个字节时未必能读出一个字符。

```python 可单独运行
raw = "能".encode("utf-8")
print(list(raw))                       # [232, 131, 189]
print(len(raw), raw.decode("utf-8"))   # 3 能
```

**8 · 在 Python 和 JSON 之间往返。** JSON 是跨程序交换数据的文本格式。对象的键和字符串用双引号，布尔值是 `true` 和 `false`，空值是 `null`，最后一项后不允许多一个逗号。列表、数字等也可以作为顶层值，解析成功后仍要检查结构。`dumps` 输出字符串，`loads` 读回 Python 对象。

```python 可单独运行
import json
payload = json.dumps({"ok": True, "err": None}, ensure_ascii=False, allow_nan=False)
print(payload)                     # {"ok": true, "err": null}
print(json.loads(payload)["ok"])   # True
```

## 0.3 一封寄给大模型的信：Chat Completions 与 Responses 怎样延续对话？

到目前为止，我们一直在同一台电脑上调用函数。可如果要调用的大模型运行在一千公里以外的服务器上，程序该怎么把手头的实验记录交给它呢？

你可以把一次 HTTP 请求想象成寄一封挂号信。**客户端**是寄信的程序，**服务端**是收信并处理请求的程序。信封上的 `Host` 和路径决定寄给谁、交到哪个窗口，`Authorization` 用来表明身份，`Content-Type` 说明信里的内容采用什么格式。真正要让模型处理的那条记录，就写在信纸上，也就是请求体里。

双方事先约好怎么寄、能问什么、回执怎样表示成功或错误，这套约定叫**应用程序编程接口（API）**。下面这封信采用 HTTP 的 `POST` 方法发送，省略了与本例无关的传输细节。尖括号里是占位符，字段按 [DeepSeek 官方入门示例](https://api-docs.deepseek.com/)核对（2026-12-26）。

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

在这个例子里，`system` 写应用的规则，`user` 写用户的问题。响应里模型的回答或工具请求记在 `assistant` 名下，程序执行工具的结果则以 `tool` 身份送回去。模型会把这些文本切成一小段一小段的 词元（`token`），第 02 章会从这里出发计算概率。

现在想象你收到第一份响应，上面写着“请补查右路”。你查完以后，只给对方寄了三个字“断线了”。如果收信人每天接到一万封信，又没有上封信的记录，它怎么知道你说的是哪一路、哪一次采集？这就是多轮调用首先要解决的**上下文续接**问题。

| 对比项 | Chat Completions | Responses |
|---|---|---|
| 典型路径 | `/v1/chat/completions` | `/v1/responses` |
| 发送与读取 | 提交 `messages`，从 `choices[0].message` 读取 | 提交 `input`，分类型读取 `output` 数组里的消息、推理项与工具调用 |
| 延续对话 | 常见做法是客户端把需要的历史放在下一次请求中 | OpenAI 支持用 `previous_response_id` 引用可访问的前次响应，也可自行维护历史，在无状态模式传回所需条目 |
| 工具回传 | `role="tool"` 带对应的 `tool_call_id` | `function_call_output` 带对应的 `call_id` |
| 如何选 | 兼容网关较常见，但支持的字段因服务而异 | OpenAI 的推理与工具组合优先查看此接口；DeepSeek 也提供 Responses 接口 |

这里有两个很容易混淆的编号。假设第一份响应的编号是 `resp_17`，其中“查通道 2”这项工具请求的编号是 `c7`。第二轮中，`previous_response_id="resp_17"` 表示“接着哪封信往下谈”，`call_id="c7"` 则表示“这份结果回答的是信里的哪件事”。一份响应可能同时要求查两个通道，所以两种编号不能互相替代。

Chat 模式通常把相关的用户请求、模型响应和工具结果一起寄回。Responses 模式若可以引用前次响应，就只需追加工具结果，并按需重新提供本轮指令。无论采用哪一种，查到的“连接中断”都只说明这次没能取得读数，依然无法推出右路计数是 0。

![第二轮请求如何使用客户端保存的对话或服务端的响应编号](../assets/diagrams/00a-api-json-rpc.svg)

传输层的请求和应用保存的状态要分开看。即使服务端替你保存上下文，历史仍可能计入输入用量。若每轮新增 100 个词元，且始终读全历史，前三轮新增部分的累计输入量就是 100 + 200 + 300。第 08 章会把它推到任意轮数。缓存能改变实际价格和延迟，不能据此推断账单一定按平方增长。

把工具改接另一家服务时，哪些字段还可以原样发送？

- [OpenAI Responses](https://developers.openai.com/api/docs/guides/conversation-state/) 可引用服务端保存的响应。自己维护历史时，将返回的 `output` 按原顺序放回去，再追加工具结果。GPT-6.2 Sol 和 Astra 都不接受推理强度 `none`。[模型与推理参数](https://developers.openai.com/api/docs/guides/reasoning)
- [DeepSeek Responses](https://api-docs.deepseek.com/guides/responses_api/) 是无状态接口，不支持 `previous_response_id`、`store` 或 `include`。客户端需要保留上下文。要关闭思考，使用 `reasoning` 下的 `effort` 值 `"none"`。这与本课在 DeepSeek Chat 请求中使用 `thinking={"type":"disabled"}` 的写法不同。

## 0.4 从接口说明书到自动检查：JSON Schema 与 Pydantic

你让模型给模拟旋转台选一个角度，它回复“转到 22.5°”。这句话缺了设备名。还要核对两个细节。要转到 22.5 度，还是在当前角度上再加 22.5 度？能不能把带度数符号的文字直接交给只接收数字的函数？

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

手写一张参数表，再写一份判断逻辑，改上限时容易只改一处。现在按[安装步骤](#sdk)补齐依赖，用 Pydantic 从同一个类生成 Schema 并在本机检查。`Literal` 列出允许的值，`StrictFloat` 拒绝布尔值和数字字符串，`ge`、`le` 分别是“大于等于”和“小于等于”。运行下面的程序，预测四行里有几行可以通过。

```python SDK · Pydantic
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

**把刚才的参数检查接回第一个智能体。** 去做 [1.6 的三次反馈实验](01-what-is-agent.html#feedback)。同一个任务，分别让第一版出错、第一版通过、验证服务超时。找出三次实验的第一个不同决策，再回来查一下超时后该怎么办。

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

同为 429，请先看服务给出的错误类型和错误码。例如 `insufficient_quota`、`credit_balance_exhausted` 表示用量或余额问题。改成多等一秒并不能恢复额度。实验 02 的两个客户端都会暂停这类请求，仅返回原因，不把服务端原始错误正文写进日志。[OpenAI 错误码与处理建议](https://developers.openai.com/api/docs/guides/error-codes)

### 为什么退避要加随机量

想象一下，十位同学同时挤到食堂唯一的取餐窗口，师傅说“都等半分钟再来”。半分钟后，窗口会清静下来吗？如果大家都守时，十个人又会同时挤回来。哪怕师傅把等候时间一次次翻倍，只要大家都按同一张时间表行动，下一次仍会撞在一起。

这种大量请求同时恢复的现象叫**惊群效应**。当服务端没有指定重试时刻时，[Full Jitter（全抖动）](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/) 给出了一种简单办法。把“都等半秒”改成“各自在 0 到半秒之间随机挑一个等待时间”，再随着失败次数增加逐渐放宽这个区间。

从第 0 次失败开始，上限为 $c_i=\min(c_{\max},0.5\times 2^i)$ 秒。`uniform(0, cap)` 从这个区间取样。下面用固定的随机种子和模拟等待演示，以便复查。`max_attempts=3` 包含第一次请求，因此最多只会等待两次。

```python 可单独运行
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

```python 可单独运行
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

**一条帧收全了，回答也完成了吗？** 假设收到了“通道 1 的功率是 0.9”，最后还有 `[DONE]`。若结束原因是 `aborted`，后面本来可能还有两位数。实验 02 的标准库客户端和离线回放对纯文本 Chat 都要求先看到 `finish_reason="stop"`，再等结束标记。`aborted`、`insufficient_system_resource`、长度截断或未知原因都不采用部分结果。工具请求则要看 `tool_calls` 和完整的参数。看 [DeepSeek 的结束原因和用量字段](https://api-docs.deepseek.com/api/create-chat-completion/)。

改用 `AsyncOpenAI` 后，SDK 已在内部消费 `[DONE]`。应用层的 `read_text_stream` 可以检查 `stop`，但仅凭迭代结束无法判断底层究竟收到了结束标记，还是连接直接关闭。需要验证原始帧时，应在传输层另做测试。[本课使用的 SDK 流解析](https://github.com/openai/openai-python/blob/v3.76.1/src/openai/_streaming.py)

Responses 事件另有名称。课程客户端收到 `response.completed` 后仍会核对完整响应的状态。`phase="commentary"` 表示中途进度，例如“正在核对 0.982”。把它保留在历史里，提取最终报告时跳过它。第 04 章会用原始回执检查报告中的数字。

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

可以用 `await asyncio.to_thread(fn, ...)` 把阻塞式读操作移到线程中。取消等待它的协程，未必会让底层驱动停止，尤其不能把这一动作当成设备急停。

[[widget:async-loop-sim]]

### 跟踪一次实际调度

下面限制同时在读的通道最多为两个。`async with sem` 进入时占一个位置，离开时释放。`wait_for` 在获得位置后才开始给单次读取计时。星号把多个任务拆成单个参数交给 `gather`。运行前猜一猜，最后打印的第一项是最先完成的任务，还是最先提交的任务？

```python 可单独运行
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

D 比 C 先结束，程序为什么先打印 C？因为 `gather` 会等大家交卷，再按提交任务时的名单顺序返回 A、B、C、D。要是想谁先交卷就先看谁，可把 `main` 里从 `results =` 到 `print(item)` 的三行换成下面两行，注意它们仍在函数内部。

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
| `TaskGroup` | 通常会取消未完成的同伴，等待清理后把错误成组抛出。若想保留独立读数，可在各任务内部处理预期的单路错误。 |

`except*` 处理异常组里的相应错误。比较两行输出，先解释哪一个任务还有结果，再考虑四个通道应不应该放进同一个失败即取消的组里。

```python 可单独运行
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

手写了重试规则，怎么确认遇到 429 时真的没多发一次请求？用 `httpx` 的模拟传输统计调用次数。下面第一次响应要求等待 60 秒，客户端最多愿等 15 秒，因此应立即把“延期”返回给上层，调用次数保持 1。把 60 改成 0，第二次就能读到 100。这里的模拟 429 只表示临时限流，只处理秒数格式，其余情况保留给调用方；生产中还要处理日期、网络错误和总截止时间。

```python SDK · httpx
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

刚才的 `as_completed` 按完成顺序交回结果。两台仪器一前一后返回数字 100，你怎么知道第一条是哪一路的？

[JSON-RPC 2.0](https://www.jsonrpc.org/specification) 把这张取餐小票写进了消息。`id` 是请求编号，`method` 说明要调用哪个远程方法，`params` 装着这个方法需要的参数。下面用自定义的只读方法演示，第 05 章再看 MCP 和 A2A 的 JSON-RPC 绑定各自增加了哪些规则。

请求 42 包含通道号 1。

```json
{"jsonrpc":"2.0","id":42,"method":"read_channel","params":{"channel":1}}
```

服务器成功处理时返回 `result`，协议层调用失败时改用 `error`。[通知消息](https://www.jsonrpc.org/specification#notification)必须省略 `id`，服务端不得返回 JSON-RPC 响应。写成 `"id":null` 仍是带编号字段的请求，不是通知。

```json
{"jsonrpc":"2.0","id":42,"result":{"counts":100}}
```

假如第二个请求的编号是 43，调用者忘了写通道号，可能先收到下面这份回复。错误码 `-32602` 表示传入的参数不符合方法要求。不要把这条错误当成通道 1 的读数，也不要用数字 0 代替它。

```json
{"jsonrpc":"2.0","id":43,"error":{"code":-32602,"message":"缺少 channel"}}
```

编号说明回复属于哪次请求。重试会不会重复执行一项物理动作，需要第 04 章的幂等保护另行保证。

## 0.8 动手实战：在 stage-02 里找出两个“应该发生”的错误

现在我们可以把前面分开练习的几件事合到一起了。如果你已经在第 01 章完成了 `stage-01`，回到根目录运行下面的命令。运行前先预测，四路采集有两路失败，为什么这次实验依然可能通过？

```bash
python labs/02_async_resilient_client.py --offline
```

这道题考查的是故障发生时程序怎样处理它。四个通道中，一个故意断线，一个故意超时。能识别这两个错误，又完整保留另外两路的数据，恰好说明异常隔离起了作用。再看被拆开的“智能体”三个字是否恢复，比较第二、三次请求的 `cache_hit_r2` 与 `cache_hit_r3`。三次使用同一段固定规则，仅替换末尾的问题。离线回放里的词元数和延迟只是示例记录，不能据此报告真实服务速度或命中率。

从[分帧实验](../labs/02_async_resilient_client.py)找出保留半个汉字的位置，再到 [httpx 故障注入](../labs_ecosystem/02_httpx_async_client.py)看 429 后请求了几次。尝试让一个慢通道变快，先预测成功数会怎么变，再用 0.6 的独立脚本检验，别修改课程的通过条件。

[[workbench:stage-02]]

## 思考练习

<details><summary>思考练习 1 · 同一组并发任务中，A 已完成，B 刚报错，C 还在等待。去掉单路异常捕获，默认 gather、收集异常的 gather 和 TaskGroup 分别怎样处理 C？如果主程序也退出呢？</summary>

默认 `gather` 传播首个异常，拿不到整组返回值，但已完成的任务仍可经保存的任务对象读取。收集异常的写法等各项完成后按原顺序返回。`TaskGroup` 遇到普通未处理异常通常取消其他未完成任务并等待清理。若各路是独立采样，可把预期的读数错误就地转成结构化结果。若必须整组同时有效，任一路失败时停止整组可能更合适。

`Semaphore(2)` 只限制在途数。两个永不返回的任务占满位置后，后面的任务都要等。因此还需要单次读取超时、整组截止时间和取消后的资源清理。

请让主程序捕获 B 的错误并留在事件循环中等待 C，再试一次直接退出。默认 `gather` 传播异常后，C 仍可运行。若异常一路传到 `asyncio.run` 并导致主程序退出，清理阶段也会取消未完成任务。只看最后一行日志分不清两种原因。

</details>

<details><summary>思考练习 2 · 10 个客户端同时被限流，服务未指定等待时长。三次等待的上限依次为 0.5、1、2 秒。若每次都等到上限，三轮重试何时到达？改用全抖动，期望到达时刻各是多少？忽略网络耗时。</summary>

每轮都等到上限，客户端会一起在第 0.5、1.5、3.5 秒到达。全抖动让每个客户端独立地在 0 至上限之间均匀抽一个时长，三次等待分别平均 0.25、0.5、1 秒。累加得到期望时刻 0.25、0.75、1.75 秒。

第一轮的到达时刻均匀分布，第二轮要把两次等待相加，通常已不均匀。若服务另要求至少等待 30 秒，就不能用上面的办法在半秒内重试。

</details>

<details><summary>思考练习 3 · 一条事件的第一行是 `data: {"word":"能",`，第二行是 `data: "n":1}`，随后才有空行。第一块字节恰好断在“能”的中间。指出两次不能提前解析的时机，写出最终对象。</summary>

第一块只收到汉字的部分字节，同一个 UTF-8 增量解码器应保留它们。即使读完第一行，也只得到半个对象。等空行出现，再用换行符连接同一事件的两段 `data` 内容，解析为 `{"word":"能","n":1}`。如果连接在空行前断开，应将这条事件记为未完成。

</details>

:::summary 本章自查
- 不看笔记，能从项目根目录运行一次离线实验，解释零、缺测和异常的区别。
- 可以指明谁保存对话历史、谁执行参数校验、谁有权决定请求是否重试。
- 能沿着 A、B、C、D 的时间线解释“完成顺序”和“返回列表顺序”的差别。

已经从第 03 章回到这里的同学，完成下方自测就能直接进入[第 04 章的工具调用](04-tool-calling-aci.html)。
:::

延伸阅读：[uv 安装指南](https://docs.astral.sh/uv/getting-started/installation/)、[Python 教程](https://docs.python.org/zh-cn/3/tutorial/)、[Pydantic v2](https://docs.pydantic.dev/latest/)、[HTTPX 模拟传输](https://www.python-httpx.org/advanced/transports/#mock-transports)。
