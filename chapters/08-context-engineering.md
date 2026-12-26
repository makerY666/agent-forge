---
title: 上下文工程：把每一枚 Token 都花在刀刃上
part: 第三篇 · 上下文工程与长程记忆
subtitle: Quadratic Cost Control, Filesystem-as-Context, Progressive Disclosure, and Compaction
intro: 推导多轮不裁剪历史的平方级 Token 账单公式，系统拆解四层缓存友好型上下文排版、2026 核心范式 Filesystem-as-Context 与渐进式披露、带滞后水位线的四槽位诚实压缩算法，以及子智能体空间隔离契约。
tldr_pain: 长任务既面临 Token 账单呈 $O(T^2)$ 快速攀升与首字延迟恶化，又面临冗长原始日志把核心安全规则淹没而诱发上下文腐烂（Context Rot）。
tldr_idea: 像操作系统调度有限物理内存一样编排上下文窗口：静态前缀钉头以最大化命中 Prefix Cache，海量数据以指针卸载，噪声探索隔离给阅后即焚的子智能体，压缩过程严格区分事实与假设。
tldr_gain: 能定量核算多轮上下文成本与缓存权衡，掌握四槽位结构化 Compaction 规范，并在 `stage-07` 实验台验证百倍指针压缩与真实 API 摘要保真度。
lab: true
workbench: true
---

## 8.1 一笔扎心的数学账：不裁剪历史为何呈平方级 $O(T^2)$ 增长？

第 00 章指出，主流 LLM API 在协议语义上是无状态的，宿主程序每一轮都必须重新打包上传历史消息。假设固定系统规则与工具定义占 $S = 2{,}000$ Token，每一轮工具调用与返回平均新增 $m = 2{,}000$ Token，共运行 $T$ 轮。

如果偷懒将全部历史原样保留，第 $t$ 轮输入 Token 量为 $S + (t-1)m$。跑完 $T$ 轮后的**累计输入 Token 总量**恰好是一个等差数列求和：

$$\text{Total Input}(T) = \sum_{t=1}^{T}\bigl(S + (t-1)m\bigr) = TS + \frac{T(T-1)}{2}\,m$$

:::example 定量推演：20 轮任务“硬堆历史” vs “状态机 + 滚动窗口压缩”
代入 $S = 2{,}000$、$m = 2{,}000$、$T = 20$：
- **不裁剪硬堆历史**：
  $$20 \times 2{,}000 + \frac{20 \times 19}{2} \times 2{,}000 = 40{,}000 + 380{,}000 = 420{,}000\text{ Tokens}$$
  且到第 20 轮时，单次请求输入已膨胀至 40,000 Tokens，TTFT 延迟与注意力稀释同步恶化。
- **改用显式状态机 + 滚动窗口上限（保留最近 3 轮 + 800 Token 结构化摘要）**：
  前 4 轮正常累加（$2{,}000 + 4{,}000 + 6{,}000 + 8{,}000 = 20{,}000$），从第 5 轮起稳态单轮上限封顶在 $2{,}000 + 800 + 3 \times 2{,}000 = 8{,}800$ Tokens，20 轮累计输入降至精确 **`160,800`** Tokens（节省逾六成，且运行 100 轮仍呈线性增长而非平方爆炸）。在真实生产系统中，为避免每轮滑动裁剪反复击穿 Layer 3 前缀缓存，通常会再叠加 8.4 节的**水位线滞后压缩（锯齿状在 30%–70% 间攀升回落）**。
:::

为了把这笔账看得更透彻，下面列出第 1、5、10、15、20 轮在两种策略下的**逐轮上下文体积快照对照**：

