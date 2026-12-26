---
title: 长程记忆：智能体怎样记住经验，又怎样改正记错的事？
part: 第三篇 · 上下文工程与长程记忆
subtitle: Hierarchical Memory, MemGPT, Infini Memory, ACE, and Provenance DAG Governance
intro: 如果实验记录里有一处错误，你会把它划掉，再检查引用过它的表格、结论和操作规程。智能体也得学会顺着这条线往回查。这一章我们就从一份填错了设备编号的校准记录讲起。
tldr_pain: 原始记录已经作废，助手却仍按旧结论安排校准。究竟是哪一步没跟着改？
tldr_idea: 给每份观察、每条结论、每项操作规程分别编号，再把它们之间的引用关系画出来。哪条证据出了问题，就沿箭头查下去。
tldr_gain: 你能亲手追踪一次撤回，算出一条经验多久没复核会淡出常用列表，并解释为什么经常读到的消息也可能不可信。
lab: true
workbench: true
---

## 10.1 什么值得留给下一次会话？

假设师兄把实验记录本递给你，指着其中一页说：“这次测的是 2 号探测器，我把编号填成了 1 号，你帮我改一下。”

改一个数字很容易。可你再往后翻几页，发现同组的同学把它和另一次测量放在一起，算出了 1 号探测器的基准偏移，还据此写了一条复核建议。更巧的是，你昨天刚把这条建议交给了实验助手，让它以后自动生成校准任务。

现在，**只改第一页够吗？** 先把刚才翻到的三处内容按顺序抄下来，给它们各起个编号。

| 类型 | 编号 | 内容 |
|---|---|---|
| 事件 | ep_101、ep_102 | 两次独立的模拟校准观察 |
| 结论 | sem_01 | 根据这两次观察，建议每周复核基准偏移 |
| 流程 | proc_01 | 按这条建议生成每周的校准任务 |

假设原先的建议已经过审核。改正设备编号以后，能用来说明 1 号探测器情况的只剩 `ep_102` 了。已有结论 `sem_01` 到底还能不能用，要按实验规程重新判断。在此之前，依赖这条结论的 `proc_01` 得先暂停。你看，原始记录改了一个数字，后面两页虽一个字都没动，**我们能拿它们做的事却变了**。

:::tip 本章主线 · 拿一支笔，追踪这三类记录
第 08 章讲桌面上该留哪些资料，第 09 章讲怎样从书柜里把它们找出来。这一章再往前走一步，看看哪些内容值得写进记录本，写错了又怎样改。初读时先认清 10.2 节的四类记录，顺着 10.3 节末尾的图找出所有受影响的条目，再用 10.5 节的实验核对。中间几种论文方案和版本管理代码，可等你真的要设计记录本时再回来比较。
:::

在单次问答或短任务中，临时上下文加上基础 RAG 往往已经够用。但面向**跨周、跨月持续运行的常驻智能体（Always-On Agents）**（如值班运维助手、长期研发协作者、持续跟踪批次运行的科研系统），简单地将每轮原始对话 `insert(raw_chunk)` 丢进向量数据库，很快会引发三类系统性故障：

1. **时间与版本冲突**：3 月 1 日记录“重试超时上限建议 15 秒”，3 月 25 日变更为“45 秒”。仅按语义相似度检索时，两条记录得分接近且可能同时被召回，模型缺乏有效时间锚点来判断哪条才是现行有效配置。
2. **摘要坍塌（Context Collapse）与简洁偏置（Brevity Bias）**：Stanford 等团队在 **ACE（Agentic Context Engineering, `arXiv:2510.04618`, ICLR 2026）** 中揭示，反复让大模型“将整份长期笔记重新总结覆写一遍”，模型倾向于追求行文简洁，逐轮悄然丢弃看似琐碎却至关重要的领域边界细则，最终退化为空洞泛化的口号。
3. **下游结论未撤回（Unretracted Derivatives）**：某次历史运行后来被证实存在采集错误并被作废删除，但此前从中提炼出的多份总结报告与启发规则依然留在记忆库中，持续污染未来决策。

