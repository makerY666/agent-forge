---
title: Tool Calling 与 ACI：给智能体装上可靠“手脚”
part: 第二篇 · 智能体骨架：工具、协议、状态机与安全
subtitle: Function Calling, Five-Gate Execution Gateways, ACI, and CodeAgent
intro: 从真实线路层多轮 `tool_calls` JSON 报文出发，深入解剖五道确定性执行网关及幂等顺序证明、SWE-agent 的 ACI 设计哲学、2026 年动态工具检索（Tool Search）、CodeAgent 范式与绝对目标值幂等接口。
tldr_pain: 工具数量增多后模型容易选错或传错参数单位，网络重试可能引发重复写入或重复动作，生硬的堆栈报错往往让模型在原地反复试错十余轮。
tldr_idea: Tool Calling 本质上是结构化回合制文本协议，安全性与可靠性取决于外围五道确定性执行网关；优质的 ACI（智能体-计算机接口）是专门面向模型 Token 窗口设计的操作界面。
tldr_gain: 掌握多轮并行的 `tool_calls` 协议配对细节，理解幂等缓存必须在扣预算之前检查，学会编写可自纠的错误信息，并在 `stage-03` 实验台中亲手测试五道安检网关。
lab: true
workbench: true
---

## 4.1 线路层真相：一次完整的 Tool Calling 往返报文

初学者常误以为大模型内部存在某种“直接调用 Python 函数”的硬件开关。事实上，大模型从始至终只做一件事：**根据当前输入上下文，预测下一个 Token 的概率分布**。之所以能“调用工具”，是因为宿主程序与模型约定了一套严谨的**回合制结构化文本协议**。

下面这段简化后的真实线路层 JSON 往返，清晰展示了整个过程（以一个带物理边界的抽象执行器 `set_actuator` 为例，你无需任何光学知识即可理解其数值范围语义）：

```json
// Turn 1 · 宿主发给模型：同时传入工具 Schema 与用户需求
{
  "messages": [
    {"role": "user", "content": "请先读取 calib.cfg，再将 stage_a 设置到推荐目标角度。"}
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "set_actuator",
        "parameters": {
          "type": "object",
          "additionalProperties": false,
          "required": ["device", "target_deg"],
          "properties": {
            "device": {"type": "string", "enum": ["stage_a", "stage_b"]},
            "target_deg": {"type": "number", "minimum": 0.0, "maximum": 360.0}
          }
        }
      }
    }
  ]
}

// Turn 1 · 模型暂停生成自然语言回答，输出结构化“动作提议”（finish_reason = "tool_calls"）
{
  "role": "assistant",
  "content": null,
  "tool_calls": [
    {
      "id": "call_9f2a",
      "type": "function",
      "function": {
        "name": "set_actuator",
        "arguments": "{\"device\":\"stage_a\",\"target_deg\":22.5}"
      }
    }
  ]
}

// Turn 2 · 宿主完成安检与真实执行后，使用完全相同的 tool_call_id 回传收据
{
  "role": "tool",
  "tool_call_id": "call_9f2a",
  "content": "{\"ok\":true,\"stage\":\"executed\",\"data\":{\"device\":\"stage_a\",\"target_deg\":22.5}}"
}
```

解析该协议时有三个极易踩坑的 2026 实战细节：
1. **`arguments` 在线路层是转义后的 JSON 字符串**：宿主程序必须自行调用 `json.loads()` 并捕获解析异常，切忌假设它一定是合法对象（即便是开启受限解码，某些兼容代理节点仍可能透传异常截断字符串）。
2. **`tool_call_id` 必须严格配对，且推理块须原样回传**：现代模型支持在单轮内**并行提议多个工具调用（Parallel Tool Calling）**。宿主回传每条 `role: "tool"` 消息时必须携带对应的 `call_id`；同时若底层是原生推理模型（回顾第 02 章），**`assistant` 轮次附带的 `reasoning_content` / `encrypted_content` / `thought_signature` 必须原样保留在历史里**，否则下一轮请求会触发 `400 Bad Request`。
3. **2026 原生多模态工具回执（Multimodal Tool Results）**：工具输出早已不再局限于纯文本或 JSON！现代主流 API 与 MCP 协议均原生支持在工具回执中直接返回**图像内容块（Image Content Block）**——对搭建量子实验智能体尤其关键：工具可以把**示波器波形截图、CCD 光斑图或干涉条纹残差图**连同紧凑 JSON 摘要一并回传给多模态模型，让它一眼识别纯标量指标（如 $R^2$）容易漏掉的平顶饱和、双峰畸变或光斑偏心。