| 当前轮次 | 不裁剪硬堆（单轮输入） | 不裁剪累计消耗 | 状态机 + 3 轮滚动封顶（单轮输入） | 封顶模式累计消耗 |
| :--- | :--- | :--- | :--- | :--- |
| **第 1 轮** | `2,000` | `2,000` | `2,000` | `2,000` |
| **第 5 轮** | `10,000` | `30,000` | `8,800` | `28,800` |
| **第 10 轮** | `20,000` | `110,000` | `8,800` | `72,800` |
| **第 15 轮** | `30,000` | `240,000` | `8,800` | `116,800` |
| **第 20 轮** | `40,000` | **`420,000`** | **`8,800`** | **`160,800`** |

可以看到，前 5 轮差距几乎看不出来——这就是为什么很多演示 Demo 在 3 轮内显得一切顺利，而一旦投入 20 轮以上的真实排障任务，账单与延迟就会突然失控。

正如 Anthropic 在《*Effective Context Engineering for AI Agents*》中所总结的：**上下文工程（Context Engineering）的目标并非“尽可能多塞资料”，而是为下一步决策构造“最小且高信号的 Token 集合”。**

![四层上下文编排与子智能体空间隔离架构图](../assets/diagrams/08-context-layers.svg)

## 8.2 四层上下文黄金排版（兼顾缓存命中与注意力近因效应）

将每次发往模型的 Token 序列严格按**变化频率从低到高**排布为四个层次，可同时优化 KV Prefix Cache 命中率与第 03 章提到的“U 型遗忘曲线”：

| 层级 | 放置内容 | 变化频率 | 核心工程意图 |
| :--- | :--- | :--- | :--- |
| **Layer 1（最前）** | 系统身份、不可变安全约束、输出格式契约 | 永不变 | 字节级稳定，持续命中前缀缓存 |
| **Layer 2** | 当前阶段所需的工具 Schema（**按名称排序后确定性序列化**） | 阶段内不变 | 避免无序抖动击穿缓存，避免无关工具稀释注意力 |
| **Layer 3** | 结构化历史摘要 + 检索精排后的少量证据片段（含出处 ID） | 偶尔更新 | 提供必要背景，绝不塞入未经筛选的整页原始日志 |
| **Layer 4（最末）** | 紧凑显式 `state` JSON + 最近 $k$ 轮完整交互 + 当前目标 | 每轮必变 | 利用注意力**近因效应（Recency）**强化最新约束，且不影响前 3 层缓存 |

你可以拖动下面交互分配器中的各层滑块，直观感受失控的原始日志如何压缩可用推理空间并诱发 Context Rot，再点击一键治理按钮查看信噪比改善：

[[widget:context-budget]]

:::tip 生产预算分配经验：云端物理窗口已达 128K–1M，为何单轮仍要控住“有效高精工作预算”？
2026 年主流大模型 API 的**物理上下文上限**普遍高达 `128K–1M+` Token，但这绝不意味着应该放任每轮对话无限膨胀！原因有三：① **上下文腐烂（Context Rot）**：无关历史越多，中段约束被注意力稀释得越严重；② **平方级账单与高尾延迟**：即便有 Prefix Cache，未命中的动态长尾仍按轮次累计计费，且推理模型的内部 Thinking Tokens 动辄额外消耗 `2K–8K`；③ **突发报错缓冲**：某次工具意外吐出大段堆栈需要留出余量。

因此一线工程通常给单轮活跃工作区设定一个远小于物理上限的**有效高精预算（例如 `32K`–`64K` 软上限，并预留 35%+ 呼吸区）**。以下是一套经实战检验的 `32K` 活跃工作预算示范配比（大窗口下可按同比例缩放）：
- **Layer 1（静态规则与安全护栏）**：约 `2K`（6%）
- **Layer 2（按需挂载的工具 Schema）**：约 `3K`（9%）
- **Layer 3（诚实压缩摘要 + 精排 RAG 证据）**：约 `5K`（16%）
- **Layer 4（最新显式状态 JSON + 最近 3 轮原文）**：约 `8K`（25%）
- **预留呼吸区（Thinking Tokens + 本轮输出 + 突发报错缓冲）**：约 **`14K`（44%）**
:::

## 8.3 2026 核心范式：Filesystem-as-Context 与渐进式披露

