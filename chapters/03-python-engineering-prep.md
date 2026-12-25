---
title: 零基础工程底座：Python 语法速查、HTTP、Schema 与异步抗抖动客户端
part: 第一篇 · 零基础起跑：认识大模型与智能体
subtitle: Python Essentials, Stateless APIs, JSON Schema, SSE Framing, and Asyncio Concurrency
intro: 专为刚接触 Python 工程的本科生与初学者设计：先集中补齐阅读和编写全部 12 阶实战代码所需的 6 项核心 Python 语法，再循序渐进拆解无状态 HTTP 请求、JSON Schema 与 Pydantic v2 契约、指数退避与 Full Jitter、TCP 字节流与 SSE 增量分帧、asyncio 餐厅服务员模型，以及 JSON-RPC 2.0 通信规范。
tldr_pain: 刚学完基础 Python 语法的同学在阅读开源 Agent 源码时，常被 `@dataclass`、类型注解、JSON Schema 关键字、HTTP 429 限流重试、流式 SSE 中文断字报错以及 `asyncio.Semaphore` 并发控制拦在门外。
tldr_idea: 现代智能体的外围通信层并不复杂，本质上围绕同一条清晰流水线运转：“用强类型 Python 打包 JSON → 通过异步限流发往无状态服务端 → 按状态码区分报错或抖动重试 → 按完整帧增量还原流式响应”。
tldr_gain: 彻底读懂并熟练运用本书 12 阶源码中的 Python 核心惯用法，亲手掌握无依赖 OpenAI-Compatible 客户端的设计逻辑，并在 `stage-02` 实验台实测前缀缓存命中与 SSE 流式还原。
lab: true
workbench: true
---

读完前两章后，你已经建立了两个重要认识：第 01 章讲清了为什么智能体必须把“大模型提议”和“确定性代码验收”分开；第 02 章掀开了大模型的引擎盖，看懂了概率采样、推理模型、受限解码和前缀缓存。

从这一章开始，我们正式动手写代码。不过在此之前，很多刚上大一、刚学完 Python 基础语法（变量、`if`、`for`、函数）的同学，一打开真实的开源 Agent 仓库，往往会被各种陌生的语法符号和网络术语吓住。因此，本章的第一节专门为你准备了一份**“Agent 工程必备 Python 语法速查卡”**，然后再把 HTTP 接口、JSON Schema、重试退避、SSE 流式解析与 `asyncio` 异步并发一步步讲透。

---

## 3.1 Python 初学者工程速查：读懂全书 12 阶源码只需这 6 招

本书配套的 `labs/` 目录下有 12 个真实可运行的 Python 智能体程序，而且**全部只用 Python 标准库编写，不依赖任何隐藏黑盒框架**。只要先掌握下面这 6 项最常用的现代 Python 工程写法，你就能无障碍读懂全书每一行源码：

1. **字典安全取值 `.get()` 与集合运算**：
   大语言模型返回的 JSON 参数在 Python 里都是字典（`dict`）。如果你直接写 `args["angle"]`，万一模型漏传了这个字段，程序会当场抛出 `KeyError` 崩溃。工程代码一律优先使用 `args.get("angle", None)`（找不到就返回默认值 `None`）；需要检查模型是否擅自编造了多余字段时，用集合减法 `set(args.keys()) - allowed_keys` 一行即可揪出。
2. **类型注解（Type Hints）**：
   你会在函数参数上看到类似 `def run(prompt: str, max_steps: int = 5) -> Dict[str, Any]:` 的写法。冒号后面的 `str`、`int` 以及箭头后面的 `Dict[str, Any]`（键为字符串、值可为任意类型的字典）不会拖慢运行速度，而是给人类和编辑器看的**接口说明书**——一眼就能知道“这个函数吃进去什么、吐出来什么”。
3. **`@dataclass`（结构化数据类）**：
   如果我们用普通字典存智能体状态（例如 `state["verfiy_status"]`），不小心拼错一个字母 Python 根本不会提醒。加上 `@dataclass` 装饰器定义一个类，Python 会自动帮你生成初始化函数 `__init__`，字段名清晰固定。特别注意一个小陷阱：**数据类里的列表或字典默认值不能直接写 `events: list = []`**（否则所有实例会共用同一个列表导致串数据），必须写成 `events: List[str] = field(default_factory=list)`。