:::example 逐行看懂“并行工具调用（Parallel Tool Calling）”的配对规则
假设模型在同一轮回复里同时提出两个只读查询，此时 `assistant` 消息的 `tool_calls` 数组里有两项：
- 第 1 项：`id = "call_a1"`, `name = "read_config"`, `arguments = "{\"file\":\"calib.cfg\"}"`
- 第 2 项：`id = "call_b2"`, `name = "list_devices"`, `arguments = "{}"`

宿主程序可以用第 00 章的 `asyncio.gather` 并发执行这两个查询，然后**必须按每条独立 `role: "tool"` 消息依次追加回 `messages`**：
```json
{"role": "tool", "tool_call_id": "call_a1", "content": "{\"ok\":true,\"target_deg\":22.5}"}
{"role": "tool", "tool_call_id": "call_b2", "content": "{\"ok\":true,\"devices\":[\"stage_a\",\"stage_b\"]}"}
```
只要漏回其中任意一条 `tool_call_id`（哪怕另一个调用中途抛了异常），下一轮请求 API 时服务端就会直接报错拒绝服务。因此，工具执行失败时也**必须**封装成 `{"ok": false, "error": "..."}` 合法收据按对应 `tool_call_id` 回传，而不是直接跳过不回。
:::

![Tool Calling 五步协议链路与五道确定性执行网关图](../assets/diagrams/04-tool-calling-pipeline.svg)

## 4.2 五道确定性执行网关与幂等顺序证明

即使开启了第 02 章介绍的受限解码（Structured Outputs）以确保 JSON 语法正确，生产系统也不应把模型输出的字典直接传入 `subprocess`、数据库写接口或设备驱动。宿主层应在真实执行之前设置五道顺序严密的确定性安检门：

| 闸门 | 校验内容 | 防范的典型故障 |
| :--- | :--- | :--- |
| **Gate 1：Schema 结构门** | 工具名存在于注册白名单、必填字段齐全、`additionalProperties: false` | 模型幻觉调用未授权函数或自造参数名 |
| **Gate 2：类型与范围门** | 排除 Python 布尔值冒充整数（`isinstance(True, int)` 为 `True`）、拒绝带单位字符串（如 `"22.5°"`）、卡死数值上下界 | 单位混淆、越界写入、除零或硬件超程 |
| **Gate 3：路径与权限白名单门** | 拼接根目录并规范化路径（`posixpath.normpath` + 末尾 `/` 边界检查，真实文件系统加 `os.path.realpath` 防符号链接逃逸）；按当前阶段最小权限矩阵过滤 | `../../etc/passwd` 路径穿越（`..` 在 Linux/macOS/Windows 均表示上一级目录）、同级前缀绕过（`/workspace_secret`）与越权外发 |
| **Gate 4：幂等 `call_id` 缓存门（先于预算门）** | 以 `call_id` 为键检索已成功收据（并核验工具名一致），命中则直接返回缓存结果且不重做副作用 | 网络抖动触发重试时重复扣费、重复建单或重复驱动执行器 |
| **Gate 5：全局预算门** | 联合检查调用次数、累计 Token 与绝对墙钟截止时间 `deadline_epoch_s`（Unix 纪元秒级时间戳） | 死循环耗尽预算或长时间阻塞队列 |

