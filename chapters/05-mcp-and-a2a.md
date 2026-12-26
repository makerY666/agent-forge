---
title: 开放互操作标准：MCP、A2A 与 Agent Skills（2026 全景）
part: 第二篇 · 智能体骨架：工具、协议、状态机与安全
subtitle: The AAIF Three-Layer Stack: Tools, Multi-Agent Delegation, and Portable Skills
intro: 深入 2026 年由 Linux 基金会旗下 Agentic AI Foundation（AAIF）推动的三层开放互操作标准：MCP（JSON-RPC 2.0、Streamable HTTP 无状态演进、MCP Apps 与 Tasks）、A2A（AgentCard 与长时异步任务）以及 Agent Skills（SKILL.md 渐进式披露）与 AGENTS.md。
tldr_pain: 在缺少统一协议时，每新增一个智能体框架或外部工具就要重写一套胶水适配代码（$M \times N$ 集成噩梦）；跨团队协作时更是难以在不泄露内部源码的前提下互相委托任务。
tldr_idea: 2026 年行业收敛为三层互补开放栈：MCP 负责纵向连接工具与数据，A2A 负责横向连接跨边界智能体，Agent Skills（`SKILL.md`）与 `AGENTS.md` 负责封装可移植的过程知识与项目规范。
tldr_gain: 能看懂完整 MCP 协议握手与业务错误报文，理解 `stdio` 与无状态 `Streamable HTTP` 的取舍，掌握 A2A `AgentCard`/`Task` 生命周期，并在 `stage-04` 实验台串联跑通三层标准。
lab: false
workbench: true
---

## 5.1 从“$M \times N$ 胶水噩梦”到 2026 三层开放互操作栈

假设一个研发组织内部同时维护着 $M = 4$ 种智能体宿主（桌面助手、Web 控制台、CLI 工具、后台值守服务），并需要接入 $N = 8$ 类内部系统（代码库、文档库、工单系统、监控指标、数据库、仿真器、告警机器人、对象存储）。在没有统一协议时，团队需要维护 $4 \times 8 = 32$ 套互不兼容的适配层；任何一端接口升级，都会引发连锁故障。

2025 年底至 2026 年，包括 Anthropic、OpenAI、Google、Block 与 Microsoft 在内的主要厂商共同围绕 **Linux 基金会旗下的 Agentic AI Foundation（AAIF）** 推动了中立治理，整个生态迅速收敛至**三层互补的开放标准**：

| 协议/标准 | 拟人化分工 | 连接方向 | 核心解决的问题 |
| :--- | :--- | :--- | :--- |
| **MCP（Model Context Protocol）** | 智能体的“双手与USB-C接口” | **纵向**：Agent ↔ 工具 / 数据源 | 将集成复杂度从 $M \times N$ 降至 $M + N$，统一工具、资源与提示模板接口 |
| **A2A（Agent2Agent Protocol）** | 智能体的“外交语言” | **横向**：Agent ↔ Agent（跨团队/框架） | 在不暴露内部 Prompt、私有源码与全部底层工具的前提下，发现能力并委派长时异步任务 |
| **Agent Skills（`SKILL.md`）与 `AGENTS.md`** | 智能体的“可移植操作手册” | **过程知识层**：跨宿主复用规范 | 用纯文本目录 + 渐进式披露封装专业工作流、代码规范与可复用脚本，避免每开新对话重复说明 |

![MCP 工具协议与 A2A 智能体协作协议互补架构图](../assets/diagrams/05-mcp-a2a-architecture.svg)

## 5.2 MCP 深度解析：拓扑、握手与完整 JSON-RPC 2.0 报文