面对现代软件仓库、长篇文档与大规模数值监测数据，2025–2026 年的顶尖智能体架构普遍收敛到两条高度互补的上下文策略：

### 1. Filesystem-as-Context（指针优于载荷 + 自动输出卸载）
当工具返回值超过阈值（例如 4 KB 或 1,000 行）时，宿主执行层不应把整块载荷直接塞回 `messages` 列表，而是自动将其**落盘保存至本地工作区文件或对象存储**（如 Parquet、HDF5、Zarr 或临时 `.log`），仅向模型回传一份极短的元数据信封（Pointer）：

```json
{
  "uri": "uri://runs/scan07.json",
  "sha256": "sha256:a91f3c2b8d10",
  "rows": 5000,
  "preview": "head=0.5000,0.5010,0.5020 ... (4997 more)",
  "hint": "数据体积较大，请调用分析脚本工具按 URI 读取并计算统计量"
}
```

如果模型确实需要局部细节，它可以调用分页工具（例如 `read_lines(uri, start=120, end=180)`）或提交向量化 Python 分析脚本（`CodeAgent` 计算卸载），把原始数据留在磁盘与沙箱内存中，只让百余 Token 的精炼结论——以及在视觉诊断场景下**降采样后的轻量诊断缩略图 PNG**（多模态工具回执，保留原始高清 TIFF/HDF5 在磁盘上）——进入窗口。下面是一段可直接接入执行网关的**自动输出卸载拦截器**参考代码：

```python
import hashlib, json, os

def maybe_offload_tool_output(raw_text: str, run_dir: str, max_inline_bytes: int = 4096) -> str:
    encoded = raw_text.encode("utf-8")
    if len(encoded) <= max_inline_bytes:
        return raw_text
    digest = hashlib.sha256(encoded).hexdigest()[:12]
    out_path = os.path.join(run_dir, "tool_out_{}.txt".format(digest))
    with open(out_path, "wb") as f:
        f.write(encoded)
    lines = raw_text.splitlines()
    envelope = {
        "offloaded": True,
        "uri": out_path,
        "sha256": "sha256:" + digest,
        "bytes": len(encoded),
        "lines": len(lines),
        "preview_head": "\n".join(lines[:5])[:240],
        "hint": "输出过大已落盘，请使用 read_lines 或分析脚本按需查阅。",
    }
    return json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
```

### 2. 渐进式披露（Progressive Disclosure）
与第 05 章的 `SKILL.md` 及第 04 章的动态工具检索一脉相承，渐进式披露采用三级按需加载模型：**常驻轻量索引（几十 Token）→ 命中后按需加载正文规程 → 复杂流程直接调外置脚本执行**。这一思想从根本上避免了“为了预防万一而提前把所有说明书一次性塞满上下文”。

### 3. 主流服务商 Prompt Caching 机制差异速查
工程落地时需留意不同推理服务的缓存触发策略（以各家最新官方文档为准）：
- **自动前缀匹配型（如 DeepSeek、OpenAI）**：服务端自动对逐字节一致的开头前缀执行分块命中（例如按 64 或 128 Token 对齐），无需额外标注，但须确保工具顺序与 JSON 键序完全固定；
- **显式断点标注型（如 Anthropic）**：允许在 System Prompt 或工具定义末尾显式放置 `cache_control` 断点，清晰界定可复用前缀并掌控缓存生命周期（**TTL，Time To Live，即到期自动失效清理的倒计时**，如 5 分钟或 1 小时）。

## 8.4 结构化压缩（Compaction）与水位线滞后策略

当上下文使用率逼近上限时，需要触发历史压缩（Compaction）。如果只是笼统地要求大模型“总结一下刚才做了什么”，极易发生两类隐蔽失真：
1. **传话失真（Epistemic Collapse）**：原始日志写着 `响应变慢，可能与上游限流有关（尚未复查监控）`；粗暴摘要改写成 `原因：上游限流导致响应变慢`。随后十余轮里模型都会把这个未证实猜测当成铁证去排查，错过真正根因。
2. **负经验丢失**：摘要只保留了“当前目标”，抹掉了“之前试过哪些错误方案”，导致模型失忆后重新走同一条死胡同。

