---
title: 推理与规划：从 ReAct 到 Reflexion，再到树搜索 LATS
part: 第四篇 · 规划、自主探索与异步多智能体
subtitle: Reasoning Models, Plan-and-Execute, Verbal Reinforcement, and MCTS
intro: 如果助手手里只有一张填错单位的实验表，让模型多想一会儿有用吗？我们先看它该在什么时候停笔查资料，再从“午饭去哪家餐厅吃”出发，亲手算一轮树搜索，看看一个只试过一次的方案为什么值得再试。
tldr_pain: 一路追着当前分数最高的方案走，可能错过更好的选择。把每种方案都试个遍，测量次数又不够用。
tldr_idea: 先写清楚每次试验想看到什么，再结合已有结果和尝试次数，决定下一次机会分给谁。结果出乎意料时，就停下来调整计划。
tldr_gain: 你能手算一次分支选择，跟着一次试验的得分沿树往回走，看懂它如何影响下一次选择，也能为失败的尝试写一份有用的复盘。
lab: true
workbench: false
---

## 11.1 模型已经会自己推理了，为什么还要另写一份计划？

回想一下第 09 章的 `integration=100`。假如助手不知道采集软件的版本，你愿意多花一些费用，让推理模型仔仔细细把这道除法题再算十遍，还是让它先去读一行文件头？

:::intuition 两道题，什么时候该多想，什么时候该去查？
**第一道**　已知探测器在 100 毫秒里记录了 20 次信号。求每秒计数。所有已知条件都在题干里。你拿张草稿纸，先把毫秒换成秒，再验算一遍，确实能减少犯错的机会。

**第二道**　同样是 20 次信号，采集时长却只写了 100。你把草稿纸写满，也推不出采集软件当时用的是秒还是毫秒。先查软件版本，再翻那一版手册，接下来的计算就和第一道题一样简单。
:::

我们希望助手也能分得清这两种情况。决定先查什么、拿到哪种结果后怎么走、什么情况下该停下来，这就是**规划（Planning）**。把检索、计算等步骤交给工具，拿到结果后再接着推理，叫作**工具集成推理（TIR）**。模型能在几次工具调用之间继续思考，也就有了第 02 章提到的**交错思考**。

### 试着把“检查这批实验数据”写成助手能执行的计划

光写“读文件、算数值、出报告”够不够？假如第二个探测器少记了一行，程序是照常出报告，还是先停下来标出缺测的位置？在每一步旁边再写两栏，计划就具体多了。

| 现在要做什么 | 预期观测 | 不符合预期怎么办 |
|---|---|---|
| 对照文件头和版本手册 | 采集时长、单位唯一 | 标记版本不明，停止换算 |
| 检查两个端口是否同步 | 时间戳属于同一次采样，均未饱和 | 暂停估计，列出缺测或失效的行 |
| 重新算归一化差分 | 两路和为正，可以计算差除以和 | 分母接近零时报告证据不足 |
| 比较相位变化前后的读数 | 两路随相位互补变化 | 先查是否探测到同一时段和相同单位的数据 |

对着这张表再想一步。助手在第二步检查到一半，电脑突然重启了。重新启动以后，它怎么知道哪一份文件已经检查过，哪一次采集已经执行过，哪项审批还在等人确认？

这就用到了第 06 章的检查点。`plan.md` 可以留给人读，真正恢复任务还要靠程序保存的文件版本、已执行动作、回执和审批状态。若约定先在只读模式下拟定计划（Plan Mode），执行层也要把写入权限收起来。

:::tip 初读先沿这条主线走
读懂计划表以后，可以先看 11.2 节的餐厅例子，手算一次探索分数，接着试试 11.3 节的失败复盘。若想亲手实现一棵搜索树，再回头读 11.2 节的代码。11.4 节的后半部分留给想比较不同推理预算的同学。
:::

