---
title: 工程起跑底座：Python 工程惯用法、uv、HTTP/Responses API 与异步抗抖动客户端
part: 第一篇 · 零障碍起跑：工程底座、闭环思维与大模型引擎
subtitle: Python Essentials, uv, Responses vs Chat Completions, Pydantic v2, SSE Framing, and Asyncio
intro: 面向具备基础 Python 语法的读者量身定制的起跑底座：先把环境搭建（uv/venv 与环境变量）、读懂全书 12 阶源码与主流 SDK 所需的 Python 工程核心惯用法一次补齐，再拆解 JSON 语法、无状态 Chat Completions 与 2026 Responses API、Pydantic v2 契约、带 Retry-After 的 Full Jitter 重试、UTF-8 增量 SSE 分帧与 asyncio 并发实战。
tldr_pain: 刚学完变量、循环与函数的同学打开真实开源 Agent 仓库时，常被 `@dataclass`、类型注解、OOP 类、`uv` 环境配置、HTTP 429 限流重试、流式 SSE 中文断字报错以及 `asyncio.Semaphore` 并发控制拦在门外。
tldr_idea: 现代智能体的外围通信层并不神秘，核心围绕同一条清晰流水线运转：“用 Pydantic/强类型 Python 打包 JSON → 通过异步限流发往 API 端点 → 按状态码区分报错或抖动重试 → 按完整帧增量还原流式响应”。
tldr_gain: 彻底配好本机开发与真实 API 环境，熟练掌握全书与主流生态（`openai`/`httpx`/`pydantic`）通用 Python 惯用法，并在内嵌 `stage-02` 实验台对照手写内核与 `httpx` 主流生态源码。
lab: true
workbench: true
---

只要你有过一点 Python 编程经验（熟悉变量、`if`、`for`、`def` 函数和列表字典），就已经完全具备学完本教材的全部前置条件。

**为什么第 00 章排在“什么是 Agent”之前？** 很多教程第一章就直接贴出几百行工程代码，结果读者还没明白 Agent 的思想，就先被 `@dataclass`、类型注解、环境变量、JSON 转义和异步协程卡住了。本章把全书 22 章与 2026 主流开源生态（`uv`、`openai`、`pydantic`、`httpx`、`mcp`、`langgraph`）共同依赖的工程积木一次性铺平。

:::tip 阅读节奏建议（避免开局信息过载）
本章覆盖了“Python 工程惯用法 + 网络通信 + 异步并发”三块底座，初次上手不必一口气全背完：
1. **第一遍快速起跑**：先读完 **0.1–0.4 节**（环境、8 项 Python 惯用法、API 与 JSON Schema），然后直接进入**第 01 章**跑通第一个最小闭环 `stage-01`；
2. **第二遍补齐并发与流式**：学完第 02–03 章准备进入工具与协议实战前，再回来细读 **0.5–0.8 节**（限流抖动重试、UTF-8 增量 SSE、`asyncio` 与 `stage-02`）。
:::

---

## 0.1 五分钟搭好 2026 现代 Python 开发环境（`uv` + 环境变量）

本教材采用**双轨实战设计**：
1. **底层手写内核（`labs/`，纯 Python 标准库）**：不隐藏任何黑盒，让你看清 HTTP 报文、UTF-8 流式分帧、五道网关和状态机的每一行底层逻辑，同时支持网页内嵌实验台一键零依赖离线回放；
2. **真实主流生态（`labs_ecosystem/`，由 `pyproject.toml` + `uv` 管理）**：直接上手 2026 年工业界真实使用的 `openai`（含 Responses API）、`pydantic` v2、`httpx`、`mcp`（FastMCP）、`langgraph`、`openai-agents`、`opentelemetry` 与 `pytest`。

在 2026 年的 AI Python 工程界，Rust 编写的超高速包管理器 **`uv`** 已基本取代传统缓慢的 `pip + venv` 组合，一行命令即可自动安装 Python 3.11+ 并锁定全部依赖：

```bash
# 0. 先打开终端（Windows 可用 PowerShell，macOS/Linux 用 Terminal）确认基础工具就绪
python --version   # 期望 Python 3.8+（跑轨道 B 主流生态建议 3.11+）
git --version      # 期望输出 git 版本号

# 1. 安装 uv（仅首次需要；Windows PowerShell 与 macOS/Linux 二选一）
# Windows PowerShell:
#   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# macOS / Linux:
#   curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. 在仓库根目录同步安装 2026 真实主流生态依赖（自动创建隔离 .venv 虚拟环境）
uv sync

# 3. 也可先用系统自带 Python 启动本地交互教材工作台（无需安装第三方包）
python server.py
```

