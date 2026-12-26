---
title: MCP、A2A 与 Agent Skills：让不同程序和智能体协作起来
part: 第二篇 · 智能体骨架：工具、协议、状态机与安全
subtitle: MCP Discovery and Transports, A2A Tasks, Agent Skills and Project Instructions
intro: 如果你的 Python 程序想读隔壁实验室的探测器，难道每换一台设备、换一个智能体，就得重写一套接口？从这道集成题出发，我们一起来看三个常被放在一起讨论的名字。
tldr_pain: 你说“帮我分析数据”，对方却回了一句“还缺校准版本”。程序怎么知道该继续刚才的任务，还是重新下单？
tldr_idea: 调用具体工具、委托完整任务、复用操作手册，各有各的约定。先分清你想交给对方多少决定权。
tldr_gain: 在本机读一次模拟通道，跟踪一份需要补充资料的分析报告，并把常用的排查流程写成可复用的技能。
lab: false
workbench: true
---

## 5.1 四个智能体，八套工具，真得写 32 份接口吗？

前一章里，你只要写 `files["calib.cfg"]`，就能拿到模拟校准表。现在，隔壁小组也看中了这份程序。他们想把探测器接到你的智能体上，还希望桌面助手、网页控制台和后台值守程序都能读取同一份数据。

“把函数复制过去不就行了吗？”如果四套程序都用相同版本的 Python，大家也都能访问同一份文件，确实可以先这样做。可一旦仪器换了驱动、配置换了位置，四份副本由谁来改？若其中一套程序用的是另一种语言呢？

更省事的办法，是让掌握数据的那台机器负责查询，其他程序发消息来问。两个正在运行的程序各有自己的内存，不能直接拿对方字典里的值，所以大家要约好怎样提问、怎样回答、出错了又该怎么说。这套约定就是**协议**。

:::intuition 试算一下，约定一套通用接口能省多少事
有 $M=4$ 种宿主，要接入 $N=8$ 种服务。若每一对都单写一份转换程序，俗称“胶水代码”，就要维护 $4\times8=32$ 份。若四种宿主都能说同一种“普通话”，每个服务也只要学会这一种说法，理想情况下就只需 $4+8=12$ 份适配器。

最直观的好处在第九台设备到来时才看得出来。原来要为它写四份接口，现在只需让它接入已有约定。节省的是重复开发。四种宿主是否都能正确读数、单位是否一致，仍要分别验证。
:::

再把“请帮我完成一次校准”拆开看看。你可能只想让对方读一个数字，也可能希望对方自己调查异常、出一份报告，还可能只需要把经验留给下次实验。对照下表，先把三件事分清楚。

| 实验室里提出的要求 | 合适的约定 | 谁负责最后的决定 |
| :--- | :--- | :--- |
| “帮我取第 1 路的读数。” | MCP（Model Context Protocol）让不同宿主访问工具、资源和提示模板。 | 宿主核对授权，工具端复核权限并返回数值。 |
| “请另一个团队分析这两路数据，信息不够时再问我。” | A2A（Agent2Agent）发现另一位智能体及其能力，发送消息或委派任务。 | 对方决定如何分析，本方按约定检查成果。 |
| “下次碰到同样的日志，仍按这个次序核对。” | Agent Skills 的 `SKILL.md` 封装规程，`AGENTS.md` 说明项目约定。 | 宿主选择加载哪些文件，执行器始终独立检查权限。 |

三者可以各自使用。只在一个程序里做一个简单计算，直接调用函数最快。已有成熟命令行工具时，也可以只开放受限的固定命令。若多台客户端要共同发现工具、接收图像和结构化输出，才值得评估标准协议带来的收益。

![先找宿主内的 Client，再沿箭头区分调用工具、委派分析与返回结果。](../assets/diagrams/05-mcp-a2a-architecture.svg)

## 5.2 MCP 像一排通用接口，谁来插上这根线？

初学 MCP 时，最容易把 Host、Client、Server 混在一起。想象桌上一台笔记本电脑，左边插着相机，右边插着移动硬盘。你只操作同一台电脑，电脑却要分别和两个外设打交道。