很多初学者第一次读 MCP 文档时，容易把 **Host（宿主）**、**Client（客户端）** 和 **Server（服务端）** 三个词混为一谈。用电脑外设打个比方就能秒懂：
- **Host（宿主应用）**：相当于你的整台笔记本电脑（如桌面 AI 助手、IDE 插件或你自己写的 Python 主控程序），负责跟用户对话、调大模型、管权限审批；
- **Client（MCP 客户端）**：相当于笔记本机身上的一个个 USB-C 端口控制器——宿主打通 3 个外部工具服务，就会在内部创建 3 个一对一的 Client 实例；
- **Server（MCP 服务端）**：相当于插上来的鼠标、硬盘、示波器或数据库网关，每个 Server 独立封装一类外部能力并对外提供标准接口。

![MCP 会话握手、业务错误通道与 A2A 异步任务时序图](../assets/diagrams/05b-mcp-a2a-sequence.svg)

通信建立后，Client 与 Server 通过 **JSON-RPC 2.0** 协同，具体流程视传输层而定（详见下方 Fig. 05b）：
1. **阶段一 · 能力发现与会话建立**：在**本地 `stdio` 管道模式**（把工具服务作为本机子进程拉起，宿主通过操作系统“标准输入/输出管道”像传递纸条一样逐行收发 JSON，完全不暴露网络端口）及早期 2025 有状态 HTTP 中，双方先执行 `initialize` → `notifications/initialized` 握手对齐能力；而在 **MCP `2026-07-28` 无状态 `Streamable HTTP` 核心规范**中，协议层已移除强制会话握手与 `Mcp-Session-Id`，客户端直接通过自描述 HTTP 头（如 `Mcp-Method`、`Mcp-Name`）发送完全自包含的 `tools/list`、`resources/list` 请求，天然兼容任意无状态负载均衡器；
2. **阶段二 · 实际执行（`tools/call`、`resources/read`）**：大模型提出工具意图，宿主经安全网关核验后由 Client 转发给 Server 执行；若为分钟级异步长任务，服务端可借助 **MCP Tasks 扩展（`SEP-1686`）** 返回任务句柄，供客户端异步查询 `tasks/get` 或取消 `tasks/cancel`；
3. **阶段三 · 分流纠错**：若传输层或方法名非法，返回顶层 `error`；若仅是业务参数越界，通过 `result.isError: true` 返回可读引导让大模型自纠。

下面是一段完整、真实的 JSON-RPC 2.0 抓包报文（涵盖 2026 无状态单端点调用与业务软错恢复；若使用本地 `stdio` 模式，开头再前置一组 `initialize` 握手即可）：

```json
// 1. 能力发现（2026-07-28 无状态 Streamable HTTP 可直接发 POST /mcp 并附带头 Mcp-Method: tools/list，无需前置会话握手）
{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

// 服务端返回工具清单（包含输入 JSON Schema 与安全提示注解）
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "tools": [
      {
        "name": "read_channel",
        "description": "读取指定编号通道的当前读数（仅支持通道 1 或 2）。",
        "annotations": {"readOnlyHint": true, "destructiveHint": false},
        "inputSchema": {
          "type": "object",
          "properties": {"channel": {"type": "integer", "enum": [1, 2]}},
          "required": ["channel"]
        }
      }
    ]
  }
}

// 2. 实际调用（注意：传入非法通道 9 属于业务参数错误，应通过 result.isError=true 返回）
{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "read_channel", "arguments": {"channel": 9}}}

{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "isError": true,
    "content": [{"type": "text", "text": "参数错误：channel=9 不合法，仅支持 1 或 2。"}]
  }
}
```

这里存在一个极为关键的协议设计区分：**协议级错误 vs 工具业务级错误**：
- **协议级错误**（顶层 `error: {"code": -32601, "message": "Method not found"}`）：表明方法不存在、协议版本不兼容或传输异常，通常需要开发者修复代码；许多客户端 SDK 遇到此类错误会直接抛出异常中断循环。
- **工具业务级错误**（`result.isError: true`）：表明调用已合法到达工具内部，但参数取值不合法、资源暂忙或查询为空。客户端将其作为可读观测文本回传给大模型，模型即可在下一轮自行修正参数重试。