因此，工程级 Compaction 模板应当保留**最近 $k$ 轮完整收据不压缩**，仅对更早轮次执行分槽位折叠，并强制标注认识论状态：

```text
1. 原封不动保留：Layer 1 系统规则 + 最新显式 state JSON（含 hash、verify_status、预算）
2. 原封不动保留：最近 k = 3 轮完整 tool_calls 与收据（维持短期连贯排错手感）
3. 更早历史（1..T-k）强制按四个槽位折叠：
   - [VERIFIED FACTS]（仅限具备客观工具收据证实的结论，须附 hash 或行号引用）
   - [FAILED ATTEMPTS]（已失败路径与简短错误码，防止重复踩坑）
   - [OPEN HYPOTHESES]（尚未核实的猜测，严禁混写成既定事实）
   - [KEY FILE POINTERS]（关键文件路径、行号范围与数据 URI）
```

:::example 实景对比：同一段 10 轮排障历史，粗暴摘要 vs 四槽位诚实压缩
- **原始日志片段**：第 3 轮实测 `p95 = 420 ms`（`sha256:a1b2`）；第 5 轮尝试把并发从 4 改到 8 导致大量 `HTTP 429` 失败；第 7 轮模型顺嘴猜了一句“怀疑可能是机房供电电压波动，但尚未检查电源监控”。
- **糟糕的自由摘要**：“经过排查，当前系统延迟 420ms，由机房供电电压波动引发。接下来继续优化并发配置。”（既把未证实猜想写成了铁证，又删掉了并发调到 8 已经撞 429 的负经验。）
- **四槽位诚实压缩输出**：
  - `[VERIFIED FACTS]`：实测 `p95 = 420 ms`（`receipt:a1b2`）。
  - `[FAILED ATTEMPTS]`：并发调至 `8` 触发 `HTTP 429` 限流（禁止重复尝试无退避增并发）。
  - `[OPEN HYPOTHESES]`：供电波动猜测（**尚未查电源监控，未证实**）。
  - `[KEY FILE POINTERS]`：`uri://runs/scan07.json`（5,000 点原始曲线，已落盘）。
:::

### 为何采用水位线滞后（Hysteresis）而非“每轮压缩”？（附 2026 签名冲突深坑）
每一次触发压缩都会改写 Layer 3 内容，**这会导致 Layer 3 及之后的 KV Prefix Cache 在压缩那一轮失效重算**。如果每增加 1 轮就压缩 1 次，系统不仅会付出高频摘要调用成本，还会反复击穿缓存。成熟做法就像家用空调温控器的**滞后回差（Hysteresis）**（26℃ 才开制冷、一口气降到 24℃ 再停机，绝不在 25℃ 反复开关）：设定高位触发线（如活跃预算占用达 `70%`）与低位目标线（如一次性折叠回 `30%`），在两线之间保持历史只追加（Append-Only），最大化复用前缀缓存（见下方 Fig. 08b 对比）。另外，2025–2026 年 Anthropic 与 OpenAI 也在 API 层推出了原生的**服务端自动压缩 / Context Editing**（自动清理过期冗长 `tool_result`），与客户端滞后策略理念相通。

![水位线滞后压缩 30%–70% 锯齿曲线 vs 滑动窗口 KV 缓存击穿对比图](../assets/diagrams/08b-hysteresis-compaction.svg)

:::warning 2026 实战必避深坑：Compaction 压缩边界与 Thinking 签名冲突！
如果你在压缩历史时使用的是带密码学推理签名的模型（如 Anthropic Claude 交错思考的 `signature` 块），**严禁在替换掉早期对话前缀后，把压缩前残留的旧 signed thinking block 原封不动留给下游轮次**！因为服务端会拿新的历史前缀重新校验签名，旧前缀已被摘要取代，立刻触发 `HTTP 400: Invalid signature in thinking block`。正确做法是在跨越 Compaction 边界时，**显式剥离压缩点之前残留的旧 thinking/redacted_thinking 块**，仅保留摘要之后的活跃轮次签名。
:::

