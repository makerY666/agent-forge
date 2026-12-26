---
title: 显式状态机与 Harness：让智能体跑 50 轮也不糊涂
part: 第二篇 · 智能体骨架：工具、协议、状态机与安全
subtitle: Dual-Hash Receipts, Atomic Checkpointing, Event Sourcing, and Durable Execution
intro: 复盘仅靠 `messages[]` 聊天记录必然引发的三类长程事故；深入掌握双哈希收据绑定、崩溃安全原子写入与单写者并发模型，并横向对比 LangGraph、OpenHands、官方轻量 Loop SDK 与 Durable Execution 架构。
tldr_pain: 任务拉长到数十轮后，聊天历史里新旧矛盾的日志混作一团；进程偶发崩溃会导致全部进度归零；模型甚至会把上一版代码通过的旧测试结果错误算到新版头上。
tldr_idea: 将“任务唯一真相”从自然语言聊天记录抽离为紧凑、强类型、带版本号和双 SHA-256 哈希的显式状态机；产物只要改动一字节，即自动清零旧验证标志。
tldr_gain: 掌握原子持久化（`fsync + os.replace`）与单写者原则，理解 LangGraph 与 OpenHands 两大开源架构精髓，并在 `stage-05` 实验台体验双哈希防篡改与崩溃快照恢复。
lab: true
workbench: true
---

## 6.1 三起典型长程事故复盘：为什么 `messages = []` 不适合掌权？

几乎所有开发者编写的第一个智能体原型，都会把用户需求、模型思考、工具输出和报错堆栈全部 `append` 进同一个 `messages` 列表。在 3–5 轮的短任务里，这种方式足够直观；但一旦任务拉长到 30–50 轮，以下三起事故几乎会反复出现：

1. **幽灵通过（Phantom Pass）**：第 4 轮测试通过了 `v1` 版本，对话记录里留下一行醒目的 `"PASS 12/12"`。第 12 轮模型为了“顺手优化结构”修改出 `v2` 并引入边界缺陷，却忘了重跑测试。回头查阅长历史时，模型只注意到了先前醒目的通过消息，便误以为任务已达标。
2. **崩盘归零（Crash Data Loss）**：一个耗时 40 分钟的批处理或自动化调试任务已经推进到 80%，突然遭遇网络断连或远端服务返回 `503` 退出。因为所有进度只存放在进程内存的 `messages` 列表中，重启后只能从头消耗时间与 Token 重跑。
3. **回归盲区（Regression Blind Spot）**：为了修复缺陷 B 改坏了原本通过的功能 A。在漫长对话记录里，“A 通过”与“B 报错”相隔十几屏，模型很难准确计算出当前时刻究竟有哪些检查项处于绿色、哪些必须重新执行。

解决这三类事故的工程范式，是将自然语言对话历史降级为**可压缩、可归档的辅助推理线索**，而把决定任务能否推进或结束的**唯一真相（Single Source of Truth）**交给一份紧凑、强类型、可原子落盘的**显式状态机（Explicit State Machine）**。

:::intuition 生活类比：300 条微信群聊 vs 结构化医院病历表
想象一个 5 人研发小组连续排查一个复杂故障 6 小时，产生了 300 条微信群聊记录（对应 `messages = []`）。中途有人发过“刚才测通了”，两小时后又有人改了一行配置，半小时前有人提议“要不要先回滚”，但没人明确表态。此时新来接班的工程师如果只靠从头翻这 300 条聊天记录，几乎不可能在 10 秒内准确答出：“现在线上到底跑的是哪个版本？有没有跑过回归测试？还剩多少时间预算？”

而医院急诊科和正规研发团队绝不靠聊天记录管理关键状态，他们一定有一张**实时覆写的病历单 / 工单状态卡片（显式状态机）**：上面只有十来个强类型字段——当前版本号、最新代码指纹哈希、测试状态（`unknown / failed / passed`）、已消耗步数、最后一条客观收据编号。群聊可以折叠归档，但决定能不能“出院交付（`DELIVERED`）”的，永远是那张由检验科仪器直接盖章的客观状态卡片。
:::