**配置 API Key 的唯一安全方式（密钥永不写入 `.py` 代码或 Git）**：
申请任意 OpenAI-Compatible API Key（例如 DeepSeek、OpenAI、OpenRouter，或本机运行 Ollama 免费开源模型）后，在终端通过**操作系统环境变量**临时注入：

```bash
# Windows PowerShell（注意用 $env:）
$env:DEEPSEEK_API_KEY="sk-你的密钥"
python labs/run_all.py --live

# macOS / Linux Bash / Zsh（注意用 export）
export DEEPSEEK_API_KEY="sk-你的密钥"
python labs/run_all.py --live
```

:::tip 四条能救命的项目卫生习惯
1. **依赖隔离**：永远在项目独立的 `.venv` 虚拟环境中装包（`uv sync` 会自动管理），切忌污染全局 Python；
2. **密钥隔离**：只用 `os.environ.get("DEEPSEEK_API_KEY")` 读取密钥，绝不在日志或 `print()` 中打印完整 Key；
3. **第一时间检查 `.gitignore`**：把 `.env`、`*.key`、`__pycache__/`、`.venv/` 和动辄数百 MB 的实验原始数据目录排除在 Git 追踪外；
4. **结构化留痕**：每次调用 LLM 尽量记录 `model`、`latency_ms`、`prompt_tokens`、`cache_hit_tokens` 与错误码，为第 15 章可观测性打底。
:::

---

## 0.2 读懂全书与开源 Agent 源码的 8 项 Python 工程惯用法

从基础 Python 过渡到阅读真实的 Agent 开源项目（如 OpenHands、LangGraph、SWE-agent、OpenAI Agents SDK），只需要掌握下面 **8 项高频工程写法**：

1. **字典安全取值 `.get()`、集合减法与 `**dict` 解包**：
   大模型返回的 JSON 参数解析进 Python 后都是字典 `dict`。直接写 `args["angle"]` 遇到缺字段会立即抛出 `KeyError` 崩溃；工程代码一律用 `args.get("angle", None)`。检查模型是否擅自编造多余字段时，用集合减法 `set(args.keys()) - allowed_keys` 一行即可揪出；合并新字段到旧字典时常用解包语法 `{**old_dict, "replayed": True}`。
2. **类型注解（Type Hints）**：
   形如 `def run(prompt: str, max_steps: int = 5) -> dict[str, Any]:`（在 Python 3.8 兼容代码中写作 `Dict[str, Any]`）不会影响运行速度，它是写给人类、IDE 自动补全以及 Pydantic/FastMCP 运行期校验器的**强类型接口说明书**。
3. **面向对象基础（`class`、`self` 与 `@classmethod`）**：
   当一个模块既要保存持久状态（如当前代码哈希、预算余额），又要提供一组操作这些状态的方法时，我们用 `class` 把它们打包成一个“对象”。每个实例方法第一个参数都是 `self`（指代当前这个具体对象）；而 `@classmethod` 修饰的类方法（如 `VersionedHarness.load(path)`）则是“工厂方法”，不需要先有实例，直接从磁盘快照造出一个新对象。
4. **`@dataclass` 与可变默认值陷阱**：
   在类定义上方加一个**装饰器（Decorator，以 `@` 开头，用来给类或函数自动附加能力的语法糖）** `@dataclass`，Python 会自动帮你生成 `__init__` 初始化函数。切记经典陷阱：**绝不能写 `events: list = []`**（否则所有实例会共用同一个列表串数据），必须写成 `events: list[str] = field(default_factory=list)`。
5. **异常捕获 `try / except / finally`**：
   智能体面对的是充满不确定性的外部网络、LLM 输出与硬件仪器。用 `try:` 包裹高风险调用，用 `except ValueError as exc:` 接住特定异常并转为大模型可读的提示，用 `finally:` 确保无论成功还是报错都必然执行清理动作（如释放锁、恢复环境变量）。