- **Host（宿主）**像整台笔记本。这里是你写的主程序，它和你对话，调用模型，也管着权限和审批。
- **Client（客户端）**像电脑里负责某个接口的控制器。它把“查一下第 1 路”按约定写成消息，并把收到的结果交回宿主。
- **Server（服务端）**像提供某种能力的外设。它背后可以接模拟器、文件库，甚至只是一个返回固定读数的 Python 函数。

这也解释了为什么一个宿主里常有多个 Client，各自负责一个 Server。在同一台电脑上就能试。让 Python 再启动一个程序，双方通过标准输入和标准输出（`stdio`）逐行传递 JSON 就可以了。这里还有一个实际的小坑。服务端如果顺手用 `print` 输出“收到请求啦”，客户端就会把它也当成一条 JSON。调试内容请写到标准错误流。

### 先跑一次，再解释两种版本

在仓库根目录运行下列命令，看看第 1 路和第 9 路各自得到什么回答。用的是第 00 章轨道 B 安装好的 SDK。手边只有浏览器的话，也可以对照表格，在图下方的交互面板里试一遍。

```bash
uv run python labs_ecosystem/04_fastmcp_server_client.py --probe
```

同一份[服务代码](../labs_ecosystem/04_fastmcp_server_client.py)，分别开启独立的 stdio 连接。观察下面三件事。表中的版本来自教材环境的 `mcp 2.4.1`，升级 SDK 后要重新核对。

| 如何开始对话 | 本例使用的协议版本 | 读取 1 号通道 | 读取 9 号通道 |
| :--- | :--- | :--- | :--- |
| 现代发现 `server/discover` | `2026-07-28` | 成功，归一化功率 0.982 | 工具返回错误 |
| 旧版握手 `initialize`，随后 `notifications/initialized` | `2025-11-25` | 同一结果 | 同一错误 |

如果你注意到终端里打印的是 `channel=1 (int)  isError=False`，先别急着找错。它问的是“出错了吗？”所以这里的 `False` 恰恰表示第 1 路读取成功了。第 9 路根本不存在，读出 `True` 才说明预期的错误被发现了。

你还会看见 `True`、`1.0`、`'1'` 三行，它们的 `isError` 也应当为 `True`。口头说的“第一路”，在程序里只能用整数 1 表示。为什么还要拦住数值相等的 `1.0`？5.3 写服务端时，我们会追到这个检查实际发生的那一行。

再看表格第一列。明明两次都走 stdio，为什么一句以 `server/discover` 开头，另一句却是 `initialize`？就像你用同一部电话，既能说中文也能说英文。**传输方式决定消息怎样送达，协议代际决定消息需要写什么。** `mcp 2.4.1` 是安装的 Python 包版本，`2026-07-28` 是报文规则的修订号。两者无需长得一样。

**第一遍请先看懂通道 1 和 9 的差别。** 接着在 5.4 跟完一次补问，读 5.5 的技能示例，再做 5.6 的模拟。等你要自己写客户端或接远端服务时，再回头逐字段看下方报文和 5.3 的 HTTP 细节。

若误运行 `--stdio` 后终端一直等待，这是服务端在等客户端送来消息。结束该本地进程后改用 `--probe`。两种协议各测试四个不合法的参数，所以你可能会先看到八行 `rejected arguments`。再看通道 1 和 2，它们应当成功返回读数。

![同一传输可承载不同协议代际。下方的 A2A 任务暂停后要带原任务编号继续。](../assets/diagrams/05b-mcp-a2a-sequence.svg)

先保持通道号为 1，只切换第一条消息，预测版本号与读数中哪一个会改变。再固定版本，换成通道 9。把两个因素分开改变，才能判断出错的是协议还是参数。

### 读懂现代版本的一次请求