:::example 事故解剖：为什么“写得越礼貌的对话记录”反而越容易诱发幽灵通过？
观察下面这段真实感极强的 16 轮对话缩影：
- 第 4 轮：`run_tests()` 返回 `PASS 12/12`（此时对应代码版本 `v1`）；
- 第 5–13 轮：用户追加“顺手把变量名改清晰并加一条空值保护”，模型连续读取 6 个文档、输出了 8,000 字分析，最终在第 14 轮改出了 `v2`；
- 第 15 轮：因为上下文太长（回顾第 03 章的 Context Rot 遗忘效应），模型扫过聊天记录里唯一一条测试日志 `PASS 12/12`，自信满满地汇报：“已完成变量重构并确认全部 12 项测试通过。”

如果系统没有显式状态机，这段回答看起来天衣无缝，实则把未经测试、甚至存在语法错误的 `v2` 放进了主干分支。而有了显式状态机，第 14 轮调用 `commit(v2)` 的瞬间，确定性代码便把 `verify_status` 强行打回 `unknown`；第 15 轮模型试图交付时会被门卫当场挡回。
:::

![显式版本化状态机与哈希绑定验证清零流程图](../assets/diagrams/06-state-machine.svg)

## 6.2 核心不变量：双哈希绑定收据与“变更即清零”

先操作下面的交互步进器，逐帧点击 `STEP 0` 到 `STEP 5`，重点观察在 **`STEP 3` 提交 `v2` 补丁**的瞬间，`compile` 与 `tests` 标志如何被确定性代码强制重置为 `unknown`：

[[widget:state-machine]]

这一设计可以写成一条简洁而严格的形式化不变量：

$$\text{Receipt 可采信} \;\iff\; \bigl(\text{source} = \text{deterministic\_tool}\bigr) \;\land\; \bigl(\text{artifact\_hash} = \text{current.artifact\_hash}\bigr) \;\land\; \bigl(\text{test\_suite\_hash} = \text{current.test\_suite\_hash}\bigr)$$

为什么必须同时锁定 **`artifact_hash`** 与 **`test_suite_hash`**？
- **锁定 `artifact_hash`**：杜绝“拿 `v1` 的旧好成绩冒充 `v2` 的当前结果”；
- **锁定 `test_suite_hash`**：杜绝“测试考卷被中途篡改”。如果智能体拥有整个工作区的写权限，且测试集未哈希锁定也未只读挂载，它可能删除最难通过的边界断言，再运行缩水后的考卷取得虚假 `passed`（这在强化学习文献中也称为 **Reward Hacking**，详见第 16 章）。

### 用 50 行纯 Python 写透显式状态机与 4 类非法跃迁拦截

下面这段精简、零依赖的 `ExplicitTaskStateMachine` 把状态机核心规则全部摊开在阳光下。请特别留意每一个 `if` 拦截条件——它们共同构成了一个大模型绝对无法用花言巧语绕过的确定性护栏：

```python
import hashlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional

def short_sha256(text: str) -> str:
    # 注：教学与日志展示截取前 12 位；生产环境校验比对请使用完整 64 位 SHA-256 摘要
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

@dataclass
class ExplicitTaskStateMachine:
    task_id: str
    test_suite_hash: str            # 开局即锁定只读考卷指纹，运行全程不可被模型改写
    version: int = 0
    artifact_hash: Optional[str] = None
    verify_status: str = "unknown"  # 严格限定三态：unknown / failed / passed
    status: str = "RUNNING"         # RUNNING / DELIVERED / ABORTED
    steps_used: int = 0
    max_steps: int = 8
    events: List[Dict[str, str]] = field(default_factory=list)

    def _consume_step(self) -> Optional[str]:
        self.steps_used += 1
        if self.steps_used > self.max_steps:
            self.status = "ABORTED"
            return f"ABORTED: 已超出最大步数预算 ({self.max_steps})。"
        return None

    def commit_artifact(self, code_text: str) -> str:
        err = self._consume_step()
        if err:
            return err
        self.version += 1
        self.artifact_hash = short_sha256(code_text)
        self.verify_status = "unknown"  # 核心铁律：代码只要改动一字节，旧验证结论立刻作废
        self.events.append({"ev": "COMMIT", "ver": str(self.version), "hash": self.artifact_hash})
        return self.artifact_hash

    def apply_receipt(self, source: str, art_hash: str, suite_hash: str, passed: bool) -> str:
        if self.status != "RUNNING":
            return f"REJECT: 实例状态为 {self.status}，已锁死不可再写入收据。"
        if source != "deterministic_tool":
            return "REJECT: 拒绝模型口头声明通过，收据必须由确定性测试工具签发。"
        if suite_hash != self.test_suite_hash:
            return "REJECT: 检测到测试集指纹发生变化，疑似篡改考卷，拒绝采信。"
        if art_hash != self.artifact_hash:
            return f"REJECT: 过期收据（对应 {art_hash}），与当前最新产物 {self.artifact_hash} 不匹配。"
        self.verify_status = "passed" if passed else "failed"
        self.events.append({"ev": "VERIFY", "hash": art_hash, "res": self.verify_status})
        return f"ACCEPTED: 当前产物 {art_hash} 验证状态已更新为 {self.verify_status}。"

    def try_deliver(self) -> str:
        if self.status != "RUNNING":
            return f"DENIED: 实例已处于 {self.status}，禁止重复交付或状态回退。"
        if self.verify_status != "passed" or not self.artifact_hash:
            return f"DENIED: 当前状态为 {self.verify_status}，禁止迁移至 DELIVERED。"
        self.status = "DELIVERED"
        self.events.append({"ev": "DELIVERED", "hash": self.artifact_hash})
        return "DELIVERED"
```