4. **异常捕获 `try / except / finally`**：
   智能体面对的是充满不确定性的外部世界（网络断连、JSON 缺括号、工具报错）。用 `try:` 包住可能出错的操作，用 `except ValueError as exc:` 接住特定错误并转成模型能看懂的文字提示，才能保证单次失误不会让整个智能体进程崩溃退出。
5. **上下文管理器 `with open(...) as f:`**：
   读写文件或获取并发锁时，使用 `with` 语句可以确保无论中间是否抛出异常，代码块结束时 Python 都会自动帮你关闭文件句柄或释放锁，彻底杜绝资源泄漏。
6. **字符串 `str` 与原始字节串 `bytes` 的区别**：
   我们在屏幕上看的是字符（`str`，如 `"智能体"`），但网卡和光纤里传输的只能是 `0–255` 的字节（`bytes`，例如 UTF-8 编码下每个汉字占 3 个字节）。`text.encode("utf-8")` 把字符变成字节发往网络，`raw.decode("utf-8")` 把收到的字节还原回字符。后面的 3.5 节会展示为什么不懂这一点会在流式输出中频频踩坑。

```python
from dataclasses import dataclass, field
from typing import Any, Dict, List

@dataclass
class AgentState:
    task_id: str
    steps_used: int = 0
    max_steps: int = 6
    verify_status: str = "unknown"
    events: List[Dict[str, Any]] = field(default_factory=list)  # 每个实例独立拥有空列表

def safe_extract_angle(args: Dict[str, Any]) -> float:
    raw = args.get("angle_deg")
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError("angle_deg 必须是纯数字，不能是布尔值或带单位字符串")
    return float(raw)
```

---

## 3.2 无状态 HTTP 本质：大模型 SDK 背后究竟在发什么？

无论你调用的是 DeepSeek、OpenAI、Claude 还是本地部署的 Ollama / vLLM，当你在 Python 里写下 `client.chat.completions.create(...)` 时，底层并没有什么神秘魔法——它只是通过互联网向对方服务器发送了一次普通的 **HTTP POST 请求**，请求体是一段 **JSON 文本**。

这里有一条贯穿全书的核心事实：**主流大模型推理 API 在协议上是完全无状态的（Stateless）**。服务端就像一位记忆清零的接线员，它**不会**在服务器端为你永久记住三分钟前聊过的内容。之所以你在聊天界面里感觉它记得上下文，全靠你的客户端程序在每一轮发请求时，把 `[system, user1, assistant1, tool1, user2]` 整串历史消息**从头到尾打包再发一遍**。

下面是一次真实的 OpenAI-Compatible HTTP 请求报文（去掉了次要请求头）：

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

服务端算完后，同样返回一段标准 JSON，包含：
- `choices[0].message`：模型本轮给出的回复文本 `content`，以及它申请调用的工具列表 `tool_calls`；
- `usage`：本轮精确消耗的 `prompt_tokens`（输入）、`completion_tokens`（输出）以及 `prompt_cache_hit_tokens`（前缀缓存命中数）。

看懂“无状态 HTTP”这个本质，你立刻就能想通两件事：
1. **为什么长任务账单会滚雪球增长？** 如果第 1 轮发 `2,000` Token、第 2 轮发 `3,000` Token、第 10 轮发 `11,000` Token，10 轮累计上传的总输入 Token 会呈平方级膨胀（第 08 章会详细计算并治理它），同时也解释了第 02 章里 KV Prefix Caching 为什么如此值钱。
2. **为什么我们能轻松做出高级架构？** 正因为远端不保留隐式状态，宿主程序完全掌控 `messages` 列表——想做**历史压缩、错误分支回退、或者给子智能体开一个干净的新窗口**，本质上都只是在 Python 里拼接或切片一个列表。

![Python 智能体异步通信、HTTP/JSON-RPC 与无状态 API 架构图](../assets/diagrams/03-api-json-rpc.svg)

---

## 3.3 结构化契约：JSON Schema 与 Pydantic v2