:::intuition 关键顺序证明：为何幂等缓存（Gate 4）必须排在全局预算（Gate 5）之前？
**幂等性（Idempotency）**在软件工程中指“同一个操作被重复执行一次或多次，对外部系统产生的最终状态影响完全相同”。设想预算上限 `max_budget = 3`，前 3 次合法调用已成功执行并消耗了全部预算。此时第 1 次调用 `c-001` 因网络闪断重传：
- 若**先查预算门再查幂等缓存**：网关会误报 `budget_exceeded`，上层误以为 `c-001` 从未成功执行，进而陷入状态不一致。更糟的是，如果预算尚余 1 点且先执行 `budget_used += 1`，重传就会白白多扣预算。
- 若**在合法性校验（Gate 1–3）之后、预算扣减（Gate 5）与副作用执行之前先查 Gate 4 幂等缓存**：重传既不会重复触发副作用，也不会重复消耗预算，还能安全取回原始收据。
:::

### 用 35 行 Python 吃透五道安检网关的关键细节

把下面这段精简版网关逻辑逐行读一遍（并在下方 `stage-03` 的「2. 真实主流生态 (SDK)」标签中对照 [labs_ecosystem/03_pydantic_gateway.py](../labs_ecosystem/03_pydantic_gateway.py) 用 Pydantic v2 `StrictFloat` + `Path.is_relative_to()` 的生产写法），里面藏着三个极易踩中的 Python 陷阱：

```python
import posixpath

class MiniGateway:
    ALLOWED_SCHEMA = {
        "read_file": {"required": {"path"}, "allowed": {"path"}},
        "set_actuator": {"required": {"device", "target_deg"}, "allowed": {"device", "target_deg"}},
    }

    def __init__(self, allowed_root: str = "/workspace", max_budget: int = 5):
        self.root = posixpath.normpath(allowed_root)
        self.budget_left = max_budget
        self.cache = {}  # call_id -> 已执行的历史收据

    def dispatch(self, call_id: str, tool: str, args: dict) -> dict:
        # Gate 1: 工具白名单、多余字段与必填字段检查（additionalProperties: false）
        if tool not in self.ALLOWED_SCHEMA:
            return {"ok": False, "error": f"工具 {tool} 不在白名单内，请仅从注册列表选择。"}
        spec = self.ALLOWED_SCHEMA[tool]
        extra = set(args.keys()) - spec["allowed"]
        missing = spec["required"] - set(args.keys())
        if extra or missing:
            return {"ok": False, "error": f"Schema 校验失败：多余字段={sorted(extra)}，缺少必填={sorted(missing)}。"}

        # Gate 2: 类型与数值范围检查（陷阱 1：Python 里 isinstance(True, int) 为 True）
        if tool == "set_actuator":
            deg = args.get("target_deg")
            if isinstance(deg, bool) or not isinstance(deg, (int, float)):
                return {"ok": False, "error": "target_deg 须为纯数字 float（如 22.5），不能带单位或传布尔值。"}
            if not (0.0 <= deg <= 360.0):
                return {"ok": False, "error": f"target_deg={deg} 超出安全区间 [0, 360]，禁止静默取模。"}

        # Gate 3: 路径穿越与前缀绕过检查（陷阱 2：先 join 再 normpath，并补斜杠防 /workspace_secret 绕过）
        if tool == "read_file":
            raw = str(args.get("path", "")).replace("\\", "/")
            norm = posixpath.normpath(posixpath.join(self.root, raw))
            if not (norm == self.root or norm.startswith(self.root + "/")):
                return {"ok": False, "error": f"越权路径拦截：{norm} 超出允许目录 {self.root}"}

        # Gate 4（先于预算门）: 幂等缓存命中则核验 tool 一致性后复用旧收据，不重复扣预算
        if call_id in self.cache:
            prev = self.cache[call_id]
            if prev["tool"] != tool:
                return {"ok": False, "error": f"call_id={call_id} 冲突：原工具为 {prev['tool']}，禁止复用到 {tool}。"}
            return {**prev, "replayed": True}

        # Gate 5: 全局预算检查与扣减
        if self.budget_left <= 0:
            return {"ok": False, "error": "预算耗尽，触发全局熔断。"}

        self.budget_left -= 1
        receipt = {"ok": True, "call_id": call_id, "tool": tool, "args": args}
        self.cache[call_id] = receipt
        return receipt
```

你可以在下面的交互模拟器中依次点击「合法调用 → 类型错误 → 提示注入攻击 → 重复投递」，直观体验五道安检门对每类请求的拦截行为：

[[widget:tool-validator]]