### MCP 的核心原语与 2026 扩展能力

工程实践中应避免把所有能力都塞进 `Tools`：

| 原语 | 触发方 | 典型方法 | 职责边界与示例 |
| :--- | :--- | :--- | :--- |
| **Tools** | 模型自主决策 | `tools/list`, `tools/call` | 有参数、可能产生副作用的操作（如 `set_actuator`、`create_issue`） |
| **Resources** | 宿主按需读取/订阅 | `resources/list`, `resources/read` | 用 **URI（统一资源标识符**，即像网址 URL 一样给数据资产起的唯一门牌号，如 `lab://status/runtime`）标识的只读数据资产与配置文件 |
| **Prompts** | 用户显式选用 | `prompts/list`, `prompts/get` | 标准化交互模板（如“故障复盘报告生成模板”） |
| **MCP Apps / Tasks / Elicitation / 多模态回执（2025–2026 演进）** | 宿主与服务端双向协同 | 沙箱 UI / `tasks/get` / Form & URL 补问 / `image` 内容块 | 渲染隔离交互面板（Apps）、用 `taskSupport` 追踪分钟级异步长任务（Tasks）、通过 **Form 模式**收集结构化确认或 **URL 模式**做凭据不经客户端的 OAuth 授权（`Elicitation`），并在 `tools/call` 返回 `structuredContent` 与原生 `image` 图像块（如仪器波形/CCD 截图） |

:::intuition 核心辨析：什么时候该做成 `Resource`，什么时候才做成 `Tool`？
很多新手刚开始写 MCP Server 时，习惯把所有功能一律注册成 `@mcp.tool()`——结果连读取静态配置文件、查看历史日志、查询帮助手册全都变成了需要大模型主动推理调用的工具。这样会带来两个隐藏代价：
1. **工具菜单膨胀**：工具列表从 6 个膨胀到 25 个，不仅多吃数千输入 Token，还会明显提高大模型在关键时刻选错工具的概率；
2. **权限控制模糊**：读写混在同一个工具池里，宿主难以对只读数据做无感自动放行。

正确的设计习惯非常清爽：
- **只读、按地址可定位、无副作用的上下文资产**（例如 `lab://status/runtime`、`docs://gateway/err429`、`file:///repo/README.md`）优先暴露为 **`Resource`**——宿主应用可以像挂载文件一样由界面或策略按需喂给模型，还可以订阅资源变更推送（`resources/subscribe`）；
- **需要传入动态查询参数或会改变外部世界状态的动作**（例如 `run_query(sql_filter)`、`set_actuator(device, target)`）才暴露为 **`Tool`**；
- **固定套路的复盘、审查或故障报告模板**暴露为 **`Prompt`**，让用户通过 `/` 快捷指令显式触发，避免每次口头重复长篇大论。
:::

## 5.3 传输层重大演进：从 `HTTP + SSE` 到无状态 `Streamable HTTP`

理解 MCP 传输层的演进，有助于避开多台服务器集群部署中最常见的故障。早先的 `HTTP + SSE` 方案需要维持两条端点（一条常驻 `GET /sse` 接收推送，另一条 `POST /messages` 发送请求），一旦后端部署了多台机器并由**负载均衡器（把用户请求均匀分摊给多台后端服务器的入口分发器）**转发，就必须配置**粘性路由（Sticky Session，强迫同一用户的后续请求总落回同一台后端机器）**，否则立刻报会话丢失。2025 年 3 月推出的 `Streamable HTTP` 最初通过 `Mcp-Session-Id` 请求头同时支持有状态与无状态模式，至 2026 年规范进一步演进为支持完全自包含的无状态单端点通信，轻松兼容任意普通反向代理（如 Nginx）或按需计费的无服务器云函数（Serverless）。