6. **上下文管理器 `with ... as ...:`**：
   读写文件、申请并发锁或创建临时目录时，用 `with open(...) as f:` 可以保证代码块离开时自动关闭资源，彻底杜绝文件句柄泄漏。
7. **字符串 `str` 与原始字节串 `bytes`（UTF-8 编码）**：
   屏幕上看的是字符 `str`（如 `"智能体"`），但网卡与串口里传输的只能是 `0–255` 的字节 `bytes`（UTF-8 下一个英文字符占 1 字节，一个汉字占 3 字节）。`text.encode("utf-8")` 把字符编成字节发往网络，`raw.decode("utf-8")` 把字节还原成字符。
8. **30 秒看懂 JSON 语法（与 Python 字典的 4 处微小差异）**：
   **JSON（JavaScript Object Notation）**是跨语言 API 通信的通用纯文本数据格式。它长得极像 Python 字典和列表，只须记住 4 处硬差异：① 字符串和键名**必须用双引号 `"`**（不能用单引号）；② 布尔值是小写 `true`/`false`（Python 是 `True`/`False`）；③ 空值是 `null`（Python 是 `None`）；④ 最后一个元素后面**不能多写逗号**。在 Python 中用 `json.dumps(obj)` 转成 JSON 字符串，用 `json.loads(text)` 解析回字典。

```python
from dataclasses import dataclass, field
from typing import Any

@dataclass
class AgentState:
    task_id: str
    steps_used: int = 0
    max_steps: int = 6
    verify_status: str = "unknown"
    events: list[dict[str, Any]] = field(default_factory=list)  # 每个实例独立空列表

def safe_extract_angle(args: dict[str, Any]) -> float:
    raw = args.get("angle_deg")
    # 重要冷知识：在 Python 中 bool 是 int 的子类，isinstance(True, int) 为 True，必须显式排除！
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("angle_deg 必须是纯数字，不能是布尔值或带单位字符串")
    return float(raw)
```

---

## 0.3 API 通信真相：无状态 Chat Completions vs 2026 Responses API

无论你调用的是 DeepSeek、OpenAI、Claude 还是本地部署的 Ollama / vLLM，在底层都只是向服务端发送一次 **HTTP POST 请求**（请求头携带 `Authorization: Bearer <API_KEY>` 鉴权，请求体是一段 JSON 文本）。

理解 2026 年的大模型 API 生态，需要同时认识并区分两代主流接口：

| 对比维度 | **Chat Completions API（`/v1/chat/completions`）** | **2026 Responses API（`/v1/responses` / Open Responses）** |
| :--- | :--- | :--- |
| **定位与生态覆盖** | 跨厂商最大公约数（DeepSeek、Ollama、vLLM、OpenRouter、OpenAI 全兼容） | OpenAI 新一代默认主力接口（Codex CLI、OpenAI Agents SDK 首选），并正通过开源社区向 Open Responses 演进 |
| **状态管理方式** | **完全无状态（Stateless）**：服务端不记历史，客户端每轮须把完整 `messages[]` 从头打包重发 | 支持**无状态与有状态双模式**：既可传完整 `input` 列表，也可用 `previous_response_id` 增量续航 |
| **数据结构** | 扁平 `messages` 数组（`system/user/assistant/tool`）与 `choices[0].message` | 强类型 `Item` 数组（统一建模 `message`、`reasoning`、`function_call`、`function_call_output` 与内置服务端工具） |
| **本教材用法** | `labs/` 纯标准库全覆盖（确保任意免费/国产/本地端点开箱即用） | `labs_ecosystem/01_openai_responses_agent.py` 完整实战示范 |

下面是一次真实的 OpenAI-Compatible HTTP 报文（看清无状态通信的底层结构）：

```text
POST /v1/chat/completions HTTP/1.1
Host: api.deepseek.com
Authorization: Bearer <YOUR_API_KEY>
Content-Type: application/json

{
  "model": "deepseek-chat",
  "temperature": 0.1,
  "messages": [
    {"role": "system", "content": "你是一位严谨的 Python 工程助手。"},
    {"role": "user", "content": "请返回 JSON 格式的健康检查状态。"}
  ]
}
```

