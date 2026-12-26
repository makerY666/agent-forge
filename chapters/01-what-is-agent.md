---
title: 从聊天机器人到自主智能体：什么是 Agent？
part: 第一篇 · 零障碍起跑：工程底座、闭环思维与大模型引擎
subtitle: Closing the Feedback Loop, ReAct, and Harness Engineering
intro: 从零门槛的数值函数边界缺陷切入，阐明开环对话与闭环系统的本质差异，系统拆解职责分离第一原则、ReAct 闭环、2026 年业界核心共识 Harness Engineering、五种经典工作流模式，并在 `stage-01` 实验台中亲手对比纯标准库与 OpenAI Responses SDK 最小闭环 Agent。
tldr_pain: 普通聊天模型（Chat LLM）只能一次性生成文本建议，既看不到代码报错，也无法调用外部验证工具，遇到隐藏边界缺陷或动态环境变化时高度依赖人工反复复制粘贴。
tldr_idea: 自主智能体（Agent）由大模型策略层（Policy）与确定性执行层（Runtime / Harness）共同组成，每轮遵循“观察状态 → 推理规划 → 提议动作 → 安检执行 → 客观收据回写”。
tldr_gain: 理解 Workflow 与 Agent 的选型边界，掌握职责分离原则与六类常见失效模式，并在本章内嵌的 `stage-01` 实验台中跑通首个闭环智能体。
lab: true
workbench: true
---

## 1.1 一个零门槛的工程场景：为什么“一次性答对”往往不够？

设想一个在软件工程、数据分析和实验信号处理中都非常常见的需求：编写一个 Python 函数，对两个非负读数 `hi` 与 `lo` 计算归一化相对差值（工程上常称为**对比度**）：

$$V(hi, lo) = \frac{hi - lo}{hi + lo}$$

这里的 `hi` 和 `lo` 可以是任意两组同量纲非负读数（例如信号监测曲线的峰值与谷值，完全无需物理背景即可理解）。当我们向普通网页版聊天机器人（Chat LLM）提问时，它往往几秒内就会给出如下代码：

```python
def normalized_contrast(hi: float, lo: float) -> float:
    return (hi - lo) / (hi + lo)
```

在常规输入（如 `hi = 10.0, lo = 2.0`）下，它返回 `0.6667`，看似完美。但一旦放进无人值守的批处理或自动测控管线，三个隐蔽缺陷就会在运行期暴露出来：

1. **零分母崩溃**：当输入全为零 `(0.0, 0.0)` 时，分母 `hi + lo == 0`，直接抛出 `ZeroDivisionError` 中断整批任务。
2. **静默越界错误**：若上游采集异常导致 `lo > hi` 或出现负值（例如 `hi = 2.0, lo = 5.0`），函数不报错，而是静默返回 `-0.4286`（甚至大于 `1.0` 的异常结果），污染后续决策。
3. **缺少契约验证**：没有随附单元测试，无法客观证实代码是否满足全部边界规范。

为什么网页版聊天模型没有自己发现这些问题？因为它运行在一个**开环系统（Open-Loop System）**中——控制器发出一次文本回答后，不接收外部环境的执行反馈，也无法根据反馈修正自身行动。

**自主智能体（Autonomous Agent）**的本质跃迁其实非常朴素：把同一个大模型嵌入一个由**确定性宿主程序**驱动的持续反馈闭环里（在学术文献中，最早将其清晰公式化为“交替思考与行动”的代表作是 Yao et al., ICLR 2023 的 **ReAct** 范式），为其连接受保护的工具（文件读写、测试运行器、检索库、仪器接口等），每轮按固定节拍循环推进：

$$\text{观察状态 (Observe)} \;\longrightarrow\; \text{推理规划 (Think)} \;\longrightarrow\; \text{提议动作 (Propose)} \;\longrightarrow\; \text{安检执行 (Act)} \;\longrightarrow\; \text{客观收据回写 (Update)}$$