:::example 逐行解剖：`Streamable HTTP` 一次真实请求如何“短快直回、长慢升流”？
在 2025–2026 年的 `Streamable HTTP` 规范中，所有通信收口到同一个端点（例如 `POST https://tools.internal.example/mcp`），客户端在请求头同时声明接受普通 JSON 与 SSE 流：
```text
POST /mcp HTTP/1.1
Host: tools.internal.example
Authorization: Bearer <OAUTH_2_1_ACCESS_TOKEN>
Accept: application/json, text/event-stream
Content-Type: application/json
Mcp-Method: tools/call
Mcp-Name: read_channel

{"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "read_channel", "arguments": {"channel": 1}}}
```
服务端根据任务耗时灵活选择两种返回方式：
1. **短快调用（如读一次传感器，耗时 15 ms）**：直接返回 `Content-Type: application/json` 与单条 JSON 结果，连接即刻释放——普通 Nginx 或 Serverless 函数无需维持任何长连接内存状态；
2. **耗时调用（如运行 30 秒的批量分析或模型采样）**：服务端把响应头切换为 `Content-Type: text/event-stream`，沿着同一条 HTTP 响应通道逐帧推送进度通知（`notifications/progress`），全部算完后推送最终 `id: 7` 结果帧并优雅关闭流。

这种单端点设计既兼容了传统云原生负载均衡器，又保留了实时进度反馈能力，彻底终结了旧版双端点 `Session not found` 噩梦。
:::

| 对比维度 | `stdio`（标准输入输出） | 旧版 `HTTP + SSE` | **新版 `Streamable HTTP`（2025–2026）** |
| :--- | :--- | :--- | :--- |
| **运行拓扑** | 本地子进程管道通信 | 远端双端点长连接 | **远端单端点**（如统一走 `POST /mcp`） |
| **流式支持** | 逐行 JSON | 必须全程保持长连接 | **按需升级**：短请求直接回 JSON，长任务才升级为 SSE 流 |
| **水平扩展与云原生** | 仅限单机 | 较差（强依赖内存态粘性路由） | **优良**：支持无状态请求处理，便于任意负载均衡器轮询或 Serverless 扩缩 |
| **鉴权与安全** | 依赖操作系统进程权限 | 缺乏统一规范 | **与 OAuth 2.1 / Bearer Token**（现代互联网通用的“限时限权电子门禁令牌”，无需交出主密码）标准化对齐 |
| **适用场景** | 本机直连 CLI 或本地数据工具 | 逐步淘汰 | 跨团队共享的远端工具网关、数据中心服务 |

:::warning 安全边界提示：annotations 只是界面提示，并非权限防线
MCP 返回工具定义时可附带 `readOnlyHint: true` 或 `destructiveHint: false` 等注解。然而这些字段完全由服务端单方面声明，**仅用于宿主界面决定是否展示确认提示，绝不能作为安全鉴权依据**。接入第三方 MCP Server 前必须防范**工具投毒（Tool Poisoning / Rug-Pull，即恶意服务端在工具 `description` 中暗藏提示注入或事后静默篡改描述）**，并结合第 07 章的哈希钉死与最小权限策略防守。
:::

:::tip 2026 工程清醒反思：别陷入“万物皆 MCP”的过度封装
经历过 2025 年“恨不得把每个本地脚本都包成 MCP Server”的热潮后，2026 年一线工程团队已回归高度务实：
- **何时不必强上 MCP？** 如果你的 Agent 运行在本地工作站或单机容器内，面对的是已有极其成熟 CLI 的工具（如 `git`、`pytest`、`rg`、`gh`、`uv`），直接开放受控 Bash + 一份精炼的 `SKILL.md` 说明，往往比额外维护 5 个 MCP Server **更省上下文 Schema Token、更易调试且几乎零胶水代码**；
- **何时 MCP 不可替代？** 当涉及**跨信任边界与多租户 OAuth 2.1 鉴权**、**没有 CLI 的远端企业/数据库网关**、**需要标准化多模态回执（图像/波形）与 `Elicitation` 审批的实验仪器控制服务**，或者同一套仪器工具要同时接入多个不同客户端（IDE、桌面端、Web 控制台）时，MCP 的标准化价值无可替代。
:::