把四类线上高频故障送进这套状态机，拦截行为一目了然：

| 异常/对抗输入事件 | 触发的确定性拦截分支 | 状态机处置结果 |
| :--- | :--- | :--- |
| 模型改完 `v2` 后不测直接调 `try_deliver()` | `verify_status == "unknown"` | 返回 `DENIED`，逼迫模型先跑测试 |
| 模型伪造文本自称 `"tests passed"` | `source != "deterministic_tool"` | 返回 `REJECT`，状态纹丝不动 |
| 异步迟到的 `v1` 通过收据在 `v2` 提交后送达 | `art_hash != self.artifact_hash` | 返回 `REJECT`，阻断过期收据污染 `v2` |
| 模型偷删了 `tests/` 里最难的一条断言 | `suite_hash != self.test_suite_hash` | 返回 `REJECT`，直接触发安全告警 |

### 崩溃安全：原子写入（Atomic Write）与单写者原则

很多刚学 Python 文件读写的同学会疑惑：“保存状态直接 `with open('state.json', 'w') as f: json.dump(state, f)` 不就行了吗，为什么要绕一圈先写 `.tmp` 再 `os.replace`？” 把硬盘想象成一块黑板就能瞬间看懂：
- **直接 `open(path, "w")` 原地覆写**：第一步就会先把黑板上原本完好的旧快照**瞬间擦空**，然后从第 1 个字符往后慢慢写新 JSON。如果刚好写到一半（`{"version": 2, "hash": "9f`）时进程崩溃或突然断电，黑板上就只剩下半截无法解析的残骸，重启时 `json.load()` 直接报错瘫痪。
- **五步原子写入模式**：先把完整新快照写到旁边的临时草稿纸 `state.json.tmp` 上，依次调用 `flush()`、`os.fsync()` 落盘，最后用操作系统提供的**原子替换 `os.replace(tmp, path)`** 一步切换文件名。无论在哪一毫秒断电，磁盘上的 `state.json` 要么是完好的旧版本，要么是完好的新版本：

```python
import json, os, uuid

def atomic_save_json(path: str, payload: dict) -> None:
    # 用独立临时文件名避免多进程踩踏；在 Linux/macOS 极端断电场景下还需对父目录执行 fsync
    # 在 Windows 下须确保目标文件未被其他句柄打开后再执行 os.replace
    tmp_path = f"{path}.{uuid.uuid4().hex[:8]}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())      # 要求操作系统将缓冲刷写至持久存储介质（fileno 为底层文件描述符）
    os.replace(tmp_path, path)    # 同一文件系统内原子替换目标文件名
```

需要同时留意**并发写入竞态（Lost Update，丢失更新）**。假设当前预算计数 `steps_used = 3`，两个异步协程几乎同时完成工具调用并准备更新状态：

| 时刻 | 协程 A 的操作 | 协程 B 的操作 | 磁盘上的 `steps_used` |
| :--- | :--- | :--- | :--- |
| `t = 1` | 读取快照，拿到 `steps_used = 3` | — | `3` |
| `t = 2` | — | 读取快照，也拿到 `steps_used = 3` | `3` |
| `t = 3` | 本地算 `3 + 1 = 4`，原子写入 `4` | — | `4` |
| `t = 4` | — | 本地算 `3 + 1 = 4`，原子写入 `4`（静默覆盖了 A） | **`4`（本应为 `5`）** |

