---
title: 推理与规划范式：工具集成推理、Reflexion 与树搜索 LATS
part: 第四篇 · 规划、自主探索与异步多智能体
subtitle: Reasoning Models, Plan-and-Execute, Verbal Reinforcement, and MCTS
intro: 结合 2026 年原生推理模型与工具集成推理（TIR）的范式变迁，系统对比 ReAct、Plan-and-Execute、Reflexion 与 LATS/MCTS 四大经典规划框架，完整推演一轮 UCT 选点与反向回传，并设计兼顾延迟与智能的强弱协同升级机制。
tldr_pain: 朴素 ReAct 遇事走一步看一步，在多步骤依赖任务中容易短视走入死胡同；盲目对所有任务开启树搜索或高强度思考，又会急剧推高成本且在不可逆真实环境中无法回滚试错。
tldr_idea: 规划范式应依据“环境可逆性 × 单步犯错代价 × 搜索预算”动态选型：短链用 ReAct，多阶段可拆解用 Plan-and-Execute，支持重开的失败任务用 Reflexion，可隔离快照回滚的高难任务用 LATS/MCTS。
tldr_gain: 理解内部隐式思考与外部显式规划的互补关系，能手算完整一轮 UCT 与回传更新，写出杜绝空话的三要素 Reflexion 复盘，并掌握强 Planner + 快 Executor 分层架构。
lab: true
workbench: false
---

## 11.1 2026 规划范式演进：原生推理模型与外部框架如何分工？

所谓**规划（Planning）**，解决的是这样一个核心问题：“**在付出昂贵代价（API 算力、墙钟时间、不可逆写入或物理设备损耗）之前，智能体如何预先安排多步行动，并在环境偏离预期时动态调整？**”

在 2022–2024 年，研究者通常依赖脆弱的提示词模板来外显推理过程，并发展出 ReAct、Reflexion、LATS/MCTS 等经典学术范式。进入 2025–2026 年，随着具备**交错思考（Interleaved Thinking）**与**工具集成推理（TIR）**的原生推理模型普及，一线工业 Agent（Claude Code、Codex CLI、OpenHands 等）日常真正作为主力跑的规划范式已经非常务实：**原生推理模型 + Plan Mode（先只读调研并产出结构化方案经人类审批后再动手修改）+ 持久化外部任务清单（如 `plan.md` / 待办清单防长程跑偏）**。

请分清这两类知识的定位：
- **工业日常主力**：**原生交错推理 + Plan Mode + 持久化清单 / Checkpointer**（覆盖 90% 以上的日常编码、运维与科研自动化任务）；
- **理论基石与特种武器**：后文深入手算的 **Reflexion（三要素跨局复盘）** 与 **LATS / MCTS（可回滚树搜索）** 是理解“探索-利用平衡”与“失败记忆提炼”的最佳教材，实战中主要用在**离线数字孪生仿真优化、竞赛级算法求解与高难度策略预演**。

为什么有了能交错思考的 2026 推理模型，外部确定性规划框架依然不可或缺？因为内部思考只存在于会话流中，它**无法替代跨小时/跨重启的持久化检查点、人工审批挂起（`interrupt`）、环境可逆性快照隔离与硬预算熔断**。

:::intuition 两个极端对比：为什么“草稿纸算得再久”也替代不了外部规划？
- **场景 A（封闭纯逻辑难题）**：比如解一道竞赛级动态规划算法题。全部已知条件都在题干里，不存在未知外部世界。此时把 `reasoning_effort` 调高，让推理模型在内部草稿纸上深思 4,000 个 Thinking Tokens 往往能一步到位。
- **场景 B（开放动态工程排障）**：排查线上某微服务间歇报错。模型脑子里再怎么推演，在真正调用 `query_logs` 和 `inspect_config` 拿到真实数据之前，根本不知道报错来自 Redis 满载、DNS 抖动还是证书过期。如果强迫它在第 1 步对着空气苦想 5,000 个 Token，只是在用高昂算力做无米之炊。**外部信息缺失时，先花小成本收集确定性观测，再按真实反馈重规划，远胜闭门冥想。**
:::