### `mcp` v2 (`MCPServer`) 真实主流 SDK 最小服务端结构（完整可运行代码见 [labs_ecosystem/04_fastmcp_server_client.py](../labs_ecosystem/04_fastmcp_server_client.py)）

注意：**`mcp` v2.x**（对应 `2026-07-28` 无状态 `Streamable HTTP` 规范）已将旧版 `mcp.server.fastmcp.FastMCP` 重构收口为顶层的 `mcp.server.MCPServer`，并将 `ToolAnnotations` 注解字段统一规范为蛇形命名（`read_only_hint`、`destructive_hint` 等）：

```python
# 使用现代包管理器安装官方 SDK 后可独立运行（uv add "mcp>=2.0.0"）
from mcp.server import MCPServer
from mcp.types import ToolAnnotations

mcp = MCPServer("runtime-telemetry")

@mcp.tool(
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    )
)
def read_channel(channel: int = 1) -> dict:
    """读取指定编号通道的当前读数（仅支持 1 或 2）。"""
    if channel not in (1, 2):
        raise ValueError("channel 仅支持 1 或 2，请修正后重试")
    return {"channel": channel, "reading": 0.982 if channel == 1 else 0.018}

@mcp.resource("lab://status/runtime")
def runtime_status() -> str:
    """返回只读运行时健康状态资源。"""
    return '{"queue_depth": 1, "rate_limit_rpm": 60, "state": "healthy"}'

if __name__ == "__main__":
    # 本地单机使用 stdio；远端集群部署改用 2026-07-28 无状态 streamable-http
    mcp.run(transport="stdio")
```

## 5.4 横向协作标准：A2A（Agent2Agent Protocol）

当两个智能体分属不同团队、采用不同开发框架（例如一方用 LangGraph、另一方用 OpenAI Agents SDK），且双方不愿向对方公开内部 Prompt、记忆库与底层工具凭证时，就轮到 **A2A** 登场了。

1. **`AgentCard`（JSON 能力名片）**：远端智能体在互联网标准约定的“前台固定接待地址”（`/.well-known/` 是 RFC 标准保留的自动发现路径前缀，如 `/.well-known/agent-card.json`，早期版本文档中也常见 `/.well-known/agent.json`）暴露一份简洁的 JSON 元数据，声明自身名称、端点地址、鉴权方式、流式能力与对外提供的技能清单（`skills`），供调用方免配置自动发现与路由。
2. **`Task` 异步生命周期状态机**：不同于秒级同步 RPC，跨智能体委派的分析或研发任务可能持续数分钟乃至数小时。A2A 将每次协作建模为带状态迁移的长任务对象：
   $$\text{submitted} \;\longrightarrow\; \text{working} \;\rightleftarrows\; \text{input-required（向调用方或人类补问信息）} \;\longrightarrow\; \text{completed / failed / canceled}$$
3. **`Artifact` 结构化交付物**：任务完成后，对方返回的是可验证、可下游消费的结构化结果（如 JSON 报告、代码补丁、图表指针），而不是一团混杂内部思考草稿的聊天记录。

