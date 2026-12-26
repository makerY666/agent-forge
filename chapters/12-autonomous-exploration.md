---
title: 长程自主探索：该从哪里分叉，怎样发现自己在原地打转？
part: 第四篇 · 规划、自主探索与异步多智能体
subtitle: Dynamic Branching, Explore-then-Act, Trajectory Error Graphs, and Drift Breakers
intro: 假如助手有 80 次与环境交互的机会，是从头到尾做四遍，还是在最拿不准的地方多试几条路？我们先把这笔账算明白，再借六篇探索研究看看，怎样判断一次尝试到底带来了什么新信息。
tldr_pain: 一个助手把同一个错误请求发了四遍，另一个翻了四份不同的文件，却始终没找到要查的单位。怎样识别这两种空转，又不误伤必要的回查？
tldr_idea: 给走过的路做个记号，再给真正完成的子目标打个勾。前者告诉我们是不是又绕回来了，后者告诉我们离交付还有多远。
tldr_gain: 你会算出有限预算下能完成几次试验、覆盖几种假设，还能编写一个空转检测器，让助手在暂停之后真正查到一条新证据。
lab: false
workbench: true
---

## 12.1 同一个地方卡了四次，为什么每次都要从头再来？

上一章里，几个分支都要先读文件、查版本、换单位。换一条路线的时候，这些准备工作能只做一次吗？

假设你在排查一批模拟读数偏低的原因。从打开文件、核对软件版本、换算单位，一直到复现异常，总共用了 12 步。走到这里，大家才有了不同意见。有人怀疑积分时间太短，有人想查两个通道是否同步，还有人建议检查背景扣除和数据截断。四条路，每条都要再花 8 步才能走完。

**从头重来一次**，就得花 $12+8=20$ 步。研究里常把这样一次从起点跑到终点的尝试叫作一条采样轨迹（rollout），从根节点重新开始叫作 Root Rollout。**在分叉前存一次档**，则可以把前面 12 步得到的状态完整保留下来，接下来每换一种假设，只需要重新做后面那 8 步。

:::intuition 什么时候不能共用起点
试着把问题换成：“换一批数据，助手还能把单位换算对吗？”这时再从第 12 步后面接着跑，恰好绕过了你最想考的那部分。

同一份数据、同一处异常，想比较几种诊断方法，可以共享快照。想检验新数据上的表现，就得另选独立起点。尤其要当心，假如存档之前单位就算错了，后面四条路线会把同一个错误一起继承下来。
:::

![先摸底后执行与关键分叉动态分支探索策略图](../assets/diagrams/12-exploration-branching.svg)

### 重复一次，是补证据还是浪费机会？