| 上下文水位区间 | 运行策略 | Prefix Cache 状态 | 摘要调用开销 |
| :--- | :--- | :--- | :--- |
| `< 70%`（正常增长） | 只追加新轮次，不动历史 Layer 3 | 持续命中前 $t-1$ 轮全部前缀 | 无 |
| `>= 70%`（触发阈值） | 保留最近 $k$ 轮，折叠更早历史至 `~30%` | 仅本次在 Layer 3 处重算一次 | 触发 1 次 |
| 折叠回 `30%` 后 | 恢复只追加模式，再次积累至 70% | 随后连续多轮重新享受高命中率 | 无 |

### 用 35 行 Python 实现带水位线滞后的压缩调度器

下面这段完整可复用的调度器展示了如何把“滞后回差 + 保留最近 `k` 轮 + 四槽位诚实折叠”写成一个清晰模块：

```python
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Tuple

@dataclass
class HysteresisCompactor:
    window_budget: int = 32000
    high_ratio: float = 0.70   # 涨到 70%（22,400 tok）才触发压缩
    low_ratio: float = 0.30    # 目标压回至 <= 30%（9,600 tok）
    keep_recent_turns: int = 3 # 默认保留最近 3 轮完整收据，必要时动态收缩防死循环压缩
    summary_slots: Dict[str, List[str]] = field(default_factory=lambda: {
        "VERIFIED_FACTS": [], "FAILED_ATTEMPTS": [], "OPEN_HYPOTHESES": [], "KEY_POINTERS": []
    })
    compaction_count: int = 0

    def estimate_tokens(self, messages: List[Dict[str, Any]]) -> int:
        # 同时计入 content 与 tool_calls JSON，生产中优先直接读 API 返回的 usage.prompt_tokens
        return sum(max(1, len(json.dumps(m, ensure_ascii=False)) // 3) for m in messages)

    def maybe_compact(
        self, static_prefix: List[Dict[str, Any]], history_turns: List[Dict[str, Any]], summarize_fn: Callable
    ) -> Tuple[List[Dict[str, Any]], bool]:
        static_tok = self.estimate_tokens(static_prefix)
        used = static_tok + self.estimate_tokens(history_turns)
        if used < int(self.window_budget * self.high_ratio) or len(history_turns) <= 1:
            return history_turns, False  # 水位健康：只追加不动历史，保住 KV Prefix Cache

        # 1. 剥离头部已有的 [COMPACTED_SUMMARY]（及配套衔接消息），严禁把旧摘要当成原始日志再次喂给 summarize_fn
        turns = list(history_turns)
        if turns and str(turns[0].get("content", "")).startswith("[COMPACTED_SUMMARY]"):
            turns = turns[1:]
            if turns and turns[0].get("role") == "assistant" and turns[0].get("content") == "[COMPACTED_ACK]":
                turns = turns[1:]
        if len(turns) <= 1:
            return history_turns, False

        # 2. 先估算摘要本身占用的 Token 预算，确保压后总水位真正回落至 low_ratio
        est_summary_tok = max(300, len(json.dumps(self.summary_slots, ensure_ascii=False)) // 3 + 120)
        target_hist_tok = max(800, int(self.window_budget * self.low_ratio) - static_tok - est_summary_tok)
        keep_n = min(self.keep_recent_turns, len(turns) - 1)
        while keep_n > 0 and self.estimate_tokens(turns[-keep_n:]) > target_hist_tok:
            keep_n -= 1
        # 不截断在 tool 回执中间：若起点落在 tool，先尝试回溯到所属 assistant(tool_calls)，超预算则整组折叠
        if keep_n > 0 and turns[-keep_n].get("role") == "tool":
            expand = keep_n
            while expand < len(turns) and turns[-expand].get("role") == "tool":
                expand += 1
            if turns[-expand].get("role") != "tool" and expand < len(turns) and self.estimate_tokens(turns[-expand:]) <= target_hist_tok:
                keep_n = expand
            else:
                keep_n = 0

        split_idx = len(turns) - keep_n
        older, recent = turns[:split_idx], turns[split_idx:]
        self.summary_slots = summarize_fn(self.summary_slots, older)
        self.compaction_count += 1
        compact_msg = {"role": "user", "content": f"[COMPACTED_SUMMARY]\n{json.dumps(self.summary_slots, ensure_ascii=False)}"}
        # 3. 保持严格 user/assistant 角色交替（若 recent 首条已是 user，插入轻量 assistant 确认承接）
        bridge = [{"role": "assistant", "content": "[COMPACTED_ACK]"}] if recent and recent[0].get("role") == "user" else []
        return [compact_msg] + bridge + recent, True
```