只要目标尚未通过**外部客观验证器**（如单元测试套件、编译器或数据校验脚本）的验收，且预设预算（最大步数、Token 额度与**墙钟截止时间**——即真实挂钟流逝的最大允许秒数）尚未耗尽，宿主程序就会把上一轮工具返回的真实报错或状态变化重新送回模型，驱动它迭代修正并复测，直到产出经过实测确认的可靠结果。

![开环对话模型与闭环自主智能体职责分离架构图](../assets/diagrams/01-open-vs-closed-loop.svg)

操作下方交互模拟器，切换「开环 Chat LLM」与「闭环自主智能体」，直观对比面对 `(0, 0)` 边界缺陷时的执行路径差异：

[[widget:loop-sim]]

### 术语速览：本节首次出现的核心概念

- **Token（词元）**：大模型处理文本的最小数字切片，大约对应半个英文单词或 1–2 个汉字（详见第 02 章）。
- **上下文（Context）**：模型在单次 API 调用中能同时看到的全部文本序列，包括系统规则、工具说明书、历史对话与最新工具输出（详见第 03、08 章）。
- **客观收据（Receipt）**：由确定性外部工具（而非模型口头陈述）生成的结果记录，通常附带产物的内容哈希指纹，用来证实某版产物确实跑过某项检查（详见第 06 章）。
- **内容哈希（Hash，如 SHA-256）**：一种确定性数学函数，能把任意长度的代码或文件映射成固定长度的“数字指纹”。内容只要改了一个空格，哈希值就会完全不同。
- **提示注入（Prompt Injection）**：外部网页、论文或日志中夹带的恶意文本，试图伪装成系统指令诱导模型越权操作（详见第 07 章）。

---

## 1.2 贯穿全书的第一原则：职责分离与 Harness Engineering

刚接触智能体开发时，最容易陷入的误区是：“如果 Agent 不够稳，是不是把 Prompt 写长一点、把模型换贵一点就行了？” 在严肃工程实践中，答案是否定的。构建高可靠自主智能体必须遵循同一条第一原则——**职责分离（Separation of Concerns）**：

$$\text{自主智能体系统} = \underbrace{\text{LLM 策略层（Policy）}}_{\text{概率性：理解意图、归纳报错、规划与提议动作}} \;+\; \underbrace{\text{确定性执行层（Runtime / Harness）}}_{\text{确定性：状态机、参数校验、权限沙箱、预算与收据}}$$

:::intuition 生活类比：把大模型视为“项目策划师”，确定性代码视为“财务与质检闸口”
想象一家运转严密的公司：
- **项目策划师（大模型）**极其擅长读懂模糊的客户需求、翻阅几十页混乱的故障报告归纳根因、提出巧妙的修复方案——这些模糊语义推理很难用传统 `if/else` 写死；
- **财务出纳与质检员（确定性 Python / Rust 代码）**从不靠直觉猜测，而是严格核对单据数字、预算额度、签字权限、时间戳和检验报告单——这些精确规则校验恰好是概率采样模型容易波动的短板。

让“策划师”只负责**提议方案**、让“财务质检闸口”负责**验真、记账与实际放行**，系统才能同时具备语义灵活性与工程可复现性。
:::

### 2026 年的核心工程共识：Harness Engineering

进入 2025–2026 年，学术界与工业界（如 SWE-bench、Terminal-Bench 以及 OpenAI Codex / Anthropic Claude Code 团队的公开工程复盘）达成了一项关键共识：**决定智能体真实可用性的，绝不只是底层大模型权重本身，更是包裹在模型外围的 Harness（执行底座 / 脚手架）**。在真实软件工程与终端任务榜单上，保持底层模型完全不变，仅改进工具接口、验证反馈、沙箱隔离与状态恢复机制（即 **Harness Engineering**），整题成功率就常常出现十余甚至二十余个百分点的显著差异。

一个成熟的 Harness 包含六大核心模块，恰好构成全书的主干：