:::example 用 30 天的假想日志定位问题
设想一个团队把值班运维智能体的所有对话直接切块存进普通向量库，没有任何时间版本与治理机制：
- **第 1 天**：智能体记住了项目采用 `timeout = 15s` 与旧版接口 `/v1/jobs`，排查问题又快又准；
- **第 12 天**：后端升级把超时放宽到 `45s`、接口迁至 `/v2/jobs`。新对话也被切块写进向量库，但第 1 天的旧块仍在库里且字面高度相似；此后每次提问，检索器把 `15s` 和 `45s` 两条矛盾记录同时塞进上下文，智能体开始误用旧参数；
- **第 20 天**：团队发现一次异常日志实际上是测试数据混入导致的，删掉了那条原始日志，但第 18 天自动生成的《周度故障汇总》里依然写着那条假结论，智能体继续按假结论反复误报；
- **第 30 天**：团队启用“每晚让 LLM 重写精简所有长期笔记”，连跑一周后笔记缩水成几句空洞口号，关键适用条件丢失。

回头看看，助手记性最好的时候反而也会犯错。第 12 天它把过期参数记得清清楚楚，第 20 天它还记得那份错误的汇总。到了第 30 天，我们嫌它记得太多，干脆让它每天写摘要，却又把真正有用的细节弄丢了。
:::

![长程智能体四层记忆架构与巩固遗忘治理闭环图](../assets/diagrams/10-memory-hierarchy.svg)

## 10.2 四层记忆架构与可治理数据结构

### 书桌、实验记录本、知识笔记和操作手册

还记得你在第 08 章整理过的书桌吗？桌上摊开的那几页就是**工作记忆**。做完一次实验，你在记录本上写下“哪天、哪台仪器、观测到了什么”，这叫**情节记忆**。几次实验做下来，你发现某个条件下读数特别容易漂移，把这个发现记在知识笔记里，这叫**语义记忆**。等到它经过反复复核，变成一套“遇到这种现象，按哪几步排查”的操作规程，就有了**技能记忆**。

把书桌收干净，不等于销毁实验记录。改了一条知识笔记，也不能顺手改写当时实际看到的读数。分清四者，才知道该让程序更新哪一处。

| 记忆层级 | 操作系统类比 | 写入与更新模式 | 推荐存储格式与治理重点 |
| :--- | :--- | :--- | :--- |
| **Working（工作记忆）** | CPU 寄存器 / 活动页 | 每轮高频读写 | 上下文窗口内的紧凑 `state` JSON + 最近 $k$ 轮对话 |
| **Episodic（情节记忆）** | 只追加审计日志（WAL） | **只追加（Append-Only）** | SQLite / JSONL：`{event_id, ts, action, obs, status, raw_sha256}` |
| **Semantic（语义记忆）** | 结构化文档与索引缓存 | 异步巩固、增量修订 | 可维护 Markdown 主题文档 + 元数据索引 |
| **Procedural（技能记忆）** | 可执行库 / 操作手册 | 多次实测通过后晋升 | Git 版本化的 `SKILL.md` 与带测试哈希的 Python 脚本 |

下面是本课的一条语义记录。WAL 是预写日志的缩写，这里仅借它的追加记录思路。JSONL 指每行一个完整 JSON 对象。`derived_from` 回答“这条判断依据什么”，`superseded_by` 回答“后来有谁取代了它”。两种关系不能混为一谈。

```json
{
  "mem_id": "sem_retry_jitter_03",
  "topic": "api_retry_policy",
  "claim": "这批测试中，10 路并发遇到 HTTP 429 后，使用 Full Jitter 的请求在首次退避后恢复。其他配置尚未验证。",
  "confidence": "verified",
  "valid_from": "2026-12-10T00:00:00Z",
  "superseded_by": null,
  "scope": "prod",
  "derived_from": ["ep_1042", "ep_1089", "ep_1134"],
  "last_verified_day": 24
}
```

请特别留意 **`scope` 隔离字段**：务必将评测调试环境（`scope: "eval"`）与正式运行环境（`scope: "prod"`）严格隔离，防止评测集中的测试线索泄漏进生产记忆（导致虚高指标或策略污染），也防止测试草稿覆盖线上真实结论。

### 进阶回读 · 怎样让新版生效，旧版仍有据可查？

接着第 09 章的例子。新软件把积分时间单位从毫秒换成秒，难道要把旧手册里的 `ms` 直接改成 `s` 吗？这样一来，等你再读之前的文件，计数率就会差一千倍。