本节采用 [MCP 2026-07-28 基础规范](https://modelcontextprotocol.io/specification/2026-07-28/basic)。现代请求携带自己的元数据，已知版本时可以直接调用。若需确认能力，先用 `server/discover`。下例是教学构造的完整请求对象，换行便于阅读。经 stdio 发送时应压成单行。

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/list",
  "params": {
    "_meta": {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientInfo": {"name":"lab-reader","version":"1.0"},
      "io.modelcontextprotocol/clientCapabilities": {}
    }
  }
}
```

这么多字段，服务端首先关心哪几个？先把下面那段 `_meta` 用手挡住，外面只剩一封按 JSON-RPC 2.0 约定写的短信。`id: 1` 是这封信的编号，`method: "tools/list"` 是在问“你有哪些工具？”同一个发送方不能同时发出两封还没等到答复、编号又相同的信，否则回信就对不上了。

现在再看 `params._meta`。新版允许你上来就提问，省掉了事先商量版本的握手，那对方怎么知道你说的是哪个版本？答案就在这里。每次请求都要写清协议版本和客户端能力，客户端信息也建议附上。能力栏的 `{}` 表示没有声明额外能力。这里的名称像来信上的署名，不能单凭署名决定授予权限。

下面给出一个简化的工具列表响应。只保留一个工具，字段名与后文一致。`enum` 把允许值限制为 1 和 2。

```json
{
  "jsonrpc":"2.0","id":1,
  "result":{
    "resultType":"complete",
    "_meta":{"io.modelcontextprotocol/serverInfo":{"name":"sim","version":"1.0"}},
    "tools":[{
      "name":"read_detector_channel",
      "description":"读取模拟通道的归一化功率",
      "annotations":{"readOnlyHint":true,"destructiveHint":false},
      "inputSchema":{
        "type":"object",
        "properties":{"channel":{"type":"integer","enum":[1,2]}},
        "required":["channel"]
      }
    }]
  }
}
```

接着构造一个越界请求。这里刻意让客户端送出错误参数来观察服务端的反应。实际宿主也可以在本地先拒绝。留意第 04 章函数调用的 `arguments` 是 JSON 字符串，这里的 `arguments` 已经是一个对象。

```json
{
  "jsonrpc":"2.0","id":2,"method":"tools/call",
  "params":{
    "name":"read_detector_channel","arguments":{"channel":9},
    "_meta":{
      "io.modelcontextprotocol/protocolVersion":"2026-07-28",
      "io.modelcontextprotocol/clientInfo":{"name":"lab-reader","version":"1.0"},
      "io.modelcontextprotocol/clientCapabilities":{}
    }
  }
}
```

```json
{
  "jsonrpc":"2.0","id":2,
  "result":{
    "resultType":"complete","isError":true,
    "content":[{"type":"text","text":"通道编号只能为 1 或 2。"}]
  }
}
```

这个响应同时出现了 `complete` 和 `isError: true`。前者说明本次请求有了最终结果，后者说明工具未成功读到数据。拿到回应与拿到有效测量值是两件事。

| 看到的信号 | 能推断什么 | 处理方式 |
| :--- | :--- | :--- |
| 网络超时，未收到 JSON | 请求结果未知 | 核对连接与操作记录，写入类请求不得盲目重发。 |
| 顶层 `error`，如 `-32601` | RPC 方法不存在 | 检查方法名和版本。请求结构不合法、工具名未知等也走协议错误通道。 |
| `result.isError=true` | 收到了工具错误 | 按[工具错误规范](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)读取可操作提示。若原任务确实授权读取 1 号通道，用新 RPC ID 修正。 |
| `result.isError=false` | 工具声明调用成功 | 再核对通道、单位、时间戳与有效范围。成功的空查询是否可用，由任务决定。 |

### 工具、资源和提示模板如何分工

- **Tools** 通过 `tools/list` 发现、`tools/call` 调用。查询通道号需要传入参数，适合做成工具。工具也可以只读。
- **Resources** 通过 `resources/list` 发现、`resources/read` 读取。`lab://status/runtime` 是一个 URI，即资源的标识符。已有校准记录或手册适合让宿主按地址读取。若支持订阅，还可按版本和能力监听更新。
- **Prompts** 通过 `prompts/list` 和 `prompts/get` 提供可复用提示模板。例如由实验员选择“按日期生成复盘报告”，先预览其中要填的字段。

:::tip 进阶阅读 · 长任务、补问与图像
[版本与扩展协商](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)决定哪些扩展可以用。MCP Apps 可以在支持它的宿主中显示隔离面板。工具输出可同时含结构化 `structuredContent` 和 `image` 图像块。补问（Elicitation）可用表单收集普通字段，或在受信页面完成授权，不能要求用户把密码交给模型。现代多次往返请求把补问放在需要输入的结果中。