## 4.3 SWE-agent 与 ACI（智能体-计算机接口）设计哲学

普林斯顿大学团队在 **SWE-agent**（2024）中提出了一个深刻改变行业工具设计范式的概念：**ACI（Agent-Computer Interface，智能体-计算机接口）**。该研究在真实开源 GitHub 代码修复基准 **SWE-bench**（包含真实仓库、真实 Issue 与真实单元测试套件）上证实：保持底层模型完全不变，仅仅把面向人类的原始命令行工具替换为专为大模型设计的 ACI，问题解决率就能显著提升。

核心原因在于**感知介质不同**：人类工程师有高分辨率屏幕、滚动条、语法高亮与 IDE 错误波浪线，而大模型只能通过有限的 Token 窗口读写文本。以下是几项经反复验证的 ACI 黄金设计（下方 Fig. 04b 直观对照了糟糕脚本接口与 ACI 契约的差异）：

![脆弱底层脚本接口与面向智能体的 ACI 契约设计对照图](../assets/diagrams/04b-aci-bad-vs-good.svg)

| 工具环节 | 传统原始命令（面向人类 HCI） | 面向模型优化的 ACI 设计 | 核心工程收益 |
| :--- | :--- | :--- | :--- |
| **查看文件** | `cat large_file.py`（一次输出数千行） | **带行号分页窗口**（如每次 100 行 + 总行数与翻页提示） | 避免单次读取灌爆上下文诱发 Context Rot |
| **检索符号** | `grep -rn foo .`（吐回海量杂乱匹配行） | **按文件聚合计数**（若匹配过多提示缩小查询范围） | 引导模型“先定位文件，再按行精读” |
| **编辑代码** | 直接 `sed -i` 原地覆写 | **写入前自动运行语法/Linter 检查**，失败则自动回滚并返回出错行与上下文 | 防止一个缩进失误破坏整个文件 |
| **空结果/报错** | 沉默返回空字符串或冷冰冰的异常堆栈 | **显式返回可行动的自纠提示**（含格式要求、合法范围与当前状态参考） | 帮助模型在下一轮一次修正参数 |

:::example 报错信息对比：决定模型下一轮是“一次修对”还是“原地打转”
- **低质量报错**：`ValueError: could not convert string to float: '22.5°'`（缺乏上下文与规则，模型可能改成 `'22.5 deg'` 再次失败）。
- **高质量 ACI 报错**：`REJECTED [gate2_type_range]: target_deg='22.5°' 必须是纯数字 float（例如 22.5），请移除单位符号并保证取值位于 [0.0, 360.0]。提示：stage_a 当前位置为 10.0。`
:::

:::example 实景对照：文件编辑 ACI 的“原子语法回滚”如何救下一整个代码库？
设想智能体正在修改一份 600 行的 `gateway.py`：
- **原始 `write_file` / `sed` 工具**：模型在第 214 行少敲了两个缩进空格。工具沉默返回 `"OK: written 600 lines"`。直到 3 轮后跑测试才抛出 `IndentationError`，此时模型又改了另外两个文件，现场已经一团糟。
- **SWE-agent 风格 ACI 编辑工具**：写入前先在内存里调用 `ast.parse(new_code)` 做语法检查——一旦发现第 214 行缩进非法，**拒绝覆盖磁盘原文件（自动回滚）**，并立刻返回第 208–220 行的带行号片段与精准定位：`EDIT_REJECTED: 第 214 行 IndentationError（原文件未改动），请修正缩进后重试`。模型只需 1 轮就能干净修对，绝不留下半损坏的中间态。
:::

## 4.4 2026 工具扩展新标准：动态工具检索与三种动作范式

当一个企业级智能体需要连接数十个系统、上百个工具时，把所有工具 Schema 无条件拼进每次请求的顶部会带来两个严重后果：① 仅工具定义就吃掉数万 Token（且拉高首字延迟）；② 相似名称的工具大幅增加模型选错的概率。

2025–2026 年的成熟方案是 **动态工具检索 / 延迟加载（Tool Search / Deferred Tool Loading）**：开局仅常驻少量核心元工具（例如 `search_tools(query)` 与基础读写工具），其余几十上百个业务工具按需检索出 Top-3–5 的 Schema 后再动态挂载进当前轮次。配合第 05 章的 `SKILL.md` 渐进式披露，可同时兼顾工具覆盖面与上下文信噪比。