看懂“无状态 HTTP”本质后，两条贯穿全书的工程推论立即可见：
1. **多轮账单会平方级增长**：每轮都要把历史消息打包重发，因此第 03 章的 **KV Prefix Caching** 与第 08 章的 **上下文压缩** 决定了智能体跑 30 轮到底花几分钱还是几块钱；
2. **宿主全权掌控上下文**：历史压缩、错误分支回退、给子智能体开干净窗口，本质上都只是在 Python 里灵活拼接和切片 `messages` 列表。

![Python 智能体异步通信、HTTP/JSON-RPC 与无状态 API 架构图](../assets/diagrams/03-api-json-rpc.svg)

---

## 0.4 结构化契约：JSON Schema 与主流生态 Pydantic v2

如果说自然语言文档是写给人类看的说明书，那么 **JSON Schema** 就是写给大模型和校验程序共同阅读的“强类型接口说明书”。掌握以下 **6 个核心关键字**，就能看懂并编写所有工具契约：

- **`type`**：字段类型（`object` / `array` / `string` / `number` / `integer` / `boolean`）；
- **`additionalProperties: false`**：强约束开关，禁止模型擅自添加契约外字段（例如偷偷塞入 `"force": true`）；
- **`required`**：必填字段列表；
- **`enum`**：白名单枚举，大幅降低模型把 `stage_a` 拼错成 `Stage-A` 的幻觉；
- **`minimum` / `maximum`**：把数值安全上下界直接写进接口契约；
- **`description`**：这部分文字**不是给人类看的注释，而是直接拼进 Prompt 给大模型读的操作指南**，写清单位、合法区间与示例至关重要。

在 2026 真实主流工程（FastAPI、OpenAI SDK、PydanticAI、FastMCP）中，我们几乎不手写冗长的 JSON Schema，而是用 **Pydantic v2** 写一次 Python 类，同时自动得到**标准 JSON Schema 导出 + 运行期强校验**（完整工程见 [labs_ecosystem/03_pydantic_gateway.py](../labs_ecosystem/03_pydantic_gateway.py)）：

```python
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, StrictFloat

class MoveStageArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 自动生成 additionalProperties: false
    device: Literal["stage_a", "stage_b"] = Field(description="执行器唯一编号")
    # StrictFloat 既校验范围 [0, 360]，又天然拒绝 True（bool）与 "22.5°"（带单位字符串）
    target_deg: StrictFloat = Field(ge=0.0, le=360.0, description="绝对目标角度（纯浮点数）")

# 一行导出标准 JSON Schema 喂给大模型：
schema = MoveStageArgs.model_json_schema()
```

---

## 0.5 HTTP 状态码分诊、Full Jitter 重试与 SSE 增量分帧

真实智能体一次任务会连续发起几十次 API 与仪器网关请求，难免遇上限流或网络闪断。成熟客户端必须像急诊分诊一样先看 **HTTP 状态码**：

| HTTP 状态码 | 含义 | 标准处置策略 | 原因 |
| :--- | :--- | :--- | :--- |
| **`200 OK`** | 请求成功 | 校验响应 JSON 结构完整性 | 进入下一步解析 |
| **`400 / 422`** | 请求参数或格式非法 | **立即停止，绝不重试** | 信封地址写错了，重寄 100 遍依然报错 |
| **`401 / 403`** | API Key 失效或无权限 | **立即终止并告警** | 需检查环境变量或账户余额 |
| **`429 Too Many Requests`** | 触发速率/并发限流 | 优先遵守响应头 `Retry-After`，否则 **Full Jitter 指数退避** | 对方明确提示“慢一点再来” |
| **`500 / 502 / 503 / 504`** | 服务端临时故障或超时 | 设上限（如 3 次）做 **Full Jitter 指数退避** | 云端偶发抖动通常在数秒内自愈 |

### 为什么要加 Full Jitter（全抖动）？

假设 10 个并发智能体在同一毫秒撞上 `429`。若采用固定退避（`0.5s → 1.0s → 2.0s`），10 个客户端会在同一时刻齐刷刷再次撞墙，形成分布式系统经典的**惊群效应（Thundering Herd）**。AWS 架构师 Marc Brooker（2015）推广的 **Full Jitter** 极其简洁：第 `attempt` 次重试先算上限 `cap = min(max_delay, base * 2**attempt)`，再在 `[0, cap]` 内均匀随机挑等待时间，瞬间把并发尖峰打散成平缓细流。下面给出正确处理 `429 Retry-After` 与 `5xx` 的完整异步示范（基于主流生态 `httpx`，源码见 [labs_ecosystem/02_httpx_async_client.py](../labs_ecosystem/02_httpx_async_client.py)）：

