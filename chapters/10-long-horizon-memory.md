---
title: 长程记忆：从“单次会话”到可治理的长期知识系统
part: 第三篇 · 上下文工程与长程记忆
subtitle: Hierarchical Memory, MemGPT, Infini Memory, ACE, and Provenance DAG Governance
intro: 面向连续值守数周乃至数月的常驻智能体（Always-On Agents），深入剖析时空状态冲突、摘要坍塌与幽灵残留三大病理，拆解四层记忆数据结构与 2025–2026 四项核心前沿工作（MemGPT、ACE、Infini Memory、Always-On Agents / AMA-Bench），并建立可撤回的血缘 DAG 治理体系。
tldr_pain: 将聊天日志无脑切片塞进向量库，运行数周后就会充斥相互矛盾的旧配置；每晚让模型重写全部总结又会越压越短、丢光关键边界经验；删除错误原始记录后衍生旧摘要仍继续误导后续决策。
tldr_idea: 参考操作系统与认知科学构建四层记忆（工作/情节/语义/技能），采用增量主题文档与 ACE 局部补丁防止坍塌，配合巩固衰减曲线与 `derived_from` 血缘指针实现可审计撤回重算。
tldr_gain: 掌握长期语义记忆 JSON 治理契约与 `AGENTS.md` 声明式记忆实践，理解四项代表研究的精确机制，并在 `stage-09` 实验台跑通真实 API 增量整理与血缘撤回传播。
lab: true
workbench: true
---

## 10.1 为什么“无限往向量库塞碎片”会演变为记忆沼泽？

在单次问答或短任务中，临时上下文加上基础 RAG 往往已经够用。但面向**跨周、跨月持续运行的常驻智能体（Always-On Agents）**（如值班运维助手、长期研发协作者、持续跟踪批次运行的科研系统），简单地将每轮原始对话 `insert(raw_chunk)` 丢进向量数据库，很快会引发三类系统性故障：

1. **时空状态冲突**：3 月 1 日记录“重试超时上限建议 15 秒”，3 月 25 日变更为“45 秒”。仅按语义相似度检索时，两条记录得分接近且可能同时被召回，模型缺乏有效时间锚点来判断哪条才是现行有效配置。
2. **摘要坍塌（Context Collapse）与简洁偏置（Brevity Bias）**：Stanford 等团队在 **ACE（Agentic Context Engineering, `arXiv:2510.04618`, ICLR 2026）** 中揭示，反复让大模型“将整份长期笔记重新总结覆写一遍”，模型倾向于追求行文简洁，逐轮悄然丢弃看似琐碎却至关重要的领域边界细则，最终退化为空洞泛化的口号。
3. **幽灵残留（Unretracted Derivatives）**：某次历史运行后来被证实存在采集错误并被作废删除，但此前从中提炼出的多份总结报告与启发规则依然留在记忆库中，持续污染未来决策。

:::example 真实 30 天“记忆腐化”时间轴：看朴素向量库如何一步步失控
设想一个团队把值班运维智能体的所有对话直接切块存进普通向量库，没有任何时间版本与治理机制：
- **第 1 天**：一切惊艳——智能体记住了项目采用 `timeout = 15s` 与旧版接口 `/v1/jobs`，排查问题又快又准；
- **第 12 天**：后端升级把超时放宽到 `45s`、接口迁至 `/v2/jobs`。新对话也被切块写进向量库，但第 1 天的旧块仍在库里且字面高度相似；此后每次提问，检索器把 `15s` 和 `45s` 两条矛盾记录同时塞进上下文，智能体开始忽左忽右随机报错；
- **第 20 天**：团队发现一次异常日志实际上是测试环境脏数据污染导致的，删掉了那条原始日志，但第 18 天自动生成的《周度故障汇总》里依然写着那条假结论，智能体继续按假结论反复误报；
- **第 30 天**：为救火，团队启用“每晚让 LLM 重写精简所有长期笔记”，连跑一周后笔记缩水成几句空洞口号，所有精准避坑经验荡然无存。

接下来三节介绍的四层架构、ACE 增量演化与血缘 DAG，正是为精准拆解这四颗定时炸弹而生的。
:::

![长程智能体四层记忆架构与巩固遗忘治理闭环图](../assets/diagrams/10-memory-hierarchy.svg)