:::example 算一笔清晰账：80 个企业工具的“全量挂载 vs 动态工具检索”
假设每个工具的 JSON Schema 平均占 `300` Tokens，公司共有 80 个业务工具：
- **全量预挂载**：每一轮请求还没写任务正文，工具表就先吃掉 $80 \times 300 = 24{,}000$ Tokens；而且像 `get_user_orders`、`list_recent_orders`、`query_order_status` 这类近义工具并排出现时，模型选错率明显上升；
- **动态工具检索（2 轮按需加载）**：开局仅常驻 1 个 `search_tools(query)` 与 2 个高频基础工具（约 `900` Tokens）；第 1 轮模型搜索 `"order refund"`，工具索引返回最相关的 3 个工具 Schema（`+900` Tokens）挂载至当前会话。总工具开销从 `24,000` 骤降至 `1,800` Tokens（**节省 92.5%**），选择准确率反而更高。
:::

此外，在“大模型如何表达动作”这一维度上，业界形成了三种主流范式，工程师应按场景取舍：

| 动作范式 | 代表项目 | 优势 | 局限与安全前提 |
| :--- | :--- | :--- | :--- |
| **JSON Tool Calling** | OpenAI / DeepSeek / MCP | 结构严密、权限粒度细、易过五道网关 | 多步循环或批量计算时来回调用轮次多 |
| **CodeAgent（代码即动作）** | Hugging Face `smolagents`、CodeAct | 模型输出一段 Python 完成循环、条件、变量复用与向量化计算，大幅减少交互轮次 | 执行任意生成代码存在高风险，**必须在容器/微虚拟机沙箱中运行**，绝不可在宿主机裸跑 `exec()` |
| **CLI / GUI Computer Use** | 终端 Agent、桌面操作模型 | 复用人类现成软件生态，无需逐个封装专用 API | 屏幕截图识别延迟高、像素坐标点击易受 UI 改版影响，误操作难以精细审计 |

在实际复杂系统中，推荐采用混合策略：**对状态修改与高危外部动作走严格 JSON Tool Calling + 五道网关；对大规模数据分析、统计拟合与离线批量处理走强沙箱 `CodeAgent` 计算卸载。**

:::tip 2026 前沿联动：动态工具检索的 KV Cache 陷阱、编程式工具调用与“极简原语”收敛
1. **动态挂载别改请求顶部 `tools` 数组（防击穿 KV Prefix Cache）**：回顾第 03 章黄金法则，若每轮动态增删请求头部的 `tools` 列表，会瞬间击穿整段 Layer 2 前缀缓存。2026 生产方案（如 Anthropic Tool Search / 延迟加载机制）要么保持顶部静态工具索引不变、把按需搜到的工具说明书注入 Layer 4 尾部工具回执中，要么使用服务端原生 `defer_loading` 协议字段；
2. **编程式工具调用（Programmatic Tool Calling / Code Mode，2026 核心演进）**：在纯 JSON 单步调用与裸 `CodeAgent` 之间，**Anthropic `code_execution_20260120+`** 与 **Cloudflare Code Mode** 开辟了极强有力的统一中间路线——模型不再一次只调 1 个工具再等一轮回传，而是在**持久 REPL 沙箱**中编写一小段编排脚本，在沙箱内直接并发调用由宿主注入的**强类型工具函数**，把成千上万行中间原始数据留在沙箱内存里过滤统计，只把最终极精简的结果 `print` 回 LLM 上下文！这既保留了五道网关的参数级审计，又把 20 轮串行往返压成 1–2 轮：
```python
# 模型在持久 REPL 沙箱内生成的编排代码（沙箱内注入的 run_metric / read_run 均仍走五道网关）
import asyncio

async def batch_triage(run_ids: list[str]) -> dict:
    # 并发拉取 50 份运行摘要（中间数万行明细彻底不进入 LLM 上下文）
    reports = await asyncio.gather(*(read_run(rid) for rid in run_ids))
    failing = [r for r in reports if r["score"] < 0.95]
    failing.sort(key=lambda r: r["latency_ms"], reverse=True)
    return {"total": len(reports), "fail_count": len(failing), "top3": failing[:3]}

print(asyncio.run(batch_triage([f"run_{i:02d}" for i in range(50)])))
```
3. **随模型变强向“极简核心原语”收敛**：第 17 章精读 `mini-SWE-agent` 与 `Codex CLI` 源码时会看到，随着 2025–2026 基座模型代码理解力大涨，通用编码场景往往只需 5–8 个极简原子工具（读/改/搜/受控 Shell）配合确定性 Hooks，而非堆砌几十个沉重的定制命令——但在**高危数据库写入与精密实验仪器控制**侧，严格强类型 ACI 契约仍是不可动摇的安全底线。
:::