![ReAct、Plan-and-Execute、Reflexion 与 LATS 树搜索四种规划范式对比图](../assets/diagrams/11-planning-paradigms.svg)

| 规划范式 | 典型调用成本 | 环境可逆性要求 | 最擅长场景 | 主要局限与适用前提 |
| :--- | :--- | :--- | :--- | :--- |
| **ReAct**（2022） | 低（$1\times$） | 低 | 短链查资料、实时排查、轻量工具链 | 视野偏短，长任务中易偏离全局目标 |
| **Plan-and-Execute** | 中（$1\text{–}2\times$） | 低 | 步骤可预先拆解的多阶段工程流程 | 初版计划可能过时，须定义 **Replan 重规划触发条件** |
| **Reflexion**（2023） | 中高（$2\text{–}5\times$） | 中（支持重开新一局） | 拥有明确客观终态判分、允许反复试错的任务 | 若反思流于空洞套话，反而可能带偏后续尝试 |
| **LATS / MCTS**（2024） | 极高（$5\text{–}30\times$） | **极高（须支持快照隔离回滚）** | 算法求解、复杂代码合成、**离线数字孪生搜索** | 不可直接在不可逆生产环境或真实物理设备上裸跑 |

:::example 实景轨迹对照：同一道排障任务，ReAct 与 Plan-and-Execute 究竟差在哪？
假设任务是：“修复服务启动时偶发连接超时，并确认所有单元测试通过。”
- **朴素 ReAct（边走边看）**：
  - Step 1：模型立刻想到改 `timeout=30`，直接修改代码；
  - Step 2：运行测试发现根本不是超时阈值问题，而是配置文件路径写错；
  - Step 3：模型顺手改了路径，但忘记撤销 Step 1 改坏的超时默认值，最终埋下隐蔽回归缺陷。
- **Plan-and-Execute（先拟清单 + 预期观测 + 重规划门）**：
  - 规划阶段（Planner）：先输出 3 步显式清单：① 只读采集报错堆栈与配置路径（预期：定位真实报错模块）；② 针对单一根因打最小补丁；③ 运行全量单测并核验回归；
  - 执行阶段（Executor）：第 1 步只读即查明路径错配，直接跳过盲目改超时；若第 2 步修完后出现意料之外的新报错，触发 Replan 回到强 Planner 重拟计划。
:::

## 11.2 LATS / MCTS 树搜索：从“选餐厅”看懂 UCT 探索与利用

初次看到树搜索公式 $\bar{X}_v + c\sqrt{\frac{\ln N}{n_v}}$ 往往会觉得抽象。其实它的直觉就藏在日常的**“选餐厅困境”**里：

:::intuition 生活类比：为什么既不能只去老店，也不能天天盲踩新店？
假设学校附近有 3 家餐厅，你已经吃了 $N = 12$ 顿饭：
- **餐厅 A（老牌稳妥店）**：吃过 `6` 次，平均打分 `0.80`（已经很清楚它的真实水平，波动很小）；
- **餐厅 B（去过一次的店）**：只吃过 `1` 次，恰好那次打分 `0.70`（样本太少——也许那天只是厨师手抖，实际它有 `0.95` 的隐藏招牌菜）；
- **餐厅 C（连吃 5 次都难吃的店）**：吃过 `5` 次，平均只有 `0.30`（样本够多且确实差，没必要再浪费饭钱）。

如果只看历史均分（纯**利用 Exploitation**），你会永远只去 A 而彻底错过 B；如果完全随机乱挑（纯**探索 Exploration**），你又会反复踩雷 C。理想的打分器应当给每家店一个**“乐观估计上限”** = **历史平均分** + **“因为样本少而给予的好奇心加分”**：
- 吃过的次数 $n_v$ 越少（分母越小），好奇心加分 $\sqrt{\frac{\ln N}{n_v}}$ 就越大；
- 随着你真去试吃了 B，它的 $n_v$ 变大、好奇心加分迅速缩水；如果它真的好吃，平均分 $\bar{X}_v$ 就会撑住总分；如果它确实一般，总分立刻滑落，预算自然交回给 A。
:::