试试在旧版背面贴一张纸条，写上“新版请查 v2”。要查今天的规定，顺着纸条翻到新版。要复盘从前的实验，旧页还完整保留着。下面的程序就是照这个思路写的。

先从末尾的 `for` 循环往回看。一条原始记录先由 `append_episode` 登记，再由 `propose` 提出候选，等外部逐项核对后才调用 `approve`。只有最后一步，程序才在旧版上贴上那张纸条。为便于观察，这里每次只有一个写入者。多人同时改动时，还要用数据库事务把“检查当前版本”和“替换版本”放在一起完成。

```python
from dataclasses import dataclass, replace
from typing import Optional, Tuple

@dataclass(frozen=True)
class SemanticEntry:
    mem_id: str
    topic: str
    claim: str
    scope: str
    derived_from: Tuple[str, ...]
    confidence: str = "hypothesis"
    superseded_by: Optional[str] = None
    stability_days: float = 8.0

class FourTierMemoryStore:
    def __init__(self):
        self.episodes = {}     # 按编号读取原始事件
        self.entries = {}      # 每个版本各占一项
        self.skills = {}       # 记录技能依赖的结论编号

    def append_episode(self, key, scope, text):
        if key in self.episodes:
            raise ValueError("原始事件不能同名覆盖")
        self.episodes[key] = (scope, text)

    def propose(self, entry, previous=None):
        # ADD 和 UPDATE 都先成为候选，不替换当前可用版本。
        if entry.mem_id in self.entries or entry.confidence != "hypothesis":
            raise ValueError("只能新增候选")
        if not entry.derived_from or entry.superseded_by:
            raise ValueError("候选必须列出来源，不能指定后继")
        for ref in entry.derived_from:
            if ref not in self.episodes or self.episodes[ref][0] != entry.scope:
                raise ValueError("证据不存在或来自另一个范围")
        if previous is not None:
            old = self.entries[previous]
            if (old.scope, old.topic) != (entry.scope, entry.topic):
                raise ValueError("更新目标不匹配")
        self.entries[entry.mem_id] = entry

    def approve(self, key, previous=None):
        # 只开放给独立复核流程。本例假设授权与内容复核已经完成。
        item = self.entries[key]
        if item.confidence != "hypothesis":
            raise ValueError("不是待审候选")
        active = self.query_active(item.topic, item.scope)
        if [x.mem_id for x in active] != ([] if previous is None else [previous]):
            raise ValueError("当前版本已变，请重新复核")
        if previous is not None:
            self.entries[previous] = replace(active[0], superseded_by=key)
        self.entries[key] = replace(item, confidence="verified")

    def query_active(self, topic, scope):
        return [x for x in self.entries.values()
                if x.topic == topic and x.scope == scope
                and not x.superseded_by and x.confidence == "verified"]

store = FourTierMemoryStore()
for key, previous, unit in [("v1", None, "ms"), ("v2", "v1", "s")]:
    ref = "ep_" + key
    store.append_episode(ref, "sim", "手册单位 " + unit)
    store.propose(SemanticEntry(key, "unit", unit, "sim", (ref,)), previous)
    store.approve(key, previous)
working = store.query_active("unit", "sim")
assert store.query_active("unit", "prod") == []
assert store.entries["v1"].superseded_by == "v2"
store.skills["read_current"] = working[0].mem_id
print(working[0].claim, store.skills["read_current"])  # s v2
```

运行完最后一行，应该能看到 `s v2`。现在回到程序中间，找一找旧的 `ms` 去哪儿了。执行 `print(store.entries["v1"])` 就能看到，旧记录还在，多了 `superseded_by='v2'` 这条注记。

代码里有两处写法值得停下来看看。`(ref,)` 末尾的逗号表示这是只有一个元素的元组。`frozen=True` 让你不能直接给已有对象的字段重新赋值，`replace` 则会生成一份带有新注记的副本。先前已经交给某个会话的 `working` 仍是它当时读到的内容，所以执行动作前还要再查一次当前版本。

**试着改一次**　把第二轮的 `previous` 从 `"v1"` 改成 `None`。系统发现已有可用版本，却没有被指定为更新目标，会拒绝这次审批。若有人让模型在候选里自行填入 `verified`，提议阶段就会拒绝。此例只做版本检查。后文与 S09 接着处理证据失效。

## 10.3 同一本实验记录，四种记忆设计各解决了什么问题？