如果说人类读的说明书是自然语言文档，那么写给大模型和程序校验器共同阅读的“接口说明书”就是 **JSON Schema**（一种用 JSON 格式去规定另一份 JSON 长什么样的国际标准）。后面第 04 章的工具参数、第 05 章的 MCP 协议、第 06 章的状态机快照，全部建立在这套规范之上。

只需熟练掌握下面这 **6 个高频关键字**，就能看懂并编写绝大多数工业级工具契约：

```json
{
  "type": "object",
  "additionalProperties": false,
  "required": ["device", "target_deg"],
  "properties": {
    "device": {
      "type": "string",
      "enum": ["stage_a", "stage_b"],
      "description": "受控执行器的唯一编号（应先调用 list_devices 查询）"
    },
    "target_deg": {
      "type": "number",
      "minimum": 0.0,
      "maximum": 360.0,
      "description": "目标绝对角度（纯数字，不含 ° 符号），合法区间 [0, 360]"
    }
  }
}
```

逐条拆解它们的工程作用：
- **`type`**：声明数据类型（`object` 对应 Python `dict`，`array` 对应 `list`，`string` 对应 `str`，`number` 对应 `float/int`，`integer` 仅限整数，`boolean` 对应 `bool`）。
- **`additionalProperties: false`**：强约束开关——禁止模型自作聪明添加契约里没有声明的多余字段（比如偷偷加一个 `"force": true` 试图绕过检查）。
- **`required`**：必填字段列表，缺任何一个都直接判定结构非法。
- **`enum`**：白名单枚举。当合法取值只有有限几个固定名称时，务必用 `enum` 列出，能极大降低模型拼写幻觉（例如把 `stage_a` 错拼成 `Stage-A`）。
- **`minimum` / `maximum`**：把数值上下限直接写进说明书，既能配合第 02 章的受限解码，又能作为网关校验基准。
- **`description`**：这部分文字**不是给人类程序员看的注释，而是直接拼接到 Prompt 里给大模型读的操作指南**。写清楚单位、示例和边界，比在 System Prompt 里空喊“请务必小心”有效得多。

在实际工程项目（如 FastAPI、Pydantic AI、OpenAI Agents SDK）中，开发者通常借助 **Pydantic v2**，先用带类型注解的 Python 类声明数据结构，再自动导出标准 JSON Schema 并兼顾运行期数据校验：

```python
# 安装 pydantic>=2 后使用（本书 labs/ 为保持零依赖采用等价手写 Schema）
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class MoveStageArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 等价于 additionalProperties: false
    device: Literal["stage_a", "stage_b"] = Field(description="执行器编号")
    target_deg: float = Field(ge=0.0, le=360.0, description="绝对目标角度（纯数字）")

# 调用 MoveStageArgs.model_json_schema() 即可自动生成上方完全等价的 JSON Schema
```

---

## 3.4 HTTP 状态码分类、指数退避与 Full Jitter

在宿舍写作业脚本时，API 通常一调就通；但在真实生产环境里，智能体一次任务可能连续发起几十次请求，难免撞上限流、网关超时或瞬时网络抖动。如果遇到任何报错都无脑 `while True` 死循环重试，不仅会烧光配额，还可能把本就脆弱的服务端彻底打垮。

一个成熟的客户端必须像急诊分诊一样，先看 **HTTP 状态码**再决定处置策略：

| HTTP 状态码 | 含义 | 客户端标准处置 | 为什么这样处理 |
| :--- | :--- | :--- | :--- |
| **`200 OK`** | 请求成功 | 校验响应 JSON 与 `choices` 完整性 | 正常进入下一步解析 |
| **`400 / 422`** | 请求格式或参数非法 | **立即停止，不要重试** | 你寄出的信封写错了地址，重寄 100 遍依然是错的 |
| **`401 / 403`** | API Key 失效或无权限 | **立即终止并告警** | 需人工检查环境变量或令牌余额，重试毫无意义 |
| **`429 Too Many Requests`** | 触发速率/并发限流 | 优先遵守响应头 `Retry-After`，否则执行 **Full Jitter 指数退避** | 对方明确告诉你“太快了，缓一缓再来” |
| **`500 / 502 / 503 / 504`** | 服务端临时故障或网关超时 | 设上限（如 3 次）做 **Full Jitter 指数退避** | 云端偶发抖动通常在几秒内自愈 |