## 10.2 四层记忆架构与可治理数据结构

借鉴认知科学与操作系统分层存储思想，生产级智能体记忆系统通常划分为四个职能清晰的层次：

| 记忆层级 | 操作系统类比 | 写入与更新模式 | 推荐存储格式与治理重点 |
| :--- | :--- | :--- | :--- |
| **Working（工作记忆）** | CPU 寄存器 / 活动页 | 每轮高频读写 | 上下文窗口内的紧凑 `state` JSON + 最近 $k$ 轮对话 |
| **Episodic（情节记忆）** | 只追加审计日志（WAL） | **只追加（Append-Only）** | SQLite / JSONL：`{event_id, ts, action, obs, status, raw_sha256}` |
| **Semantic（语义记忆）** | 结构化文档与索引缓存 | 异步巩固、增量修订 | 可维护 Markdown 主题文档 + 元数据索引 |
| **Procedural（技能记忆）** | 可执行库 / 操作手册 | 多次实测通过后晋升 | Git 版本化的 `SKILL.md` 与带测试哈希的 Python 脚本 |

一条具备**生产级可治理性**的长期语义记忆条目，除了结论正文之外，必须显式包含**有效性时间、作用域隔离与来源血缘**字段：

```json
{
  "mem_id": "sem_retry_jitter_03",
  "topic": "api_retry_policy",
  "claim": "10 路并发遇 HTTP 429 时，启用 Full Jitter 后可在 1 次退避内恢复，显著优于固定退避。",
  "confidence": "verified",
  "valid_from": "2026-12-10T00:00:00Z",
  "superseded_by": null,
  "scope": "prod",
  "derived_from": ["ep_1042", "ep_1089", "ep_1134"],
  "last_verified_day": 24
}
```

请特别留意 **`scope` 隔离字段**：务必将评测调试环境（`scope: "eval"`）与正式运行环境（`scope: "prod"`）严格隔离，防止评测集中的测试线索泄漏进生产记忆（导致虚高指标或策略污染），也防止测试草稿覆盖线上真实结论。

### 用 40 行 Python 串联四层记忆的写入、检索与作用域隔离

```python
from dataclasses import dataclass, field
from typing import Dict, List, Optional

@dataclass
class SemanticEntry:
    mem_id: str
    topic: str
    claim: str
    scope: str                       # 严格区分 "prod" / "eval" / "sandbox"
    confidence: str = "verified"     # verified / needs_reverification / retracted
    derived_from: List[str] = field(default_factory=list)
    superseded_by: Optional[str] = None
    stability_days: float = 8.0

class FourTierMemoryStore:
    def __init__(self) -> None:
        self.episodic_wal: List[Dict[str, str]] = []       # Layer 2: 只追加原始事件日志
        self.semantic_db: Dict[str, SemanticEntry] = {}    # Layer 3: 带血缘的语义知识条目
        self.procedural_skills: Dict[str, str] = {}        # Layer 4: 经多次验证晋升的 SKILL 路径

    def append_episode(self, event_id: str, summary: str, scope: str) -> None:
        self.episodic_wal.append({"event_id": event_id, "summary": summary, "scope": scope})

    def apply_ace_patch(self, op: str, entry: SemanticEntry) -> None:
        if op == "ADD":
            self.semantic_db[entry.mem_id] = entry
        elif op == "UPDATE" and entry.mem_id in self.semantic_db:
            # 沿 superseded_by 链追踪到当前唯一活跃版本，防止连续两次对同一基 ID UPDATE 时产生双活跃态
            cur = self.semantic_db[entry.mem_id]
            while cur.superseded_by and cur.superseded_by in self.semantic_db:
                cur = self.semantic_db[cur.superseded_by]
            base_id = entry.mem_id.split("_v")[0]
            ver = 2
            while f"{base_id}_v{ver}" in self.semantic_db:
                ver += 1
            new_id = f"{base_id}_v{ver}"
            cur.superseded_by = new_id       # 仅替代当前活跃叶节点，保留完整演进链
            entry.mem_id = new_id            # 保持对象 ID 与字典主键一致
            self.semantic_db[new_id] = entry
        elif op == "PRUNE" and entry.mem_id in self.semantic_db:
            self.semantic_db[entry.mem_id].confidence = "retracted"  # 逻辑撤回退出热检索，保留审计记录

    def query_active(self, topic: str, scope: str = "prod") -> List[SemanticEntry]:
        return [
            e for e in self.semantic_db.values()
            if e.topic == topic and e.scope == scope
            and e.superseded_by is None and e.confidence == "verified"
        ]
```