**LATS（Language Agent Tree Search）** 正是把这套经典的**蒙特卡洛树搜索（MCTS）**机制引入了大模型智能体。每当任务存在多个不确定分支且环境支持低成本快照回滚（例如 Git Worktree、Docker 容器镜像层或离线数字孪生仿真）时，算法反复执行以下四个阶段：

1. **Selection（选择）**：从根节点出发，在每一层沿 **UCT 分数最高**的子节点下行，直至抵达尚未完全展开的叶子节点。
2. **Expansion（扩展）**：在当前叶子状态快照上，令模型（可适当提高温度如 `T=0.8` 激发多样性）提议 $k$ 个不同候选动作，并在**各自独立隔离的副本环境**中实际执行一步生成 $k$ 个子节点。
3. **Evaluation（评估）**：结合环境客观反馈（例如通过测试比例、仿真指标改善量）与辅助评估打分，为每个新节点赋予奖励 $r \in [0, 1]$。
4. **Backpropagation（反向回传）**：沿着父节点链条一路回溯至根节点，对每个祖先节点同步更新访问次数 $n_v \leftarrow n_v + 1$ 与累计得分 $W_v \leftarrow W_v + r$。

平衡“深挖已知优解”与“探索冷门潜力分支”的核心公式是 **UCT（Upper Confidence Bound applied to Trees）**：

$$\text{UCT}(v) = \underbrace{\frac{W_v}{n_v}}_{\bar{X}_v\text{：利用均分}} \;+\; \underbrace{c \sqrt{\frac{\ln N}{n_v}}}_{\text{探索加成}}$$

其中 $N$ 为当前父节点的总访问次数，$n_v$ 为子节点 $v$ 的被访问次数，$c > 0$ 为探索系数（在奖励归一化于 $[0, 1]$ 时理论常参考 $\sqrt{2} \approx 1.414$，工程上需结合预算微调）。

:::example 完整推演一轮 UCT 选点与反向回传
假设根节点当前总访问次数 $N = 12$（$\ln 12 \approx 2.485$），取 $c = 1.4$。现有两个候选分支**历史平均分完全相同**：
- **节点 A（已访问 6 次）**：$W_A = 4.2, n_A = 6 \implies \bar{X}_A = 0.70$
  $$\text{UCT}(A) = 0.70 + 1.4 \sqrt{\frac{2.485}{6}} \approx 0.70 + 0.90 = 1.60$$
- **节点 C（仅访问 1 次）**：$W_C = 0.7, n_C = 1 \implies \bar{X}_C = 0.70$
  $$\text{UCT}(C) = 0.70 + 1.4 \sqrt{\frac{2.485}{1}} \approx 0.70 + 2.21 = 2.91$$

因此 **Selection 选中节点 C**。假设本次扩展 C 后获得较差客观回报 $r = 0.2$，**Backpropagation** 更新如下：
- $n_C: 1 \to 2$，$W_C: 0.7 \to 0.9$，新均分降至 $\bar{X}_C = 0.45$；
- 根节点总访问 $N: 12 \to 13$。

下一轮 C 的 UCT 分数迅速回落至 $0.45 + 1.4\sqrt{\frac{\ln 13}{2}} \approx 2.04$。若后续试探依然表现不佳，算法会自动把预算交回更稳健的节点 A。

为了看清连续两轮动态演化，下表完整追踪了根节点下 `A / B / C` 三个分支从第 1 轮到第 2 轮的数值更新全过程（取 $c = 1.4$）：