### 为什么要加“全抖动（Full Jitter）”？用操场集合打个比方

假设有 10 个并发智能体在同一秒钟撞上限流（收到 `429`）。如果程序员写的是**固定退避**（第 1 次等 `0.5s`，第 2 次等 `1.0s`，第 3 次等 `2.0s`），那这 10 个客户端就会像军训喊口号一样，在 `0.5s` 整齐划一地再次同时撞向服务器，全部再次吃 `429`，接着在 `1.5s`、`3.5s` 反复同频共振——这种现象在分布式系统里称为**惊群效应（Thundering Herd）**。

AWS 架构团队在经典工程文章中推广的 **Full Jitter（全抖动指数退避）** 用一行极其简洁的代码就化解了共振：第 `attempt` 次重试时，先算出指数退避上限 `cap = min(max_delay, base * 2**attempt)`，然后在 `[0, cap]` 区间内**均匀随机挑一个等待时间**。这样 10 个客户端的波峰会被瞬间打散成平缓的细流：

```python
import random
import time

def retry_with_full_jitter(fn, max_retries: int = 3, base_delay_s: float = 0.6, max_delay_s: float = 8.0):
    for attempt in range(max_retries):
        try:
            return fn()
        except NonRetryableAPIError:
            raise  # 400/401/403/422 绝不重试，立刻暴露真实代码缺陷
        except (TimeoutError, ConnectionError, OSError):
            if attempt == max_retries - 1:
                raise
            cap = min(max_delay_s, base_delay_s * (2 ** attempt))
            sleep_s = random.uniform(0.0, cap)  # Full Jitter 打散并发波峰
            time.sleep(sleep_s)
```

---

## 3.5 TCP 字节流与 SSE 增量分帧：为什么中文流式输出会偶发乱码？

当你把请求体里的 `"stream": true` 打开后，服务端不会等整段回答全部算完才发给你，而是通过 **SSE（Server-Sent Events，服务端推送事件）** 边生成边往回推。每一帧长这样，帧与帧之间用**一个空行 `\n\n`** 分隔：

```text
data: {"id":"req-1","choices":[{"delta":{"content":"智能"}}]}

data: {"id":"req-1","choices":[{"delta":{"content":"体"}}]}

data: [DONE]
```

许多初学者写流式客户端时，会写下看似理所当然的两行代码：
```python
for chunk in response.iter_content(chunk_size=1024):
    text = chunk.decode("utf-8")   # 危险：可能把一个汉字拦腰截断
    data = json.loads(text[6:])    # 危险：一个 JSON 可能跨两个 chunk
```
这段代码在本地测英文短句时往往一路绿灯，一旦上线输出长中文回复，就会隔三差五随机抛出 `UnicodeDecodeError` 或 `JSONDecodeError`。

原因在于网络底层的 **TCP 协议是“水管式字节流”，而不是“快递盒式消息包”**。服务器往水管里倒进去 300 字节，路由器可能在任意第 73 个字节处把水流切开分两批送达你电脑。而一个汉字在 UTF-8 编码下占 **3 个字节**（例如汉字“能”的十六进制字节是 `E8 83 BD`）：
- 如果第 1 个 `chunk` 末尾刚好停在 `E8`（缺了后面两个字节），立刻调用 `chunk.decode("utf-8")` 必然报解码异常；
- 如果一条 `data: {...}\n\n` JSON 刚传到一半，立刻调用 `json.loads()` 必然报语法截断异常。

正确做法需要两层**增量缓冲**（已完整写在 `labs/agent_builder/llm_client.py` 中，并在本节末尾的 `stage-02` 实验台里做了跨汉字切分实测）：
1. **UTF-8 增量解码器**：使用 Python 标准库 `codecs.getincrementaldecoder("utf-8")()`。当它读到残缺的 `E8` 时，不会报错，而是默默把 `E8` 留在内部缓存里，等下一块带着 `83 BD` 到达时无缝拼出完整的 `"能"`。
2. **帧边界缓冲区**：把解码出的文本先追加进字符串 `buffer`，规范化 `\r\n` 为 `\n`，**只有当 `buffer` 里出现完整的分隔符 `\n\n` 时**，才把前面完整的一帧切出来解析 `data: ` 后的 JSON，末尾尚未闭合的半截文本继续留在 `buffer` 里等下一块拼齐。

