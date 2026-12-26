---
title: 跟踪六个开源 Agent 的工具调用与交付
part: 第五篇 · 科学评测、强化学习与开源架构精读
subtitle: Source-Code Dissection of mini-SWE-agent, Codex CLI, OpenHands, LangGraph, smolagents, OpenAI Agents SDK & CUA
intro: 同样调用了一次工具，为什么有的助手拿到结果就结束，有的要等人批准，有的会在服务器重启后继续执行？这章我们带着同一个小任务，沿着六个开源项目的源码走一遍。
tldr_pain: 第一次打开大型仓库，光是目录就能占满一屏。读完类名和接口说明，还是说不清自己的请求究竟交给了谁。
tldr_idea: 先跟一条请求走到底，再故意让它失败一次。只要找到动作、回执和停止条件，就能把大项目和我们自己写过的循环对应起来。
tldr_gain: 定位六个开源项目的关键实现，复现中断与交接，判断一个软件工具实际拥有的权限以及部署时还需要补哪些检查。
lab: false
workbench: false
---

## 17.1 第一次读源码，从哪一行开始？

有两张表，一张存实验记录，另一张解释每个字段的单位。同事希望你找出异常项，写一份复核建议，经他批准后归档。

在第 01 章的小循环里，你能一眼找出提议、执行和验收。换成开源项目，试着追到真正执行工具的那一行，再沿返回值找出谁能结束任务。

:::tip 在纸上画一张追踪表
第一遍跟着 17.2 和 17.5 跑两个 Python 小程序，把一张纸分成四栏，依次写“谁接收任务”“谁执行动作”“结果存在哪里”“谁能决定结束”。再在页脚写一句，这段实现没保证什么？例如服务器重启后，刚才那次审批还找得回来吗？

等遇到具体问题再回来选读。想查权限就读 17.3，程序反复做同一件事就读 17.4，需要处理一批数据就读 17.6，想把工作转交给另一位助手就读 17.7。手头只有图形界面时，直接看 17.8。
:::

本章的六个源码例子固定在 2026 年 12 月 26 日核对的上游 Git 提交。点开链接，网址里 `blob/` 后的长字符串就是提交号，最后的 `#L` 指向行号。读源码不用先把六个项目都装好。文中的小程序是专为这道题写的教学实验，SDK 示例使用本仓库锁定的依赖版本，和上游提交之间可能存在差异。

![六个开源项目的执行入口、动作与状态管理对照](../assets/diagrams/17-oss-agent-architectures.svg)

| 开源项目（真实仓库） | 编写语言 | 核心循环形态 | 主力动作原语 | 隔离沙箱层次 | 最擅长的核心场景 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **mini-SWE-agent** | Python | `DefaultAgent` 逐轮查询 | Bash 环境等，一轮可有多条动作 | 按环境选择本地进程、Docker 等 | 追踪短循环和代码任务 |
| **Codex CLI** | Rust | 异步事件与 Responses API | Shell、局部补丁、MCP | 取决于权限与平台 | 终端开发、追踪上下文处理 |
| **OpenHands V1 SDK** | Python | `LocalConversation.run` 与事件记录 | 类型化动作、观察 | 本地或远程工作区等不同配置 | 长任务审计与故障恢复 |
| **`LangGraph`** (`langchain-ai/langgraph`) | Python / JS | `StateGraph` → `Pregel` 超步图引擎 | 任意 Python 节点 + 工具 | 交由外部执行器 | 有分支/审批/长周期断点续跑的生产工作流 |
| **`smolagents`** (`huggingface/smolagents`) | Python | `MultiStepAgent` 多步代码循环 | Python 代码即动作（`CodeAgent`） | `LocalPythonExecutor` AST 或远程 E2B/Docker | 科学计算卸载、数据处理、轻量工具编排 |
| **OpenAI Agents SDK** | Python | `Runner.run` | 函数工具、交接、MCP | 输入检查和工具权限单独配置 | 多角色路由和追踪 |

## 17.2 mini-SWE-agent：从一次模型请求追到两次动作