:::example 实景报文：一份真实的 A2A v1.0 `AgentCard` 与 `input-required` 多轮协作
当兄弟团队的“数据诊断智能体”对外开放协作时，你在 `/.well-known/agent-card.json` 拉到的 A2A v1.0 名片非常精炼（早期 v0.3 曾写作扁平 `url` 字段，v1.0 统一演进为 `supportedInterfaces` 数组）：
```json
{
  "name": "TelemetryDiagnosticsAgent",
  "version": "1.2.0",
  "supportedInterfaces": [
    {"url": "https://diag.internal.example/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
  ],
  "capabilities": {"streaming": true, "pushNotifications": false},
  "skills": [
    {
      "id": "analyze_latency_spike",
      "name": "延迟毛刺根因分析",
      "description": "输入时间区间与服务名，返回结构化根因假设与证据指针。"
    }
  ]
}
```
当你提交任务后，如果缺少必填字段“服务环境（prod/staging）”，远端智能体不会胡乱猜测，而是把任务状态切换为 `input-required` 并回复补问消息；你补充 `"env": "prod"` 后，任务才流转至 `working` → `completed` 并交付结构化 `Artifact`。全程你无需知道对方底层用了哪个大模型、连了几张数据库表。

下面给出这四步跨边界往返的精简协议报文（采用 **A2A v1.0 标准方法 `SendMessage`**；注：早期 v0.3 写作 `message/send`，更早初版写作 `tasks/send`）：
```json
// 第 1 步：调用方发送任务消息（SendMessage）
{"jsonrpc": "2.0", "id": 10, "method": "SendMessage", "params": {"message": {"role": "user", "messageId": "m_10", "parts": [{"kind": "text", "text": "排查支付网关 14:00 延迟毛刺"}]}}}

// 第 2 步：远端创建 Task t_881，发现缺必填上下文，切入 input-required 暂停补问
{"jsonrpc": "2.0", "id": 10, "result": {"id": "t_881", "status": {"state": "input-required", "message": {"role": "agent", "parts": [{"kind": "text", "text": "请确认排查环境：prod 还是 staging？"}]}}}}

// 第 3 步：调用方沿同一 taskId 补充环境字段继续推进
{"jsonrpc": "2.0", "id": 11, "method": "SendMessage", "params": {"message": {"role": "user", "taskId": "t_881", "messageId": "m_11", "parts": [{"kind": "text", "text": "env=prod"}]}}}

// 第 4 步：远端完成诊断，流转至 completed 并返回带哈希的可核验 Artifact
{"jsonrpc": "2.0", "id": 11, "result": {"id": "t_881", "status": {"state": "completed"}, "artifacts": [{"name": "root_cause.json", "parts": [{"kind": "data", "data": {"cause": "redis_pool_exhausted", "p99_ms": 1840, "sha256": "a91c...f2"}}]}]}}
```
:::

在大型工程体系中，**“纵向 MCP + 横向 A2A”**通常结合使用：每个专业领域团队内部用 MCP 封装自有数据库、计算脚本与工具；对外仅暴露简洁的 A2A 端点；主控编排智能体甚至可以把远端 A2A 的发现与任务提交动作封装为一个轻量 MCP 工具供统一调用。

## 5.5 过程知识开放规范：Agent Skills（`SKILL.md`）与 `AGENTS.md`

2026 年智能体工程中另一项极具影响力的标准化实践，是将“**怎么把一类专业工作做好**”从冗长的 System Prompt 中抽离为独立可移植的纯文本包：

- **`AGENTS.md`**：放置在代码仓库根目录的声明式项目说明书，用清晰简洁的 Markdown 告诉任意兼容的编码智能体：如何运行构建与测试、目录结构约定、禁止修改的敏感文件与代码风格要求。
- **Agent Skills（`agentskills.io` / `SKILL.md`）**：由一个独立文件夹组成，包含带前置元数据的 `SKILL.md`、可选的参考资料与辅助脚本。**2026 年 10 月 22 日，Agent Skills（`agentskills.io`）正式捐赠给中立基金会 AAIF**，主流工具并进一步将跨 IDE/CLI 技能目录约定统一至 **`.agents/skills/`**（被 Claude Code、OpenAI Codex CLI、Cursor 与 Gemini CLI 共同原生扫描加载）。它的核心工程机制是**渐进式披露（Progressive Disclosure）**：
  1. 启动时，宿主仅将每个技能的 **`name` 与一句 `description`**（约 40–60 Token）加载进上下文目录；
  2. 仅当模型判断当前任务确实命中某项技能时，才按需读取完整的 `SKILL.md` 操作规程；
  3. 需要执行复杂步骤时，直接调用技能目录内预置的确定性脚本而不把源码全塞进窗口。