| 搜索阶段 | 父节点 $N$ | 分支 A（$W_A, n_A \to \text{UCT}$） | 分支 B（$W_B, n_B \to \text{UCT}$） | 分支 C（$W_C, n_C \to \text{UCT}$） | 本轮决策与客观回传 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **第 1 轮选点前** | `12` | `4.2, 6` → `0.70 + 0.90 = 1.60` | `2.5, 5` → `0.50 + 0.99 = 1.49` | `0.7, 1` → `0.70 + 2.21 = 2.91` | **选中 C**，隔离执行得 $r = 0.20$ |
| **第 2 轮选点前** | `13` | `4.2, 6` → `0.70 + 0.92 = 1.62` | `2.5, 5` → `0.50 + 1.00 = 1.50` | `0.9, 2` → `0.45 + 1.59 = 2.04` | 再次核验 C，若再得低分 `0.15` |
| **第 3 轮选点前** | `14` | `4.2, 6` → `1.63` | `2.5, 5` → `1.52` | `1.05, 3` → **`0.35 + 1.31 = 1.66`** | C 仍略高于 A（`1.66 > 1.63`）再复验一次；若第 3 次仍得低分 `0.15`，第 4 轮 C 降至 `1.45`，预算随即自然回归稳健的 A（`1.64`） |
:::

拖动下面的探索系数 $c$ 并连续点击「模拟扩展一次」，直观观察 UCT 如何随访问次数动态收敛：

[[widget:uct-tree]]

### 在代码里落定树搜索的生命线：分支状态快照隔离

很多初学者写 LATS / MCTS 时最容易犯的工程错，是把所有节点挂在同一个可变工作目录上。下面的 20 行结构骨架展示了**“每个树节点绑定独立不可变快照”**的标准写法（代码任务可用 `git worktree` 或容器镜像层，内存仿真可直接 `copy.deepcopy`）：

```python
import copy, math
from dataclasses import dataclass, field
from typing import Any, List, Optional

@dataclass
class TreeNode:
    state_snapshot: Any          # 该节点独占的不可变状态快照（绝不与兄弟分支共享引用）
    parent: Optional["TreeNode"] = None
    visits: int = 0
    total_reward: float = 0.0
    children: List["TreeNode"] = field(default_factory=list)

    def uct_score(self, c: float = 1.414) -> float:
        if self.visits == 0:
            return float("inf")  # 未探索过的新分支优先至少试一次
        parent_n = max(1, self.parent.visits if self.parent else 1)
        return (self.total_reward / self.visits) + c * math.sqrt(math.log(parent_n) / self.visits)

def expand_isolated(node: TreeNode, action, apply_fn) -> TreeNode:
    # copy.deepcopy 深拷贝：完整复制嵌套字典/列表，避免兄弟分支共享同一内存对象互相串改
    isolated_state = copy.deepcopy(node.state_snapshot)
    next_state = apply_fn(isolated_state, action)
    child = TreeNode(state_snapshot=next_state, parent=node)
    node.children.append(child)
    return child

def select_leaf(root: TreeNode, c: float = 1.414) -> TreeNode:
    """选择阶段：从根节点一路向下挑选 UCT 最高的子节点，直到抵达叶子节点。"""
    cur = root
    while cur.children:
        cur = max(cur.children, key=lambda ch: ch.uct_score(c))
    return cur

def backpropagate(node: TreeNode, reward: float) -> None:
    """回传阶段：沿 parent 链条一路向上累加访问次数与奖励，更新整条祖先路径统计。"""
    cur: Optional[TreeNode] = node
    while cur is not None:
        cur.visits += 1
        cur.total_reward += reward
        cur = cur.parent

def run_mcts(root_state: Any, propose_actions_fn, apply_fn, eval_fn, rounds: int = 12, c: float = 1.4) -> TreeNode:
    """完整 4 步外层 MCTS 主循环：Selection -> Expansion -> Evaluation -> Backpropagation。"""
    root = TreeNode(state_snapshot=copy.deepcopy(root_state))
    for _ in range(rounds):
        # 1. Selection：沿 UCT 最高路径下行到叶子节点
        leaf = select_leaf(root, c=c)
        # 2. Expansion：为叶子生成候选动作，在各自独立深拷贝快照中展开子节点
        actions = propose_actions_fn(leaf.state_snapshot)
        if not actions:
            backpropagate(leaf, eval_fn(leaf.state_snapshot))
            continue
        children = [expand_isolated(leaf, act, apply_fn) for act in actions]
        # 3. Evaluation & 4. Backpropagation：评估每个新展开子节点并逐个回传更新祖先统计
        for child in children:
            reward = eval_fn(child.state_snapshot)
            backpropagate(child, reward)
    return max(root.children, key=lambda ch: ch.total_reward / max(1, ch.visits)) if root.children else root
```