| Harness 核心模块 | 解决的核心工程问题 | 对应章节 |
| :--- | :--- | :--- |
| **执行网关与 ACI 工具层** | 校验参数类型、范围、权限，向模型返回可自纠的结构化报错 | 第 04 章 |
| **开放协议与技能层** | 统一接入外部工具（MCP）、跨团队协作（A2A）与按需技能（`SKILL.md`） | 第 05 章 |
| **显式状态机与检查点** | 把任务真相从聊天记录抽离为可持久化、双哈希绑定的结构化状态 | 第 06 章 |
| **安全平面与沙箱隔离** | 隔离不可信外部数据，用 OS/容器沙箱限制代码执行与密钥访问范围 | 第 07 章 |
| **上下文编排与长程记忆** | 治理多轮 Token 膨胀，保留已核实事实与失败教训，维护记忆血缘 | 第 08–10 章 |
| **规划探索、并发评测与开源剖析** | 树搜索与空转熔断、异步乱序防护、`pass^k` 科学评测、RL 后训练与一线开源源码精读 | 第 11–17 章 |

### 逐轮对照：显式 Harness 究竟在每一步守住了什么？

| 轮次 | 策略层（LLM）可见状态 | 策略层提议动作 | 确定性执行层（Harness）的处置 |
| :--- | :--- | :--- | :--- |
| **Round 1** | 目标：修复 `normalized_contrast` 并通过单测；`verify_status = unknown` | `write_candidate(v1)` | 保存 `v1`，计算哈希 `hash=81a2`，**强制保持 `verify_status = unknown`** |
| **Round 2** | `v1` 已提交待测 | `run_unit_tests()` | 在隔离环境运行测试，捕获 `ZeroDivisionError`，写入绑定 `81a2` 的 `failed` 收据 |
| **Round 3** | 阅读精确报错与失败用例 `(0.0, 0.0)` | `write_candidate(v2)` | 保存 `v2`，计算新哈希 `hash=9f4c`，**自动作废旧收据并重置 `verify_status = unknown`** |
| **Round 4** | 看到 `v2` 待复测；过测后申请交付 | `run_unit_tests()` → `finish_task()` | 校验收据绑定 `9f4c` 且结论为 `passed`，允许状态机迁移至 `DELIVERED` |

### 用 28 行纯 Python 概念骨架看懂智能体闭环心脏

剥掉任何开源框架的外壳，世界上绝大多数自主智能体跳动的都是下面同一个 `while` 循环（**注：本段为帮你在 1 分钟内看懂全局流程的概念骨架；已集成工具路由、隔离测试沙箱与真实 API 客户端的完整可运行版见本章末尾内嵌 `stage-01` 实验台与 [labs/01_minimal_agent_loop.py](../labs/01_minimal_agent_loop.py)**）：

```python
def run_minimal_agent(task_goal: str, max_steps: int = 6):
    # 1. 显式状态对象（确定性代码掌管，模型只能读、无权伪造）
    state = {"artifact_hash": None, "verify_status": "unknown", "steps": 0}
    messages = [{"role": "system", "content": SYSTEM_RULES}, {"role": "user", "content": task_goal}]

    while state["steps"] < max_steps:
        state["steps"] += 1
        # 2. 策略层（LLM）根据当前消息与工具表，提出下一步行动提议
        resp = call_llm(messages=messages, tools=TOOL_SCHEMAS)
        messages.append(resp.to_message())

        # 3. 拦截“口头宣布完成”：没有调工具时，先查确定性验收门
        if not resp.tool_calls:
            if state["verify_status"] == "passed":
                return {"status": "DELIVERED", "answer": resp.content}
            messages.append({"role": "user", "content": "拒绝结束：当前代码尚未通过客观单测。"})
            continue

        # 4. 确定性执行层逐一安检并执行工具，写回客观收据与状态更新
        for tc in resp.tool_calls:
            receipt = execute_with_gateway(tc.name, tc.arguments, state)
            if tc.name == "write_candidate":
                state["artifact_hash"] = receipt["hash"]
                state["verify_status"] = "unknown"          # 核心不变量：一改代码即清零旧通过状态
            elif tc.name == "run_unit_tests" and receipt["hash"] == state["artifact_hash"]:
                state["verify_status"] = "passed" if receipt["ok"] else "failed"
            messages.append({"role": "tool", "tool_call_id": tc.call_id, "content": receipt["json"]})

    return {"status": "ABORTED_BUDGET", "state": state}
```