留意这段代码为什么比“每轮滑动删掉最早 1 条消息（Sliding Window）”高明得多：滑动窗口每轮都在改写消息列表的头部，导致**每一轮都在击穿 KV Prefix Cache**；而滞后压缩在两次触发之间的十几轮里严格只做尾部追加，既省下了大量摘要调用费，又吃满了服务端前缀缓存折扣。

## 8.5 子智能体空间隔离契约（Spatial Quarantine）

当主智能体需要翻阅十几篇参考资料或排查一段 3,000 行的构建日志时，与其将大量中间噪声吞进主窗口，不如派发一个**阅后即焚的临时子智能体（Subagent）**。子智能体在独立的干净上下文中完成检索与试错，结束后销毁其庞大草稿，仅按严格契约向主窗口回传紧凑情报：

```json
{
  "subtask": "核查 ERR-429 限流退避规范",
  "conclusion": "须优先遵循 Retry-After 头，否则使用带 Full Jitter 的指数退避，最多重试 3 次。",
  "confidence": "verified",
  "evidence_refs": ["api_gateway_manual.md#L118-L134"],
  "unresolved": "文档未说明多租户并发配额的独立突发阈值"
}
```

### 子智能体回传防失真核查表
- `conclusion` 是否把尚未证实的猜测误写成确定事实（检查与 `confidence` 标签是否一致）？
- `evidence_refs` 是否精确到可回查的文件路径、行号或数据哈希，而非模糊写“来自手册”？
- `unresolved` 是否诚实列出了未能确认、存在版本歧义或权限受限未查到的内容？
- 返回载荷长度是否严格受控（如不超过 300 Tokens），若超出是否已落盘改传指针？

需要注意：**空间隔离存在有损转述风险**——子智能体可能按自己对子任务的局部理解漏掉某个与主任务暗中关联的细节。因此，回传契约中强制保留 `evidence_refs`（精确出处指针）与 `unresolved`（未核实/存疑点）尤为重要，主智能体在遇到前后矛盾时可按指针直接回读原文核验。

### 什么时候派子智能体隔离，什么时候应该留在主窗口？

| 典型任务形态 | 推荐策略 | 背后原因 |
| :--- | :--- | :--- |
| 在 30 篇论文或 50 个日志文件中查找特定错误码线索 | **强烈推荐 Subagent 隔离** | 95% 中间检索结果是噪声，用完即弃不污染主线 |
| 并发调研 3 个互相独立的开源方案做对比表 | **强烈推荐 Subagent 并行** | 既压低总耗时，又防止三套文档术语互相串味 |
| 修改紧密耦合的核心模块接口（涉及 5 个互相调用的文件） | **留在主窗口 + 分页精读** | 子智能体看不到全局依赖，有损摘要极易导致接口签名对不上 |
| 只需要调 1 次工具就能完成的简单查询 | **直接主窗口调用** | 额外开子智能体反而多付一轮启动延迟与系统提示开销 |

## 8.6 动手实战：内嵌实验台 `stage-07`（四层编排、指针卸载与诚实压缩）