**源码入口**：[DefaultAgent.run 与 step，提交 eea7bc9f](https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/agents/default.py#L92-L161)。阅读 Python 代码时，`self` 就是当前运行的对象。遇到 `self.step()`，先跳到同一个类中的 `def step`，读完再回到原处。

例如，看到 `self.execute_actions(self.query())`，你可以把它想象成高中数学里的 `f(g(x))`。先算括号里的 `self.query()`，再把它的返回值交给外层的 `execute_actions`。翻开这一层括号，就找到了两个最重要的角色：一个向模型提问，另一个把模型的提议交给环境。

现在请你先猜一猜，**模型只回答了一次，执行器就一定只工作一次吗？** 我们沿着下面四处代码找证据。

| 位置 | 沿一次调用读下去 | 为什么要停在这里看 |
| :--- | :--- | :--- |
| [92–103 行](https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/agents/default.py#L92-L103) | `run` 准备系统信息和任务输入，进入循环并调用 `step` | 分清只有首次创建的输入和每轮更新的输入 |
| [130–155 行](https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/agents/default.py#L130-L155) | `step` 先查询再执行。`query` 检查步数、成本、时间，构造本轮上下文，计入费用并保存响应 | 传给模型的是上下文管理器的结果，未必等于完整历史。一次模型查询计一次调用 |
| [158–161 行](https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/agents/default.py#L158-L161) | `execute_actions` 依次把动作交给环境，随后让模型适配器格式化观察 | 同一个 Bash 工具可以被调用多次。动作数、观察消息数和请求数各有计数规则 |
| [104–128 行](https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/agents/default.py#L104-L128) | 回到循环读异常分支，格式错误也可能已经计费。清理阶段保存轨迹，检查末条消息的退出角色 | 提交、用完预算、连续格式错误都可能结束循环，不能把“退出”当成“答对” |

### 不运行 Shell，也能跟踪一次查询

我们把执行环境缩小成一个只读字典。这里有两项记录，`counts` 表示发生了多少次事件，`duration_s` 表示这次统计持续了几秒。同事想知道平均每秒发生多少次。假设模型在一条消息里申请两次查询，先预测下面的 `len(out)` 和 `len(history)` 各是多少。

```python 可单独运行
def one_step(response, records, history):
    history.append(("assistant", response))
    outputs = []
    for name in response["actions"]:
        outputs.append((name, records.get(name, "missing")))
    history.append(("observation", outputs))
    return outputs

history = []
out = one_step({"actions": ["counts", "duration_s"]},
               {"counts": 20, "duration_s": 0.1}, history)
print(len(out), len(history))
print(history[-1])
```

第一行打印 `2 2`。这两个 2 刚好相等，含义却不同。`out` 中有两次读取的结果。`history` 的第一项是模型最初的请求，第二项是程序把两个结果合在一起写回的一条消息。改成一次查询三项信息再试，历史长度还会不会跟着加一？

再算一算，0.1 秒内记录 20 次，平均就是 20 ÷ 0.1 = 200 次/秒。删掉字典里的 `duration_s` 再运行，第二条结果变成 `missing`。此时能交付的结论是“缺少统计时长，请补充该字段”。不能擅自假定刚才测了 1 秒。

回到上游源码，观察消息怎样打包由模型适配器负责，未必恰好合成一条。因此统计费用时要分清三个数，模型请求了几轮、环境做了几次动作、历史里新增了多少条消息。

:::tip 顺着一处差异继续追
上游可用一个命令行工具组合搜索、读取和测试，例子却只允许查字典。前者适合隔离工作区，后者更容易明确每次读取的权限。即使执行轨迹能保存，做第 16 章的训练还要记录动作位置、行为策略及其概率。缓存命中同样需要实测，不能由循环形态直接推出。
:::

## 17.3 Codex CLI：命令获准后还有哪些限制？

如果你只学过 Python，第一次打开 Codex CLI 的 Rust 源码，可以先跟一条最朴素的请求走：“请读一下 A 目录里的运行日志。”这句话会经过哪些地方？

先看 `codex-rs/`。其中 `core` 管理模型与会话，接收 Responses API 的流式输出，也负责上下文压缩。模型可能提议读文件、用 `apply_patch` 做局部编辑，或调用 MCP 工具。`execpolicy` 处理命令策略。项目里的 `AGENTS.md` 能告诉模型日志在哪里、该怎样跑测试。可就算你在里面写上“允许访问所有文件”，操作系统也不会因此给进程多发一把钥匙。

从[命令策略入口](https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/execpolicy/src/lib.rs#L10-L30)可以看到 `Decision` 和 `Policy` 等类型。Rust 里的 `pub use` 表示把别处定义的名称导出，不能据此判断动作已经执行。再进入[工具执行编排](https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/core/src/tools/orchestrator.rs#L336-L406)，找第一次尝试使用的环境以及失败后怎样判断能否重试。注意重试也要遵守审批策略。

以“读取扫描 A”为例，先检查策略是否允许，再决定是否需要用户批准，最后由实际执行环境决定哪些文件和网络可用。下面是为实验设计的 Rust 风格伪代码。`match` 相当于按不同情形分支，`.await` 会等待异步结果。函数名是教学命名，无需编译。

```rust
match policy_for(request) {
    Deny => return Rejected,
    Ask => if !approved(request).await { return Rejected; },
    Allow => {}
}
// 本实验只接受已配置的只读环境，缺失时拒绝动作。
if !read_only_environment_ready() { return Rejected; }
read_named_record(request).await
```

**源码入口一**：[Linux 沙箱说明，提交 f8cc658d](https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/linux-sandbox/README.md#L83-L96)。这个版本对受限文件系统使用 bubblewrap 建立文件系统和命名空间视图，配合 seccomp 过滤系统调用。文档明确说明此类策略拒绝旧的 Landlock 选项。网络策略另有配置。macOS 可见 Seatbelt，Windows 有受限令牌和工作区权限机制。若使用免隔离模式，不能再假定系统一定会替你限制写入。

:::intuition 三张纸，三种不同的作用
想象你拿着一张写有“去资料室查 A 档案”的任务单。管理员在上面签了字，但你领到的钥匙还能打开 B 柜。

任务单说明你该做什么，签字说明管理员同意你做什么，钥匙决定你实际上能碰到什么。如果你负责写智能体，哪一步能让它确实打不开 B 柜？应该在执行环境里收紧可访问的文件，把授权绑定到本次请求，再分别检查文件和网络权限。只在提示词里重复一遍“请勿打开 B”并没有改变那把钥匙。
:::

### 从本地压缩分支读懂“保留一条待处理消息”

**源码入口二**：[compact.rs 的历史替换分支](https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/core/src/compact.rs#L437-L471)。先看函数名称，再找三个动词。`retain` 按条件保留现有项，`extend` 补进选定项，`sort_by_key` 按键排序。源码在有待处理消息的路径上拿出摘要，去除可能重复保留的待处理项，从最终压缩输入中重新选取，再按历史序号排列。

用纸笔模拟。旧记录 1–8 已汇总，新请求 9 要求“暂停分析”，而保留列表里已有 9。若再无条件追加 9，这个请求出现两次。若只保留摘要，它又可能消失。给第 08 章的压缩器增加“连续压缩三次，待处理请求仍恰好出现一次”的测试。再对照 [OpenCode 的压缩文档](https://opencode.ai/docs/compaction/)，分清近期内容保留量、窗口余量、后台摘要和超长请求恢复。不同项目的具体路径会变化。

## 17.4 OpenHands：事件记录怎样帮助识别卡住的任务？

来看一段常见对话。助手说“开始分析 A”，工具回答“缺少单位”。助手说“我再试一下”，接着又用完全相同的参数调用了一次。假如后面十轮都是这样，用户看到的也许只是一个一直在转的进度条。

为了找出它从哪里开始重复，我们需要留下“谁在什么时候提出了什么动作，随后收到了什么结果”。把这样的记录逐条保存，就有了一条事件流。图形界面可以据此显示进度，停止条件也可以据此判断。一次动作只执行一次，却可以有多个读者关心它，这就是发布与订阅的用处。

早期 V0 代码讨论常见 `EventStream`、`AgentController` 和 `CodeActAgent`。可以把它们理解为事件记录、推动下一步的控制器和提出动作的策略。沿着 V1 读时应打开 [software-agent-sdk 仓库的 LocalConversation，提交 a0ff958f](https://github.com/OpenHands/software-agent-sdk/blob/a0ff958f9174a54133fcf6d9684913f7809cb5cf/openhands-sdk/openhands/sdk/conversation/impl/local_conversation.py#L2956-L3108)。界面、日志和运行器可以订阅事件，运行循环里也有直接的 `self.agent.step(...)` 调用。

1. **动作与观察**。策略提出类型化动作，工具返回观察。写操作已被提议、已获许可、已实际成功，需要分别记录。保留事件来源、序号和运行 ID，才能在重启后重建进展。
2. **停止与恢复**。沿 [991–1028 行](https://github.com/OpenHands/software-agent-sdk/blob/a0ff958f9174a54133fcf6d9684913f7809cb5cf/openhands-sdk/openhands/sdk/conversation/impl/local_conversation.py#L991-L1028) 找 `_check_stuck_or_nudge`。若检测器给出重复错误的提醒，先把提示作为事件送回。判断已经卡住时，将执行状态切换为 `STUCK`。恢复逻辑还会更新检测窗口。不同错误需要不同处理。
3. **会话与执行位置**。本地会话调度和远程工作区、容器运行环境是不同选择。根据实际进程、挂载目录和权限判定隔离程度，不能从类名得出安全结论。
4. **声明式配置与钩子**。可把计划阶段限定为只读，执行前核验授权，结束前复验产物。钩子（Hook）是特定事件发生时执行的回调，例如工具前后的检查。各项目的文件格式和时机不同。Claude Code 可用带 YAML 元数据的 Markdown 描述子智能体，Codex 项目级自定义角色使用 [`.codex/agents/` 中的 TOML 文件](https://learn.chatgpt.com/docs/agent-configuration/subagents)。读 OpenHands 的文件式代理或 Hooks 配置时要另查对应版本。

### 自己写一个事件订阅者

我们先写一个只会数连续报错次数的“旁观者”。每次 `publish` 发布一条新记录，它都会通知订阅者 `inspect_progress`。程序从最后一条记录往前看，连续两次相同错误提醒检查，连续三次建议停止。这里用同步调用模拟事件通知，具体阈值是为了演示选的。

```python 可单独运行
class EventStream:
    def __init__(self):
        self.events = []
        self.listeners = []

    def publish(self, action, result):
        self.events.append((action, result))
        for listener in self.listeners:
            listener(tuple(self.events))  # 传入只读的历史片段

def inspect_progress(events):
    streak = 0
    for item in reversed(events):
        if item != events[-1] or item[1] == "ok":
            break
        streak += 1
    print(len(events), "stop" if streak >= 3 else
          "review" if streak == 2 else "continue")

bus = EventStream()
bus.listeners.append(inspect_progress)
for result in ["missing_unit", "missing_unit", "missing_unit"]:
    bus.publish("fit-A", result)
```

原程序依次给出 `continue`、`review` 和 `stop`。第三次换为 `ok` 后恢复到 `continue`。真实控制器收到停止建议还应切换状态、停止新动作并保存原因。此处只有提醒与打印，不能替代第 13 章的并发保护。

## 17.5 LangGraph：审批后从哪一行重新开始？

同事希望在报告归档前亲自确认一次。你在代码里写下 `approved = interrupt(...)`，再在它前面加一行“发邮件提醒同事来审批”。第一次运行，邮件顺利发出，程序停下来了。

同事点击批准后，离奇的事发生了：**他又收到一封完全相同的催办邮件。** 你明明只写了一次发送命令，为什么会收到两封？

先从“图”这个字说起。假设有两个函数，一个检查报告的单位，一个检查数据是否齐全。两项都通过，才可以申请批准。把函数画成方框，谁要等谁，就在中间画一根有方向的箭头，这就是这次任务的计算图。接下来沿源码看三层安排。

1. **声明**。先看 [StateGraph 的类型和字段合并约定](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/graph/state.py#L135-L172)。用 `TypedDict` 说明状态有哪些字段。每个节点返回准备写入的增量。若两个节点同时向同一字段写入，需要定义合并规则（Reducer）。例如 `Annotated[list, operator.add]` 表示用列表拼接，`add_messages` 还会按消息 ID 处理更新。普通列表的拼接顺序可能影响结果，必要时按记录 ID 明确排序。
2. **执行**。打开 [Pregel，提交 b7924123](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/pregel/main.py#L476-L506)。一次超步（Super-Step）分三段。Plan 根据哪些通道有新输入选择节点。Execution 运行就绪节点，本步写入尚不对其他同级节点可见。Update 把本步结果更新到各通道。若两项检查都依赖同一份数据，可以同拍执行，下一拍再由审批节点读取合并结果。这种安排又叫批量同步并行（BSP）。
3. **中断**。打开 [interrupt 的接口说明](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py#L976-L1005)和[恢复值匹配](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py#L1095-L1118)。没有对应恢复值时，运行暂停并把请求交给调用者；恢复时重新执行整个节点，通过已经保存的恢复值越过中断。若同一节点有多个中断，调用顺序也要保持稳定。暂停不代表操作系统结束进程。

把第 3 点和图中的红色提示放在一起看。我们的直觉是，像调试器一样在某行按下暂停键，恢复后自然该从下一行继续。LangGraph 的做法却是重新进入这个节点。用下面的实验数一数，节点顶部的 `enter` 到底出现几次。

把代码存为 `review_demo.py`，确认已在当前环境安装 SDK，在项目根目录运行 `python review_demo.py`。我们用一个内存列表代替真实邮件，免得观察一次重放就真的打扰同事。

![LangGraph Pregel 超步（Plan → Exec → Commit）与 interrupt() 节点重放恢复机制图](../assets/diagrams/17b-langgraph-pregel-interrupt.svg)

```python SDK · LangGraph
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command, interrupt

events = []

class WorkflowState(TypedDict):
    report: str
    status: str

def prepare_node(state):
    events.append("prepare")
    return {"status": "PENDING"}

def approval_node(state):
    events.append("enter")
    approved = interrupt({"report": state["report"]})
    events.append("resume")
    return {"status": "APPROVED" if approved is True else "REJECTED"}

builder = StateGraph(WorkflowState)
builder.add_node("prepare", prepare_node)
builder.add_node("approval", approval_node)
builder.add_edge(START, "prepare")
builder.add_edge("prepare", "approval")
builder.add_edge("approval", END)
graph = builder.compile(checkpointer=InMemorySaver())
cfg = {"configurable": {"thread_id": "review-A"}}
first = graph.invoke({"report": "A-v2", "status": "NEW"}, cfg)
assert "__interrupt__" in first
print(events)
last = graph.invoke(Command(resume=True), cfg)
print(events, last["status"])
```

第一次打印 `['prepare', 'enter']`，说明准备工作已经完成，刚进审批节点就停了。恢复后打印 `['prepare', 'enter', 'enter', 'resume'] APPROVED`。仔细看，`prepare` 只有一次，`enter` 却有两次。那封重复的邮件，就发生在第二次 `enter` 的位置。

如果把 `True` 改成 `False`，从头再运行，最后就会得到 `REJECTED`。下面再请你做个小实验，在 `interrupt` 的前后各放一次 `print`，猜猜哪一条会多打印一次。最后对照 [实验 05 的审批节点](../labs_ecosystem/05_langgraph_state_machine.py)，查看审批决定绑定了哪个版本。

上面的玩具图只收一个布尔值。若 A、B 两份报告都在等审批，一个 `True` 没有说明批准了哪份。实验 05 的 `resume_approval` 要求同时交回审批人看到的完整产物指纹、测试集指纹及暂停时的中断 ID。先在正确线程里找仍有效的中断，再在节点重入时重算版本并核对决定。试着用上一次暂停的 ID 恢复下一次审批，宿主会在恢复之前拒绝。

:::warning 重启后，哪些步骤会重跑，哪些记录会丢失？
- 同一节点的中断恢复会重新执行中断前的代码。若这里发送邮件，就可能发送两次。
- `InMemorySaver` 只在内存中保存检查点。新进程即使复用相同 `thread_id` 也找不到旧内存。需要跨进程恢复时，选择 SQLite 或 Postgres 等持久化后端并测试重启。
- 在同一超步中，已经保存下来的成功结果（`pending_writes`）可以减少一部分重算。但如果邮件已经发出，程序恰好在写入“已发送”记录前崩溃，恢复时仍会遇到“到底发过没有”的问题。给每次通知分配稳定的业务编号，重试前先查账。对于需要批准的归档动作，还得先核对批准的确实是当前报告版本，再执行和去重。
:::

## 17.6 代码即动作的轻量引擎：`Hugging Face smolagents`

现在同事变更了需求：“麻烦把这 20 批记录都算一下，看看哪批偏离平均值最多。”如果只有一个 `read_one` 工具，最朴素的助手可能读一批、等一次模型回答，再读下一批。这 20 次查询没有先后依赖，能否用一个 Python 循环替代 20 轮模型调用？

这正是“代码即动作”（Code as Action）的直觉。允许模型用一小段代码把多次读取和计算连起来，就有机会省下多轮模型往返。你也可以自己写好一个批量函数交给模型调用。两种方案都要考虑一个问题，**一次模型请求里藏了二十次读取，预算到底扣一次，还是扣二十次？**

打开 [CodeAgent._step_stream，提交 e31bf182](https://github.com/huggingface/smolagents/blob/e31bf18292d54d7708759a6b026f88f7cf06b6cc/src/smolagents/agents.py#L1641-L1767)。从 1729 行找到执行器，沿 `code_output` 往下读。观察三个用途：`logs` 说明执行过程，`output` 保存结果，`is_final_answer` 决定是否将其作为最终答案。这里的 `yield` 把当前步骤的事件逐个交还给外层。再回到[多步运行入口](https://github.com/huggingface/smolagents/blob/e31bf18292d54d7708759a6b026f88f7cf06b6cc/src/smolagents/agents.py#L480-L498)看怎样发送变量，分清智能体状态与执行器中保存的变量。

下面用三个固定读数模拟一次代码动作。原程序在模型与执行器之间传递代码，我们只运行亲自写下的固定函数。

```python 可单独运行
def run_batch(ids, budget):
    readings = {"a": 3, "b": 4, "c": 5}
    logs = []
    values = []
    for item in ids:
        if len(logs) >= budget:
            return logs, None, False
        logs.append(("read", item))
        values.append(readings[item])
    return logs, sum(values) / len(values), True

print(run_batch(["a", "b", "c"], 2))
print(run_batch(["a", "b", "c"], 3))
```

第一次只读到 a、b，无法给出完整结果。第二次记录 3 次读取，得到 4.0。这里返回三元组便于打印，上游用带字段的结果对象。若只在模型调用处扣一次预算，两次实验看起来成本相同，实际动作数却不同。

:::warning 什么能在本机运行？
[LocalPythonExecutor 的状态维护](https://github.com/huggingface/smolagents/blob/e31bf18292d54d7708759a6b026f88f7cf06b6cc/src/smolagents/local_python_executor.py#L1751-L1824)可以帮助解释为什么同一个执行器下一轮还能读到前一轮的变量。它使用 Python 抽象语法树（AST）解释支持的语法，限制导入、属性和执行操作，变量可在执行器中保留。它与宿主共享进程资源。对外部生成的代码，需要独立的访问控制、无密钥的受限环境、网络和资源限制。可查 Docker、E2B、Modal 等执行后端的配置。若计算规则已知，直接提供一个固定的分析工具更容易验收。
:::

## 17.7 OpenAI Agents SDK：一次交接和两种输入检查

回到第 14 章的交接问题。同事问：“扫描曲线出现尖峰，该怎么拟合？”分诊助手把问题转给了数据分析助手。可如果他随后改口，要求做一项没有授权的动作，程序会在哪一步拦住它？

阅读提交 `a5c9c903` 时，可以把接下来的四个文件分别当成角色名册、转接规则、值班流程和检查办法。先从运行者的角度读一遍，再和本地程序的打印结果对照。

1. [agent.py](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/agent.py#L346-L390) 的 `Agent` 是普通数据类，配置里有模型、指令、工具、交接目标和护栏。成员列表可以变化，若要固定实验条件，运行前记录配置版本，避免在并发会话间改写共享列表。
2. [handoffs 包](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/handoffs/__init__.py#L128-L165)描述交接目标和 `input_filter`。检查[默认命名和 handoff 工厂](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/handoffs/__init__.py#L226-L263)，了解模型怎样像选工具一样选择下游助手。用过滤器裁剪不必要的历史，并核对它实际收到了什么。
3. [run.py 的 Runner.run](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/run.py#L345-L428) 是外部入口。执行时可能得到普通输出、一个或多个工具调用，或切换当前角色。交接后目标角色接管工作。若只想返回一份计算结果给原角色，可用工具化子任务。
4. [guardrail.py](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/guardrail.py#L95-L110) 与 [run.py 的检查分组](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/run.py#L1284-L1308) 说明输入检查可以和主流程并行，也可以阻塞。输出检查是在返回后进行的，不能撤销此前的外部动作。通过 `mcp_servers` 接入 `MCPServerStdio` 或 `MCPServerStreamableHttp` 时，工具权限仍需逐次限制。

### 空答复可能在等什么？

再读一次 [Runner.run 的说明](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/run.py#L345-L428)。同样是“没有最终文字”，有时该继续运行，有时得等人处理。先辨认信号来自哪一层。

| 看到的状态 | 由谁继续 | 需要保留什么 |
|---|---|---|
| 模型进度 `end_turn=False` | Runner 在原有回合限制内继续 | 当前对话与剩余次数，不发布进度为答案 |
| 结果带 `checkpoint_reason` | 宿主保存 `result.to_state()`，等具备恢复条件后续接 | 暂停原因、原始状态和剩余回合。此时 `final_output` 可以为空，`interruptions` 也可以是空列表 |
| `interruptions` 含待审工具请求 | 授权人逐项复核 | 操作编号、参数、授权范围和审批结果 |
| 得到最终答复 | 等待运行和输出检查全部结束，再由应用验收 | 最终产物、版本、证据和检查记录 |

`end_turn` 是这份 SDK 中的信号，不要把它假定成所有模型的必填字段。结束钩子还可能先于输出护栏运行。需要对外发布时，不能在最早看到文字的回调里就发出报告。本课的 [final_text](../labs_ecosystem/06_openai_agents_sdk_handoff.py) 遇到暂停会阻止发布并报错，没有替你跨天调度。要实现恢复，可对照第 06 章先把运行状态放进持久存储。

```python 可单独运行
def next_step(result):
    if result.get("checkpoint_reason"):
        return "保存后恢复"
    if result.get("interruptions"):
        return "逐项等审批"
    if result.get("end_turn") is False:
        return "让运行器继续"
    if result.get("final_output"):
        return "交独立程序验收"
    return "暂停核对"

print(next_step({"final_output": None, "interruptions": [],
                 "checkpoint_reason": "reasoning_deadline_exceeded"}))
print(next_step({"final_output": None, "interruptions": ["调整请求"]}))
```

以上是把各阶段摘在一起做分支练习的字典。真实的运行器会先处理进度，调用者不一定在最终结果里看到这个中间字段。

### 动手观察一次拒绝和一次交接

已经用 Python 追过控制权。现在用真实的 SDK 运行器检验，输入被拦截时是否已经调用了模型？在项目根目录运行下面的命令。

```bash
python labs_ecosystem/06_openai_agents_sdk_handoff.py
```

[演示程序](../labs_ecosystem/06_openai_agents_sdk_handoff.py)让 SDK 的 `Runner` 调用本地 `ReplayModel`。先看风险输入被拒绝时的模型调用计数，应为 0。下一条正常问题由 `DataAnalystAgent` 接手。最后两次调用只共享规格，由宿主检查盲测数据和候选。对照第 14 章，指出哪里是交接，哪里是相互独立的两次任务。

### 检查和模型同时启动，能不能既省时间又确保动作没发生？

假设输入检查需要 80 毫秒，模型只要 20 毫秒就能提出动作。把两条时间线的起点都画在零点。到第 20 毫秒，模型已经回答，检查还有 60 毫秒才出结果。如果这时候就放行了工具，等检查报告说“不允许”时，已经发出的动作还能收得回来吗？

| 模式 | 如果输入检查 80 ms 后拒绝，而模型 20 ms 就给出动作 | 可用在哪儿 |
| :--- | :--- | :--- |
| 并行输入检查 | 主流程已启动，某些路径上工具也可能已经执行 | 只在允许提前发生计算或只读副作用时考虑 |
| 阻塞输入检查 | 检查未通过，主模型不启动 | 需要先确认输入权限的流程 |

在根目录运行这个只调用本地模型的实验。

```bash
python labs_ecosystem/06_openai_agents_sdk_handoff.py --compare
```

实验复制一个不带工具的角色，让同一项检查等待 80 毫秒后拒绝输入。两次都没有交付报告。阻塞检查时模型调用应为 0。并行时你可能已经看到 1 次调用。两次的差异说明检查何时完成，不能用来估计生产系统中有多少次写入。还可以在 `delayed_review` 里缩短等待时间，观察次数是否变化。

示例中 `run_in_parallel=False` 控制阻塞检查，`run_handoff_input_guardrails=True` 要求对目标助手收到的输入再次检查。各版本和会话模式的限制见[官方护栏文档](https://openai.github.io/openai-agents-python/guardrails/)。并发先后取决于调度。对每次实际操作，仍应由执行器检查权限和参数。

:::example 查验一次可重复的运行记录
为这次练习保存一个小表，写下本地依赖版本、拒绝请求的模型调用次数、正常任务的接手角色、独立验收结果。若本地环境已经安装，可运行下面的命令查看实际版本。

```bash
python -c "from importlib.metadata import version; print(version('langgraph'), version('openai-agents'))"
```

例如，若看到 1.3.6 和 0.30.0，就在记录中填这两个发行版本。上文链接用的是上游提交号，版本号不能替代提交号。调试差异时以本地安装的包为准，先查 `run_in_parallel` 的默认值，再跟着 Runner 的检查分组读下去。
:::

:::optional 另选一个项目，检查同一条业务约定

下面的入口以 2026 年 12 月 26 日各项目的说明为准。别一次安装十套框架。任选一个问题，找到同一版本里的文档、实现和测试。用昨天已经受理、今天才收到回执的申请，记录是否需要重新执行。

| 项目与一手资料 | 先定位什么 | 再试一项反例 |
|---|---|---|
| [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) | 查询入口和工具执行前后的回调 | 一条提议被拒绝后，记录里有没有实际工具结果？ |
| [Google ADK](https://github.com/google/adk-python) | 编排、会话状态和评测入口 | 留出一份手册更新通知，检查会话切换后读到哪一版。 |
| [Microsoft Agent Framework](https://github.com/microsoft/agent-framework) | 主仓库提供 Python 与 .NET 的工作流实现，[Go SDK](https://github.com/microsoft/agent-framework-go) 另有仓库 | 从检查点继续时，已执行的步骤会不会重放？ |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | 类型化依赖、工具与结构化输出 | 数据类型全对但工位编号错误时，谁能发现？ |
| [OpenClaw](https://github.com/openclaw/openclaw) | Gateway、会话与本地保存的状态 | 同名工位的两次任务能否读到对方的历史？ |
| [OpenCode](https://github.com/anomalyco/opencode) | 对比 plan 和 build 两种角色及实际权限 | 在只读计划中提出修改，检查工具授权记录。 |
| [Goose](https://github.com/aaif-goose/goose) | 桌面与命令行接入的 MCP 扩展 | 关闭一个扩展，区分未发现工具与已找到工具但执行失败。 |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | 会话检索与技能保留 | 手册已撤回时，旧技能还能自动使用它吗？ |
| [Gemini CLI](https://github.com/google-gemini/gemini-cli) | 先读仓库顶部的工具和许可说明 | 把 CLI、底层模型和 API 分开记录，避免用不匹配的运行器给模型排名。 |
| [Cline](https://github.com/cline/cline) | 对比编辑器、桌面端和 CLI 的交互入口 | 文件变更后，用户看到的差异和实际落盘内容是否一致？ |

Google 仓库的说明尤其值得对照。Gemini CLI 的个人免费及 Google AI Pro / Ultra 入口已转到 [Antigravity CLI](https://antigravity.google/product/antigravity-cli)。原仓库明确提示其运行框架未针对 Gemini 4 及后续型号优化，不宜用它代表这些模型的基准表现。还要区分直接请求模型的 [Gemini API CLI](https://github.com/google-gemini/gemini-api-cli)。安装之前先核对账号可用的入口，课程离线任务无需其中任何一种。
:::endoptional

## 17.8 只有图形界面时，怎样核验操作结果？

前面六个项目都有一个便利条件，程序能通过函数、终端命令或 API 取得信息。可是，如果同事拿来一份老软件，只会显示列表，得先选中一行，再点“导出 CSV”，连一行 Python 接口都没提供，怎么办？

这时就可以理解为什么有人研究**计算机使用智能体（Computer Use Agent，CUA）**。下面请你替助手操作一次。任务是导出 A 批的两条记录，单位为毫秒。先别动表格里的选项，直接点“导出”，然后打开文件检查。你会发现，弹窗里的成功和你要的成功是两回事。

[[export-demo]]

### 四步闭环

假如助手告诉你“导出按钮我已经点过了”，你还得问它四个问题。

1. **你看到的是什么？** 这一步叫感知。可以取得截图，也可以读取网页元素结构（DOM）或系统提供的无障碍树。后两者能直接告诉我们某个区域是按钮、标签还是输入框。高分辨率截图常先缩小，例如缩到 `1280×720`。
2. **你说的按钮究竟在哪儿？** 把“导出”这两个字对应到屏幕上的具体控件，叫定位（Grounding）。模型可以给出元素编号，也可以预测它在缩略图中的坐标 $(x_{\text{pred}}, y_{\text{pred}})$。
3. **你点的是原图上的哪一点？** 如果缩略图是把整块屏幕等比例缩小得到的，没有裁切、边框或额外偏移，那么横坐标要乘以原屏幕与缩略图的宽度之比，纵坐标也同理。
   $$x_{\text{real}} = \operatorname{round}\!\left(x_{\text{pred}} \cdot \frac{W_{\text{screen}}}{W_{\text{img}}}\right), \qquad y_{\text{real}} = \operatorname{round}\!\left(y_{\text{pred}} \cdot \frac{H_{\text{screen}}}{H_{\text{img}}}\right)$$
4. **怎样证明导出的是 A 批？** 等窗口和文件状态稳定下来，再打开文件，核对运行编号、表头、单位、行数与最后一条记录。成功弹窗只能说明软件显示过一条提示，不能替我们检查文件里的数据。

例如把 2560×1440 的屏幕缩成 1280×720，缩略图坐标 (320,180) 对应原图 (640,360)。若预测的是 0 到 1 的归一化坐标 (0.25,0.25)，直接乘原始尺寸。若只截取一个窗口，还需加窗口原点偏移并核对系统逻辑坐标缩放。窗口一旦移动，旧定位结果就失效。

### 两条技术路线对比与 2026 关键前沿

| 技术路线 | 代表项目/能力 | 感知输入 | 动作输出 | 优势与典型短板 |
| :--- | :--- | :--- | :--- | :--- |
| **结构化 DOM / 无障碍树** | Browser-Use、Playwright MCP 等 | 页面元素与可访问性标签 | 按元素标识选择 | 适合有明确标签的控件，Canvas 或自绘控件的结构可能不完整 |
| **纯视觉像素定位** | Claude Computer Use、OpenAI CUA、UI-TARS、ScaleCUA 等 | 截图或局部裁剪 | 坐标点击、键盘动作 | 可覆盖部分旧软件，需要核对窗口位置、缩放和视觉歧义 |

- [2025 年的 ScaleCUA](https://arxiv.org/abs/2509.15221)研究跨平台数据扩展。[2026 年的 SCALECUA](https://arxiv.org/abs/2607.11185)着重合成可验证任务、围绕当前能力选择训练任务和管理视觉历史。两篇标题相近，机制和实验要分开引用。
- [GUI-RC 与 GUI-RCPO](https://ojs.aaai.org/index.php/AAAI/article/view/40314)利用多次预测区域的一致程度辅助定位与测试时训练。许多候选都指向同一个按钮，也可能共同误解目标。
- [OSWorld](https://arxiv.org/abs/2404.07972)考察跨应用的实际任务完成情况。ScreenSpot 系列考察能否按指令定位目标，Pro 版本侧重高分辨率专业界面。能点中“导出”，与文件是否属于扫描 A，是两项不同的检查。

### 视觉输入怎样影响安全边界？

屏幕上的文案属于待处理数据，不能自行授予新的权限。用隔离的模拟桌面和最小权限账号，不共享真实登录态或剪贴板。每次操作前重新确认窗口、目标与允许的动作。遇到未识别弹窗、重置、功率调节或校准请求立即停止自动操作，请授权人员复核。仅用“危险词”黑名单无法覆盖图标、不同语言和位置变化。

[See2Work 的研究](https://arxiv.org/abs/2612.39200)把视觉信息、跨阶段判断和最终文件放在同一个任务里评估。你也可以把界面截图、执行日志和导出文件交给三位同学，让他们各自判断任务有没有完成。再把三份证据并排，看看哪一项只有读回文件才能发现。

## 17.9 给自己的智能体选哪些组件？

如果同事只需要一个读两列数字、检查单位并返回平均值的工具，前面那个只读字典加一个固定计算函数就可以先跑起来。什么时候才值得加入图编排？如果报告经常要搁置几小时等人批准，服务器还可能重启，17.5 的例子就派得上用场了。

下表给出几种可以比较的方案。请先看最右一列，选出自己确实要通过的测试，再决定是否引入中间的组件。

| 场景 | 可从哪里开始 | 先做的验证 |
| :--- | :--- | :--- |
| 学习原理、采集轨迹 | 自写小循环，对照 mini-SWE-agent | 将模型请求、内部动作和结果数分别统计 |
| 终端开发 | Codex CLI、Claude Agent SDK | 独立检查项目指令、审批和实际运行权限 |
| 长流程及人工审批 | LangGraph 加持久化检查点 | 换进程恢复、审批撤回、重复提交无额外副作用 |
| 多专家路由 | OpenAI Agents SDK、PydanticAI、Google ADK | 测错误路由、输入拒绝、交接后上下文和权限 |
| 科学计算 | 固定数值工具，或受隔离的 smolagents | 校验单位和异常数据，按每次实际工具操作计费 |
| 接入上游实验接口 | 可选 LangGraph 管审批、MCP 暴露受限工具、独立计算进程拟合数据、设备侧独立保护 | 先跑无模型基线，再比较未知状态下的复测与停止决策。下一篇使用仿真说明核心分工，各组件都需单独验证 |

**轮到你来讲解。** 请从六个项目里挑一个，把本章开头的四栏表补完整。假如你选了 LangGraph，可以先写“`graph.invoke` 收到 A-v2 的复核请求，审批节点运行，检查点保留进度，同事的选择决定批准或拒绝”。接着贴上提交号和能证明这句话的源码位置，再解释为什么重启进程后单凭相同的 `thread_id` 还不够。

下一篇把工具换成实验服务。它答复 `success`，却只交回六条记录。框架知道还缺哪四条吗？要做出这个判断，得先读实验团队的接口说明。

## 思考练习

<details><summary>思考练习 1 · 用同一种框架设计跨夜审批和限时三秒的文档咨询。分别写下状态存放处、恢复或超时入口和可能被重复执行的动作。用什么实验检查这套设计？</summary>

以 LangGraph 为例。跨夜审批把检查点存入持久数据库，记录线程号、中断 ID 和待批报告的指纹。退出进程再恢复，检查是否只归档一次。尤其要测写入成功、检查点尚未更新时的中断。章内的内存保存器做不了这项跨夜测试。

三秒咨询可只在本次调用内保存检索状态。给检索和生成共用一个截止时刻。超时就返回未完成，别让自动重试把同一查询再发一遍。用模拟慢查询记录从接单到返回的总时长、重复次数和证据完整性。框架相同，两种任务要保存的东西和失败标准并不相同。

</details>

<details><summary>思考练习 2 · 比较本章的 smolagents 本地执行器、Codex 受限 Linux 路径和 OpenHands 容器工作区。分别指出状态放在哪里，能访问哪些资源，改哪项配置会改变结论。给出查到的源码位置。</summary>

| 查阅位置 | 状态与访问范围 | 改动后要重查什么 |
|---|---|---|
| 17.6 的 `LocalPythonExecutor`，提交 e31bf182 | 同一执行器保留变量。允许导入的模块和注入的工具决定可做哪些操作，与宿主共享进程资源 | 更换执行后端或导入清单后，重新核对工具、变量和文件范围 |
| 17.3 的 Linux 沙箱说明，提交 f8cc658d | 命令进程的临时变量与持久工作区文件分开。受限路径用 bubblewrap 构建可见文件范围，网络权限另查 | 改文件写入策略、审批或网络权限后，核对实际执行环境 |
| 17.4 的 `LocalConversation`，提交 a0ff958f | 会话事件与工作区文件分开。使用容器时，文件能否保留取决于挂载，网络还取决于运行配置 | 更换本地或远程工作区、挂载和网络策略时，重新验证容器退出后还有哪些文件 |

可以在无敏感数据的练习目录留下一个测试文件，结束并重新启动环境，比较文件、变量和事件记录各自还在不在。只看类名不能推断实际边界。

</details>

<details><summary>思考练习 3 · 导出 A 批的两条记录，预期编号 1、2。界面都选了 A。第一次服务给了 B 批缓存，第二次只写了 A 的第一行。各给一条足以否决交付的文件证据，并写出重新提交之前的检查。</summary>

第一份虽然有两行，读回的首行却是 `B,1,20`，与目标批次矛盾。第二份只有 `A,1,25`，按清单还缺编号 2。若只检查弹窗文本或文件名，这两次都会误判。

重试前核对所选批次、来源、文件是否已写完和是否已经有正确的版本。再次读回表头 `batch,id,duration_ms` 和两行内容，确认 A 批的 1、2 号分别为 25、35 毫秒。

</details>

:::summary 本章核心回顾
- **六个读码入口**。mini-SWE-agent 查动作列表，Codex 查权限与压缩，OpenHands 查事件和停止，LangGraph 查中断重放，smolagents 查代码执行结果，Agents SDK 查输入检查和交接。
- **界面操作**。区分正确定位、动作生效和实验结果正确。最后一项需要独立的数据校验。
- **下一步**。在模拟实验中验证工具边界、测量质量和异常处置，先做最小可复现流程。
:::

延伸阅读：[SWE-agent / mini-swe-agent](https://github.com/SWE-agent/mini-swe-agent)、[OpenAI Codex CLI (`codex-rs`)](https://github.com/openai/codex)、[OpenHands 仓库](https://github.com/OpenHands/OpenHands)、[LangGraph 源码与文档](https://github.com/langchain-ai/langgraph)、[Hugging Face smolagents](https://github.com/huggingface/smolagents)、[OpenAI Agents SDK](https://github.com/openai/openai-agents-python)、[OpenCode](https://github.com/anomalyco/opencode)、[Goose](https://github.com/aaif-goose/goose)、[Hermes Agent](https://github.com/NousResearch/hermes-agent)、[Gemini CLI](https://github.com/google-gemini/gemini-cli)、[Cline](https://github.com/cline/cline)、[ScaleCUA (2026)](https://arxiv.org/abs/2607.11185)、[OSWorld 基准](https://arxiv.org/abs/2404.07972)。