---

## 3.6 `asyncio` 事件循环机理：用“餐厅服务员”彻底看懂异步并发

随着智能体能力升级，它经常需要同时做几件事：一边并发检索 3 个知识库、一边轮询 2 台后台计算任务的状态、还要随时响应用户的中止指令。如果用传统的同步代码一行行顺序等，总耗时就是所有等待时间的累加。

我们先用一分钟区分 Python 里的三种并发工具，避免以后选错场景：

| 并发模型 | 核心机理 | 最擅长场景 | 需要注意的边界 |
| :--- | :--- | :--- | :--- |
| **多进程 (`multiprocessing`)** | 启动多个独立 Python 进程，各自拥有独立内存 | 纯 **CPU 密集型** 重计算（大规模曲线拟合、图像处理） | 启动与跨进程传数据开销较大 |
| **多线程 (`threading`)** | 同一进程内开多条线程共享内存 | 包装传统的同步阻塞库（如旧版硬件驱动 SDK） | 受 Python 全局解释器锁（GIL）限制，纯 Python 计算无法并行提速 |
| **异步协程 (`asyncio`)** | **单线程事件循环（Event Loop）**，靠 `await` 主动让出等待时间 | **I/O 密集型** 高并发（同时调用多个 LLM API、MCP 工具、网络轮询） | 切忌在协程里做阻塞计算或 `time.sleep()` |

:::intuition 餐厅服务员类比：为什么单线程 `asyncio` 能同时伺候十桌客人？
把 `asyncio` 的单线程**事件循环（Event Loop）**想象成餐厅里一位动作利落的金牌服务员：
- **同步写法（傻等模式）**：服务员给 1 号桌点完菜、递进后厨，然后站在出菜口一动不动干等 5 分钟，直到 1 号桌菜炒好端上去，才去理 2 号桌。三桌客人一共耗时 $5 + 5 + 5 = 15$ 分钟。
- **异步写法（`async / await` 协作模式）**：服务员给 1 号桌点完菜递进后厨，遇到“等后厨炒菜”这种漫长的 I/O 等待时，喊一声 `await`，立刻转身去给 2 号桌、3 号桌下单。哪桌后厨先摇铃（网络响应到达），服务员立刻去端哪桌的菜。三桌并发总共只需大约 **5 分钟**。
- **绝对忌讳（为什么不能在协程里写 `time.sleep(5)`？）**：`await asyncio.sleep(5)` 是告诉服务员“你先去忙别的，5 秒后闹钟叫我”；而同步的 `time.sleep(5)` 相当于服务员原地闭眼站桩 5 秒谁也不理，整个餐厅（整条事件循环）都会瞬间卡死。如果协程里确实要调用耗时的同步函数（例如大型 NumPy 拟合或老式同步 SDK），必须把它卸载到后台线程池：`await asyncio.to_thread(fn, ...)`（Python 3.9+）或 `await loop.run_in_executor(None, fn, ...)`（兼容 Python 3.8）。
:::

点击下方交互时间轴模拟器，切换三种 Python 写法，直观对比总耗时以及 `time.sleep` 冻结整条事件循环的后果：

[[widget:async-loop-sim]]

在工程实战中，请记住**异步并发四件套**，它们通常成套配合使用：

1. **`asyncio.create_task(coro)`**：立刻把一个协程放进事件循环后台启动（类似于立刻把订单递进后厨），而不是等到下一行才开始执行。
2. **`asyncio.Semaphore(N)`**：并发限流闸门（比如 `Semaphore(4)` 表示同时最多允许 4 个网络请求在途），防止突发几百个协程把 API 配额打爆。
3. **`asyncio.wait_for(coro, timeout=5.0)`**：给每一个外部调用套上硬超时闹钟。如果没有超时保护，哪怕只有 2 个失联节点卡死，也会永远占住 `Semaphore(2)` 的全部名额，造成整条队列**队头阻塞**。
4. **`asyncio.gather(*tasks, return_exceptions=True)`**（或在每个子任务内部做 `try/except` 隔离）：确保单个任务抛异常时，不会把其他已经正常跑完的结果一并掀翻丢弃。