## 10.3 四大代表前沿工作核心机制精读

### 1. MemGPT / Letta（2023）：虚拟上下文与主动换页
受操作系统虚拟内存（RAM 与磁盘分页交换）启发，MemGPT 不再等到上下文爆满才由外部脚本被动截断，而是将“记忆读写”直接封装为工具授予模型（例如 `core_memory_replace` 更新常驻关键档案、`archival_memory_insert/search` 读写冷归档库），使智能体能够主动调度“此刻哪些信息应留在热窗口”。

### 2. *ACE*（Zhang et al., 2025 / ICLR 2026）：增量操作手册根治摘要坍塌
针对全量重写导致的 Context Collapse，**ACE** 将记忆与上下文视为持续演化的“操作手册（Playbook）”，并拆分为三个协作角色：
- **Generator**：执行任务并产生完整轨迹；
- **Reflector**：从成败轨迹中提炼具体的可复用经验条目；
- **Curator（整理器）**：**禁止全量重写覆写旧文档**，只对条目库执行结构化的**增量补丁（`ADD` / `UPDATE` / `PRUNE`）**，并为每条经验独立维护 `helpful_count` / `harmful_count` 统计。这使得细粒度领域约束能够在长周期演化中完整留存。

:::example 演化现场对比：连续 5 晚全量重写如何触发“摘要坍塌”？
- **第 1 晚原始经验**：`“10 路并发调用 DeepSeek 遇 HTTP 429 时，无抖动固定退避连续 3 次撞限流；启用 Full Jitter 并在读到 Retry-After 头时优先遵守，平均 1 次恢复；切忌把 400/422 纳入重试。”`
- **全量重写到第 5 晚（Context Collapse）**：模型每晚都被要求“把历史笔记重新总结精炼”，5 轮过后常缩水成一句毫无操作价值的空话：`“调用 API 遇到错误时应合理重试并做好异常处理。”`——精确的 `429 vs 400` 区分、`Retry-After` 和 Full Jitter 全部蒸发。
- **ACE 增量补丁（保留细粒度条款）**：
  ```json
  {"op": "ADD", "id": "sem_04", "text": "HTTP 429 优先遵守 Retry-After，否则 Full Jitter；400/422 禁止重试", "derived_from": ["ep_201"]}
  ```
  旧规则一字不动，新教训作为独立带编号与来源指针的条目精准增补或局部 `UPDATE`，运行数月依然锋利。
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

### 冲突消解与对抗性“记忆投毒”写入门控（兑现第 07 章防线）
当检索同时命中两条关于同一配置键的记录时，确定性合并规则优先于模糊语义判断；同时，为防止第 07 章提到的**对抗性间接提示注入把恶意指令持久写入长期记忆（Sleeper Trigger）**，写入语义库前必须过一道**写入门控（Memory Write Gate）**：只允许携带 `trusted_system` 或已过确定性工具收据哈希的观测写入 `verified` 记忆，来自外部脏网页的内容只能标注 `untrusted_external` 且禁止直接晋升为长期操作规范：

```python
from datetime import datetime

def _parse_iso_ts(ts: str) -> datetime:
    # 将 ISO-8601 UTC 时间字符串（如 "2026-12-10T00:00:00Z"）转为可精确比较的 datetime
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))

def resolve_memory_conflict(candidates: list) -> dict:
    active = [r for r in candidates if not r.get("superseded_by") and r.get("confidence") != "retracted"]
    if not active:
        return {"status": "no_active_memory"}
    rank = {"verified": 2, "needs_reverification": 1, "hypothesis": 0}
    active.sort(key=lambda r: (rank.get(r["confidence"], 0), _parse_iso_ts(r["valid_from"]), r.get("helpful_count", 0)), reverse=True)
    return active[0]

def memory_write_gate(entry: dict) -> bool:
    """防记忆投毒门控：不可信外部网页绝不允许写入 verified 长期规则或技能层。"""
    if entry.get("provenance") == "untrusted_external" and entry.get("confidence") == "verified":
        return False  # 必须经人工审批或独立工具复测后方可升级
    return bool(entry.get("derived_from"))
```