先看[手册任务 10](../practicum.html#task-10)的两条记录。`lost` 的第一次扫描正常，第二次缺测，第三次取得另一份有效样本。`blank` 的三次都缺测。两者都在第三次扫描后停下，为什么一份可以交付，另一份只能写证据不足？到 12.4 用调用号、实际读数和最后的决定核对你的解释。

## 12.2 带着四个问题读懂六篇探索论文

1. **在什么地方存档分叉？** 看 Spark 怎样让模型自己发出“这里值得多试几条路”的信号。
2. **刚进一间陌生的实验室，先做什么？** 看 *Look Before You Leap* 怎样把探索到的条件记下来，交给后面的执行者。
3. **又回到了老地方，算不算走冤枉路？** 第三篇给出了可计算的判断依据。12.3 节会把这个问题改写成 Python 程序。
4. **能不能让模型从许多次试验中学会分配机会？** 后三篇从训练的角度作答，适合作为进阶阅读，等学过第 16 章再回看。

初读时按前面三个问题走到 12.3 节，就能动手完成本章主线。下面的环境和预算是课堂算例，论文里的实际实验条件请看各自的原文。

### 1. Spark 如何选择分支点

刚才是我们事先知道第 13 步有四条岔路。换一项任务，分歧也许第 3 步就出现了，也许到第 30 步才出现。让程序每隔固定的步数分一次叉，很可能在读目录时多读了三遍，真遇到关键选择时却没有余力了。

[Spark 的做法](https://arxiv.org/html/2601.20209v1)是先通过监督微调，教模型在认为值得另试一条路时发出一个专门的 `<explore>` 标记。程序读到标记，检查剩余预算，条件允许就展开多条分支。没有标记时沿当前路线继续走。训练时再用这些分支的实际结果改进策略。

:::tip 为什么不能直接拿第 02 章的香农熵来替代？
假设有两个工具，一个叫 `read_manual`，一个叫 `open_guide`，实际打开的是同一本手册的同一页。模型恰好各有一半的概率选它们，算出来的熵是 1 比特，已经达到两个选项所能有的最大值。可如果把两条分支都跑一遍，多查到了什么？

**模型拿不准用哪个词，和这一步值得多花一次试验机会，是两个问题。** 按词元熵设阈值可以作为另一个实验方案，Spark 原文采用的是学会发出的探索标记。接口如果不提供完整的词表概率，也不必卡在这里。课堂里可以直接用“发现互相矛盾的手册版本”触发模拟分支。
:::

:::example 同样的 80 步，可以做几次完整试验？
设准备工作用 12 步，每次验证另需 8 步。只有 4 种待检验的假设。假定快照可以完整恢复，暂不计保存和读取开销。

| 怎么计算 | 每次从头来 | 只准备一次 |
|---|---|---|
| 完整试验次数 | 80 除以 20，得 4 | 先减去 12，68 除以 8，商 8 余 4 |
| 最多检验几种不同假设 | 4 种 | 4 种 |
| 每种都检验一次要多少步 | 4 × 20 = 80 | 12 + 4 × 8 = 44 |
| 检验完四种后还能做什么 | 没有剩余预算 | 剩余 36 步，可再复测 4 次，余 4 步 |

这里有两个很容易混淆的数字。

- 从头做四遍，一共有 $4\times12=48$ 步花在准备上，占总预算的 60%。其中第一次准备怎么也省不掉，真正重复的是 $48-12=36$ 步，占 45%。
- 存档后，$68/8=8.5$。第九次只能做到一半，所以**完整试验有 8 次**。四种假设各测一遍以后，余下的机会可以用来复测，仍然只有 **4 种不同的假设**。
:::

### 给存档和读档也算上成本

如果存一次档要花 2 步，每次读档还要花 1 步，原来的 8 次还能做完吗？先从 80 步里扣掉准备的 12 步和存档的 2 步，剩下 66 步。每次验证都先读档，所以一次需要 $1+8=9$ 步。$66$ 除以 $9$，商 $7$ 余 $3$。看来最多只能完整做 7 次。

把刚才的数换成字母就有了通用公式。总预算记为 $B$，共同前缀花费 $P$，保存一次花费 $C$，每次恢复花费 $R$，每次验证花费 $L$。若每次验证都必须先恢复快照，次数上限为

$$\max\left(0,\left\lfloor\frac{B-P-C}{L+R}\right\rfloor\right).$$

括号里的下取整表示只算跑完的试验，最外层取最大值是为了避免预算连准备都不够时得到负数。这里几个量的单位都是步。若保存文件按秒计、问模型按调用次数计，就要分别记账。

```python 可单独运行
def count_trials(budget, prefix, tail, options, save=0, restore=0):
    if min(budget, prefix, options, save, restore) < 0 or tail <= 0:
        raise ValueError("预算和开销应非负，后缀必须至少一步")
    rest = max(0, budget - prefix - save)
    count, leftover = divmod(rest, tail + restore)
    return count, min(count, options), leftover

print(count_trials(80, 12, 8, 4))                # (8, 4, 4)
print(count_trials(80, 12, 8, 4, 2, 1))          # (7, 4, 3)
assert count_trials(80, 10, 10, 4) == (7, 4, 0)
```

上例用 `divmod` 一次取商和余数。三个返回值分别为完成次数、最多覆盖的不同选项数、准备和保存后未用于完整后缀的剩余步数。与现实相比，还忽略了快照损坏和试验中途退出。

### 2. *Look Before You Leap*（Ye et al., 2026, `arXiv:2605.16143`）：先自由摸底，再带笔记干活
你第一次用陌生的仪器软件，很可能会先看一眼菜单，找找在哪里读型号、哪个按钮能打开历史数据、哪些选项是灰的。假如刚进界面就凭旧经验猜按钮的位置，反而容易走弯路。

研究者把“还没弄清新环境，就急于套用原有经验”叫作**过早利用（Premature Exploitation）**。*Look Before You Leap* 把熟悉环境和完成任务拆成了两段（Explore-then-Act）。先让智能体在有限步数内探索，暂时不告诉它具体要完成哪道题。再把摸索出来的笔记 $K$ 和正式任务一起交给执行者。这样还可以单独考察，换一个执行模型以后，前面做好的笔记有没有帮助。

以一套模拟运维系统为例。你希望接班的同学看到笔记后，少走哪些弯路？
```json
{
  "env_map_version": "v1",
  "discovered_tools": ["read_cfg", "query_metrics", "restart_worker"],
  "hidden_constraints": [
    "restart_worker 必须在 queue_depth == 0 时调用，否则返回 HTTP 409",
    "query_metrics 仅接受 ISO-8601 UTC 时间字符串"
  ],
  "safe_baseline": {"p95_ms": 180, "error_rate": 0.001}
}
```
比如，下一位同学从这份笔记里能读出，队列没清空时重启会遇到 409。知道限制和获得操作授权是两回事，探索阶段可以只读接口说明，不需要真的去重启服务。

怎样给这样的笔记评分？先请老师列出 5 个可以查证的检查点，譬如“是否发现时间格式要求”“是否找到了队列条件”。发现 3 个，按等权算就是 $3/5=60\%$。这就是**探索检查点覆盖率（Exploration Checkpoint Coverage，ECC）**的直觉。翻过 20 页手册，只查明 3 个关键条件，仍然只记这 3 个。

[论文](https://arxiv.org/html/2605.16143v1)进一步交替训练探索轨迹和任务轨迹，前者奖励检查点覆盖，后者奖励完成任务。仅把一次 API 请求拆成“先读后做”，复现的是执行思路。要评价笔记是否值得，比较总预算相同的两组，探索时间和读取笔记的开销都要计入。

### 3. *Exploration and Exploitation Errors*（Park et al., 2026, `arXiv:2604.13151`）：把“原地兜圈”量化为可测量指标
[原文](https://arxiv.org/html/2604.13151v1)在部分可见的二维地图上设置任务依赖图。走入未观察过的格子或完成待办任务都算进展。任务可能要求回到曾经经过的地点，因此不能见到重复就判错。原文结合了目标集合、是否更靠近目标以及无进展区间里的重复结构，某些情形下两类错误可能同时出现。

**进阶手算**　在一段连续无进展的移动中，把走过的不同地点记为顶点集合 $V$，把它们之间经过的不同无向道路记为边集合 $E$。每个顶点或边的出现次数记为 $m$。论文的停滞分数包含三项。

$$c=|E|-|V|+1,\qquad e=\sum_{a\in E}\max(m(a)-2,0),\qquad n=\sum_{v\in V}\max(m(v)-2,0)$$

第一项表示这段连通路线中有几个独立环，后两项统计同一条边、同一个顶点超过两次的部分。比如在已看过的格子之间走 `A→B→A`，两点一边，边用了两次，点的次数是 2 和 1，三项都为 0。再走回 B，边被走了 3 次，$e=1$，总分从 0 变成 1。何时把分数增加判为错误，还要看是否已推进目标等条件，见论文公式 1。

**转到应用日志**时，未必知道地图、隐含任务结构和最短路。先让人标注达成子目标需要哪些证据，再检查工具是否可用、是否返回、是否进入了模型可见的上下文。下表是工程排查的起点，不能从几行日志就断言模型的内部原因。

| 失败类型 | 轨迹特征 | 教学案例 | 可尝试的调整 |
| :--- | :--- | :--- | :--- |
| **探索不足（Exploration Error）** | 整条轨迹从未触及包含关键线索的状态或正确工具 | 排查超时故障时自始至终只看应用日志，从未查过网关限流配置 | 增加前置自由摸底、提高分叉点探索度、优化工具发现与检索召回 |
| **利用失误（Exploitation Error）** | 关键线索已经出现在记录中，后续行动却与证据不符 | 第 4 步收到 `Retry-After: 30`，第 5 步却立刻重试 | 查助手看到的回执里有没有这一行，再查执行程序实际等了多少秒 |

:::tip 进阶选读：强化学习驱动自主探索（CANOPY / ReflectPO / MAGE）
第 4–6 项需要接触训练过程。先理解三个术语即可。

- **采样轨迹（Rollout）**　一次尝试中按顺序记录的观察、动作和结果。
- **终局奖励与信号饥饿**　只按最终成败给 0 或 1 时，如果同组四次运行全得 0，就没有哪条轨迹更值得模仿。第 16 章会讲为什么此时组内相对优势为零。还要检查评分器到底给什么行为加分。
- **策略漂移与信用分配**　前者指策略分布在更新中偏移，偏离采样时的策略过远可能使更新不稳定。后者要回答长轨迹中哪些决策应当获得奖励或承担失败的代价。

**4. *Explore More, Drift Less* / CANOPY（Pu et al., 2026, `arXiv:2609.01245`）：破解信号饥饿与策略漂移**
[CANOPY](https://arxiv.org/abs/2609.01245) 研究在 AppWorld 等给定条件下怎样有效利用终局奖励。先在同一任务上增加采样，让同组出现成功和失败两类样本的机会增大。再尽量用当前策略采集的轨迹训练，以 KL 散度衡量并约束策略偏离，只对模型动作词元计算策略损失。这是训练协议。增加推理时的重试次数本身不会修改模型参数。

**5. *ReflectPO*（Li & Cai, 2026, `arXiv:2610.30933`）：根据后续试验评价反思**
[ReflectPO](https://arxiv.org/abs/2610.30933)根据不同分支的差异、重复访问等信息构造恢复提示，再用树状信用分配关联早期动作与后续结果。和第 11 章的 Reflexion 相比，多了从采样结果更新策略的环节。想象两条恢复提示各引导 4 次模拟重试，A 的 4 次均失败，B 的 3 次成功。这个小例子解释了为什么要看提示引导出的结果。只有 4 次尝试还不足以证明 B 在陌生任务上更好。

**6. *MAGE*（Yang et al., 2026, `arXiv:2603.03680`）：面向跨局试错的元强化学习**
设想一个允许连续尝试的模拟环境。第一局用少量预算查清未知参数，可以让后续几局更有效率。若只按每一局的即时分数选策略，首次调查的收益容易被低估。[MAGE](https://arxiv.org/abs/2603.03680) 用元强化学习联合优化跨局行为，研究智能体怎样在变化的环境和多方互动中根据反馈调整策略。
:::

### 六篇 2026 前沿探索论文横向机制对比

| 论文 | 关注阶段 | 关键信号或数据结构 | 解决的问题 |
| :--- | :--- | :--- | :--- |
| **Spark**（`2601.20209`） | 单局关键分叉采样 | 习得的 `<explore>` 信号与预算 | 避免重复前缀浪费 Rollout 算力 |
| **Look Before You Leap**（`2605.16143`） | 任务执行前摸底阶段 | 无目标探索笔记 $K$ 与 ECC 覆盖率 | 防止陌生环境下的过早利用 |
| **Exploration Errors**（`2604.13151`） | 失败轨迹事后诊断 | 无进展子图 $|V_{\text{np}}|, |E_{\text{np}}|, m(v)$ | 定量区分“探索不足”与“利用失误” |
| **CANOPY**（`2609.01245`） | 长程策略强化学习 | 覆盖锚定扩展探索 + KL 锚定同策略更新 | 破解 Outcome-Only RL 的信号饥饿与策略漂移 |
| **ReflectPO**（`2610.30933`） | 失败后反思优化 | 反思引导采样 + 树状信用分配 | 用后续反馈评价恢复动作 |
| **MAGE**（`2603.03680`） | 跨多局连续试错 | 元强化学习局间策略自适应 | 将试探与利用策略共同内化 |

:::example 同样是八次操作，该查什么？
以下是软件日志，不再沿用地图中“新格子一定算进展”的假设。查看无关文件不算完成子目标。

| 轨迹 | 重复模式 | 接下来查什么 |
|---|---|---|
| `A B A B A B A B` | 2 个状态，各访问 4 次。可能在两套无效参数之间来回切换 | 看前置条件是否漏填。若一次回退是为了按依赖顺序重新执行，先看是否获得了新的验证记录 |
| `A B C D E F G H` | 8 个不同状态，各访问 1 次。可能在浏览无关目录 | 检查关键手册是否命中、缺失测试是否通过，不能只看访问了多少份文件 |

下面的熔断器只做在线干预，不复现论文完整评分。阈值太低会误伤必要的回退，太高则会浪费预算。
:::

## 12.3 哪些状态变化能证明助手有了进展？

现在回到自己的程序。只用一个计数器，能不能同时识别“同一页翻了四遍”和“翻了四页却没查清单位”？

第一个助手每次又回到旧状态，第二个每次都到了新地方。如果只检查“这页以前见过没有”，第二个助手永远不会被拦下来。因此我们分开记两笔账。

- **看走过的路。** 把能代表当前处境的字段挑出来，按固定顺序编码，算出一个短标识，叫作状态指纹。同一个指纹下，同样的工具又带着同一组参数出现，程序就知道它在重复尝试。
- **看完成的事。** 在“查明采集版本”“核对计数单位”这些目标旁边打勾。翻了四页手册，页面编号变了四次，如果一个勾也没添，就要检查是否偏离了目标。

接下来只要把这两笔账接到第 01、06 章的循环中。`WARN` 提醒助手留意重复，`TRIP` 表示暂停，请程序先复核当前进展。

```python 定义类 · 与下段合用
import hashlib, json
from collections import Counter
from typing import Any, Dict, Optional

class DriftCircuitBreaker:
    """分别检测状态重访和目标停滞。"""
    def __init__(self, warn_repeat: int = 2, trip_no_progress: int = 3, trip_goal_stall: int = 6) -> None:
        self.visits = Counter()
        self.actions = Counter()
        self.no_progress = 0
        self.goal_stall = 0
        self.achieved = set()
        self.warn_repeat = warn_repeat
        self.trip_no_progress = trip_no_progress
        self.trip_goal_stall = trip_goal_stall

    def observe(
        self, tool: str, args: Dict[str, Any], substantive_state: Dict[str, Any], goal_progress_key: Optional[str] = None
    ) -> Optional[str]:
        # 关键不变量：substantive_state 绝不可混入步数计数器或当前时间戳。
        s_hash = hashlib.sha256(json.dumps(substantive_state, sort_keys=True).encode("utf-8")).hexdigest()[:10]
        a_key = tool + ":" + json.dumps(args, sort_keys=True)
        self.visits[s_hash] += 1
        self.actions[(s_hash, a_key)] += 1

        # 维度 1：抓情况 B（每步打开不同无关文件，s_hash 虽新但目标进度键 goal_progress_key 连续停滞）
        # 边界约定：若省略 goal_progress_key（传 None），则跳过维度 1（goal_stall 不计步），
        # 仅退化为依赖维度 2 的情况 A（visits[s_hash] / no_progress / actions）做原地重复检测。
        if goal_progress_key is not None:
            if goal_progress_key not in self.achieved:
                self.achieved.add(goal_progress_key)
                self.no_progress = 0
                self.goal_stall = 0
                return None  # 新证据已核实，即使回到旧页面也不算停滞
            else:
                self.goal_stall += 1
                if self.goal_stall >= self.trip_goal_stall:
                    return "TRIP"

        # 维度 2：抓情况 A（在同一几个状态间反复横跳）
        if self.visits[s_hash] == 1:
            self.no_progress = 0
            return None
        self.no_progress += 1
        if self.no_progress >= self.trip_no_progress:
            return "TRIP"
        if self.actions[(s_hash, a_key)] >= self.warn_repeat:
            return "WARN"
        return None
```

不妨用四次相同的请求，在纸上跟着 `observe` 走一遍。`Counter` 是 Python 提供的计数器，第一次查看一个没见过的键时，它把次数按 0 算。每进来一条记录，先加 1，再作判断。

| 第几次请求 | 这个状态见过几次 | 连续重访次数 | 这次返回什么 |
| :--- | :--- | :--- | :--- |
| 第 1 次 | 1 | 0 | `None`，第一次来 |
| 第 2 次 | 2 | 1 | `WARN`，同样的动作又做了一遍 |
| 第 3 次 | 3 | 2 | `WARN`，再次提醒 |
| 第 4 次 | 4 | 3 | `TRIP`，达到暂停条件 |

这里最容易算错的是第一行。第一次请求只算一次访问，第二次才叫第一次重访。所以要看到四个 400，才满足示例里“连续三次重访”的条件。

另一路计数用 `achieved` 这张集合记下已经打过的勾。每次传入最近一次完成的目标编号，开局可以用固定的 `"start"`。同一个目标只能贡献一次新进展，而且只有验收程序能发放编号。如果模型自己每轮改个名字，就绕开了我们想检查的问题。

将下面的代码接在上一个代码块之后。先在纸上计算每次调用返回什么，再运行程序。前两组分别检验重复和漫游，第三组检验带来新证据的正常回退。

```python 接在上一段之后
repeat = DriftCircuitBreaker()
signals = [repeat.observe("read", {}, {"error": "400"}) for _ in range(4)]
assert signals == [None, "WARN", "WARN", "TRIP"]

wander = DriftCircuitBreaker(trip_goal_stall=3)
steps = [wander.observe("read", {"page": i}, {"page": i}, "start")
         for i in range(4)]
assert steps == [None, None, None, "TRIP"]

backtrack = DriftCircuitBreaker(trip_goal_stall=2)
for page, goal in [("A", "start"), ("B", "version_ok"), ("A", "unit_ok")]:
    signal = backtrack.observe("read", {"page": page}, {"page": page}, goal)
    assert signal is None

repeat_page = DriftCircuitBreaker()
progress = ["start", "unit_ok", "unit_ok", "unit_ok", "unit_ok"]
observed = [repeat_page.observe("read", {}, {"page": "A"}, key)
            for key in progress]
assert observed == [None, None, "WARN", "WARN", "TRIP"]
print(signals, steps, signal, observed)
```

第三组回到 A 时第一次核实了单位，返回 `None`，不应发出警告。再让里程碑只在 `"version_ok"` 与 `"unit_ok"` 间切换，不断换新页面。由于这两个编号已经出现过，两次无新进展后仍会被拦下。

第四组始终读取同一页。第二次虽然页面没变，却获得了新证据，立即清零并返回。随后三次才分别记作连续 1、2、3 次没有进展，最后一次触发 `TRIP`。把 `trip_no_progress` 临时调为 1，第二步仍应返回 `None`，第三步就会暂停。

构造状态指纹时，先从原始状态挑出少量可比较的字段。把错误码列表转为集合可以消除重复项，再排序就能消除出现次序的差别。这里把同一错误反复写入日志视作没有变化。若在统计误差时重复次数本身就有意义，应另外保存次数。保留有业务含义的版本和错误码，把时间、已用步数等自然变化的量放到单独的预算检查中。图像等大对象可用受控索引或哈希引用。这里只用短摘要作重复检测，不能当成身份认证。

下面两个函数接收同一份记录。试试让同一个错误连续出现四次，哪个函数能看出问题仍然没变？换成模拟实验，可以按相同的思路记录已确认的单位、仪器版本和通过的校验项。

```python 可单独运行
def extract_substantive_state_GOOD(state: dict) -> dict:
    """只抽取真正标志任务往前推进的实质状态，剔除时间与步数噪声。"""
    return {
        "artifact_hash": state.get("artifact_hash"),
        "passed_tests": sorted(set(state.get("passed_tests", []))),
        "unique_error_codes": sorted(set(state.get("error_codes", []))),
        "discovered_files": sorted(set(state.get("discovered_files", []))),
    }

def extract_substantive_state_BAD(state: dict) -> dict:
    # 反例：混入了每步都会递增的 steps_used 和墙钟时间，同一状态也很可能得到不同哈希，重访检测会漏报
    return {
        "steps_used": state.get("steps_used"),
        "timestamp": state.get("now_ts"),
        "raw_log_tail": state.get("last_message"),
    }

# 同一个错误重复出现时，日志变长了，问题却没有改变。
states = [extract_substantive_state_GOOD({"error_codes": ["e"] * i})
          for i in range(1, 5)]
assert all(state == states[0] for state in states)
```

如果程序给出 `WARN`，可以让助手回看两条回执，解释再做一次会带来什么新证据。若是重复读数为了估计波动，新的有效样本和预定的样本数本来就该记进进度里。如果只是把同一份错误消息又抄了一遍，就该换个办法了。到 `TRIP` 时，宿主暂停普通工具调用，保存现场，转入第 11 章的复盘或重新规划。它不能替代第 19 章的独立安全保护。

:::warning 试着把进度键拿掉
把 `wander.observe` 最后一个参数从 `"start"` 换成 `None`，再运行上面的程序。第二组的断言会失败，因为本来预期的最后一次 `TRIP` 消失了。去看函数里的 `if goal_progress_key is not None`，你会发现整段目标检测都被跳过了。剩下的状态检测只知道页面从没重复过，所以它不会报警。
:::

## 12.4 实验 10 · 哪条新证据值得再试一次？

运行 `python labs/10_planning_exploration.py --offline`。先对照 [S10 源码](../labs/10_planning_exploration.py) 的 `tree_round`，核对第 11 章的三分支例子。C 得到 0.2，均分降到 0.45，根访问数变为 13，下次仍选 C。再对照 `stalled_events` 检查两条报警序列。

接下来助手要解释反复出现的 400 错误。它看到了什么，怀疑什么，准备怎样查证？这三个问题各对应一个字段。

```json
{"EVIDENCE":"HTTP 400","CAUSE_HYPOTHESIS":"schema_mismatch","NEXT_EXPERIMENT":"inspect_schema"}
```

打开 `run_probe`，可以看到程序把必填字段和已提交字段做了比较，发现少了 `channel`。把下一步换成 `compare_alias`，字段齐全也应被拒绝，因为它不能检验接口参数错误。换成“搜索多次，召回结果相同”这一题，才需要比较两个别名的检索结果。这里的标准答案只适合两个预设情境。开放任务应评估诊断有没有验证假说、有没有改变后续行动，并允许证据不足的结论。

[[workbench:stage-10]]

### 验证开头的预测

先用 `python practicum/run.py --task 10` 看参考结果。终端只显示结论和次数。要检查自己的每次观测，请导出记录，换一个尚未使用的文件名。

```bash
python practicum/run.py --task 10 --student --export scan12.json
```

在 `scan12.json` 里打开 `tasks → 10 → adaptive`，按 `case` 找到 `lost` 和 `blank`。依次核对 `audit` 各行的 `id`、`observed.status` 和有效时的 `observed.v`。默认种子下，`lost` 的顺序为 OK、MISSING、OK，两份有效结果要来自不同操作。`blank` 的三次结果都是 MISSING，应答 `ABSTAIN`。

## 思考练习

<details><summary>思考练习 1 · 80 步预算，准备 10 步，四种候选方案每次验证另需 10 步。每次从头来和复用一次准备各能试几次、最多覆盖几种？若快照读写共消耗 h 步，什么时候复用不再多出完整试验？</summary>

从头开始每次花 20 步，最多 4 次。复用只需准备一次，其余 70 步最多能试 7 次。两种方法最多都覆盖 4 种不同方案，多出的 3 次可用于复测。重复随机抽中同一种时，实际覆盖还会更少。

读写快照后，能做的完整试验数是 $\lfloor(70-h)/10\rfloor$，负数按零计。要多做至少一次，需保留 50 步，所以 $h\le20$。开销从 21 个整数步起，次数优势消失。

</details>

<details><summary>思考练习 2 · 同一参数错误连续出现四次，状态里含递增的 steps_used，目标进度键一直为 start。逐轮填出当前状态的 visits、no_progress 和 goal_stall。默认阈值会触发 TRIP 吗？只把目标停滞阈值改成 3 呢？</summary>

每次 `steps_used` 都变了，四个状态的访问次数分别为 1、1、1、1，`no_progress` 依次为 0、0、0、0。第一轮记录目标键，随后三轮都没有增加成果，`goal_stall` 依次为 0、1、2、3。

默认目标停滞阈值为 6，尚未触发。改为 3 后，第四次就会 `TRIP`。再把步数从比较状态中移出，即使不传目标键，也能由状态重访发现重复。

</details>

<details><summary>思考练习 3 · 同伴将接手一个陌生模拟服务。他需要查出请求必须附带的版本字段和正确的时间单位。只给四次只读机会。设计一份能由他独立复查的笔记和评分方法。</summary>

可以依次查服务说明、读取一份样例、对照字段约定、复查一处冲突。每项结论附文档版本、位置和原始字段，未确认的写成待查。禁止为摸底而启动采集。交给另一人用笔记构造模拟请求，两条约束各核实一条记一分，另列使用步数。

</details>

:::summary 本章核心回顾
- **集中预算于关键分叉**：Spark 用训练出的探索标记触发分叉。准备工作能否复用、复测是否独立和总成本都要单独核算。
- **先摸底再执行**：Look Before You Leap 通过无目标探索生成可复用的环境笔记 $K$，缓解过早利用。
- **定量诊断两类错误**：在可控任务中检查目标和无进展子图，区分探索与利用错误；借助剔除时间戳/步数的实质状态哈希构建可靠的空转熔断器。
- **策略训练与跨局适应**：参考 CANOPY 以干净结果奖励锚定目标；借助 ReflectPO 与 MAGE 提升跨局反思与试错适应能力。
:::

延伸阅读：[Spark (Wu et al., 2026)](https://arxiv.org/abs/2601.20209)、[Look Before You Leap (Ye et al., 2026)](https://arxiv.org/abs/2605.16143)、[Exploration & Exploitation Errors (Park et al., 2026)](https://arxiv.org/abs/2604.13151)、[CANOPY / Explore More, Drift Less (Pu et al., 2026)](https://arxiv.org/abs/2609.01245)、[ReflectPO (Li & Cai, 2026)](https://arxiv.org/abs/2610.30933)、[MAGE (Yang et al., 2026)](https://arxiv.org/abs/2603.03680)。