```python
import asyncio, random
import httpx

async def fetch_with_full_jitter(client: httpx.AsyncClient, url: str, max_retries: int = 3) -> httpx.Response:
    for attempt in range(max_retries):
        try:
            resp = await client.get(url)
            if resp.status_code in (400, 401, 403, 404, 422):
                resp.raise_for_status()  # 客户端错误绝不重试，立刻暴露真实缺陷
            if resp.status_code in (429, 500, 502, 503, 504):
                if attempt == max_retries - 1:
                    resp.raise_for_status()
                ra = resp.headers.get("Retry-After")
                delay = min(15.0, float(ra)) if (ra and ra.replace(".", "", 1).isdigit()) else random.uniform(0.0, 0.5 * (2 ** attempt))
                await asyncio.sleep(delay)
                continue
            return resp
        except (httpx.TimeoutException, httpx.NetworkError):
            if attempt == max_retries - 1:
                raise
            await asyncio.sleep(random.uniform(0.0, 0.5 * (2 ** attempt)))
    raise RuntimeError("unreachable")
```

### TCP 字节流与 SSE 中文增量分帧

开启流式输出（`"stream": true`）后，服务端通过 **SSE（Server-Sent Events）** 边算边推，每帧以空行 `\n\n` 分隔。初学者常对收到的每个网络包直接 `chunk.decode("utf-8")` 与 `json.loads()`，本地测英文没事，上线输出长中文却随机报 `UnicodeDecodeError` 或 `JSONDecodeError`。

根因在于底层 **TCP 是“水管式字节流”，而非“快递盒式消息包”**。汉字 `"能"` 在 UTF-8 编码中占 3 个字节（十六进制 `E8 83 BD`），路由器完全可能在 `E8` 与 `83 BD` 之间把水流切进两个 `chunk`！正确工程写法需要**两层增量缓冲**（见下方 Fig. 00b 直观示意）：
1. **UTF-8 增量解码器**：`codecs.getincrementaldecoder("utf-8")()`，遇到残缺的 `E8` 静静暂存，等下一块 `83 BD` 到达后无缝拼出 `"能"`；
2. **帧边界缓冲区**：先把文本追加进 `buf` 并把 Windows 回车换行 `\r\n` 统一成 `\n`，仅当 `buf` 里出现完整分隔符 `\n\n` 时才切出一帧解析 `data: ` 后的 JSON。

![TCP 字节流 UTF-8 跨块拼接与 Full Jitter 打散惊群波峰示意图](../assets/diagrams/00b-sse-utf8-jitter.svg)

---

## 0.6 `asyncio` 异步并发实战：餐厅服务员模型与完整代码示例

自主智能体常要一边并发查询多个知识库/仪器传感器，一边等待 LLM 回复。先用一张表分清 Python 三种并发模型：

| 并发模型 | 核心机理 | 最擅长场景 | 关键边界 |
| :--- | :--- | :--- | :--- |
| **多进程 (`multiprocessing`)** | 多个独立 Python 进程、各自独立内存 | 纯 **CPU 密集型** 重计算（大规模曲线拟合、图像处理） | 启动与跨进程传数据开销较大 |
| **多线程 (`threading`)** | 同一进程内多条线程共享内存 | 包装老式同步阻塞库（如旧版硬件驱动 SDK） | 标准 CPython 受全局解释器锁（GIL）制约（注：Python 3.13/3.14 Free-Threaded 构建正逐步解除限制，但生态默认仍以受 GIL 约束计） |
| **异步协程 (`asyncio`)** | **单线程事件循环（Event Loop）**，靠 `await` 主动让出等待时间 | **I/O 密集型** 高并发（并发调 LLM API、MCP 工具、仪器网络轮询） | 切忌在协程里做阻塞计算或 `time.sleep()` |