[Tasks 扩展](https://modelcontextprotocol.io/extensions/tasks/overview)适用于需要脱离当前请求继续的任务。用 `taskId` 查 `tasks/get`，收到 `input_required` 时按 `inputRequests` 补充信息并调用 `tasks/update`。`tasks/cancel` 是协作式取消。即便对方收到了请求，也还要确认工作是否停止。稍后 A2A 也有任务 ID，注意二者是不同协议。
:::

## 5.3 进阶回读 · 同一条请求，为什么换台服务器就找不到会话了？

假设你在实验室前台 A 领了取件号，回来时排到窗口 B。B 翻遍自己的登记簿也找不到你。只要三个窗口各自记账，轮到谁接待就成了关键问题。

把三个窗口换成三台服务器，负责分配请求的程序就叫**负载均衡器**。若旧版服务把会话只存在 A 的内存里，后续请求落到 B 或 C，就可能看到 `Session not found`。让同一会话的后续请求尽量回到 A，叫**粘性路由**。还有一种思路，把确实需要跨请求保存的任务状态放进共享存储，让每次请求都明确带上要查的编号。

想一想，三台机器都把门牌改成 `/mcp`，就能查到别人的登记簿了吗？带着这个问题看下表。

| 方式 | 数据怎样走 | 状态问题 |
| :--- | :--- | :--- |
| stdio | 本机子进程通过管道读写，每行一条 JSON 消息 | 现代请求仍自带协议元数据。进程存在不代表它知道当前是哪位用户的实验。 |
| 早期 HTTP + SSE | 常见做法是 GET 接收事件、POST 发送消息，分两个端点 | 若服务端依赖本机内存中的连接状态，要考虑路由与故障恢复。 |
| 旧代 Streamable HTTP | 一个 MCP 端点，可有 `Mcp-Session-Id` | 仍可能使用旧版握手，不能仅看 URL 判断版本。 |
| 现代 Streamable HTTP | 每条请求单独 POST，可返回 JSON 或传送 SSE 事件 | 请求自包含。实验任务、权限、预算与操作记录仍需由应用管理。 |

### 把同一次读取改写成 HTTP

这是 [Streamable HTTP 规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)下的教学示意，省去内容长度和具体认证信息。逐项对照请求头与正文的协议版本、方法、名称。

```text
POST /mcp HTTP/1.1
Host: telemetry.example
Content-Type: application/json
Accept: application/json, text/event-stream
MCP-Protocol-Version: 2026-07-28
Mcp-Method: tools/call
Mcp-Name: read_detector_channel

{
  "jsonrpc":"2.0","id":3,"method":"tools/call",
  "params":{
    "name":"read_detector_channel","arguments":{"channel":1},
    "_meta":{
      "io.modelcontextprotocol/protocolVersion":"2026-07-28",
      "io.modelcontextprotocol/clientInfo":{"name":"lab-reader","version":"1.0"},
      "io.modelcontextprotocol/clientCapabilities":{}
    }
  }
}
```

`Mcp-Name` 必须与正文一致。在 `tools/call` 和 `prompts/get` 中它对应 `params.name`，在 `resources/read` 中对应 `params.uri`。把头部工具名改成另一个名字，正文不动，服务端应拒绝不一致的报文。

返回单个 JSON 时直接按 ID 读取结果。返回 `text/event-stream` 时沿同一次响应接收相关通知和最后的结果，不能把进度条到 100% 当成成功收据。若流意外中断，现代 HTTP 传输将断开视作取消该请求。取消并不能撤销已经发生的外部动作，恢复时仍要查记录。

远端还需校验请求来源和授权。OAuth 允许用户委托应用在约定范围内访问资源。比如签发给“查询日志”服务的令牌，不能交给另一个分析服务使用。这就是检查**令牌受众**的意义。本机 stdio 则需要限制子进程可继承的凭据、目录和系统权限。

:::warning 遇到版本不兼容
兼容两代的 stdio 客户端可先探测 `server/discover`。若收到现代协议的 `-32022` 版本错误，应从服务端列出的版本中选择共同支持的现代版本。其他符合旧版回退条件的错误才进入旧握手。HTTP 还要看状态码及响应体，按[兼容流程](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)判断。不要把所有失败都降级重试，更不能因权限不足而改用另一条未授权路径。

`readOnlyHint` 等信息来自服务端。宿主应复核服务身份、权限、工具定义和实际动作，不能仅凭这些声明放行。
:::

### 函数名前的 @ 是谁加上去的？

你写好一个 `read_detector_channel` 函数，客户端怎么知道有它？总得有一张登记表，写清工具名称和对应的 Python 函数。我们先自己做一张，暂时只登记一个函数。

```python
tools = {}

def register(fn):
    tools[fn.__name__] = fn
    return fn

def read_detector_channel(channel):
    readings = {1: 0.982, 2: 0.018}
    return readings[channel]

read_detector_channel = register(read_detector_channel)
print(list(tools))
print(tools["read_detector_channel"](1))
```

运行后，第一行是 `['read_detector_channel']`，第二行才是 `0.982`。`fn.__name__` 取的是函数名字，`tools` 里存的是函数本身。直到最后拿出函数、在后面加上 `(1)`，才真正读取通道。

代码里的 `read_detector_channel = register(read_detector_channel)` 可以换一种写法。把这一行删掉，在 `def read_detector_channel` 正上方单独写一行 `@register`，就得到了 Python 的**装饰器**。这里装饰器做的事很简单，定义函数时顺手替它登记，再把函数还回来。

接到 SDK 上时，我们把登记表交给 `MCPServer` 管理。下面的 `@mcp.tool(annotations=...)` 看起来更长，其实只是先调用 `mcp.tool(...)` 取得登记函数，再把它用在下一行定义的函数上。若把注解对象取名为 `hints`，把装饰器展开，就相当于先写 `register = mcp.tool(annotations=hints)`，再定义函数，最后写 `read_detector_channel = register(read_detector_channel)`。`@mcp.resource(...)` 的道理也一样。

### 用 SDK 接收客户端请求

在仓库根目录把下面代码另存为 `reader.py`，运行 `uv run python reader.py`。启动后程序在等第一条请求。要看一问一答的完整过程，用 5.2 的 `--probe` 运行配套客户端和服务端。对照前面的 JSON，留意 `read_only_hint` 怎样变成了传输时的 `readOnlyHint`。

还有个看似多余的细节。通道只有 1、2，直接标成 `Literal[1, 2]` 不就行了？在 Python 里试试 `True == 1` 和 `1.0 == 1`，你会发现两次比较都成立。如果 SDK 在调用函数前已经把输入换成了整数 1，哪怕你在函数体第一行检查类型，也已经看不出原来传进来的是什么了。

因此我们把要求提前写到**接收参数**的那一步。先读 `Channel` 这行，`Annotated` 允许在类型后附上额外说明。这里要求 `int`，用 Pydantic 的 `Field(strict=True)` 拒绝转换其他类型，`ge=1` 表示大于等于 1，`le=2` 表示小于等于 2。既是整数，又在这个闭区间内，就只剩下 1 和 2。

```python
from typing import Annotated
from pydantic import Field
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

Channel = Annotated[int, Field(strict=True, ge=1, le=2)]
mcp = MCPServer("sim")

@mcp.tool(annotations=ToolAnnotations(
    read_only_hint=True, destructive_hint=False,
    idempotent_hint=True, open_world_hint=False,
))
def read_detector_channel(channel: Channel) -> dict:
    """读取指定模拟通道的归一化功率。"""
    if type(channel) is not int or channel not in (1, 2):
        raise ValueError("通道只允许 1 或 2")
    return {"channel": channel, "normalized_power": {1: 0.982, 2: 0.018}[channel]}

@mcp.resource("lab://status/runtime")
def runtime_status() -> str:
    """读取模拟服务的健康状态。"""
    return '{"state":"healthy"}'

if __name__ == "__main__":
    mcp.run(transport="stdio")
```

把整数 `1`、`2` 和另外四种输入 `True`、`1.0`、`"1"`、`9` 依次走一遍 stdio，预期只有前两次会读到数据。前三个错误都在考类型，最后一个错误才在考范围。上面手写的 JSON 例子用 `enum` 说明可用通道，SDK 则会根据这段注解生成整数上下界。判断参数是否真的被挡住，还要把调用送到服务端，单看生成的说明书或直接在 Python 里调用函数，都测不到中间的参数转换。

## 5.4 A2A · 从“帮我读一下”到“这份分析交给你了”

现在你拿到了两个数，0.982 和 0.018。只想求差值，用 Python 一减就行。可如果你希望隔壁小组先确认这两路数据能不能放在一起比较，再替你写出结果，事情就不同了。对方可能要查记录、等人确认，也可能先回一句“这两路用的是同一版校准吗？”

你当然不想每收到一句补问就重开一个任务。对方也没有必要把内部工具、数据目录和整段对话都交给你。这就是 A2A 适合处理的协作情形。

先读对方的 **AgentCard**，这份能力名片可从约定的 `/.well-known/agent-card.json` 获取。下面采用 [A2A v1.0 JSON-RPC 绑定](https://a2a-protocol.org/v1.0.0/specification/)，地址为示例。`version` 是服务实现版本，`protocolVersion` 才是约定的 A2A 版本。

```json
{
  "name":"Pair Analyst","description":"检查两路模拟功率和校准版本",
  "version":"1.2.0",
  "supportedInterfaces":[
    {"url":"https://analysis.example/a2a","protocolBinding":"JSONRPC","protocolVersion":"1.0"}
  ],
  "capabilities":{"streaming":false},
  "defaultInputModes":["text/plain"],
  "defaultOutputModes":["text/plain","application/json"],
  "skills":[{
    "id":"pair-check","name":"双通道检查",
    "description":"核对校准后计算两路读数之差","tags":["power","calibration"]
  }]
}
```

客户端选定接口后，在本例每次 HTTP 请求中声明 `A2A-Version: 1.0`。接下来按顺序读四份消息。每次先找最外层的 `id`，再找任务 ID 和消息 ID。

**第一步，发出委托。** 用户发出消息 `m1`，这封请求的编号是 10。此时对方还没接单，自然也没有任务编号可填。

```json
{
  "jsonrpc":"2.0","id":10,"method":"SendMessage",
  "params":{"message":{
    "role":"ROLE_USER","messageId":"m1",
    "parts":[{"text":"归一化功率为 0.982、0.018，请校验后计算差值。"}]
  }}
}
```

**第二步，收到补问。** 最外层的 10 告诉我们，这正是上一条请求等的答复。再往里看 `result.task`，对方给这件工作编了号 `t1`，把相关对话归到 `c1`。此时你手里有了任务号，却还没有拿到分析报告。

```json
{
  "jsonrpc":"2.0","id":10,
  "result":{"task":{
    "id":"t1","contextId":"c1",
    "status":{"state":"TASK_STATE_INPUT_REQUIRED","message":{
      "messageId":"m2","role":"ROLE_AGENT","taskId":"t1","contextId":"c1",
      "parts":[{"text":"两路是否都使用校准版本 v3？"}]
    }}
  }}
}
```

**第三步，查过记录再补答。** 如果你是接单的同学，突然收到一句“两路均为 v3”，怎么知道它说的是哪次实验？这就是下面两个老编号 `t1`、`c1` 的用处。请求和消息本身则分别换成了 11 和 `m3`。

```json
{
  "jsonrpc":"2.0","id":11,"method":"SendMessage",
  "params":{"message":{
    "role":"ROLE_USER","messageId":"m3","taskId":"t1","contextId":"c1",
    "parts":[{"text":"已查记录，两路均为 v3。"}]
  }}
}
```

**第四步。** 对方完成工作，返回带标识的交付物（Artifact）。宿主再检查任务、校准版本、字段和数值，复算 $0.982-0.018=0.964$。两路之差并不自动等于第 20 章要估计的干涉可见度。

```json
{
  "jsonrpc":"2.0","id":11,
  "result":{"task":{
    "id":"t1","contextId":"c1","status":{"state":"TASK_STATE_COMPLETED"},
    "artifacts":[{
      "artifactId":"a1","name":"check.json",
      "parts":[{"data":{"calibration":"v3","difference":0.964}}]
    }]
  }}
}
```

若问题只是“支持哪类报告”，也可能直接收到消息，无需创建任务。例如下面是另一条请求的答复。

```json
{
  "jsonrpc":"2.0","id":12,
  "result":{"message":{
    "messageId":"m4","role":"ROLE_AGENT",
    "parts":[{"text":"目前支持双通道校准检查。"}]
  }}
}
```

| 遇到的结果 | 下一步 |
| :--- | :--- |
| `result.message` | 处理直接答复，不假设一定有任务可轮询。 |
| `TASK_STATE_SUBMITTED` 或 `TASK_STATE_WORKING` | 保存任务标识，按接口约定查询或订阅。 |
| `TASK_STATE_INPUT_REQUIRED` 或 `TASK_STATE_AUTH_REQUIRED` | 补充经核验的信息，或转入受信认证流程。不要在消息正文发送密钥。 |
| `TASK_STATE_COMPLETED` | 独立验收成果。若数值不对，记录验收失败，不能修改对方已终止的任务。 |
| `TASK_STATE_FAILED`、`TASK_STATE_CANCELED`、`TASK_STATE_REJECTED` | 记录终态及原因，决定是否另建任务。 |

把 A2A 委托封装成宿主的一个 MCP 工具也可以。此时模型调用 ID、MCP RPC ID、A2A RPC ID 与持久任务 ID 各自有不同的寿命，日志应记录它们的对应关系。

## 5.5 Agent Skills · 为什么不把所有操作手册都贴进系统提示词？

你刚排查完一次接口超时，下一次又要把同样的排查步骤从头交代一遍。最省心的办法似乎是把整套手册写进系统提示词。可如果课题组已经积累了三十套手册，今天仅仅想读个数字，也要把三十套全带上吗？

想想你平时怎么查一本实验指导书。先看目录，找到“仪器无响应”再翻到那一页，只有屏幕真报出某个错误码，才会去查最后的附表。这正是下面要讲的渐进式披露。

2026 年 10 月 22 日，[Linux 基金会公告](https://www.linuxfoundation.org/press/agentic-ai-foundation-announces-four-new-projects-agent-skills-open-responses-openenv-and-opensandbox)介绍了 Agentic AI Foundation（AAIF）新接纳的四个项目，包括 Agent Skills、Open Responses、OpenEnv、OpenSandbox。它们分别关注技能、模型接口、训练环境和执行环境。阅读生态图时应分清项目治理归属、文件约定、报文标准和宿主实际支持的能力。

`AGENTS.md` 记录项目的构建、测试和目录约定。支持此文件的宿主会按各自规则选取作用域。一个 [Agent Skill](https://agentskills.io/specification) 则是一份可以独立复用的工作规程，包含 `SKILL.md`，还可以带参考资料和经审查的脚本。A2A 名片里的 `skills` 只是对外能力描述，不会自动安装这些文件。

**渐进式披露**先让宿主读名称和简短用途，命中任务后再读正文，遇到罕见情况才取长表。假设 30 个技能各有 1200 token 正文，索引各 50 token。全文共 $30\times1200=36000$，索引加一份正文是 $30\times50+1200=2700$，少了 $92.5\%$。实际长度由分词器、触发次数与宿主实现决定。安装目录也要查对应产品的规则，不要假定所有工具扫描同一路径。

```text
skills/diagnose-timeout/
├── SKILL.md
├── references/
│   └── codes.md
└── scripts/
    └── summarize_log.py
```

下面是规程草案，顶部 `---` 包围的键值对叫 YAML 前置元数据。示意脚本需团队另行实现和审查。

```markdown
---
name: diagnose-timeout
description: 分析已脱敏的本地延迟日志，适用于超时或 504，不处理 401、403 或访问授权。
---
1. 检查记录是否含时间、耗时单位、任务编号与状态码。缺字段时停下补问。
2. 用批准的本地工具按相同时间窗汇总耗时、样本数和限流次数。
3. 附上可定位原始记录的编号，区分观察到的事实和暂时的解释。
4. 没有足够样本时返回证据不足。禁止自行更改超时参数或发送日志。
```

试用“接口超时”“认证失败”“查昨天的温度”三条需求检验触发范围。只有第一条适用。描述太宽会让后两条也加载正文，只有正例又容易忽略例外。把长错误表留给 `references`，重复计算交给已审查脚本。技能里的文字不能扩大用户和工具的权限。

## 5.6 动手实验 04 · 通道不存在，究竟该改程序还是改参数？

```bash
python labs/04_mcp_a2a_skills.py --offline
```

打开[轨道 A 的源码](../labs/04_mcp_a2a_skills.py)，沿着 `run_demo` 看它怎样取技能说明、读通道，再把结果交给分析任务。它把服务端写成同一个进程里的对象，便于你给请求换一个字段，立刻看见错误。想知道消息到了另一个进程会怎样，再用 5.2 的轨道 B 探针沿 stdio 跑一遍。

[[workbench:stage-04]]

### 改动一个字段，分辨三种失败

在仓库根目录运行下例。眼尖的同学可能已经发现，A 轨把工具简写成 `read_channel`，B 轨注册的名称是 `read_detector_channel`。这也正是每接一个新服务都先查工具表的原因。这里用一个 `headers` 字典代表 5.3 的三项路由头，直接交给模拟服务做比对。

```python
import importlib
import sys
sys.path.insert(0, "labs")
lab = importlib.import_module("04_mcp_a2a_skills")
server = lab.MiniMCPServer()
headers = {"MCP-Protocol-Version": lab.MODERN,
           "Mcp-Method": "tools/call", "Mcp-Name": "read_channel"}
for i in range(1, 5):
    req = lab.modern_request(i, "tools/call", name="read_channel",
                             arguments={"channel": 9 if i == 2 else 1})
    h = headers.copy()
    if i == 3:
        h["Mcp-Name"] = "other_tool"
    if i == 4:
        del req["params"]["_meta"][lab.CAPABILITIES]
    reply = server.handle(req, headers=h)
    if "error" in reply:
        print(i, "protocol", reply["error"]["code"])
    else:
        print(i, "tool error?", reply["result"]["isError"])
```

预期输出依次是 `1 tool error? False`、`2 tool error? True`、`3 protocol -32020`、`4 protocol -32602`。第 2 条请求仍收到工具结果。第 3 条是头部和正文不一致，第 4 条缺少客户端能力。真实的现代 HTTP 服务对后两类请求还应返回 400 状态。A 轨的 A2A 部分在本地演示读取通道 1 后补交读数，§5.4 则把补问扩展到两路读数的校准来源。

**独立练习**　把 §5.4 的四份 JSON 依次保存到一个本地数组，检查 10 和 11 两组请求与响应的 ID，确认两轮始终关联 `t1`。故意将最后一份的任务号改成 `t2`。即使数值仍为 0.964，程序也应拒绝归档。再改成直接答复，确保程序不会尝试读取不存在的 `task` 字段。

## 思考练习

<details><summary>思考练习 1 · 同一个 tools/call 请求，缺失必要的协议元数据与通道号为 9 有什么区别？</summary>

现代请求缺少必填协议版本或客户端能力，属于请求格式错误，应返回顶层 `error`，代码为 `-32602`。若消息结构正确、工具存在，但所给通道不在该工具允许的范围内，本例服务返回 `result.isError=true`。前者先修客户端，后者先核对任务需要的正确通道。两种失败都不能写入一条值为零的测量记录。

</details>

<details><summary>思考练习 2 · 旧服务器 A、B、C 各自保存会话。一条会话只存在 A，后续每次独立、等概率选一台。失败概率是多少？单端点能否自动解决？</summary>

只有落到 A 才成功，因此失败概率为 $1-1/3=2/3$。若严格轮流分配，单次结果由顺序决定，不能套独立抽样的解释。只合并 URL 不会搬走 A 私有的状态。现代版本用每次请求的元数据消除对旧握手的依赖，应用自己的任务进度还要由显式标识和持久记录维持。

</details>

<details><summary>思考练习 3 · 兄弟团队只需要最终报告。开放 14 个工具、一个报告工具、一个 A2A 服务，如何取舍？</summary>

若对方需要组合每个步骤，14 个工具最灵活，要管理更多的选择、权限与兼容性。固定流程可封成一个报告工具，能减少内部细节泄露和接口耦合。若对方要长期独立规划、补问并提交多个成果，A2A 能明确表达任务状态与交付物。三种方案都不能向调用者分发底层凭据，都需独立验收。

</details>

:::summary 本章核心回顾
先分清工具、委托和规程的职责。MCP 传输方式与协议版本分别选择。收到了响应，仍要检查工具是否成功。A2A 可以直接答复或返回任务，继续任务时保留任务标识。下一章把这些状态保存下来，看看重启后该从哪里继续。
:::