---

## 3.7 JSON-RPC 2.0 报文与工程安全卫生清单

铺垫好 HTTP 与异步并发，我们还差最后一块小拼图就能无缝衔接第 05 章的 MCP 与 A2A 开放协议——那就是它们共同采用的轻量级远程调用格式 **JSON-RPC 2.0**。

它的设计极其干净：每个请求就是一个包含 `jsonrpc`、`id`、`method`、`params` 四个字段的 JSON 对象。其中唯一编号 **`id`** 的作用至关重要——在异步管道里，你可能连续发出了 `id=41, 42, 43` 三个请求，哪怕 `43` 比 `41` 先算完返回，客户端照着响应里的 `id` 字段也能严丝合缝地把结果送回对应的等待协程：

```json
// 客户端发出调用请求
{"jsonrpc": "2.0", "id": 42, "method": "tools/call", "params": {"name": "read_channel", "arguments": {"channel": 1}}}

// 服务端返回配对结果
{"jsonrpc": "2.0", "id": 42, "result": {"reading": 0.982}}
```

在正式动手写你的第一个工程仓库之前，还有四条看似琐碎却能救命的**项目卫生习惯**：
1. **隔离依赖环境**：每个项目使用独立虚拟环境（`python -m venv .venv`），避免不同项目的库版本互相打架。
2. **密钥永不入代码**：API Key 一律放在操作系统环境变量（如 `DEEPSEEK_API_KEY`）或本地 `.env` 文件中，通过 `os.environ.get(...)` 读取；绝不硬编码进 `.py` 文件，也绝不在日志或报错堆栈里打印完整密钥。
3. **第一时间写好 `.gitignore`**：把 `.env`、`*.key`、`__pycache__/` 以及动辄几百 MB 的原始实验日志目录排除在 Git 追踪之外。
4. **日志与产物结构化**：每轮 LLM 调用尽量记录 `model`、延迟 `latency_ms`、`prompt_tokens`、`cache_hit_tokens` 与错误码，这是第 15 章可观测性与成本排查的原始依据。

---

## 3.8 动手实战：内嵌实验台 `stage-02`（异步客户端、SSE 分帧与前缀缓存）

下面的 `stage-02` 实验台对应真实源码 [labs/02_async_resilient_client.py](../labs/02_async_resilient_client.py) 与共享客户端 [labs/agent_builder/llm_client.py](../labs/agent_builder/llm_client.py)。请依次点击步骤卡片，对照下方的 **Python 语法导读** 与 **系统架构视角** 逐段吃透源码，再切换到「真实 API 运行台」实测三件事：
1. 故意从 UTF-8 汉字 3 字节正中间拦腰切开的 SSE 分帧能否零报错完整还原；
2. `Semaphore(2) + wait_for(0.25s)` 能否隔离超时节点而不影响健康任务；
3. 连续两次共享长静态前缀的真实 DeepSeek API 请求中，第二次的 `cache_hit_tokens` 是否显著跃升。

[[workbench:stage-02]]

---

## 思考练习

<details><summary>思考练习 1（隐蔽并发缺陷）：如果某异步轮询函数移除了每个子任务内部的异常捕获，且 `asyncio.gather(*tasks)` 未设置 `return_exceptions=True`，当第 2 个请求抛出 `ConnectionResetError` 时，另外 3 个已正常完成的请求结果会怎样？此外，单独增加 `asyncio.Semaphore(2)` 能否防止“慢节点拖死整个队列”？</summary>