## 11.3 Reflexion（语言强化）：三模块设计与反套话契约

**Reflexion**（Shinn et al., 2023）的核心启发在于：**不修改任何模型权重，仅通过将历史失败轨迹压缩为“情景反思备忘录（Episodic Reflection Buffer）”注入下一局上下文，就能显著提升跨局成功率**。它包含三个协同模块：

- **Actor（行动者）**：结合任务目标与历次反思备忘录，生成完整多步轨迹；
- **Evaluator（客观评估器）**：基于单元测试、静态校验或定量指标输出客观成败与错误细节，尽量避免主观自评；
- **Self-Reflection（反思器）**：仅在失败时启动，将本局轨迹与报错提炼为简洁、可执行的结构化教训追加至缓冲。

:::warning 区分“空话反思”与“工程级三要素反思”
- **低信息量套话**：“刚才的尝试失败了，非常遗憾。下次我会更加仔细检查输入条件并谨慎调用工具。”（对下一局决策几乎无约束力。）
- **工程级三要素反思**（已在第 12 章的 `stage-10` 真实 API 实验台落地）：
  1. `[EVIDENCE]`：连续 3 次调用同一接口均返回 `HTTP 400`，且实质状态哈希未变化。
  2. `[CAUSE_HYPOTHESIS]`：当前请求参数字段与服务端契约版本不匹配（标记为待验证假设）。
  3. `[NEXT_EXPERIMENT]`：下一局先调用 `inspect_schema` 核对字段定义，再构造单次最小验证请求，禁止盲目重复原调用。
:::

:::example 跨局翻盘全过程：看看三要素 Reflexion 如何把 2 局任务一次收敛
- **第 1 局（失败）**：智能体猜参数名为 `{"timeout": 5}` 连发 3 次 `POST /jobs` 均收 `HTTP 400`，触发预算/空转熔断；
- **反思模块生成 80 字备忘录**：存入上述 `[EVIDENCE / CAUSE_HYPOTHESIS / NEXT_EXPERIMENT]` 卡片，清空旧杂乱对话历史；
- **第 2 局（开局直接注入 80 字卡片）**：模型第 1 步不再盲发 `POST /jobs`，而是直接调用 `inspect_schema`，发现真实字段名为 `timeout_seconds`，第 2 步一次通过验证收工。相比把整局几千字报错日志原样复制进第 2 局，精炼反思既省下 90% Token，又避免了错误上下文惯性。
:::

## 11.4 兼顾智商、成本与延迟的分层组合：强 Planner + 快 Executor

在实际生产系统中，全程让最昂贵的强推理模型逐步执行每一个机械微动作既缓慢又浪费预算。更成熟的模式是 **分层 Plan-and-Execute + 异常升级（Escalation）**：

- **Planner（强推理模型）**：仅在开局生成结构化阶段清单（每步须附带**预期观测特征**与**失败回退策略**），以及触发异常升级时被唤醒重规划；
- **Executor（快速小模型或确定性脚本）**：按清单低延迟推进常规步骤（例如批量查询、已知路径执行、常规格式校验）；
- **Escalation Trigger（升级触发器）**：由确定性代码监控——一旦连续 2 步观测偏离预期、命中未登记错误码，或消耗预算超过 50% 仍无实质进展，立即暂停快执行并将精简快照上报强 Planner 重新规划（Replan）。

下面是一份可直接嵌入规划循环的 **Replan 触发器与阶段清单数据结构**：

```python
from dataclasses import dataclass
from typing import List

@dataclass
class PlanStep:
    step_id: int
    action_goal: str
    expected_signal: str   # 例如 "http_status == 200 且 error_count == 0"
    fallback_hint: str

def should_escalate_replan(
    consecutive_deviations: int,
    unknown_error_code: bool,
    budget_ratio_used: float,
    progress_score: float,
) -> bool:
    if unknown_error_code:
        return True
    if consecutive_deviations >= 2:
        return True
    if budget_ratio_used >= 0.5 and progress_score < 0.25:
        return True
    return False
```