---

## 1.3 工作流（Workflow）与自主智能体（Agent）的选型边界

Anthropic 在经典工程指南《*Building Effective Agents*》（2024 年 12 月）中确立了一条被业界反复验证的铁律：**如果更简单的确定性工作流足以解决问题，就绝不要急于引入高自由度自主智能体**。自主性每提高一档，都会伴随更高的延迟、Token 成本、调试复杂度与不可预测的失控面。

在动手写 `while` 自主循环前，先看懂下方 Fig. 01b 所示的五种经典**可组合工作流（Workflow）拓扑**——在真实工程与科研自动化场景中，绝大多数需求只需组合这些可控模式即可高效解决：

![Anthropic 五种经典工作流拓扑与自主智能体复杂度光谱图](../assets/diagrams/01b-workflow-patterns.svg)

| 模式名称 | 控制流拓扑 | 主要优势 | 典型应用场景 |
| :--- | :--- | :--- | :--- |
| **1. 提示链（Prompt Chaining）** | 固定流水线 `A → 校验门 → B → C` | 每步职责单一，便于插入脚本验收 | 文献摘要抽取 → 结构化 JSON 校验 → 入库 |
| **2. 路由（Routing）** | 前置分类器将请求分发给专精分支 | 各分支提示词精简、工具最小化、延迟低 | 区分“报错排查”“文档检索”“仪器数据拟合”交由专精流程 |
| **3. 并行化（Parallelization）** | 分段并行（齐跑子任务）或投票并行（多视角复核） | 压缩总耗时或提供异构核查 | 同时扫描 10 份实验日志；并行审计代码安全性与规范 |
| **4. 编排器-工人（Orchestrator-Workers）** | 中心模型动态拆解未知数量子任务并汇总 | 无需写死步数，适应开放故障 | 针对未知异常动态调用日志、文档与代码工具后汇总 |
| **5. 评估器-优化器（Evaluator-Optimizer）** | 生成者产出 → 独立评估者按客观标准打分 → 迭代修正 | 适合目标可量化、允许反复打磨的任务 | 生成拟合脚本 → 跑单测与残差检验 → 根据反馈修补 |

:::intuition 实用选型清单（附典型反例警示）
1. **步骤完全确定、无模糊语义判断**：直接写普通 Python 脚本！例如“每天凌晨把 CSV 按日期汇总发邮件”——硬套 Agent 只会把 0.1 秒、100% 稳定的脚本变成 5 秒、偶发算错的昂贵隐患。
2. **流程固定、仅部分节点需理解非结构化文本**：用 **Prompt Chaining** 或 **Routing**。
3. **子任务相互独立、关注端到端耗时**：用 **Parallelization** 异步并发。
4. **问题开放且路径未知，但风险必须可控**：采用**“外层确定性 Workflow 护栏 + 内层有预算的 Agent 闭环”**混合架构——把自主探索限制在只读诊断或数字孪生仿真阶段，真正写生产或动硬件前必须经过固定验收门与人工审批。
:::

---

## 1.4 朴素智能体循环的六类典型失效模式

随意拼凑一个 `while True` 对话循环往往在前 3 步演示里看似顺畅，进入真实长任务后则会集中暴露以下六类故障——它们正是本书第 04–16 章的直接工程动机：