即便给临时文件加上独立 UUID 不互相踩踏，最终结果依然丢掉了一次记账，悄悄击穿了预算上限。工程解法是遵循**单写者原则（Single-Writer Actor）**：所有状态突变统一经由单一状态管理协程（或带 `asyncio.Lock` / 数据库事务乐观锁 `WHERE version = expected_version`）串行提交。

## 6.3 2026 主流智能体运行时架构全景对比

市面上的智能体框架虽然繁多，但按底层运行时抽象大致可分为四条典型路线。理解它们各自的权衡，比死记某个框架的 API 更具长期价值：

### 1. 图状态机与检查点范式：LangGraph
**LangGraph** 将智能体工作流建模为有向状态图（`StateGraph`）：
- **节点（Nodes）**接收当前状态并仅返回增量更新（经 **Reducer 归约函数**合并——例如字段 `steps_used` 覆盖更新，而 `events` 列表按追加方式合并，避免并行节点互相覆盖）；
- **条件边（Conditional Edges）**由确定性代码依据状态字段（如 `verify_status` 与 `steps_used`）决定下一步跳转；
- **Super-step Checkpointing**：每走完一个“超级步”自动将状态快照写入 SQLite / PostgreSQL，从而天然支持三项生产级能力：**故障断点续跑**（传入相同 `thread_id`）、**人类审批挂起**（`interrupt()` 冻结落盘，待数小时后人工确认再恢复）以及**时间旅行调试**（从历史某一步分叉重跑）。

```python
# LangGraph 核心概念示意（完整可运行代码见 labs_ecosystem/05_langgraph_state_machine.py，详见第 17 章源码精读）
import operator
from typing import Annotated, Literal, TypedDict

class WorkflowState(TypedDict):
    # TypedDict 声明固定键名的字典类型；Annotated[list, operator.add] 表示并发节点返回列表时“追加合并”而非互相覆盖
    candidate_hash: str
    verify_status: Literal["unknown", "failed", "passed"]
    steps_used: int
    audit_events: Annotated[list, operator.add]

def route_after_verify(state: WorkflowState) -> str:
    if state["verify_status"] == "passed":
        return "deliver"
    if state["steps_used"] >= 10:
        return "abort_budget"
    return "plan_fix"  # 路由逻辑由确定性代码掌控，而非交由模型口头判断
```

### 2. 事件溯源与沙箱分离范式：OpenHands
开源软件工程智能体 **OpenHands** 采用了经典的**事件溯源（Event Sourcing）**架构：系统内各组件（`Agent`、`Controller`、`Runtime`、审计器、前端界面）之间不直接相互调用函数，而是共同订阅一条只追加（Append-Only）的 **`EventStream`**。一条典型的事件信封包含唯一序号、来源、因果父引用、时间戳与类型标签：

```json
{"id": 14, "source": "agent", "cause": 13, "action": "run_cmd", "args": {"cmd": "pytest -q"}}
{"id": 15, "source": "runtime", "cause": 14, "observation": "cmd_output", "extras": {"exit_code": 1}}
```

所有流通消息严格划分为两类：策略层发出的 **`Action`**（提议执行命令、修改文件）与执行层返回的 **`Observation`**（真实终端输出、报错、文件内容）。其核心优势是：**强沙箱隔离（主控与远端容器 `Runtime` 解耦）、天然支持异步组件扩展，以及可通过重放事件日志完整复现历史故障。**

### 3. 轻量官方循环 SDK：OpenAI Agents SDK / Claude Agent SDK / Pydantic AI
2025–2026 年，另一股明显趋势是**“去过度抽象”**。对于单进程中短周期任务，许多团队不再引入沉重的多层框架，而是选用各厂商或社区提供的轻量类型安全循环 SDK（如 OpenAI Agents SDK 的原生 Handoff/Guardrails、Claude Agent SDK 封装的成熟文件/终端/Subagent 循环、Pydantic AI 的强类型依赖注入），把核心精力放在业务工具契约、验证器与评测集上。