### 原生推理模型（Budget Forcing / Best-of-N）与外部规划器的对照

除了外部显式树搜索，2025–2026 年的**测试时计算扩展**还形成了四类常见配套模式。在看对照表前，先用一句话分清 **ORM（Outcome Reward Model，结果奖励模型）** 与 **PRM（Process Reward Model，过程奖励模型）**：**ORM 就像期末只看最终答案对错的阅卷老师**，不管中间草稿怎么写，只给最终结果打分；**PRM 则是盯着你草稿纸每一步推理的随堂助教**，哪怕还没算出最终答案，只要第 3 步列错公式就会立刻扣分剪枝。

| 测试时扩展技术 | 核心做法 | 最适用场景 | 典型代价 |
| :--- | :--- | :--- | :--- |
| **Budget Forcing（*s1*, 2025）** | 模型想提前结束思考时插入 `"Wait"` 迫使复查；超预算时注入 `"</think>"` 强制收尾 | 开源推理模型精细控制单步思考时长 | 过长思考可能陷入反复怀疑（Overthinking） |
| **Best-of-N + ORM（结果裁判）** | 并行采样 $N$ 条候选解，用单测/结果奖励模型挑出最终胜者 | 有廉价确定性验收器的代码/数学题 | 消耗 $N\times$ 生成算力 |
| **PRM（过程奖励模型）** | 对每条推理/工具中间步逐一打分，提前剪枝走歪分支 | 终态反馈极稀疏的超长链推理 | 训练高质量过程裁判成本高 |
| **并行 DAG 规划（ReWOO / LLMCompiler）** | 先把互不依赖的多个工具调用编成有向无环图一次性并发派发 | 多源信息聚合与低延迟只读调研 | 不适合后续步骤高度依赖前一步未知报错的探索 |

下表总结内部隐式思考与外部确定性规划的分工边界（本章 UCT 树搜索与三要素 Reflexion 的完整可运行代码合并在下一章 `stage-10` 实验台中一并演练）：

:::example 实算一笔工程账：12 步任务“全程强推理” vs “强 Planner + 快 Executor”
假设一项常规 12 步研发任务：第 1 步需要统筹拆解、第 7 步偶发异常需要重规划，其余 10 步均为按计划读取、修改与跑单测。设强推理模型单步平均耗时 `6.0 s`、花费 `10` 单位费用；快速执行模型单步耗时 `1.2 s`、花费 `1` 单位费用：
- **全程强推理模型**：总耗时 $12 \times 6.0 = \mathbf{72.0\text{ s}}$，总花费 $12 \times 10 = \mathbf{120}$ 单位；
- **强 Planner（2 次）+ 快 Executor（10 次）**：总耗时 $2 \times 6.0 + 10 \times 1.2 = \mathbf{24.0\text{ s}}$（**提速 3 倍**），总花费 $2 \times 10 + 10 \times 1 = \mathbf{30}$ 单位（**省费 75%**），同时关键决策点的推理上限丝毫不打折。
:::

| 维度 | 2026 模型内部交错思考（Interleaved Thinking） | 外部显式规划框架（Plan Mode / LangGraph / MCTS） |
| :--- | :--- | :--- |
| **作用区间** | 可跨多轮工具调用连续推理（需原样透传加密推理块/签名，见第 02 章） | 跨多阶段任务、跨进程重启与多智能体协同生命周期 |
| **可否观测外部新信息** | **可以**（每收到工具返回后可再次进入内部思考验算，已突破 2024 初代 `o1` 限制） | **可以**，且能基于确定性规则自动拦截越界或触发异常升级 |
| **可否持久化 / 人工审批** | **否**（随单次会话或压缩边界结束，且不可跨天释放进程内存） | **是**（支持 `plan.md`、数据库检查点冻结、人工 `interrupt` 挂起与回滚） |
| **最佳配合方式** | 控制单步 `reasoning_effort` 做深度根因分析与代码草拟 | 管住 Plan Mode 只读审批、全局预算、物理可逆性与隔离快照 |