:::intuition 一道题看懂 JSON Tool Calling 与 CodeAgent 的真实轮次差距
任务：“遍历 `runs/` 目录下 50 个实验结果 JSON 文件，挑出 `score >= 0.95` 且延迟最低的前 3 个文件名。”
- **纯 JSON Tool Calling**（假设只有 `list_files` 和 `read_json(path)`）：模型先调 1 次 `list_files`，接着不得不发出 50 次 `read_json` 把 50 份文件全部吞进上下文窗口，最后靠自己肉眼排序——耗时十余秒、消耗数万 Token 且极易排错序；
- **沙箱 `CodeAgent`（代码即动作）**：模型仅用 **1 轮**输出 7 行标准 Python（遍历目录、过滤 `>= 0.95`、按延迟排序取前 3），在只读断网容器中 `20 ms` 算完，只把 3 个文件名和数值回传给上下文。这正是第 08 章与第 20 章“计算卸载”威力的最佳注脚。
:::

## 4.5 接口幂等设计准则：优先“绝对目标值”，谨慎使用“相对增量”

在设计会改变外部状态的工具接口（如更新库存、调节参数、移动滑台）时，务必自问：“如果这条请求因网络超时被重发两次，最终状态会怎样？”

- **脆弱的相对增量接口**：`adjust_position(delta=+5.0)`。一旦幂等缓存失效或跨进程重启丢失，重试一次就会变成 `+10.0`，造成难以察觉的累计漂移。
- **稳健的绝对目标接口**：`set_actuator(target_deg=22.5)` 搭配 `call_id` 幂等键。即便重复投递多次，目标值依然收敛在 `22.5`。如果底层执行器有“单次变化幅度不能过大”的安全约束，应由网关读取当前位置后计算 `|target - current| <= max_step` 进行核查，而不是退回相对增量接口。

同样重要的是：**切勿对越界参数做“静默取模兜底”**。例如对存在机械线缆限位的旋转设备，若模型传入 `-5.0`，自动做 `-5.0 % 360.0` 会变成 `355.0`，导致电机朝反方向旋转 `350°` 拉扯线缆。网关应当明确拒绝并提示合法区间，让模型重新决策。

## 4.6 动手实战：内嵌实验台 `stage-03`（五道执行网关与真实 API 调用）

下面的实验台同步自 [labs/03_tool_gateway_aci.py](../labs/03_tool_gateway_aci.py)。它会先用 4 组对抗请求（字符串带单位、数值越界、路径穿越、未授权外传工具）检验网关拦截，再连接真实 OpenAI-Compatible API 完成“读取配置 → 设置执行器绝对位置 → 重放相同 `call_id` 验证不重复动作且不重复扣预算”的完整闭环。

[[workbench:stage-03]]

## 思考练习

<details><summary>思考练习 1（隐蔽顺序缺陷）：在 `labs/03_tool_gateway_aci.py` 中，如果把 Gate 4（查询 `call_id` 幂等缓存）挪到 Gate 5（检查并递增 `budget_used`）之后，当 `max_budget = 3` 且已经成功执行了 3 次不同调用时，第 1 次调用 `c_move` 因网络延迟触发重传，会发生什么故障？</summary>