假设现在轮到你接手一个长期运行的实验助手。它已经积累了几千页笔记，开机第一件事该读哪几页？昨天又添了五条观察，今天该怎么更新？如果有一页作废了，怎么知道还有哪些脚本在引用它？带着这些问题读下面几项研究，就不必把每个缩写孤零零地背下来。

### 1. MemGPT / Letta：桌面放不下时，谁来决定换哪几页？

电脑打开几个大程序后，操作系统会在内存与磁盘之间调入、调出暂时不用的数据页。这个机制叫作虚拟内存换页。[MemGPT](https://arxiv.org/abs/2310.08560) 借用了这个直觉，把读写记忆做成模型可调用的工具。例如，助手可以把“本次核对 1 号探测器”写进常驻笔记，只有遇到基准偏移的争议时，才从归档里查上次校准记录。

看到 `core_memory_replace`、`archival_memory_insert` 或 `archival_memory_search` 这类名称时，就想想它们分别在改桌上的纸条、收起旧页，还是翻查存档。工具名会随实现变化，能存多少、允许读哪几页，仍由外部程序控制。

### 2. *ACE*（Zhang et al., 2025 / ICLR 2026）：增量操作手册减少反复改写带来的损失
针对全量重写导致的 Context Collapse，**ACE** 将记忆与上下文视为持续演化的“操作手册（Playbook）”，并拆分为三个协作角色：
- **Generator**：执行任务并产生完整轨迹；
- **Reflector**：从成败轨迹中提炼具体的可复用经验条目；
- **Curator（整理器）**：用局部更新整合新经验。可以给各条经验记录有帮助和有害的次数（`helpful_count` 和 `harmful_count`），定期去重。S09 用 `ADD`、`UPDATE`、`PRUNE` 三个操作演示这一思路。操作名是本课约定，具体流程可对照 [ACE 论文第 3 节](https://arxiv.org/html/2510.04618v1)。

:::example 假设连续五晚重写笔记，哪些信息容易消失？
- **第 1 晚原始经验**：`“10 路并发调用 DeepSeek 遇 HTTP 429 时，无抖动固定退避连续 3 次撞限流；启用 Full Jitter 并在读到 Retry-After 头时优先遵守，平均 1 次恢复；切忌把 400/422 纳入重试。”`
- **全量重写到第 5 晚（Context Collapse）**：模型每晚都被要求“把历史笔记重新总结精炼”，5 轮过后常缩水成一句毫无操作价值的空话：`“调用 API 遇到错误时应合理重试并做好异常处理。”`——精确的 `429 vs 400` 区分、`Retry-After` 和 Full Jitter 全部蒸发。
- **ACE 增量补丁（保留细粒度条款）**：
  ```json
  {"op":"ADD","topic":"retry_policy","claim":"10 个并发客户端遇到 HTTP 429 时，无抖动重试连续失败 3 次；启用 Full Jitter 后 1 次恢复。","derived_from":["ep_201"]}
  ```
  S09 另设了一次模拟事件 ep_201，补丁只摘录它的原文。它不能证明所有请求一次就能恢复。已有规则仍可查阅，新候选经独立复核才有机会晋升。
:::

### 3. *Infini Memory*（Ji et al., 2026, `arXiv:2606.10677`）：可维护主题文档
与其把记忆拆碎成上万条缺乏上下文的孤立短句，**Infini Memory** 将长期记忆组织为少数结构清晰的 **Markdown 主题文档**（例如 `retry_policy.md`、`calibration_notes.md`），采用“缓冲写入 + 定期局部巩固”更新对应主题。这种方案兼具两个显著优势：既保留了完整的主题内语境相关性，又支持人类工程师直接打开编辑器审阅、纠错与使用 Git 做版本差异对比。

在工程落地中，第 05 章介绍的 **`AGENTS.md`（声明式项目规范文件）** 与人工维护的专题手册，正是这种人类可读、可版本化语义记忆的轻量起点。一套简洁且易于长期维护的记忆仓库目录结构如下：

```text
memory_store/
├── AGENTS.md                   # 项目级常驻约定（构建命令、禁改目录、风格规范）
├── episodic/
│   └── events.sqlite           # 只追加原始事件表（含 event_id, ts, raw_sha256, scope）
├── semantic/
│   ├── retry_policy.md         # Infini Memory 风格主题文档（附 derived_from frontmatter）
│   └── calibration_notes.md    # 人工可审查、Git 可 diff 的长期专题知识
└── procedural/
    └── skills/                 # 反复实测通过后晋升的 SKILL.md 与确定性脚本
```

### 为什么一条新记录不一定推翻旧记录

先筛选授权范围、主题、状态和时间。只允许受信任的采集器登记事件。提议者给出的来源标签或哈希，至多帮助定位记录，仍需回查受控登记表。外部文档只能进入待审区，程序不得把它直接当作项目配置。下面的简化规则处理一个主题在某时刻的有效结论。假设历史版本有结束时间，未替换的版本该字段为空。时间区间包含开始、不包含结束。

```python
from datetime import datetime

def parse_time(s):
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("缺少时区")
    return t

def resolve(candidates, topic, scope, at, valid_ids):
    now = parse_time(at)
    active = []
    for row in candidates:
        if (row["topic"], row["scope"]) != (topic, scope):
            continue
        if row["confidence"] != "verified" or not row["derived_from"]:
            continue
        if not set(row["derived_from"]).issubset(valid_ids):
            continue
        if parse_time(row["valid_from"]) > now:
            continue
        if row.get("valid_to") and now >= parse_time(row["valid_to"]):
            continue
        active.append(row["claim"])
    if not active:
        return "insufficient_evidence"
    if len(set(active)) > 1:
        return "needs_review"
    return active[0]

row = dict(topic="unit", scope="sim", confidence="verified",
           derived_from=["ep_1"], valid_from="2026-03-05T00:00:00Z", claim="ms")
args = ("unit", "sim", "2026-03-06T00:00:00Z", {"ep_1"})
assert resolve([row], *args) == "ms"
assert resolve([row, dict(row, claim="s")], *args) == "needs_review"
assert resolve([row], *args[:-1], set()) == "insufficient_evidence"
```

这三条断言只改了证据。第一条查到唯一的有效答案 `ms`。第二条多了一份写着 `s` 的记录，两份都曾通过审核，现在互相矛盾，要请人复核。第三条把允许使用的原始证据编号 `valid_ids` 清空了，助手便得承认“依据不足”。实际使用时，编号由该工位的可信登记表提供，换版时刻记到上一版的 `valid_to`。

### 编写高质量 `AGENTS.md` 的四条经验准则
1. **保持简短且可验证**：只写智能体难以从代码自动推断的约定（例如“测试须运行 `npm test`”“禁止修改只读快照”），避免堆砌泛泛鼓励语；
2. **显式列出精确命令与目录边界**：给出构建、检查与验证命令，减少摸索试错步数；
3. **定期随仓库演化清理**：当脚本路径变更时同步更新，防止过时规则误导新会话；
4. **敏感信息零入库**：绝不把真实 API Key 或内部账号写进可被检索提交的记忆文件。

### 4. 常驻智能体失忆或记错时，怎样考它？

如果你问“昨天记录了什么”，助手能一字不差地背出来，自然得分。再追问“这份记录刚被撤回，原先排好的校准任务怎么办”，它若照旧执行，前一道题的高分就没多大用了。

[Always-On Agents 综述](https://arxiv.org/abs/2606.30306) 提出的六个检查角度可以直接套在这张校准单上。它还提出了试验性的 AOEP-v0 评测协议，关心系统能否正确变更、恢复持久状态。

| 问一问这张校准单 | 论文里的术语 |
| :--- | :--- |
| 谁有资格确认它有效？ | 权威性（authority） |
| 它适用于哪台仪器和哪种环境？ | 作用域（scope） |
| 哪些内容可以更正，哪些要保留原样？ | 可变性（mutability） |
| 它引用了哪几次观测？ | 来源（provenance） |
| 程序重启后还能查清之前做过什么吗？ | 可恢复性（recoverability） |
| 它能不能直接触发一次操作？ | 可执行性（actionability） |

[AMA-Bench](https://arxiv.org/abs/2602.22769) 把程序的状态、动作、观测和工具输出放进长程记忆考题里。读论文时留意两个相近的名字，AMA-Bench 指考题，AMA-Agent 指作者用因果图和检索工具解题的系统。还可以和 LoCoMo、LongMemEval 这类多会话评测比较。

工程中，Mem0 一类工具帮助提取和检索跨会话的事实。Zep / Graphiti 一类时序知识图谱还会追踪**两条时间线**。想想 2 月 20 日就生效的规定，3 月 5 日才补录进系统。如果你问“2 月底适用哪一版”，该看规定何时生效。如果要判断“助手在 2 月底有没有可能知道新规定”，还得查系统何时收到记录。设计表格时可以把生效、失效和录入时间分成 `valid_from`、`invalid_at` 和 `recorded_at` 三列。

### 如何根据任务选择记忆结构

| 记忆架构思路 | 核心存储形态 | 人类可直接审查 / Git Diff？ | 维护重点 | 最适合的工程场景 |
| :--- | :--- | :--- | :--- | :--- |
| **纯向量切片库** | 扁平 Embedding 向量块 | 差（碎片难人工维护） | 要另加版本过滤 | 仅适合静态只读手册的短期 RAG，单独使用难以管理长期变更 |
| **MemGPT / Letta** | Core 热区 + Archival 冷区工具换页 | 中（需配套查看器） | 记录换页依据和成本 | 个人长期陪伴助手、需要自主换页的交互对话 |
| **ACE 增量操作手册** | 带 `helpful/harmful` 计数的结构化条目 | 强（JSON/YAML 清晰可读） | 局部更新并去重 | 频繁踩坑迭代的研发/运维/科研经验库 |
| **Infini Memory + 血缘 DAG** | 主题 Markdown 文档 + `derived_from` 边 | **极强**（原生 Git 协作审查） | 按依赖撤回 | 团队级常驻智能体、需要高合规可审计的科研与工程平台 |

把开头那本记录本摊开。`ep_101` 支持了哪条结论？`sem_01` 又被哪个流程用到了？从证据画一根箭头，指向使用它的条目，就得到 `ep_101 → sem_01 → proc_01`。只要顺着箭头不会绕回原处，这张图就是**有向无环图（DAG）**。记录里存的 `derived_from` 则指回来源。从失效的 `ep_101` 出发，找出谁的来源列表里写了这个编号，接着逐层往下找，就知道哪些结论要重算、哪些流程得暂停。

![长程记忆血缘 DAG 与异常原始记录撤回传播状态流转图](../assets/diagrams/10b-provenance-dag.svg)

### 亲手沿图走一遍

把图上的箭头与记录中的指针放在一起看。`sem_01.derived_from = ["ep_101", "ep_102"]` 表示结论引用两次观察，图中的箭头则从观察指向结论。两次扫描若都复制了同一条观测，要追到共同来源，不能误算成两份独立证据。

1. 圈出失效的 `ep_101`，先不要删除历史。把它从可用证据中排除。
2. 顺着箭头到 `sem_01`。虽然还剩 `ep_102`，原结论的数值可能受影响，先标 `needs_reverification`。仅靠 `ep_101` 的 `sem_02` 已无支持，标 `retracted`。
3. 继续到依赖 `sem_01` 的 `proc_01`。把它标成 `paused`。即使脚本没变，也不能按待复核的规则自动执行。
4. 在原始事件和更正日志的基础上重算。若结论必须同时由两组实验支持，失去其中一组就不能凭另一组放行。新版本复核通过后再逐项恢复技能。

先处理依赖，再处理引用它的条目，称为**拓扑排序**。若 A 依赖 B，B 又反过来依赖 A，既无法先复核其中任何一项，也没有独立来源，应当报告循环。S09 在递归访问时记录当前路径，再次遇到路径上的编号就会报错。共享来源只需处理一次。

## 10.4 记忆巩固与遗忘数学模型

实验记录本里有几百条排查经验，桌面却只放得下十条。刚刚在另一组实验里复核过的那一条，要不要放到靠前的位置？三年前只碰到过一次、此后再也没见过的情况，能不能先收进档案柜？

我们给每条仍然有效的普通经验算一个**保留度**。刚刚复核过的记作 1，离复核那天越远，数值就越小。借用遗忘曲线的直觉，可以先试一个指数函数。式中的 $t$ 是今天，$t_{\text{last}}$ 是上次独立复核的日期，两者相减就是过了多少天。$S$ 也用天作单位，它越大，数值下降得越慢。

$$R(t) = \exp\!\left(-\frac{t - t_{\text{last}}}{S}\right)$$

:::intuition 直观理解：区分特征时间常数 $S$ 与“半衰期”
先问一个容易猜错的问题。要是 $S=8$ 天，过了 8 天，保留度是不是刚好还剩一半？把 8 代回上面的式子，你会算出 $e^{-8/8}=e^{-1}\approx0.368$。原来还没等到第 8 天，保留度就已经降到一半了。

到底是哪一天呢？把经过的天数记作 $\Delta t$，令 $e^{-\Delta t/S}=1/2$。两边取自然对数，得到 $-\Delta t/S=-\ln 2$。因此半衰期为 $S\ln 2$，代入 8 天，约为 **5.55 天**。再将几个有代表性的时刻连起来看。
- 当天刚验证过的经验（$t - t_{\text{last}} = 0$）：$e^0 = 1.00$（`100%` 新鲜）；
- **经过半衰期 $t_{1/2} = S \ln 2 \approx 0.693\,S$ 天**：保留度恰好降到 `50%`（$R = 0.5$）；
- **过了正好 $S$ 天（特征时间常数）且没人复验**：$e^{-1} \approx 0.368$（只剩约 `36.8%` 热度）；
- 过了 $2S$ 天还没用过：$e^{-2} \approx 0.135$（自然沉入冷归档，不再挤占日常 Top-$k$ 检索席位）。
这是安排检索顺序的启发式。`R = 0.8` 绝不等于“这条结论有 80% 概率为真”。即使刚被访问，失效的结论也必须先排除。关键安全约束始终由执行层检查，不参加普通经验的热度淘汰。
:::

- 其中 $t_{\text{last}}$ 为该条记忆最近一次在**新的独立任务**中被验证有效的时间，$S$ 为记忆稳定度（**特征时间常数**，即衰减至 $1/e \approx 36.8\%$ 所需天数；对应的半衰期为 $S\ln 2 \approx 0.693\,S$）。
- 每当一条经验被再次独立复验并证实有效时，不仅刷新 $t_{\text{last}} \leftarrow t$，还按巩固因子放大稳定度 $S \leftarrow \alpha S$（例如 $\alpha = 1.55$）。
- 当 $R(t)$ 低于淘汰阈值 $\theta$ 时，将其移出默认 Top-$k$ 热检索范围转入冷归档（**不物理删掉原始日志**，既减少日常检索干扰，又保留完整审计溯源）。

拖动下方滑块调整基础稳定度、巩固次数与淘汰阈值，再撤回一项证据。即使调高保留度，已失效的证据也不应重新成为可信依据。

[[widget:memory-decay]]

## 10.5 动手实战：内嵌实验台 `stage-09`（ACE 增量演化与血缘撤回）

先遮住本章开头的判断，自己在纸上写下 `ep_101` 作废后，哪条结论要复核，哪条得撤回，哪个流程要暂停。再运行 `python labs/09_memory_governance.py --offline`，对照 [S09 的输出](../labs/09_memory_governance.py)。

看见 `0.153` 和 `0.446` 了吗？这两个数分别对应“从未再复核”和“第 5 天独立复核了一次”两种情形，第一道思考题会带你算一遍。再找找新增的 `draft_4`。它还在 `review` 范围里，标着 `hypothesis`，所以不会自动加入有效经验。这里用内存对象演示变化，进程退出后对象就释放了。

### 回到实训任务 8，试着撤掉一本手册

第 08 章教你按编号找回收据。现在先运行 `python practicum/run.py --task 8`，看示范里为什么做了三次压缩，最后却只显示两条记录的状态。

打开 `practicum/bench.py` 里的 `notebook_history`。最初的三张收据都能从档案里找到。接着程序撤回了第一张收据引用的手册 `A-v1`。如果助手仍然拿原来的三个编号来查，就应当收到 `None`，提醒它这组证据已经不完整。等助手明确去掉第一张收据，再按剩下的两个编号重查，才会读到 `VERIFIED` 和 `HYPOTHESIS`。

在 `practicum/student.py` 中补好 `restore`，运行 `python practicum/run.py --task 8 --student` 验证自己的版本。倘若你在第 08 章已写完这个函数，不妨回头检查一个细节。假设拿到了一张真实的收据，可它引用的手册已经失效，你的函数能发现吗？

**跨会话挑战**　给同一台虚拟仪器的校准结论做一份变更记录，依次演练“写入、复核、撤回、换版”。每一步都把事件和变更保存到新的 JSONL 记录。另开进程，只靠记录恢复状态，不能读原来的聊天。分别测试当时所知、当前有效、撤回后仍被引用三类问题。若只数“助手记住了多少条”，就会把“仍记得过时数据”也算成进步。可对照 [Anthropic 的记忆实验](https://www.anthropic.com/research/components-of-agent-memory) 中跨会话的记录、巩固和提取环节。

[[workbench:stage-09]]

## 思考练习

<details><summary>思考练习 1（定量推导）：某条经验初始稳定度 $S_0 = 8$ 天，热检索淘汰阈值 $\theta = 0.35$。① 若之后从未复验巩固，约多少天后会低于阈值转入冷归档？（提示：$\ln(1/0.35) \approx 1.050$）② 若在第 5 天被独立复验一次使 $S_1 = 1.55 S_0$，则第 15 天时保留度 $R(15)$ 是多少？</summary>

1. **未巩固转冷天数**：由 $\exp(-t / 8) < 0.35$ 取对数得 $t > 8 \times \ln(1/0.35) \approx 8 \times 1.050 = 8.4$ 天。
2. **第 5 天巩固后**：$t_{\text{last}} = 5$，$S_1 = 8 \times 1.55 = 12.4$ 天。到第 15 天经过了 $10$ 天，故：
   $$R(15) = \exp(-10 / 12.4) \approx \exp(-0.806) \approx 0.446 > 0.35$$
   因此该经验继续保留在热检索集合中。

</details>

<details><summary>思考练习 2（血缘治理状态机）：`sem_01` 的 `derived_from` 列表包含 `[ep_101, ep_102]`。若发现 `ep_101` 数据采集有误而作废，对比“直接物理删除 `sem_01`”与“保留原状不做处理”两者的缺陷，并写出更严谨的状态迁移流程。</summary>

- **直接物理删除**：会同时丢掉有效独立实验 `ep_102` 的佐证价值，造成过度删除。
- **保留原状**：`sem_01` 中的数值结论可能已被错误的 `ep_101` 拉偏，继续标为 `verified` 会持续误导决策。
- **严谨流程**：在当前有效集合排除 `ep_101`，保留原始审计关系，将状态由 `verified` 降级为 `needs_reverification`（暂停自动作为强证据引用）；触发后台整理任务仅基于剩余有效集合 `[ep_102]` 重新评估或重算结论；仅当有效支持集合归零时，才迁移至 `retracted` 撤回归档状态。

</details>

<details><summary>思考练习 3（演化策略权衡）：对比 ACE 的增量补丁追加与传统“每晚全量重写摘要”，运行 6 个月后各自会面临什么工程瓶颈？应如何设计折中的定期维护机制？</summary>

- **传统全量重写**：反复触发 Context Collapse 与 Brevity Bias，数月后易退化为缺乏细节的参数口号。
- **无节制纯追加**：条目数量膨胀、新旧观点并存冲突，拉高检索噪声并侵占上下文预算。
- **折中维护**：日常更新严格走 ACE 增量补丁，保留 `helpful/harmful` 统计与原始细节；仅在低频后台任务中对**高度重复的同主题条目**执行带 `derived_from` 合并指针的局部去重，并配合保留度衰减模型将陈旧低效条目移入冷归档。

</details>

:::summary 本章核心回顾
- **四层记忆分层**：Working（活动窗口）→ Episodic（只追加原始记录）→ Semantic（可维护主题文档与索引）→ Procedural（版本化脚本与 `SKILL.md`）。
- **防坍塌演化**：学 MemGPT 主动换页、学 Infini Memory 维护人类可读主题文档、学 ACE 用增量补丁替代全量重写。
- **可治理性底线**：显式维护 `confidence`、`valid_from`、`superseded_by`、`scope`（严防 `eval/prod` 污染）以及 `derived_from` 血缘 DAG 以支持安全撤回与重算。
:::

延伸阅读：[MemGPT (Packer et al., 2023)](https://arxiv.org/abs/2310.08560)、[ACE (Zhang et al., 2025 / ICLR 2026)](https://arxiv.org/abs/2510.04618)、[Infini Memory (Ji et al., 2026)](https://arxiv.org/abs/2606.10677)、[AMA-Bench (Zhao et al., 2026)](https://arxiv.org/abs/2602.22769)、[Always-On Agents (Ding et al., 2026)](https://arxiv.org/abs/2606.30306)。