:::intuition 餐厅服务员类比：为什么单线程 `asyncio` 能同时伺候十桌客人？
把事件循环想象成一位金牌服务员：
- **同步写法（傻等）**：给 1 号桌下单后原地干等 5 分钟菜炒好，再去理 2 号桌，3 桌共耗时 `15` 分钟；
- **异步写法（`async / await`）**：给 1 号桌下单后喊一声 `await`（交出控制权），立刻去伺候 2、3 号桌；哪桌后厨先摇铃就先去端菜，3 桌总共约 `5` 分钟；
- **致命忌讳**：协程里写同步 `time.sleep(5)` 相当于服务员闭眼原地站桩 5 秒谁也不理，整条事件循环瞬间冻结！遇到必须调用的同步耗时函数（如重型 NumPy 拟合或老式串口 SDK），应通过 `await asyncio.to_thread(fn, ...)` 卸载到后台线程池。
:::

点击下方交互时间轴模拟器，对比同步阻塞、`time.sleep` 冻结与 `asyncio` 并发的直观差异：

[[widget:async-loop-sim]]

下面是一段**完整可直接运行的 `asyncio` 并发四件套示范**（组合 `create_task`、`Semaphore` 限流、`wait_for` 超时防队头阻塞与 `gather(..., return_exceptions=True)` 异常隔离；Python 3.11+ 亦可用结构化并发 `asyncio.TaskGroup`，详见 `labs_ecosystem/02_httpx_async_client.py`）：

```python
import asyncio

async def poll_sensor(name: str, delay_s: float, sem: asyncio.Semaphore, fail: bool = False) -> dict:
    async with sem:  # 最多同时允许 2 路请求在途，防止突发并发打爆限流
        try:
            async def _io() -> str:
                await asyncio.sleep(delay_s)  # 异步让出事件循环，绝不用 time.sleep()
                if fail:
                    raise ConnectionResetError("模拟网络瞬断")
                return "ok"
            status = await asyncio.wait_for(_io(), timeout=0.25)  # 单路超时闹钟，防慢节点占死信号量
            return {"sensor": name, "ok": True, "status": status}
        except (asyncio.TimeoutError, ConnectionResetError) as exc:
            return {"sensor": name, "ok": False, "error": type(exc).__name__}

async def main() -> None:
    sem = asyncio.Semaphore(2)
    jobs = [("ch_1", 0.05, False), ("ch_2", 0.08, True), ("ch_3_slow", 0.40, False), ("ch_4", 0.04, False)]
    tasks = [asyncio.create_task(poll_sensor(n, d, sem, fl)) for n, d, fl in jobs]
    results = await asyncio.gather(*tasks, return_exceptions=True)  # 单个失败不掀翻同伴结果
    print(results)

if __name__ == "__main__":
    asyncio.run(main())
```

---

## 0.7 衔接第 05 章协议的最后一块拼图：JSON-RPC 2.0

第 05 章的 MCP（工具协议）与 A2A（智能体协作协议）底层共同采用极简的远程调用格式 **JSON-RPC 2.0**：每条请求包含 `jsonrpc`、`id`、`method`、`params`。其中唯一编号 **`id`** 让客户端在异步并发发送多条指令后，即使响应乱序返回也能严丝合缝地配回对应协程：

```json
// 客户端发出调用请求
{"jsonrpc": "2.0", "id": 42, "method": "tools/call", "params": {"name": "read_channel", "arguments": {"channel": 1}}}

// 服务端返回按 id 配对的结果
{"jsonrpc": "2.0", "id": 42, "result": {"reading": 0.982}}
```

---

## 0.8 动手实战：内嵌实验台 `stage-02`（手写内核 vs `httpx` 主流生态双轨对照）

下面的 `stage-02` 实验台同时提供 **「1. 底层手写内核 (stdlib)」**（[labs/02_async_resilient_client.py](../labs/02_async_resilient_client.py)）与 **「2. 真实主流生态 (SDK)」**（[labs_ecosystem/02_httpx_async_client.py](../labs_ecosystem/02_httpx_async_client.py)）两个视角。建议依次切换两个标签对比阅读，再点击「真实 API 运行台」实测跨汉字切分的 SSE 还原、并发隔离与前缀缓存探针：

[[workbench:stage-02]]

---

## 思考练习

<details><summary>思考练习 1（并发隔离排错）：在 0.6 节的异步轮询代码里，如果去掉 `poll_sensor` 内部的 `try / except`，并且把 `asyncio.gather(*tasks, return_exceptions=True)` 改成 `return_exceptions=False`，当第 2 个传感器抛出 `ConnectionResetError` 时，另外 3 个已经正常跑完的结果会怎样？此外，单靠 `asyncio.Semaphore(2)` 能不能防止两台死机仪器拖垮整条队列？</summary>