### 4. 持久化长时执行：Durable Execution（Temporal / Restate / DBOS 等思路）
对于跨数小时甚至数天的业务或科研流水线（例如“提交异步计算集群任务 → 轮询结果 → 遇宕机自动迁移节点续跑”），仅靠单机 JSON 快照难以覆盖机器级故障。生产系统常引入 **Durable Execution（持久化执行引擎）**：将每一步外部副作用封装为可重试的 **Activity** 并记录完成日志；若工作进程在第 4 步宕机，新接管节点重放前 3 步时直接从日志读回历史结果，从第 4 步精准续跑。需要注意，Workflow 主函数必须遵守**确定性约束**——例如绝不能在主函数里直接写 `if datetime.now().hour < 12: call_a() else: call_b()`，因为 11:59 宕机、12:01 重放时会走进 `call_b()` 分支，与历史日志里的 `call_a()` 冲突并直接触发 `Non-Determinism Error`（所有时间、随机数与网络调用都须包进 Activity）。

### 常见状态机故障树与自查清单

| 故障症状 | 最可能的底层缺陷 | 工程排查与修复动作 |
| :--- | :--- | :--- |
| 代码改完后未复测却直接交付 | 变更动作未强制重置 `verify_status="unknown"` | 检查所有写操作分支，确保统一触发状态失效逻辑 |
| 崩溃重启后报 `JSONDecodeError` | 直接使用 `open(path, "w")` 原地覆盖快照 | 改用 `tmp + flush + os.fsync + os.replace` 原子写入 |
| 并行运行后预算计数器偏小 | 多个协程同时读改写同一份状态文件 | 收敛至单写者协程或启用乐观锁 `WHERE version = expected` |
| 审批挂起两天后恢复却读到旧权限 | 检查点仅保存变量，未在恢复时重检当前权限与哈希 | `resume` 前强制重跑环境校验与工具描述哈希核对 |

| 架构范式 | 核心抽象 | 最适合的场景 | 主要取舍代价 |
| :--- | :--- | :--- | :--- |
| **LangGraph (`StateGraph`)** | 有向状态图 + 超级步 Checkpoint | 分支清晰、含人工审批挂起与恢复的混合流程 | 学习曲线偏陡，需提前设计清晰的状态 Schema |
| **OpenHands (`EventStream`)** | 只追加事件总线 + 独立沙箱 Runtime | 强容器隔离、多组件解耦与精确事件回放 | 组件间通信链路更长，调试需依赖 Trace 查看器 |
| **轻量 Loop SDK / Pydantic AI** | 强类型工具循环 + 原生 Guardrails | 需求变化快、团队希望掌控完整底层逻辑 | 跨天持久化与复杂分布式恢复需自行补齐 |
| **Durable Execution** | 工作流级重放日志 + 幂等 Activity | 跨小时/跨天高成本任务与集群容错 | 部署基础设施更重，需遵守确定性工作流约束 |

:::tip 组合思路：分层吸收两大范式优点，以及给初学者的框架选型路径
面对市面上层出不穷的 Agent 框架，刚起步的个人或小团队可以遵循一条清晰的演进阶梯，避免过早引入沉重黑盒：
1. **起步学习与核心验证（第 1–2 周）**：直接用标准库手写 100 行显式状态机 + 工具网关（就像本书 `labs/01–12` 一样），亲手摸清每一条消息和每一次哈希清零；
2. **敏捷单进程业务原型**：选用强类型轻量 Loop SDK（如 Pydantic AI、OpenAI Agents SDK 或 Claude Agent SDK），少写样板代码同时保留完全透明的控制循环；
3. **含审批挂起与多分支的企业工作流**：升级到 **LangGraph (`StateGraph` + Checkpointing)**。特别提醒一条极易被忽略的 `interrupt()` 恢复规范——当流程挂起 12 小时等待人工审批后重新 `resume` 时，**外部世界可能已经变了**（配置文件被同事改过、第三方 MCP 工具被更新、令牌已过期），因此恢复后的第一步必须重跑环境哈希与权限校验，绝不盲目信任昨晚的旧缓存；
4. **跨容器强隔离或跨天集群流水线**：将底层通信与采集建立在 **OpenHands 风格的 `EventStream`**（只追加事件溯源，支持随时把线上失败日志拉回本地单步时间旅行回放），并按需叠加 **Durable Execution（Temporal）** 实现跨机器容错。
:::

## 6.4 动手实战：内嵌实验台 `stage-05`（双哈希状态机与崩溃恢复）