下面的实验台同步自 [labs/07_context_engineering.py](../labs/07_context_engineering.py)。它演示了 5,000 行原始传感器数组（含 4 个真实尖峰）如何通过确定性统计 + Pointer-over-Payload 信封实现逾 180 倍体积压缩，并调用真实 OpenAI-Compatible 模型执行四槽位诚实压缩，检验模型是否准确把“供电干扰”保留在 `[OPEN HYPOTHESES]` 而非误写成已证实结论。

[[workbench:stage-07]]

## 思考练习

<details><summary>思考练习 1（定量推导）：某长任务固定规则占 $S = 3{,}000$ Tokens，每轮新增观测 $m = 1{,}500$ Tokens。若完全不裁剪并连续运行 $T = 40$ 轮，第 40 轮**单轮**输入是多少？40 轮**累计**输入总计多少？同时说明水位线滞后策略在节省缓存失效成本上的直觉。</summary>

1. **第 40 轮单轮输入**：$3{,}000 + 39 \times 1{,}500 = 61{,}500$ Tokens。
2. **40 轮累计输入**：
   $$40 \times 3{,}000 + \frac{40 \times 39}{2} \times 1{,}500 = 120{,}000 + 1{,}170{,}000 = 1{,}290{,}000\text{ Tokens}$$
3. **滞后策略价值**：压缩会改写 Layer 3 引发一次性前缀缓存失效重算。若采用“涨至 70% 水位才一次性压至 30%”而不是每轮滑动删改，在两次压缩之间的数十轮内都能保持前缀只追加，持续享受高比例 KV Prefix Cache 命中。

</details>

<details><summary>思考练习 2（隐蔽故障诊断）：某工程师为了节省摘要长度，在四槽位压缩模板中删去了 `[FAILED ATTEMPTS]`，仅保留 `[VERIFIED FACTS]` 与当前目标。请推演任务在后续 10 轮最可能出现的病理循环。</summary>

系统容易陷入**失忆式循环（Amnesic Loop）**：模型在第 5 轮尝试方案 X 并失败，第 12 轮压缩把失败记录丢弃后，第 13 轮模型在相似上下文下又认为“方案 X 看起来很合理”，于是再次发起相同尝试，直至消耗完预算。简短保留“已尝试路径 + 失败原因码”是打破长程死循环的关键负经验索引。

</details>

<details><summary>思考练习 3（隔离契约权衡）：把大量探索任务外包给临时子智能体能显著降低主窗口噪声，但会带来哪项主要信息风险？在什么类型的任务中反而不应过度拆分子智能体？</summary>

主要风险是**有损转述失真（Lossy Handoff）**——子智能体难以预知哪些边缘细节会影响主任务后续步骤。对于**强耦合、高度依赖全局跨文件上下文一致性的任务**（例如重设计多个互相引用的核心接口），过度拆分子智能体反而容易造成各子视图彼此矛盾，不如由单个主上下文配合精确分页读取与结构化笔记直接完成。

</details>

:::summary 本章核心回顾
- **平方级账单**：不裁剪的多轮历史累计 Token 呈 $O(T^2)$ 增长，需配合显式状态机与滚动窗口控制在可控线性区间。
- **四层排版**：静态规则（最前吃缓存）→ 排序固定工具 Schema → 摘要与精排证据 → 动态状态 JSON 与最近 $k$ 轮（最末吃近因效应）。
- **2026 核心范式**：Filesystem-as-Context（指针优于载荷）+ 渐进式披露（按需加载）+ 水位线滞后压缩。
- **诚实压缩与空间隔离**：强制分离 `[VERIFIED FACTS]`、`[FAILED ATTEMPTS]`、`[OPEN HYPOTHESES]` 与 `[KEY FILE POINTERS]`；子智能体回传须保留原文引用指针。
:::

延伸阅读：[Anthropic · Effective Context Engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)、[ACE: Agentic Context Engineering (2025)](https://arxiv.org/abs/2510.04618)。