1. **异常传染导致结果丢失**：去掉内部捕获且关闭 `return_exceptions=True` 后，`asyncio.gather()` 碰到首个未捕获异常会立即向外抛出，调用方拿不到其他已经成功完成的传感器结果。因此必须采用“协程内局部容错 + `return_exceptions=True`”双保险。
2. **`Semaphore` 防不住队头阻塞**：`Semaphore(2)` 只限制“同时在途并发数 ≤ 2”。如果这 2 个槽位刚好被两台永不回应的死机设备占满，而代码没套 `asyncio.wait_for(..., timeout=...)`（或 Python 3.11+ `asyncio.timeout`），后续所有健康任务都会无限期饿死。

</details>

<details><summary>思考练习 2（定量对比）：假设 10 个并发智能体在同一毫秒收到 HTTP `429`。比较无抖动指数退避 `delay = 0.5 * 2**attempt` 与 Full Jitter `uniform(0, 0.5 * 2**attempt)` 在第 1、2、3 轮重试时的请求到达时间形态。</summary>

- **无抖动纯指数退避**：10 个客户端会在 `t = 0.5s`、`1.5s`、`3.5s` 分秒不差地齐刷刷再次撞向服务端，每次都是 10 路瞬时波峰触发连环限流（惊群效应）。
- **Full Jitter 全抖动退避**：第 1 轮 10 个请求均匀散布在 `[0, 0.5]s`，第 2 轮散布在 `[0, 1.0]s`，第 3 轮散布在 `[0, 2.0]s`。波峰被彻底削平，大多数客户端在第 1–2 轮即可错峰恢复，整体端到端等待时间反而更短。

</details>

<details><summary>思考练习 3（协议分帧排错）：为什么对流式响应直接执行 `chunk.decode("utf-8")` 与按行 `json.loads()` 在本地短英文测试时一路绿灯，上线输出长中文报告时却偶发 `UnicodeDecodeError` 或 `JSONDecodeError`？正确两层缓冲怎么设计？</summary>

1. **成因**：英文字母在 ASCII/UTF-8 中仅占 1 字节，且本地环回短报文常恰好落在同一个 TCP 分片内；公网长中文输出中每个汉字占 3 字节，TCP 作为纯字节流随时可能在汉字 3 字节中间或 JSON 半截处切分，直接解码或反序列化必然偶发崩溃。
2. **两层缓冲**：① 用 `codecs.getincrementaldecoder("utf-8")()` 跨块保存残缺的多字节前缀；② 用字符串缓冲区持续拼接，规范化 `\r\n` 为 `\n`，仅当出现完整分隔符 `\n\n` 时才切出整帧解析 `data: ` 后的 JSON。

</details>

:::summary 本章核心回顾
- **现代环境与卫生**：用 `uv sync` 管理 2026 主流生态依赖；API Key 只进环境变量、绝不入代码与 Git。
- **8 项 Python 核心惯用法**：掌握 `.get()`/集合运算/`**dict`、类型注解、`class`/`self`/`@classmethod`、`@dataclass(field(default_factory=...))`、`try/except/finally`、`with`、`str`/`bytes` 与 JSON 四条硬规则，即可畅读全书与一线开源源码。
- **双代 API 与契约**：理解无状态 Chat Completions 与 2026 Responses API 的分工；用 Pydantic v2（`StrictFloat` + `extra="forbid"`）一体化完成 Schema 导出与运行期强校验。
- **稳健网络与并发**：按 HTTP 状态码精准分诊（不重试 `400/401/403/422`，对 `429/5xx` 遵守 `Retry-After` 或 Full Jitter）；双层增量缓冲解 SSE；成套运用 `asyncio` 限流、超时与异常隔离。
:::

延伸阅读：[uv 官方文档](https://docs.astral.sh/uv/)、[OpenAI Responses API 指南](https://platform.openai.com/docs/api-reference/responses)、[Pydantic v2 文档](https://docs.pydantic.dev/latest/)、[Marc Brooker · Exponential Backoff And Jitter (AWS, 2015)](https://aws.amazon.com/blogs/architecture/exponential-backoff-and-jitter/)、[JSON-RPC 2.0 规范](https://www.jsonrpc.org/specification)。