1. **无限空转（Infinite Loop）**：模型反复传入相似错误参数并道歉重试直至烧干预算（对策：第 04 章 ACI 自纠报错 + 第 12 章空转熔断器）。
2. **虚假完工（Phantom Pass）**：程序未抛异常退出或模型口头宣称“修好了”，实际业务指标并未达标（对策：第 06 章双哈希客观收据）。
3. **上下文腐烂（Context Rot）**：把每轮数千行原始日志无差别拼进聊天历史，关键规则在长文本中段被注意力稀释（对策：第 03、08 章四层上下文排版与子智能体隔离）。
4. **间接提示注入（Indirect Prompt Injection）**：外部网页或文档里夹带恶意文本诱导高权限模型越权外泄（对策：第 07 章控制/数据平面分离与沙箱）。
5. **异步乱序覆写（Stale Overwrite）**：多任务并发时，早发出却晚返回的过期结果覆写了最新状态（对策：第 13 章域隔离 `epoch` 版本护栏）。
6. **偶发演示假象（Fragile Demo）**：单次演示碰巧跑通，连续无人值守跑十次却失败数次（对策：第 15 章 `pass^k` 连续可靠性与第 19 章域随机化压测）。

---

## 1.5 本书结构：面向自主智能体与量子实验自动化的双主线

本教材以**通用自主智能体核心工程**为绝对重心（占全书八成以上篇幅），同时专为“**希望搭建量子光学实验自主智能体、但没有任何量子光学实验基础**”的学习者铺平从软件工程到实验仪器闭环的衔接之路：

- **第一至第五篇（第 00–17 章，通用自主智能体核心与开源源码精读）**：聚焦现代 Agent 架构、底层引擎、主流生态（OpenAI Responses/Agents SDK、Pydantic v2、httpx、`mcp` v2 `MCPServer`、LangGraph、OpenTelemetry + pytest）、上下文/RAG/记忆、异步多智能体、科学评测、强化学习后训练，并在 **第 17 章** 逐段解剖 6 个一线开源 Agent 项目（mini-SWE-agent、Codex CLI、OpenHands、LangGraph、smolagents、OpenAI Agents SDK）的真实源码。全程**不要求任何物理或光学基础**，仅在部分案例中自然引入“带行程限位的执行器”“带噪声的传感器读数”等通用软件接口模型。
- **第六篇（第 18–20 章，量子光学实验仪器操作与数据处理闭环实战；第 21 章为全书术语与 12 周路线图）**：严格站在**零量子光学基础的软件与智能体工程师**视角——不讲深奥量子光学物理推导，而是直接把实验台抽象为受控软件驱动（VISA/SCPI、Ophyd/Bluesky）、非理想信号仿真、硬件安全互锁与海量数据计算卸载管线，带你把前 17 章全部通用架构落进一个真实可运行的科研实验闭环系统中。

---

## 1.6 动手实战：内嵌实验台 `stage-01`（手写最小闭环 vs OpenAI Responses SDK）

下面的内嵌实验台同步自底层内核 [labs/01_minimal_agent_loop.py](../labs/01_minimal_agent_loop.py)，并在「2. 真实主流生态 (SDK)」标签中完整对照了基于 2026 **OpenAI Responses API + Pydantic v2** 的生产实现 [labs_ecosystem/01_openai_responses_agent.py](../labs_ecosystem/01_openai_responses_agent.py)。建议按三步体验：

1. 在「1. 底层手写内核 (stdlib)」依次点击 STEP 01–04，结合代码高亮与下方语法导读吃透工具契约、隔离测试器、主循环验收门与“修改即重置 `unknown`”不变量；
2. 切换到「2. 真实主流生态 (SDK)」，对照观察官方 `openai.OpenAI` + `client.responses.create` + `Pydantic` 如何消除手写样板代码而保持完全一致的安全不变量；
3. 切换到「3. 真实 API 运行台」，点击「运行离线回放验证」，或在本地运行 `python server.py` 后填入 API Key 驱动真实大模型完成多轮编写 → 报错 → 修复 → `DELIVERED`。

[[workbench:stage-01]]

---

## 思考练习