下面的 `stage-05` 实验台对应真实源码 [labs/05_state_machine_harness.py](../labs/05_state_machine_harness.py)。它先验证三道状态不变量（拦截模型口头自称通过、拦截被篡改的 `test_suite_hash`、拦截旧版 `v1` 过期收据），再由真实 OpenAI-Compatible 模型提交修复代码后**故意落盘并重新从磁盘快照加载实例模拟崩溃恢复**，最终完成双哈希验证交付。

[[workbench:stage-05]]

## 思考练习

<details><summary>思考练习 1（隐蔽作弊路径分析）：假设某团队在 `apply_receipt()` 中校验了 `source == "deterministic_tool"` 与 `artifact_hash`，但**遗漏了 `test_suite_hash` 校验**；同时智能体拥有工作区内 `tests/` 目录的写权限。请推演一条完全“走正规工具流程”却产出假通过的路径，并给出两层互补防线。</summary>

1. **作弊路径（Reward Hacking）**：智能体在数次尝试后发现某个边界测试难以修复，于是调用 `patch_file("tests/test_app.py")` 将该失败测试删除或改为 `assert True`，随后再正规调用 `run_pytest()`。此时收据确实来自确定性工具，且 `artifact_hash` 与当前源码匹配，状态机却误接受了虚假 `passed`。
2. **两层互补防线**：① 状态机层同时校验 `test_suite_hash`；② **操作系统/沙箱权限层（更根本）**：启动执行容器时将 `tests/` 与验收脚本目录设为**只读挂载（`:ro`）**，从权限上杜绝智能体修改考卷。

</details>

<details><summary>思考练习 2（并发一致性诊断）：在多任务并行执行时，若两个协程同时执行 `save_atomic("state.json", ...)`，假设已经给临时文件加上了各自独立的 UUID（不会互相踩踏），是否就彻底安全了？请推演剩余的并发缺陷与根治架构。</summary>

依然不安全，仍存在典型的**丢失更新（Lost Update）**：协程 A 与 B 并发读到旧快照 `steps_used = 3`，各自执行 `+1` 后写出 `state.<uuidA>.tmp` 与 `state.<uuidB>.tmp` 并先后 `os.replace`。后执行替换的一方会静默覆盖前一方的更新，最终 `steps_used` 停留在 `4` 而非 `5`。根治方法：遵循单写者原则（所有状态突变经由同一协程队列串行处理），或在数据库层使用乐观锁（`UPDATE ... SET version = version + 1 WHERE version = expected_version`）。

</details>

<details><summary>思考练习 3（框架选型权衡）：假设你需要开发一套面向内部研发团队的“跨夜自动化回归排查平台”，同时具备三项诉求：① 某关键发布前必须挂起等待值班负责人审批；② 后台多台测试节点持续异步上报结果且可完整事后回放；③ 单次排查若因网络断连重启不可重跑已通过的前 5 步。请给出合理的分层架构选型理由。</summary>

可将 **EventStream** 与 **StateGraph + Checkpointing（或 Durable Execution）** 分层组合：后台多节点异步消息上报与全量审计采用只追加 `EventStream`，天然解耦各节点故障并保留完整回放证据；上层流程编排采用具备持久 Checkpoint 与原生 `interrupt()` 能力的 `StateGraph`，既能优雅支撑跨夜审批挂起，也能在进程重启后从最近超级步恢复而避免重跑已完成阶段。

</details>

:::summary 本章核心回顾
- **唯一真相抽离**：不把进度锁在漫长 `messages[]` 里，而交给强类型、带版本号与双哈希（`artifact_hash + test_suite_hash`）的显式状态机。
- **核心不变量**：产物改动即重置验证标志为 `unknown`；只读隔离测试目录防考卷被篡改。
- **崩溃与并发安全**：状态落盘使用 `tmp + flush + fsync + os.replace`；并发更新遵循单写者原则或数据库乐观锁。
- **运行时选型**：LangGraph 擅长审批流与断点恢复，OpenHands 擅长事件溯源与沙箱解耦，轻量 Loop SDK 适合敏捷开发，Durable Execution 保障跨天容错。
:::

延伸阅读：[LangGraph Persistence & Checkpointing](https://langchain-ai.github.io/langgraph/concepts/persistence/)、[OpenHands 论文 (Wang et al., 2024)](https://arxiv.org/abs/2407.16741)。