### 编写高质量 `AGENTS.md` 的四条经验准则
1. **保持简短且可验证**：只写智能体难以从代码自动推断的约定（例如“测试须运行 `npm test`”“禁止修改只读快照”），避免堆砌泛泛鼓励语；
2. **显式列出精确命令与目录边界**：给出构建、检查与验证命令，减少摸索试错步数；
3. **定期随仓库演化清理**：当脚本路径变更时同步更新，防止过时规则误导新会话；
4. **敏感信息零入库**：绝不把真实 API Key 或内部账号写进可被检索提交的记忆文件。

### 4. *Always-On Agents*（Ding et al., 2026, `arXiv:2606.30306`）、*AMA-Bench*（`arXiv:2602.22769`）与主流开源生态
常驻智能体综述 *Always-On Agents* 系统梳理了持久状态的**六大治理维度（权威性 authority、作用域 scope、可变性 mutability、血缘 provenance、可恢复性 recoverability、可执行性 actionability）**与 AOEP-v0 评测协议；*AMA-Bench*（连同社区常用的 *LoCoMo*、*LongMemEval* 等多会话长记忆基准）则以因果图与工具增强检索评估超长程记忆覆盖与溯源。在 2025–2026 工业开源生态中，你还会频繁见到 **Mem0**（轻量跨会话事实提取与检索层）与 **Zep / Graphiti**（时序知识图谱 Temporal KG，原生跟踪**双时间轴**：事实在真实世界生效的 `valid_from / invalid_at` 与系统入库记录的 `recorded_at`，从而精准回答“3 月 5 日才补录进来的 2 月份配置变更”这类跨时间查询）——它们本质上都是上述四层治理思想的不同工程封装。

### 四大主流长程记忆架构选型对照（帮你的项目挑对方案）

| 记忆架构思路 | 核心存储形态 | 人类可直接审查 / Git Diff？ | 防坍塌能力 | 最适合的工程场景 |
| :--- | :--- | :--- | :--- | :--- |
| **纯向量切片库** | 扁平 Embedding 向量块 | 差（碎片难人工维护） | 弱（易新旧冲突） | 仅适合静态只读手册的短期 RAG，**不适合长程记忆** |
| **MemGPT / Letta** | Core 热区 + Archival 冷区工具换页 | 中（需配套查看器） | 中 | 个人长期陪伴助手、需要自主换页的交互对话 |
| **ACE 增量操作手册** | 带 `helpful/harmful` 计数的结构化条目 | 强（JSON/YAML 清晰可读） | **极强**（禁止全量重写） | 频繁踩坑迭代的研发/运维/科研经验库 |
| **Infini Memory + 血缘 DAG** | 主题 Markdown 文档 + `derived_from` 边 | **极强**（原生 Git 协作审查） | **极强**（支持精准撤回） | 团队级常驻智能体、需要高合规可审计的科研与工程平台 |

实现可靠撤回的核心数据结构是 **来源血缘有向无环图（Provenance DAG，即不存在循环依赖的节点-箭头图）**：`原始事件 ep_1042 → 语义结论 sem_03 → 技能脚本 proc_01`。一旦底层记录 `ep_1042` 被判定无效并撤回，治理引擎沿 `derived_from` 反向边精准定位下游受影响节点，自动执行降级或重算。**若仅保存纯文本 Markdown 而未显式维护事件 ID 指针，系统在数据纠错时将无法做到精确撤回。**

![长程记忆血缘 DAG 与异常原始记录撤回传播状态流转图](../assets/diagrams/10b-provenance-dag.svg)

## 10.4 记忆巩固与遗忘数学模型

什么时候让一条偶发经验自然淡出热检索，什么时候将其巩固保留？工程上常借用受艾宾浩斯遗忘曲线启发的指数保留度模型：

$$R(t) = \exp\!\left(-\frac{t - t_{\text{last}}}{S}\right)$$