:::tip 2026 年 12 月接口示例
[GPT-6.3 Astra 的官方说明](https://developers.openai.com/api/docs/models/gpt-6.3-astra)区分固定推理档位和持续推理。选择持续推理时省略固定 effort。让模型在多轮工具调用间持续处理目标，不代表它知道一条未收到回执的动作是否已经生效。恢复时必须先查状态，避免重复提交。其他模型与端点要分别核对。
:::

![ReAct、Plan-and-Execute、Reflexion 与 LATS 树搜索四种规划范式对比图](../assets/diagrams/11-planning-paradigms.svg)

### 用同一任务比较四种组织方式

还是这批数据，假设在检查时发现通道 2 的读数偏低。你可以查一条线索，见招拆招。也可以先列一份检查表，逐项执行。如果已经失败过一回，下次还能带着复盘重新来过。要是在可以随时恢复的模拟器里，更可以同时保留几套假设，分头试一试。

请在图里找找这四条路线。每多画出一个分支，程序就可能要多调一次工具、多做一次测量。下面把它们各自适合的场合放在一起比较。

| 规划范式 | 主要开销 | 环境要求 | 在上例怎么用 | 主要局限 |
| :--- | :--- | :--- | :--- | :--- |
| **ReAct**（推理、行动、观察） | 每轮根据反馈重新判断 | 能取得观测 | 读文件头后再选择手册 | 多轮后可能忽略早先的限制 |
| **Plan-and-Execute**（先计划再执行） | 拟定计划，偏离时重拟 | 各步骤可验收 | 先列版本、同步、估计、复测四项 | 缺证据时不能机械执行下一步 |
| **Reflexion**（跨局反思） | 评估一局并复盘，再用新一局检验 | 能重开且有可靠判分 | 记下漏检单位，下一局先查版本 | 错误归因会传到下一局 |
| **LATS / MCTS**（树搜索） | 每条分支需要模拟和评价 | 有独立副本或可重建状态 | 分别试验不同诊断策略 | 不能把实物设备当成可复制的状态 |

:::example 实景轨迹对照：同一道排障任务，ReAct 与 Plan-and-Execute 究竟差在哪？
假设任务是：“修复服务启动时偶发连接超时，并确认所有单元测试通过。”
- **一次没有先查证据的 ReAct 尝试**：
  - Step 1：模型先猜测要改 `timeout=30`，直接修改代码；
  - Step 2：运行测试发现配置文件路径写错，调整阈值没有解决问题；
  - Step 3：模型顺手改了路径，但忘记撤销 Step 1 改坏的超时默认值，最终埋下隐蔽回归缺陷。
- **Plan-and-Execute（先拟清单 + 预期观测 + 重规划门）**：
  - 规划阶段（Planner）：先输出 3 步显式清单：① 只读采集报错堆栈与配置路径（预期：定位真实报错模块）；② 针对单一根因打最小补丁；③ 运行全量单测并核验回归；
  - 执行阶段（Executor）：第 1 步只读即查明路径错配，直接跳过盲目改超时；若第 2 步修完后出现意料之外的新报错，触发重规划（Replan）。

这次差异来自是否先读证据、是否核验了改动范围。ReAct 同样可以先查路径，列过计划也可能漏查。要评估两种方法的作用，需给它们相同的起点、工具与预算，再用独立测试检查最终结果。
:::

## 11.2 LATS / MCTS 树搜索：从“选餐厅”看懂 UCT 探索与利用

假如今天中午你约了同学去学校附近吃饭，翻开手机上的记录，发现自己在三家店里一共吃过 12 顿。满分是 1 分，你给它们打过这样的分数。

:::intuition 明明 A 的平均分最高，为什么还想去 B？
- **餐厅 A**　吃过 6 次，平均 0.80 分。点哪两个菜不容易失手，你已经心里有数。
- **餐厅 B**　只去过 1 次，那天给了 0.70 分。也许正巧没点到它的招牌菜，下次会有惊喜。
- **餐厅 C**　吃过 5 次，平均 0.30 分。你愿意给它机会，可它已经有过五次机会了。

要是今天吃完就毕业离校，挑 A 很自然。可假如以后还有上百顿午饭要在这儿解决呢？花一顿饭的代价去 B 再尝一尝，就有可能让以后的许多顿饭吃得更满意。

挑已经知道不错的店，叫作**利用（Exploitation）**。为了让以后选得更好，今天拿出一次机会去了解不熟悉的店，叫作**探索（Exploration）**。两件事都值得做，怎样把它们放在同一把尺子上衡量？
:::

我们给每家店的历史平均分添一笔“好奇心加分”。吃过的次数越少，得到的加分就越多。等你又去了几次 B，这笔额外的分数会逐渐缩小。到那时，它得靠真正的菜品得分来吸引你了。

现在把餐厅换成模拟实验的三个诊断方案。若每个方案下面还可以继续选不同的测试方法，把这些选择连起来，就得到一棵树。

**蒙特卡洛树搜索（MCTS）**把一串动作画成树，根是当前局面，子节点是尝试一个动作后的新局面。用有限次模拟的平均结果估计各分支价值。[LATS（Language Agent Tree Search）](https://arxiv.org/abs/2310.04406)还结合了语言模型估值、自我反思和环境反馈。下面先实现其中的搜索部分。假设有多个分支可试，环境支持低成本快照恢复，算法反复执行以下四个阶段。

1. **Selection（选择）**：从根节点出发，在每一层沿 **UCT 分数最高**的子节点下行，直至抵达尚未完全展开的叶子节点。
2. **Expansion（扩展）**：在当前叶子状态快照上，令模型（若端点允许，可比较不同采样参数）提议 $k$ 个不同候选动作，并在**各自独立隔离的副本环境**中实际执行一步生成 $k$ 个子节点。
3. **Evaluation（评估）**：结合环境客观反馈（例如通过测试比例、仿真指标改善量）与辅助评估打分，为每个新节点赋予奖励 $r \in [0, 1]$。
4. **Backpropagation（反向回传）**：沿着父节点链条一路回溯至根节点，对每个祖先节点同步更新访问次数 $n_v \leftarrow n_v + 1$ 与累计得分 $W_v \leftarrow W_v + r$。

平衡“深挖已知优解”与“探索冷门潜力分支”的核心公式是 **UCT（Upper Confidence Bound applied to Trees）**：

$$\text{UCT}(v) = \underbrace{\frac{W_v}{n_v}}_{\bar{X}_v\text{：利用均分}} \;+\; \underbrace{c \sqrt{\frac{\ln N}{n_v}}}_{\text{探索加成}}$$

其中 $N$ 为当前父节点的总访问次数，$n_v$ 为子节点 $v$ 的被访问次数，$c > 0$ 为探索系数（在奖励归一化于 $[0, 1]$ 时理论常参考 $\sqrt{2} \approx 1.414$，工程上需结合预算微调）。

### 公式里为什么要开平方、取对数？

先试着把公式的左半边遮住。假如两个分支都挂在同一个父节点上，$N$ 一样，$c$ 也一样。其中一个分支已经试了 4 次，另一个只试过 1 次，后者能多拿多少探索奖励？因为 $\sqrt{4}=2$，它拿到的正好是前者的两倍。

这和我们平常做重复测量的经验很接近。假设同样的测量每次都有些随机波动，单次的标准差是 $\sigma$，方差就是 $\sigma^2$。测量彼此独立时，做 $n$ 次再求和，方差会相加，得到 $n\sigma^2$。我们要的是平均值，还得把这个和除以 $n$。标准差跟着除以 $n$，方差便跟着除以 $n^2$。于是

$$\operatorname{Var}(\bar X)=\frac{n\sigma^2}{n^2}=\frac{\sigma^2}{n},\qquad \operatorname{SD}(\bar X)=\frac{\sigma}{\sqrt n}.$$

这也解释了为什么想让平均值的随机波动缩小一半，往往得把测量次数增加到四倍。这里借测量来理解平方根项。树上的策略会随着反馈变化，回报未必独立，**不能把 UCT 奖励当成实验误差条**。

再看分子里的 $\ln N$。假如很久没试过 B，B 的访问数停在原地，父节点的访问数却一直增加。这个增长很慢的对数项，就会一点一点把 B 的探索奖励抬起来，让它有机会再被选中。对于从来没试过的分支，程序会先安排一次试验，避免除以零。

:::example 完整推演一轮 UCT 选点与反向回传
假设根节点当前总访问次数 $N = 12$（$\ln 12 \approx 2.485$），取 $c = 1.4$。这里换一组模拟观测，A、B、C 三个分支中 A 与 C 的**历史平均分相同**，B 的统计为 5 次合计 2.5 分：
- **节点 A（已访问 6 次）**：$W_A = 4.2, n_A = 6 \implies \bar{X}_A = 0.70$
  $$\text{UCT}(A) = 0.70 + 1.4 \sqrt{\frac{2.485}{6}} \approx 0.70 + 0.90 = 1.60$$
- **节点 C（仅访问 1 次）**：$W_C = 0.7, n_C = 1 \implies \bar{X}_C = 0.70$
  $$\text{UCT}(C) = 0.70 + 1.4 \sqrt{\frac{2.485}{1}} \approx 0.70 + 2.21 = 2.91$$

- **节点 B（已访问 5 次）**：$2.5/5+1.4\sqrt{2.485/5}\approx1.49$。

C 得了 2.91 分，难道一次试验能有 291% 的成功率吗？当然不能。这里的分数只回答“下一次更值得试谁”，所以哪怕超过 1 也很正常。

现在轮到 C。假设它的下一项检查要读 5 条样本，结果只有 1 条通过，这次得分是 $1/5=0.2$。沿原路把这个结果记回去，先更新 C，再更新根节点。
- $n_C: 1 \to 2$，$W_C: 0.7 \to 0.9$，新均分降至 $\bar{X}_C = 0.45$；
- 根节点总访问 $N: 12 \to 13$。

下一轮 C 的 UCT 分数迅速回落至 $0.45 + 1.4\sqrt{\frac{\ln 13}{2}} \approx 2.04$。若后续试探依然表现不佳，算法会自动把预算交回更稳健的节点 A。

已经失败了一次，怎么还是 C 排在前面？往下再算两轮，看看它的历史均分和探索奖励各自怎样变化。

| 搜索阶段 | 父节点 $N$ | 分支 A（$W_A, n_A \to \text{UCT}$） | 分支 B（$W_B, n_B \to \text{UCT}$） | 分支 C（$W_C, n_C \to \text{UCT}$） | 本轮决策与客观回传 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **第 1 轮选点前** | `12` | `4.2, 6` → `0.70 + 0.90 = 1.60` | `2.5, 5` → `0.50 + 0.99 = 1.49` | `0.7, 1` → `0.70 + 2.21 = 2.91` | **选中 C**，隔离执行得 $r = 0.20$ |
| **第 2 轮选点前** | `13` | `4.2, 6` → `0.70 + 0.92 = 1.62` | `2.5, 5` → `0.50 + 1.00 = 1.50` | `0.9, 2` → `0.45 + 1.59 = 2.04` | 再次核验 C，若再得低分 `0.15` |
| **第 3 轮选点前** | `14` | `4.2, 6` → `1.63` | `2.5, 5` → `1.52` | `1.05, 3` → **`0.35 + 1.31 = 1.66`** | C 仍略高于 A（`1.66 > 1.63`）再复验一次；若第 3 次仍得低分 `0.15`，第 4 轮 C 降至 `1.45`，预算随即自然回归稳健的 A（`1.64`） |
:::

拖动下面的探索系数 $c$ 并连续点击「模拟扩展一次」，直观观察 UCT 如何随访问次数动态收敛：

[[widget:uct-tree]]

### 进阶回读：让两个分支从同一份状态独立出发

先设想一个容易忽略的错误。你让分支 A 把模拟相机的曝光时间改成 50 毫秒，分支 B 原本想保留 100 毫秒作对照。如果两份方案拿的是同一个字典，A 刚一改动，B 看见的也是 50。两组结果完全相同，究竟能说明什么？

下面用 `deepcopy` 连字典里的列表也一起复制。只改新副本，再回头查旧记录，就能判断两个分支有没有互相干扰。建议先看代码最后的 `chosen`、`leaf` 和 `backpropagate` 三行，它们正对应刚算过的选 C、增加测试、把 0.2 分记回去。再向上找这三个函数的实现。

这里复制的只是内存对象。`deepcopy` 不会撤销磁盘写入、网络请求或仪器动作。代码仓库可用 `git worktree` 隔开工作文件，外部资源和共享依赖仍需另行隔离。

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

# 重建上表第 1 轮的树，根节点记录所有分支的访问总数。
root = TreeNode({"history": []}, visits=12, total_reward=7.4)
for name, n, w in [("A", 6, 4.2), ("B", 5, 2.5), ("C", 1, 0.7)]:
    child = TreeNode({"history": [name]}, parent=root, visits=n, total_reward=w)
    root.children.append(child)

def act(state, label):
    state["history"].append(label)
    return state

chosen = select_leaf(root, 1.4)
leaf = expand_isolated(chosen, "read_five", act)
readings = [1, 0, 0, 0, 0]  # 五次模拟检查中只有一次通过
backpropagate(leaf, sum(readings) / len(readings))
assert root.visits == sum(c.visits for c in root.children) == 13
assert root.children[0].state_snapshot["history"] == ["A"]
assert chosen.state_snapshot["history"] == ["C"]
print(leaf.state_snapshot["history"], round(chosen.total_reward / chosen.visits, 2))
print(select_leaf(root, 1.4).state_snapshot["history"])
```

应先看到 `['C', 'read_five'] 0.45`，再看到同一路径。第二次从根节点出发时，C 的 UCT 仍最高，沿着 C 继续往下就到了它唯一的孩子。父节点 C 还保留了一次旧评价，所以 C 的次数比新孩子多 1。根的总分从 7.4 加到 7.6。若把 `deepcopy` 换成只复制字典外壳，旧 C 的 `history` 也会多出一项，断言能发现这一点。

**练习**　把通过记录改为五个 1，先算新均分再运行。答案应为 0.85。接着看 `run_mcts`，它每轮把叶子的候选动作一起展开，分别评价、回传。这里的一轮意味着一次扩展机会，每次扩展可能消耗多次评估。若预算按测量次数计算，需要在每个候选执行前扣除预算。最后挑均分最高的根分支是示例规则，不一定等于下一次 UCT 最想探索的分支。

## 11.3 Reflexion：复盘怎样改变下一次行动

**Reflexion**（Shinn et al., 2023）的核心启发在于：在不修改模型权重的情况下，将试验中的得失写进情景反思备忘录（Episodic Reflection Buffer），供下一局参考。能否提升成功率取决于归因是否准确。它包含三个协同模块：

- **Actor（行动者）**：结合任务目标与历次反思备忘录，生成完整多步轨迹；
- **Evaluator（客观评估器）**：基于单元测试、静态校验或定量指标输出客观成败与错误细节，尽量避免主观自评；
- **Self-Reflection（反思器）**：仅在失败时启动，将本局轨迹与报错提炼为简洁、可执行的结构化教训追加至缓冲。

:::warning 如何写一份能检验的复盘
- **低信息量套话**：“刚才的尝试失败了，非常遗憾。下次我会更加仔细检查输入条件并谨慎调用工具。”（对下一局决策几乎无约束力。）
- **三项复盘内容**（第 12 章的 `stage-10` 用 JSON 表示这三个字段）：
  1. `[EVIDENCE]`：连续 3 次调用同一接口均返回 `HTTP 400`，且实质状态哈希未变化。
  2. `[CAUSE_HYPOTHESIS]`：当前请求参数字段与服务端契约版本不匹配（标记为待验证假设）。
  3. `[NEXT_EXPERIMENT]`：下一局先调用 `inspect_schema` 核对字段定义，再构造单次最小验证请求，禁止盲目重复原调用。
:::

:::example 两次模拟尝试，第二次先核对字段
- **第 1 局（失败）**：智能体猜参数名为 `{"timeout": 5}` 连发 3 次 `POST /jobs` 均收 `HTTP 400`，触发预算/空转熔断；
- **反思模块生成备忘录**：存入上述 `[EVIDENCE / CAUSE_HYPOTHESIS / NEXT_EXPERIMENT]` 卡片，清空旧杂乱对话历史；
- **第 2 局（先读备忘录）**：模型第 1 步不再盲发 `POST /jobs`，而是直接调用 `inspect_schema`，发现真实字段名为 `timeout_seconds`，第 2 步按新版字段进行模拟验证。若字段本来就正确，原假设就被削弱，下一步应另查字段类型或服务版本。
:::

## 11.4 分层计划：何时需要重新规划

假设一次实验要查 300 份文件。决定查哪些字段、遇到缺测怎么办，值得仔细想一想。等这些问题说清楚了，逐份打开文件核对字段，交给一段 Python 循环就行。只有遇到从没见过的格式，才需要把新情况带回来重新讨论。我们把这种做法叫作**分层计划与执行**。

- **Planner（强推理模型）**：仅在开局生成结构化阶段清单（每步须附带**预期观测特征**与**失败回退策略**），以及触发异常升级时被唤醒重规划；
- **Executor（快速小模型或确定性脚本）**：按清单低延迟推进常规步骤（例如批量查询、已知路径执行、常规格式校验）；
- **Escalation Trigger（升级触发器）**：由确定性代码监控——一旦连续 2 步观测偏离预期、命中未登记错误码，或消耗预算达到 50% 且进度分数低于 0.25，暂停执行并上报精简快照。所有阈值都是教学示例。若出现饱和等保护信号，优先进入独立保护流程，不能等待规划模型处理。

下面是一份可直接嵌入规划循环的 **Replan 触发器与阶段清单数据结构**：

```python
from dataclasses import dataclass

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

assert should_escalate_replan(2, False, 0.2, 0.5)
assert should_escalate_replan(0, False, 0.6, 0.1)
assert not should_escalate_replan(0, False, 0.6, 0.8)
```

### 进阶回读：多给一笔推理预算，花在哪里？

在推理阶段追加计算，可能用在同一条解答上，也可能用在并行候选上。**结果奖励模型（ORM）**评价最终答案，**过程奖励模型（PRM）**给中间步骤评分。设想在阅卷时，一位老师只看最终数值，另一位老师也检查每一步的单位转换。后者有机会定位第一次换算错误，但若评分器自己误判，就可能提前放弃正确路线。

| 测试时扩展技术 | 核心做法 | 最适用场景 | 典型代价 |
| :--- | :--- | :--- | :--- |
| **Budget Forcing（[s1](https://arxiv.org/abs/2501.19393)，2025）** | 模型想提前结束思考时插入 `"Wait"` 迫使复查；超预算时按该模型的结束标记终止思考。只适用于可直接控制解码的场景 | 开源推理模型精细控制单步思考时长 | 过长思考可能陷入反复怀疑（Overthinking） |
| **Best-of-N + ORM（结果裁判）** | 并行采样 $N$ 条候选解，用单测/结果奖励模型挑出最终胜者 | 有廉价确定性验收器的代码/数学题 | 等长且不复用时约 $N\times$ 生成量 |
| **PRM（过程奖励模型）** | 对每条推理/工具中间步逐一打分，提前剪枝走歪分支 | 终态反馈极稀疏的超长链推理 | 训练高质量过程裁判成本高 |
| **并行 DAG 规划（ReWOO / LLMCompiler）** | 先把互不依赖的多个工具调用编成有向无环图一次性并发派发 | 多源信息聚合与低延迟只读调研 | 不适合后续步骤高度依赖前一步未知报错的探索 |

先算时间和费用，再比较正确率。下一章 `stage-10` 会重现 UCT 选点、回传和复盘后的验证动作。

:::example 实算一笔工程账：12 步任务“全程强推理” vs “强 Planner + 快 Executor”
假设一项常规 12 步研发任务：第 1 步需要统筹拆解、第 7 步偶发异常需要重规划，其余 10 步均为按计划读取、修改与跑单测。设强推理模型单步平均耗时 `6.0 s`、花费 `10` 单位费用；快速执行模型单步耗时 `1.2 s`、花费 `1` 单位费用：
- **全程强推理模型**：总耗时 $12 \times 6.0 = \mathbf{72.0\text{ s}}$，总花费 $12 \times 10 = \mathbf{120}$ 单位；
- **强 Planner（2 次）+ 快 Executor（10 次）**：总耗时 $2 \times 6.0 + 10 \times 1.2 = \mathbf{24.0\text{ s}}$（**提速 3 倍**），总花费 $2 \times 10 + 10 \times 1 = \mathbf{30}$ 单位（**省费 75%**），这里假设串行且没有额外重试。若快执行器经常漏掉异常，就需要把返工成本和最终通过率一起计入。
:::

| 维度 | 2026 模型内部交错思考（Interleaved Thinking） | 外部显式规划框架（Plan Mode / LangGraph / MCTS） |
| :--- | :--- | :--- |
| **作用区间** | 可跨多轮工具调用连续推理（如接口要求，应保留推理项和签名，见第 02 章） | 跨多阶段任务、跨进程重启与多智能体协同生命周期 |
| **可否观测外部新信息** | **可以**（每收到工具返回后可再次进入内部思考验算，已突破 2024 初代 `o1` 限制） | **可以**，且能基于确定性规则自动拦截越界或触发异常升级 |
| **可否持久化 / 人工审批** | **否**（不能只靠内部思考保证跨会话状态或审批，服务端续接能力因接口而异） | **是**（支持 `plan.md`、数据库检查点冻结、人工 `interrupt` 挂起与回滚） |
| **最佳配合方式** | 控制单步 `reasoning_effort` 做深度根因分析与代码草拟 | 管住 Plan Mode 只读审批、全局预算、物理可逆性与隔离快照 |

### 把计划交给自己的实验助手

运行 `python practicum/run.py --task 10`。这次你写的是 `policy(history, remaining)`。助手拿到的只有过去的观测和剩余测量次数，看不到模拟器内部的真实参数。

先给它一次有效扫描，预算还剩一次。它要不要再测？再给它两次有效扫描，假设得到的条纹可见度分别是 0.95 和 0.82。两次差了 0.13，超过本题设定的 0.08，应该报告漂移。换成 0.95 和 0.94 时又该怎样处理？最后再试试，有一次测量已经报警，还有没有必要继续比较差值？

注意，这道题的策略只要几个判断就能写清楚。等到一个动作之后还有多种值得尝试的后续方案，才有理由拿它和树搜索做同预算对照。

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

合理方案是**先在可快照回滚的离线仿真环境（或数字孪生，详见第 19 章）中低成本搜索并筛选出 2–3 条稳健候选策略**，再将候选方案提炼为带检查点、限幅保护与异常升级触发器的 **Plan-and-Execute** 计划，交由实验室授权人员复核。课程模拟结果不能替代装置实测和独立的硬件保护验证。

</details>

:::summary 本章核心回顾
- **内隐与外显协同**：2026 推理模型负责单步深度思考与假设筛查，外部显式规划框架负责环境可逆性、检查点与预算约束。
- **四大范式选型**：ReAct（短链快响应）、Plan-and-Execute（多阶段 + Replan）、Reflexion（允许重开局的跨局错题改进）、LATS/MCTS（**仅限可快照隔离回滚**的高难度探索）。
- **UCT 与三要素反思**：利用均分 + 探索加成自适应平衡搜索预算；结构化反思严格分离证据、待验假设与下一步最小实验。
- **分层方案**：强推理 Planner 负责开局与异常重规划，快速 Executor 负责稳态执行。
:::

延伸阅读：[ReAct (Yao et al., 2022)](https://arxiv.org/abs/2210.03629)、[Reflexion (Shinn et al., 2023)](https://arxiv.org/abs/2303.11366)、[LATS (Zhou et al., 2024)](https://arxiv.org/abs/2310.04406)。