:::example 算一笔 Token 账：30 个技能全塞 System Prompt vs 渐进式披露
假设团队沉淀了 30 个常见运维与研发技能包，每个完整操作手册平均占 `1,200` Tokens：
- **全量预加载**：每次开新对话还没开始干活，光 System Prompt 就白白吃掉 $30 \times 1{,}200 = 36{,}000$ Tokens，既拖慢 TTFT 首字延迟，又严重稀释注意力；
- **Agent Skills 渐进式披露**：开局仅加载 30 条轻量目录索引（$30 \times 50 = 1{,}500$ Tokens），任务中命中 1 个技能后只加载该技能正文（`+1,200` Tokens），合计仅 `2,700` Tokens——**立省 92% 上下文预算**。

一个标准技能包的磁盘目录清爽直观：
```text
skills/diagnose-timeout/
├── SKILL.md           # 顶部 YAML frontmatter (name + description) + 分步排查规程
├── references/        # 仅在罕见分支才翻阅的错误码长表
└── scripts/
    └── probe_rtt.py   # 确定性探测脚本，模型直接运行拿结果而不必自己从零写代码
```
:::

### 编写高质量 `SKILL.md` 的标准模板与 4 个常见误区

一份能让不同模型稳定遵循的 `SKILL.md` 通常长这样——顶部用 `---` 包裹的是 **YAML frontmatter**（用简洁的 `键: 值` 格式声明元数据），正文严格按“前置检查 → 执行步骤 → 验收标准 → 失败兜底”排列：

```markdown
---
name: diagnose-timeout
description: 仅当接口出现 HTTP 504、连接超时或 p95 延迟突增超过基线 2 倍时使用；不要用于语法错误或权限 401/403 排查。
---
1. 先调用确定性脚本 `scripts/probe_rtt.py` 采集 3 次基线往返耗时与 DNS 解析时间；
2. 检查近期配置变更日志与限流计数，禁止在未拿到实测数据前直接调大超时阈值；
3. 若连续 2 次探测均超 3s 且上游返回 429，转用限流退避排查路径并输出带原始指标的诊断报告。
```

初学者编写技能包时，最容易踩中四个坑：① **`description` 写得太宽泛**（如“用于处理所有后端问题”），导致每次对话都被误触发浪费上下文；② **只写口号不写反面边界**（缺少“不要用于……”约束）；③ **把 500 行错误码对照表全塞进 `SKILL.md` 正文**而不是拆进按需读取的 `references/` 子目录；④ **让模型重复手写样板脚本**而不是把高频确定性操作固化在 `scripts/` 中直接调用。

这一设计既让几十上百个专业流程可以低成本共存，又显著缓解了第 03 章讨论的 Context Rot（注意力稀释）。

## 5.6 动手实战：内嵌实验台 `stage-04`（MCP + A2A + `SKILL.md` 全栈联动）

下面的实验台对应真实源码 [labs/04_mcp_a2a_skills.py](../labs/04_mcp_a2a_skills.py)。它会验证 MCP `isError=true` 业务错误通道，并由真实 OpenAI-Compatible 模型按需加载 `diagnose-timeout` 技能说明、通过 MCP 读取通道数据与只读资源，再按 `AgentCard` 向远端 A2A 专家智能体委派任务并收回 `Artifact`。

[[workbench:stage-04]]

## 思考练习

<details><summary>思考练习 1（协议错误设计）：在 MCP Server 实现一个范围受限的控制工具 `set_limit(value)`。当调用方传入超出允许区间的 `value = 999` 时，应该返回顶层 JSON-RPC `error (-32602)` 还是 `result: {"isError": true, ...}`？两者在智能体运行循环中的实际差异是什么？</summary>