网关会在预算门直接返回 `budget_exceeded` 拒绝请求，而实际上 `c_move` 早已成功执行并缓存在收据表中。这会让上层智能体误判该操作失败，甚至重新生成一个新的 `call_id` 再次提交，彻底破坏幂等性并造成状态混乱。更隐蔽的情形是当预算还剩 1 点且先递增后查缓存时，重传会额外消耗 1 点预算。因此幂等缓存查询（Gate 4）必须置于合法性校验之后、预算扣减（Gate 5）与副作用执行之前。

</details>

<details><summary>思考练习 2（路径校验绕过排错）：某开发者在 Gate 3 写下 `norm = posixpath.normpath(posixpath.join(self.allowed_root, raw_path))`（其中 `self.allowed_root = "/workspace"`），但下一行只写了 `if norm.startswith(self.allowed_root):` 而漏掉了末尾斜杠检查。请构造一个能直接绕过该校验读取敏感文件的输入 `raw_path`，并说明在真实磁盘文件系统上为何还需要 `os.path.realpath`（或 `Path.resolve()`）。</summary>

只需传入相对路径 `../workspace_secrets/api_keys.json`（或绝对路径 `/workspace/../workspace_secrets/api_keys.json`）：经 `join("/workspace", ...)` 再 `normpath` 规范化后变为 `"/workspace_secrets/api_keys.json"`，它确实以 `"/workspace"` 开头，从而成功骗过缺少末尾 `/` 的 `startswith` 校验！（注意：若网关未先 `join` 根目录，单纯对相对路径 `../workspace_secrets/...` 调 `normpath` 不会变成绝对路径，必须传 `/workspace_secrets/...`。）

修复方法至少需满足 `norm == allowed_root or norm.startswith(allowed_root + "/")`。在存在符号链接（Symlink，类似快捷方式的文件指针）的真实操作系统目录上，还需用 `os.path.realpath` 或 Python 3.9+ 的 `Path.resolve().is_relative_to(allowed_root)` 解析物理真实路径后再判定，防止攻击者在 `/workspace` 内放一个指向 `/etc/passwd` 的符号链接绕过纯字符串检查。

</details>

<details><summary>思考练习 3（范式选型权衡）：对比“只给模型一个通用 `bash(cmd)` 工具”与“设计 8 个定制专用 ACI 工具（分页读文件、Linter 回滚编辑、聚合搜索等）”，分析两者在泛化能力、上下文效率与安全审计粒度上的权衡，并说明在受控硬件/生产数据库侧应如何组合。</summary>

- **通用 `bash` 单工具**：Schema 极短、泛化表达能力极强，但输出极易失控灌爆上下文，语法错误缺少自动回滚，权限审计也只能看到粗粒度的命令行字符串。
- **定制 ACI 工具集**：初期研发封装成本较高、无法覆盖极冷门操作，但上下文信噪比高、报错可精准指导自纠，且能够做到参数级最小权限控制。
- **混合组合**：面向生产数据库写入或物理设备控制等高风险面，应优先采用定制 ACI 与严格 JSON 契约；面向只读统计、日志筛选与离线分析，可在强隔离容器沙箱内结合脚本或 `CodeAgent` 兼得灵活性。

</details>

:::summary 本章核心回顾
- **协议真相**：Tool Calling 是基于 `tools`、`tool_calls` 与 `tool_call_id` 配对的结构化回合制文本协议；宿主必须安全解析转义后的 `arguments` 字符串。
- **五道网关与顺序**：Schema 结构 → 类型与范围（排除 `bool` 冒充数字）→ 路径与白名单（防前缀绕过）→ 幂等 `call_id` 缓存（先于预算扣减）→ 全局预算门。
- **ACI 与 2026 工具演进**：为 Token 窗口设计分页、聚合、自动回滚与可自纠报错；工具过多时使用动态工具检索；高危写操作优先 JSON 契约，重分析走沙箱 `CodeAgent`。
- **绝对优于相对**：尽量设计绝对目标值接口并杜绝静默取模兜底。
:::

延伸阅读：[SWE-agent: Agent-Computer Interfaces (Yang et al., 2024)](https://arxiv.org/abs/2405.15793)、[Hugging Face smolagents 文档](https://huggingface.co/docs/smolagents)、[OpenAI Function Calling 指南](https://platform.openai.com/docs/guides/function-calling)。