1. **异常传染导致结果丢失**：去掉内部异常隔离且未开 `return_exceptions=True` 时，`asyncio.gather()` 一旦碰到首个未捕获异常就会立即向上抛出异常，调用方根本拿不到另外 3 个已经正常完成的结果。正确做法是始终配合 `return_exceptions=True`，或在每个子协程内部用 `try / except` 把异常转换成结构化状态字典（例如 `{"ok": False, "error": str(exc)}`）。
2. **`Semaphore` 防不住队头阻塞**：`Semaphore(2)` 只负责限制“同时在途的并发数不超过 2”。如果这 2 个名额恰好被两台失联卡死的慢设备占满，而代码又没有加 `asyncio.wait_for(..., timeout=...)`，那么后面排队的所有健康任务都会永久饿死。因此 `Semaphore`、`wait_for` 超时与异常隔离必须成套联用。

</details>

<details><summary>思考练习 2（定量估算）：假设 10 个并发客户端在同一毫秒收到 HTTP `429`。对比无抖动纯指数退避 `delay = 0.5 * 2**attempt` 与 Full Jitter `uniform(0, 0.5 * 2**attempt)` 在第 1、2、3 轮重试时的流量形态差异。</summary>

- **无抖动纯指数退避**：10 个客户端会在 `t = 0.5s`（第 1 轮）、`t = 0.5 + 1.0 = 1.5s`（第 2 轮）、`t = 1.5 + 2.0 = 3.5s`（第 3 轮）分秒不差地**同时再次涌向服务端**，每次都是 10 路瞬时尖峰撞击限流阈值，极易连环失败（惊群效应）。
- **Full Jitter 全抖动退避**：第 1 轮 10 个请求被随机铺开在 `[0, 0.5]s` 内，第 2 轮铺开在 `[0, 1.0]s` 内，第 3 轮铺开在 `[0, 2.0]s` 内。瞬时并发波峰被显著削平，大多数请求在第 1–2 轮就能错峰成功，整体恢复速度反而比死等更短。

</details>

<details><summary>思考练习 3（协议分帧排错）：在解析 SSE 响应流时，若代码直接对每个收到的网络字节块调用 `chunk.decode("utf-8")` 并按行 `json.loads()`，本地短英文测试往往全部通过，上线长中文回答却偶发报错。请解释根本原因并简述正确缓冲设计。</summary>

1. **根本原因**：英文 ASCII 字符每个只占 1 字节，且本地环回测试时短报文常常刚好落在单个 TCP 分片内，掩盖了隐患；但在公网长中文流式输出中，每个汉字占 3 字节，TCP 作为纯字节流随时可能把一个汉字的 3 字节或一条完整 JSON 切分到相邻两个 `chunk` 中，直接按块解码或解析必然偶发 `UnicodeDecodeError` 与 `JSONDecodeError`。
2. **正确两层缓冲设计**：① 用 `codecs.getincrementaldecoder("utf-8")()` 跨块维持未完结的多字节字符状态；② 用文本缓冲区持续累加，仅在出现完整事件分隔符 `\n\n` 时才切分并解析 `data: ` 后的 JSON 载荷，末尾半截数据留待下一块拼接。

</details>

:::summary 本章核心回顾
- **Python 工程 6 招**：熟练运用 `.get()` 与集合运算、类型注解、`@dataclass(field(default_factory=...))`、`try/except` 容错、`with` 上下文管理器以及 `str`/`bytes` 编解码，即可通读全书 12 阶实战源码。
- **无状态通信与契约**：LLM API 无状态，宿主全权管理 `messages` 列表；使用带 `additionalProperties: false`、`enum` 和清晰单位描述的 JSON Schema / Pydantic v2 约束工具接口。
- **稳健网络层**：按 HTTP 状态码精准分诊（不重试 `400/401/403/422`，对 `429/5xx` 使用 Full Jitter 指数退避）；使用增量 UTF-8 解码与 `\n\n` 帧缓冲解析 SSE。
- **`asyncio` 并发纪律**：记住“餐厅服务员”单线程协作模型，成套使用 `create_task`、`Semaphore`、`wait_for` 与异常隔离，阻塞计算一律卸载至线程池/进程池；严格用环境变量与 `.gitignore` 保护密钥。
:::

延伸阅读：[Python 官方 asyncio 文档](https://docs.python.org/3/library/asyncio.html)、[JSON Schema 规范指南](https://json-schema.org/learn/getting-started-step-by-step)、[JSON-RPC 2.0 规范](https://www.jsonrpc.org/specification)。