## 思考练习

<details><summary>思考练习 1（定量反推）：在 UCT 公式中，节点 A（$n_A = 16, \bar{X}_A = 0.85$）与节点 B（$n_B = 4, \bar{X}_B = 0.65$），父节点总访问 $N = 20$（$\ln 20 \approx 2.996$，$\sqrt{2.996} \approx 1.731$）。探索系数 $c$ 至少须大于多少，算法才会把下一次探索机会分配给当前落后的 B？</summary>

解不等式 $\text{UCT}(B) > \text{UCT}(A)$：
$$0.65 + c\sqrt{\frac{2.996}{4}} > 0.85 + c\sqrt{\frac{2.996}{16}}$$
注意到 $\frac{1}{\sqrt{4}} - \frac{1}{\sqrt{16}} = 0.5 - 0.25 = 0.25$，整理得：
$$c \times 1.731 \times 0.25 > 0.20 \implies c > \frac{0.20}{0.43275} \approx 0.462$$
即便 B 的平均得分比 A 低了 `0.20`，只要探索系数高于约 `0.46`（仍远小于常见默认值 `1.4`），UCT 依然会因 B 的样本量较少而给予补测机会；而若将 $c$ 设为 `0.1`，搜索则基本退化为短视贪心。

</details>

<details><summary>思考练习 2（隐蔽架构缺陷）：某工程师在代码修复智能体中实现 LATS 树搜索，并行展开了 4 个分支，但这 4 个分支**共享了磁盘上同一个 `/workspace` 目录**（未使用 `git worktree` 或独立容器快照隔离）。请推演这会导致怎样的结果失真？</summary>

将引发严重的**跨分支状态污染（Cross-Branch Contamination）**：分支 1 修改了文件 A 的第 10 行，紧接着分支 2 在同一目录修改了文件 B 并运行测试，分支 2 得到的客观奖励其实对应“分支 1 + 分支 2”混合后的状态，而非分支 2 本身；更糟的是，当算法随后回溯到历史高分分支 1 时，工作目录早已被分支 3、4 覆盖得面目全非。**可隔离的不可变状态快照是 LATS/MCTS 正确运行的前提条件。**

</details>

<details><summary>思考练习 3（现实权衡）：面对一个**不可回滚、单次采样耗时较长且有安全风险的真实生产/物理系统**，为什么不宜直接把 LATS 树搜索连上去执行？怎样设计“双阶段”替代方案？</summary>

真实生产/物理环境无法像内存对象或 Git 分支那样零成本回滚到上一状态，一次探索性激进试错可能造成难以恢复的副作用、高额资源损耗乃至安全风险；同时树搜索需要成倍的模型调用与交互步数。

合理方案是**先在可快照回滚的离线仿真环境（或数字孪生，详见第 19 章）中低成本搜索并筛选出 2–3 条稳健候选策略**，再将最优方案提炼为带检查点、限幅保护与异常升级触发器的 **Plan-and-Execute** 计划，受安全护栏约束后交付真实环境执行。

</details>

:::summary 本章核心回顾
- **内隐与外显协同**：2026 推理模型负责单步深度思考与假设筛查，外部显式规划框架负责环境可逆性、检查点与预算约束。
- **四大范式选型**：ReAct（短链快响应）、Plan-and-Execute（多阶段 + Replan）、Reflexion（允许重开局的跨局错题改进）、LATS/MCTS（**仅限可快照隔离回滚**的高难度探索）。
- **UCT 与三要素反思**：利用均分 + 探索加成自适应平衡搜索预算；结构化反思严格分离证据、待验假设与下一步最小实验。
- **生产性价比组合**：强推理 Planner 负责开局与异常重规划，快速 Executor 负责稳态执行。
:::

延伸阅读：[ReAct (Yao et al., 2022)](https://arxiv.org/abs/2210.03629)、[Reflexion (Shinn et al., 2023)](https://arxiv.org/abs/2303.11366)、[LATS (Zhou et al., 2024)](https://arxiv.org/abs/2310.04406)。