<details><summary>思考练习 1（边界推演）：在 `labs/01_minimal_agent_loop.py` 中，如果某个自定义工具在修改代码的同时，在同一次返回的收据字典里同时写入 `mutated_artifact=True` 和 `verdict="passed"`（“改完顺便自己宣布通过”），执行层应当如何处置？为什么？</summary>

执行层应优先触发变更分支（`if receipt.mutated_artifact:`），写入新哈希并强制将 `verify_status` 重置为 `"unknown"`，而忽略同一事件中夹带的 `verdict="passed"`。

背后的架构不变量是：**“状态变更（Mutation）”与“独立验证（Verification）”必须拆分为两次原子事件**，并分属不同工具权限与执行环境。若允许合并，先改后验的哈希边界就会模糊，一旦修改动作本身破坏了测试逻辑，收据的客观性便荡然无存。

</details>

<details><summary>思考练习 2（隐蔽 Bug 诊断）：某团队为了省去几轮调用，把闭环终止条件改写成 `if state.steps_used >= 3 and state.last_error == "": return "DELIVERED"`（以为连续三步没报错就代表修好了）。请构造一个具体的 3 步反例路径证明该逻辑存在严重漏洞，并给出修复方案。</summary>

只需 3 步纯只读操作即可触发“虚假完工”：
- 第 1 步：`list_files()` → 执行成功，`last_error == ""`；
- 第 2 步：`read_file("contrast.py")` → 执行成功，`last_error == ""`；
- 第 3 步：`search_docs("normalized_contrast")` → 执行成功，`last_error == ""`。

此时一行代码都没改、一次单测都没跑，宿主程序却直接返回 `DELIVERED`。根因在于混淆了**“未发生异常（Absence of Error）”**与**“目标已被实测证实（Presence of Proof）”**。正确做法是维护三态验证标志（`unknown / failed / passed`），初值为 `unknown`，且仅接受绑定当前产物哈希的确定性验证器收据将其置为 `passed`。

</details>

<details><summary>思考练习 3（架构选型权衡）：假设你要为校园实验室搭建一个“自动整理每天的仪器采样日志、发现异常尖峰并生成调整建议”的助手。对比三种方案：① 纯固定 Python 规则脚本；② 赋予全部文件删除与仪器控制权限的高自由度单体 Agent；③ 外层确定性 Workflow（定时脚本采集 → 异常检测 → 只读诊断 Agent 生成建议 → 人工确认门 → 受限执行）。请分析方案 ① 的局限以及方案 ③ 相比方案 ② 的工程价值。</summary>

1. **方案 ① 的局限**：当异常形态超出预设阈值规则（例如不同日志格式混杂、需要综合多份历史实验记录归纳异常成因）时，纯静态 `if/else` 无法灵活做跨文档语义归因。
2. **方案 ③ 相比方案 ② 的价值**：虽然需要多写一点外层状态流转与审批确认逻辑，但它把大模型的自由探索严格圈禁在无副作用的“只读诊断与建议”环节；真正改配置或发控制指令前必须经过人工确认门与确定性范围校验，既保留了智能排障能力，又将误操作风险压到了可控下限。

</details>

:::summary 本章核心回顾
- **闭环本质**：普通聊天模型属于开环生成；自主智能体沿 ReAct 思想将模型嵌入“观察 → 推理 → 提议 → 安检执行 → 客观收据回写”的受控闭环。
- **职责分离与 Harness**：大模型策略层负责语义推理与动作提议；确定性执行层负责状态机、验证门、安全边界、预算熔断与收据绑定。
- **先简单后复杂**：熟练运用 Anthropic 五种工作流模式，仅在路径不确定的子环节引入有预算的自主循环。
- **双轨实战**：`stage-01` 同时提供零黑盒标准库内核与 2026 OpenAI Responses API + Pydantic 主流生态实现。
:::

延伸阅读：[Anthropic · Building Effective Agents (2024)](https://www.anthropic.com/research/building-effective-agents)、[ReAct: Synergizing Reasoning and Acting in Language Models (Yao et al., ICLR 2023)](https://arxiv.org/abs/2210.03629)。