:::intuition 直观理解：区分特征时间常数 $S$ 与“半衰期”
没学过微积分也能一眼看懂这个指数公式：
- 当天刚验证过的经验（$t - t_{\text{last}} = 0$）：$e^0 = 1.00$（`100%` 新鲜）；
- **经过半衰期 $t_{1/2} = S \ln 2 \approx 0.693\,S$ 天**：保留度恰好降到 `50%`（$R = 0.5$）；
- **过了正好 $S$ 天（特征时间常数）且没人复验**：$e^{-1} \approx 0.368$（只剩约 `36.8%` 热度）；
- 过了 $2S$ 天还没用过：$e^{-2} \approx 0.135$（自然沉入冷归档，不再挤占日常 Top-$k$ 检索席位）。
每当这条经验在**新的独立任务**中被再次验证有效，稳定度 $S$ 乘以放大因子（如 $1.55\times$），它的“保鲜期”就会越来越长，最终沉淀为常驻核心知识。
:::

- 其中 $t_{\text{last}}$ 为该条记忆最近一次在**新的独立任务**中被验证有效的时间，$S$ 为记忆稳定度（**特征时间常数**，即衰减至 $1/e \approx 36.8\%$ 所需天数；对应的半衰期为 $S\ln 2 \approx 0.693\,S$）。
- 每当一条经验被再次独立复验并证实有效时，不仅刷新 $t_{\text{last}} \leftarrow t$，还按巩固因子放大稳定度 $S \leftarrow \alpha S$（例如 $\alpha = 1.55$）。
- 当 $R(t)$ 低于淘汰阈值 $\theta$ 时，将其移出默认 Top-$k$ 热检索范围转入冷归档（**不物理删掉原始日志**，既减少日常检索干扰，又保留完整审计溯源）。

拖动下方滑块调整基础稳定度、巩固次数与淘汰阈值，观察第 30 天保留度如何决定经验是“晋升保留”还是“转入冷归档”：

[[widget:memory-decay]]

## 10.5 动手实战：内嵌实验台 `stage-09`（ACE 增量演化与血缘撤回）

下面的实验台同步自 [labs/09_memory_governance.py](../labs/09_memory_governance.py)。它会定量验证巩固前后第 15 天的保留度变化，调用真实 OpenAI-Compatible 模型扮演 **ACE Curator** 输出结构化增量 `ADD/UPDATE/PRUNE` 补丁，随后模拟作废原始事件 `ep_101`，展示血缘 DAG 如何把仍有独立佐证的 `sem_01` 降级为 `needs_reverification`、把孤立支撑的 `sem_02` 标记为 `retracted`。

[[workbench:stage-09]]

## 思考练习

<details><summary>思考练习 1（定量推导）：某条经验初始稳定度 $S_0 = 8$ 天，热检索淘汰阈值 $\theta = 0.35$。① 若之后从未复验巩固，约多少天后会低于阈值转入冷归档？（提示：$\ln(1/0.35) \approx 1.050$）② 若在第 5 天被独立复验一次使 $S_1 = 1.55 S_0$，则第 15 天时保留度 $R(15)$ 是多少？</summary>

1. **未巩固转冷天数**：由 $\exp(-t / 8) < 0.35$ 取对数得 $t > 8 \times \ln(1/0.35) \approx 8 \times 1.050 = 8.4$ 天。
2. **第 5 天巩固后**：$t_{\text{last}} = 5$，$S_1 = 8 \times 1.55 = 12.4$ 天。到第 15 天经过了 $10$ 天，故：
   $$R(15) = \exp(-10 / 12.4) \approx \exp(-0.806) \approx 0.446 > 0.35$$
   因此该经验继续稳稳保留在热检索集合中。

</details>

<details><summary>思考练习 2（血缘治理状态机）：`sem_01` 的 `derived_from` 列表包含 `[ep_101, ep_102]`。若发现 `ep_101` 数据采集有误而作废，对比“直接物理删除 `sem_01`”与“保留原状不做处理”两者的缺陷，并写出更严谨的状态迁移流程。</summary>

- **直接物理删除**：会同时丢掉有效独立实验 `ep_102` 的佐证价值，造成过度删除。
- **保留原状**：`sem_01` 中的数值结论可能已被错误的 `ep_101` 拉偏，继续标为 `verified` 会持续误导决策。
- **严谨流程**：移除失效引用 `ep_101`，将状态由 `verified` 降级为 `needs_reverification`（暂停自动作为强证据引用）；触发后台整理任务仅基于剩余有效集合 `[ep_102]` 重新评估或重算结论；仅当有效支持集合归零时，才迁移至 `retracted` 撤回归档状态。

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