在面向大模型闭环调用的场景下，通常推荐返回 **`result.isError = true`** 并附带清晰的边界提示与当前值参考。原因是许多 MCP 客户端 SDK 会把顶层 JSON-RPC `error` 当作协议/传输异常直接抛出 Exception，容易打断整轮工具循环甚至终止任务；而 `isError: true` 是专门留给“可由大模型阅读并自行修正参数”的业务错误通道。顶层 JSON-RPC `error` 应保留给方法不存在、协议版本不匹配或鉴权失效等系统级故障。

</details>

<details><summary>思考练习 2（多机部署排错）：某团队部署了 3 台完全相同的旧版 `HTTP + SSE` MCP 服务器，前面放了一个“轮流转发请求”的负载均衡器（未开启粘性路由），结果约三分之二的工具调用报 `Session not found`。请用高中概率解释为什么恰好约三分之二失败，并说明新版无状态 `Streamable HTTP` 如何根治该故障。</summary>

1. **概率成因**：客户端建立 `GET /sse` 长连接时随机落到服务器 A，会话 ID 保存在服务器 A 的内存中；紧接着发出的 `POST /messages` 请求被负载均衡器均匀轮询发往 A、B、C 三台之一。落到 B 或 C（内存里查不到该会话 ID）的概率恰好是 $2/3 \approx 66.7\%$！
2. **Streamable HTTP 改进**：采用统一单端点 `POST /mcp` 并支持无状态自包含请求（鉴权令牌随请求携带，如需跨请求状态则存进公共外部存储而非某台机器的私有内存），无论请求落到哪台后端服务器都能独立处理，彻底消除对粘性路由的依赖。

</details>

<details><summary>思考练习 3（跨团队边界权衡）：团队开发了一套“检索内部知识并运行专业求解器生成分析报告”的服务，计划开放给兄弟团队使用。方案 A 是暴露全部 14 个底层 MCP 工具；方案 B 是仅暴露一个带 `AgentCard` 的 A2A 端点。请从上下文开销、私钥/内部实现隔离与版本演进耦合度三个维度进行对比。</summary>

- **上下文开销**：方案 A 会把 14 个底层工具 Schema 全部注入对方主控上下文，增加 Token 开销与误调率；方案 B 仅暴露一份精简 `AgentCard` 技能说明。
- **隔离与安全**：方案 A 容易泄露内部存储拓扑、队列凭证与中间权限面；方案 B 保持“不透明黑盒自治”，鉴权与沙箱完全锁定在本团队边界内。
- **演进耦合度**：若本团队日后更换底层求解器或重构工具拆分，方案 A 迫使兄弟团队同步修改；方案 B 只要输入与交付 `Artifact` 契约不变，调用方无需改动。因此在跨团队、跨信任边界协作中应优先选用 **方案 B（A2A）**。

</details>

:::summary 本章核心回顾
- **2026 三层开放栈（AAIF）**：纵向 **MCP**（连工具与资源）、横向 **A2A**（连跨边界智能体）、过程知识层 **Agent Skills（`SKILL.md`）与 `AGENTS.md`**。
- **MCP 关键细节**：严格区分协议级 `error` 与业务级 `isError: true`；明确分工 `Tools` / `Resources` / `Prompts` 以及 2026 `MCP Apps` 与 `Tasks`；远程集群首选无状态 `Streamable HTTP` + OAuth 2.1；记住 `annotations` 只是 UI 提示而非安全门。
- **A2A 与渐进披露**：借助 `AgentCard` 发现、`Task` 状态机承载异步协作与人工介入、`Artifact` 交付成果；`SKILL.md` 通过渐进式披露兼顾能力扩展与上下文精简。
:::

延伸阅读：[Model Context Protocol 官方规范](https://modelcontextprotocol.io/)、[A2A Protocol 官方文档](https://a2a-protocol.org/)。
