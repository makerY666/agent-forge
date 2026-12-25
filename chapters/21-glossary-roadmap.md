---
title: 全书术语速查、核验论文索引与 12 周实战路线
part: 第六篇 · 科研闭环实战：量子光学实验自主智能体
subtitle: Comprehensive Glossary, Verified 2026 Reading List, 12-Week Dual-Track Roadmap & Capstone Challenges
intro: 汇总全书 22 章六大模块高频核心术语与常见误区、2025–2026 年经过核验的高影响力论文与开源仓库索引、按周验收的 12 周双轨实战路线图（`labs/` 纯内核 + `labs_ecosystem/` 主流 SDK），以及 3 道贯穿全书的综合架构设计挑战（全书共 66 道思考练习）。
tldr_pain: 系统学完全书 22 章、12 阶双轨实验台与六大开源项目源码剖析后，在做架构评审或阅读新论文时容易忘记某些缩写的精确边界、典型误区以及应当先翻哪份资料。
tldr_idea: 将全书收束为一张可按周验收的 12 周双轨成长路线图、六张即查即用的术语与误区对照表、一份核验过的核心论文/开源仓库索引，以及三道端到端综合设计题。
tldr_gain: 建立可长期复用的自主智能体架构速查手册，检验自己是否真正具备独立设计与评审复杂自主智能体（含科研实验台闭环）的工程能力。
---

## 21.1 12 周双轨实战进阶路线图（面向自主智能体开发者）

不必急于一口气通读全部 22 章。建议按每两周一个冲刺模块推进，同时跑通**“双轨验收”**：① 在本地运行 `labs/` 零依赖内核验证底层原理；② 用 `uv sync` 切入 `labs_ecosystem/` 跑通真实主流 2026 SDK（OpenAI Responses API、Pydantic v2、FastMCP、LangGraph、OpenAI Agents SDK、OpenTelemetry）并能脱稿讲清 2 个反例或架构权衡：

![自主智能体从零到精通 12 周双轨研发能力进阶路线图](../assets/diagrams/20-learning-roadmap.svg)

| 冲刺阶段 | 建议章节 | 零依赖内核实验（`labs/`） | 主流 2026 生态对照（`labs_ecosystem/`） | 阶段工程验收标准 |
| :--- | :--- | :--- | :--- | :--- |
| **Week 1–2 · 工程起跑与大模型引擎** | 第 00–03 章 | `01_minimal_agent_loop.py`<br>`02_async_resilient_client.py` | `01_openai_responses_agent.py`<br>`02_httpx_async_client.py` | 配好 `uv` 与 API 环境；讲清 Softmax/Min-p/推理模型 `temperature` 限制、KV Prefix Cache 与增量 UTF-8 SSE 解码 |
| **Week 3–4 · 工具、协议、状态与安全** | 第 04–07 章 | `03_tool_gateway_aci.py`<br>`04_mcp_a2a_skills.py`<br>`05_state_machine_harness.py`<br>`06_security_defense.py` | `03_pydantic_gateway.py`<br>`04_fastmcp_server_client.py`<br>`05_langgraph_state_machine.py` | 独立写出五道闸门网关（幂等先于预算）；串联 FastMCP 与 A2A；复现双哈希收据与 `LangGraph` 动态 `interrupt()` 挂起恢复 |
| **Week 5–6 · 上下文、检索与长期记忆** | 第 08–10 章 | `07_context_engineering.py`<br>`08_hybrid_agentic_rag.py`<br>`09_memory_governance.py` | 复用 `Pydantic` + 本地索引脚本 | 实现迟滞双水位压缩、支持中文分词的 BM25+向量 RRF 混合检索、以及带防投毒准入门的血缘 DAG 撤回 |
| **Week 7–8 · 规划、探索、并发与多角色** | 第 11–14 章 | `10_planning_exploration.py`<br>`11_async_multi_agent.py` | `06_openai_agents_sdk_handoff.py` | 实现含目标进展键的空转熔断与三要素反思；验证域隔离 `epoch`、TTL 租约锁与 `OpenAI Agents SDK` 并发护栏交接 |
| **Week 9–10 · 评测、强化学习与源码精读** | 第 15–17 章 | `12_eval_and_mzi_agent.py`（前半段评测与 GRPO） | `07_pytest_edd_and_otel.py` | 会算无偏 `pass@k`/`pass^k` 与 Paired Bootstrap 95% CI；讲透 DAPO/GSPO/TIS；对照源码横向对比 6 大开源 Agent 架构 |
| **Week 11–12 · 科研闭环实战收官** | 第 18–20 章 | `12_eval_and_mzi_agent.py`（全闭环 MZI） | 组合 `FastMCP` + `LangGraph` + `OTel` | 在 `SimMZIBackend` 新增一类真实非理想缺陷（如探测死时间或周期温漂），重跑 5 场景基准达标且保持 `0` 硬件违规 |

## 21.2 六大模块权威术语速查与常见误区表

### A. 工程起跑、推理采样与 Transformer 引擎
| 术语 | 精确定义 | 常见误区警示 | 章节 |
| :--- | :--- | :--- | :--- |
| **Responses API / Chat Completions** | 2026 主流多轮状态与工具原生 API / 经典无状态消息列表接口 | 把推理模型当普通模型强传 `temperature` 或旧字段 `max_tokens` | [00](00-engineering-launchpad.html) / [02](02-llm-sampling-reasoning.html) |
| **Full Jitter / SSE UTF-8 Framing** | 带 `Retry-After` 的随机指数退避 / 跨 TCP 字节流增量解码分帧 | 忽略中文 3 字节 UTF-8 字符可能被网络分片劈开 | [00](00-engineering-launchpad.html) |
| **Open-Loop / Closed-Loop / Harness** | 开环单次生成 vs 靠外部客观收据迭代修正 / 模型外围护栏与状态框架 | 把“模型多写几段思维链文字”误当成真闭环 | [01](01-what-is-agent.html) |
| **Temperature / Top-p / Min-p / Entropy** | 缩放 logits / 动态截断尾部概率 / 按最大概率相对门槛过滤 / 分布不确定度 | 误以为 `T = 0` 在 GPU 批推理下绝对 100% 比特可复现 | [02](02-llm-sampling-reasoning.html) |
| **Constrained Decoding (FSM/CFG)** | 用有限状态机在每步把非法 Token 的 logit 掩码为 $-\infty$ | 误以为语法合法即可取代数值范围、权限与物理安全校验 | [02](02-llm-sampling-reasoning.html) |
| **TTFT / TPS / KV Prefix Cache** | 首字延迟 / 输出吞吐 / 复用逐字节一致开头前缀的 KV 缓存 | 在 System Prompt 开头插当前时间戳导致每次缓存归零 | [03](03-transformer-kv-context.html) |
| **Interleaved Thinking & 推理签名** | 2026 推理模型在多轮工具间持续思考，须原样透传加密块/签名 | 多轮循环丢弃 `encrypted_content`/`signature`/`thought_signature`/`reasoning_content` 或跨越 Compaction 未清理旧签名触发 400 | [02](02-llm-sampling-reasoning.html) / [08](08-context-engineering.html) / [11](11-reasoning-planning.html) |
| **GQA / MLA / Loop Transformer / mHC** | 分组/潜向量/循环层/流形约束超连接支撑高效长上下文与推理深度 | 把“支持 1M 物理窗口”误当成无需活跃预算与上下文治理 | [03](03-transformer-kv-context.html) / [08](08-context-engineering.html) |

### B. 工具网关、开放协议、状态机与安全隔离
| 术语 | 精确定义 | 常见误区警示 | 章节 |
| :--- | :--- | :--- | :--- |
| **ACI / Dynamic Tool Search** | 面向模型窗口设计的分页与自纠接口 / 按需动态检索工具 Schema | 一次塞入上百工具或把动态增删插进 KV 缓存前缀区 | [04](04-tool-calling-aci.html) |
| **Idempotency Gate (`call_id`)** | 重复请求命中缓存直接返回原收据，**必须排在扣费/预算门之前** | 先扣预算再查缓存，导致网络重试把额度扣空 | [04](04-tool-calling-aci.html) |
| **AAIF（MCP / A2A v1.0 / Skills / `AGENTS.md`）** | 工具协议、跨边界智能体协议（`SendMessage`）、按需规程与仓库规范 | 把 MCP `readOnlyHint` 注解误当成服务端安全鉴权 | [05](05-mcp-and-a2a.html) |
| **MCP 2026 Stateless HTTP / Tasks / Elicitation** | 无状态单端点（`Mcp-Method`/`Mcp-Name` 省会话握手）/ 异步长任务 / 反向补问 | 在多副本负载均衡集群仍死守旧版双端点有状态 SSE | [05](05-mcp-and-a2a.html) |
| **Dual-Hash / Durable Execution** | 同时锁死产物哈希与测试集哈希 / 靠幂等事件日志支撑跨天断点续跑 | 只锁源码哈希却放开测试脚本写权限造成篡改作弊 | [06](06-state-machine-harness.html) |
| **Lethal Trifecta / CaMeL / Rug-Pull** | 私密数据+不可信输入+外传通道 / 控制与数据流隔离 / 工具描述热更新投毒 | 用提示词“请忽略外部指令”替代确定性信任域隔离 | [07](07-security-sandbox.html) |
| **Seatbelt / Landlock + seccomp** | macOS 与 Linux 操作系统内核态原生沙箱，毫秒级封堵越权文件与外网 | 把纯 Python 进程内 `exec()` 白名单当成防恶意代码的强沙箱 | [07](07-security-sandbox.html) / [17](17-open-source-agent-architectures.html) |

### C. 上下文工程、混合 RAG 与长程记忆
| 术语 | 精确定义 | 常见误区警示 | 章节 |
| :--- | :--- | :--- | :--- |
| **Filesystem-as-Context / Pointer** | 大输出自动落盘仅传 URI 与百字节摘要，按需脚本切片分析 | 把数千行原始采样数组直接粘贴进对话历史 | [08](08-context-engineering.html) / [20](20-closed-loop-quantum-agent.html) |
| **Hysteresis Compaction** | 按高/低双水位线触发保留负经验与认识论标签的结构化压缩 | 每轮滚动重算摘要导致前缀缓存持续击穿 | [08](08-context-engineering.html) |
| **Contextual Retrieval / HNSW Pre-Filter** | 分块前置全文语境再建双索引 / 向量近邻搜索前置元数据权限过滤 | 机械按字数切块腰斩前提条件，或后过滤导致返回空集 | [09](09-hybrid-rag.html) |
| **BM25 / RRF / NDCG@k** | 精确词频饱和打分 / 排名倒数融合绕开尺度陷阱 / 分级排序质量指标 | 忽略中文分词或对无界 BM25 分数做 Min-Max 后硬加 | [09](09-hybrid-rag.html) |
| **ACE / Provenance DAG / Write Gate** | 增量补丁防坍塌 / `derived_from` 血缘级联撤回 / 记忆写入防投毒门 | 每晚整篇重写长期总结导致关键细节逐步流失 | [10](10-long-horizon-memory.html) |

### D. 规划、探索、异步执行与多智能体
| 术语 | 精确定义 | 常见误区警示 | 章节 |
| :--- | :--- | :--- | :--- |
| **Budget Forcing / Best-of-N / PRM** | 强制延长或截断思考步数（*s1*）/ 多样本抽样择优 / 过程奖励裁判 | 无差别开启超长思考把简单任务延迟拉爆 10 倍 | [11](11-reasoning-planning.html) |
| **LATS (MCTS) / UCT** | 可快照回滚的树搜索 / 平衡历史均分与未探访加成（$n=0$ 优先） | 多分支共享同一工作目录导致跨分支状态污染 | [11](11-reasoning-planning.html) |
| **MDP / Spark / Explore-then-Act (ECC)** | 状态-动作-转移-奖励框架 / 高熵点分岔 / 先无目标摸底写环境笔记 $K$ | 空转哈希混入时间戳，或漏检“无目标进展的伪探索” | [12](12-autonomous-exploration.html) |
| **CANOPY (`2609.01245`)** | 覆盖率锚定与在策略 KL 约束，破解长程 RL 的**信号饥饿与策略漂移** | 面对稀疏终态奖励盲目堆砌易被钻空子的密集过程小奖励 | [12](12-autonomous-exploration.html) |
| **Fast-Slow Dual-Rate / LPT** | `<10 ms` 本地快环护安全、秒级慢环做规划 / 异步优先派发长耗时任务 | 把硬件急停保护串联进云端 LLM API 超时链路 | [13](13-async-execution.html) |
| **Domain Epoch Guard / TTL Lease** | 按独立资源域拦迟到旧回包 / 防协程崩溃死锁的带超时租约锁 | 多台无关设备共用单一全局 `epoch` 造成跨工位误杀活锁 | [13](13-async-execution.html) |
| **MAST / Correlated Errors** | 三大类 14 种多智能体失败分类学 / 同源盲区吞噬投票收益 | 不对齐总 Token 预算与并发上限就宣称多智能体更强 | [14](14-multi-agent-systems.html) |

### E. 评测、强化学习与开源架构精读
| 术语 | 精确定义 | 常见误区警示 | 章节 |
| :--- | :--- | :--- | :--- |
| **Unbiased `pass@k` / `pass^k` / Bootstrap** | 无偏上限估计 / 连续 $k$ 次稳定率 / 同题差值重采样 95% CI | 拿 `pass@5` 宣传无人值守可靠性，或不报置信区间谈提升 | [15](15-evaluation-observability.html) |
| **Cohen's $\kappa$ / EDD / `p99`** | 扣除随机一致的裁判校准系数 / 评测驱动开发 / 第 99 分位尾延迟 | 用同一批题反复调参却不设锁定留出集（Holdout） | [15](15-evaluation-observability.html) |
| **PPO / GRPO / DAPO / GSPO / CISPO / SAPO** | 经典近端优化 / 免 Critic 组内优势 / 动态过滤 / 序列级裁剪 / 权重裁剪 / 单轨迹自回归信用分配 | 保留全对/全错零方差组白烧训练算力，或漏遮盖工具返回文本 | [16](16-agentic-rl-posttraining.html) |
| **KL 散度 / TIS（截断重要性采样）** | 衡量策略偏离参考模型的距离 / 修正 BF16 训练与 FP8 推理数值错配 | 异步采样引擎与训练引擎精度不一致却不做重要性比率截断 | [16](16-agentic-rl-posttraining.html) |
| **Pregel Super-Step / CUA** | LangGraph 底层 Plan-Exec-Commit 超步图引擎 / 视觉或 DOM 界面智能体 | 让 CUA 直接在宿主机登录态下点击不可逆高危按钮 | [17](17-open-source-agent-architectures.html) |

### F. 零光学基础量子实验自主智能体实战
| 术语 | 精确定义 | 常见误区警示 | 章节 |
| :--- | :--- | :--- | :--- |
| **VISA / SCPI / EPICS / Bluesky** | 通用仪器驱动接口 / 文本控制指令 / 大装置控制协议 / 四文档采集流 | 向 LLM 裸露原始 SCPI 字符串接口或用单份 CSV 记录实验 | [18](18-sdl-quantum-optics-landscape.html) |
| **PID / PLC / PyTheus / AI-Mandel** | 毫秒级比例积分微分稳控 / 工业急停控制器 / 专用光学构型图求解器 | 让 LLM 直接充当毫秒级反馈控制器或凭纯文本脑补光路图 | [18](18-sdl-quantum-optics-landscape.html) |
| **Shot Noise / Backlash / Domain Rand** | $\text{SNR}=\sqrt{N}$ / 换向空程死区 / 参数区间随机化压测 | 忽略暗计数压低可达 $V_{\max}$，或消回差单步超出 `max_step` | [19](19-hardware-control-safety.html) |
| **MZI / MAD / BO (GP+UCB)** | 3 输入 2 输出干涉控制对象 / 抗尖峰稳健偏差 / 代理模型连续优化 | 把 5,000 点原始曲线塞进提示词，或让大模型口头盲猜浮点角 | [20](20-closed-loop-quantum-agent.html) |

## 21.3 核验核心论文与开源项目精选索引

| 类别 | 名称与核验链接 | 阅读时重点关注的核心贡献 |
| :--- | :--- | :--- |
| **工程权威** | [Anthropic · Building Effective Agents](https://www.anthropic.com/research/building-effective-agents) | 5 种确定性 Workflow 与自主 Agent 的选型边界 |
| **工程权威** | [Anthropic · Effective Context Engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) | Context Rot、最小高信号 Token 集合与子智能体隔离 |
| **工程权威** | [Anthropic · Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) | 分块前置语境 + BM25/向量混合 + 精排降低检索失败率 |
| **开放协议** | [MCP 官方规范](https://modelcontextprotocol.io/) / [A2A v1.0 官方文档](https://a2a-protocol.org/) | 2026-07-28 无状态 Streamable HTTP、Tasks、Elicitation、`AgentCard` 与 `SendMessage` |
| **开源源码** | [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent) / [OpenAI Codex CLI](https://github.com/openai/codex) | 百行极简 Bash 循环 vs Rust 内核 + 分层 `AGENTS.md` + OS 原生沙箱 |
| **开源源码** | [OpenHands](https://github.com/OpenHands/OpenHands) / [LangGraph](https://github.com/langchain-ai/langgraph) | `EventStream` + 容器 Runtime vs `Pregel` 超步 Checkpointer + `interrupt()` |
| **开源源码** | [Hugging Face smolagents](https://github.com/huggingface/smolagents) / [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) | `CodeAgent` 代码即动作 vs 极简 `Runner` + 交接即工具 + 并发护栏 |
| **安全防御** | [CaMeL (2503.18813)](https://arxiv.org/abs/2503.18813) / [Lethal Trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) | 控制/数据流能力隔离与高危会话三要素审计 |
| **记忆治理** | [MemGPT (2310.08560)](https://arxiv.org/abs/2310.08560) / [ACE (2510.04618)](https://arxiv.org/abs/2510.04618) / [Infini Memory (2606.10677)](https://arxiv.org/abs/2606.10677) / [AMA-Bench (2602.22769)](https://arxiv.org/abs/2602.22769) / [Always-On Agents (2606.30306)](https://arxiv.org/abs/2606.30306) | 主动换页、增量补丁防坍塌、可维护主题文档与血缘撤回 |
| **规划探索** | [s1: Budget Forcing (2501.19393)](https://arxiv.org/abs/2501.19393) / [Spark (2601.20209)](https://arxiv.org/abs/2601.20209) / [Look Before You Leap (2605.16143)](https://arxiv.org/abs/2605.16143) / [CANOPY (2609.01245)](https://arxiv.org/abs/2609.01245) / [ReflectPO (2610.30933)](https://arxiv.org/abs/2610.30933) / [MAGE (2603.03680)](https://arxiv.org/abs/2603.03680) | 思考预算控制、动态分岔、自由摸底笔记、覆盖锚定与跨局进化 |
| **异步与协作** | [AsyncLM (2412.07017)](https://arxiv.org/abs/2412.07017) / [AsyncFC (2605.15077)](https://arxiv.org/abs/2605.15077) / [Gaia2 (2602.11964)](https://arxiv.org/abs/2602.11964) / [Async-RBench (2610.32429)](https://arxiv.org/abs/2610.32429) / [MAST (2503.13657)](https://arxiv.org/abs/2503.13657) | Future 并发、异步乱序基准与 14 种多智能体失效分类学 |
| **基准评测** | [SWE-bench (2310.06770)](https://arxiv.org/abs/2310.06770) / [SWE-bench Pro](https://scale.com/leaderboard/swe_bench_pro_public) / [Terminal-Bench](https://www.tbench.ai/) / [τ²-bench (2506.07982)](https://arxiv.org/abs/2506.07982) / [OSWorld (2404.07972)](https://arxiv.org/abs/2404.07972) / [ScienceAgentBench (2410.05080)](https://arxiv.org/abs/2410.05080) | 执行终态核验、抗污染多语言基准、终端与桌面 GUI 评测 |
| **Agentic RL** | [GRPO (2402.03300)](https://arxiv.org/abs/2402.03300) / [Dr.GRPO (2503.20783)](https://arxiv.org/abs/2503.20783) / [DAPO (2503.14476)](https://arxiv.org/abs/2503.14476) / [GSPO (2507.18071)](https://arxiv.org/abs/2507.18071) / [ARPO (2507.19849)](https://arxiv.org/abs/2507.19849) / [AReaL (2505.24298)](https://arxiv.org/abs/2505.24298) / [ASearcher (2508.07976)](https://arxiv.org/abs/2508.07976) | 组内优势、去偏置与动态过滤、序列级裁剪、异步解耦与搜索 RL |
| **科研与光学** | [PyTheus (Quantum 2023, 2210.09980)](https://arxiv.org/abs/2210.09980) / [AI-Mandel (2511.11752)](https://arxiv.org/abs/2511.11752) / [Domain Randomization (1703.06907)](https://arxiv.org/abs/1703.06907) / [Coscientist (Nature 2023)](https://www.nature.com/articles/s41586-023-06792-0) / [Bluesky Project](https://blueskyproject.io/) | 专用求解器封装、多智能体联动、域随机化与四文档采集标准 |

## 21.4 全书收官综合架构设计挑战

<details><summary>综合挑战 1（端到端架构与威胁建模）：你要为一个量子光学课题组构建“文献调研 + 实验 SOP 检索 + 数据拟合 + 仪器调参 + 邮件汇报”智能体系统。请用“致命三要素”标出高危交叉点，并结合 AAIF 标准（MCP / A2A / `SKILL.md`）、Dual-LLM、OS/容器沙箱、开源框架选型与 L0/L1/L2 审批给出完整防御方案。</summary>

1. **高危交叉点**：该系统同时接触外部不可信论文网页（要素 2）、内部未发表实验数据与仪器控制权限（要素 1）以及对外邮件发送通道（要素 3），处于高危数据外泄与硬件误控暴露面。
2. **分层防御与框架选型**：
   - **编排与协议层**：用 `LangGraph`（带数据库 Checkpointer 与 `interrupt()`）管理长周期实验状态机；仪器驱动与计算工具通过 `FastMCP`（Streamable HTTP + 描述 SHA-256 钉死防 Rug-Pull）暴露；实验 SOP 规程写成 `SKILL.md` 按需披露。
   - **信任域隔离（Dual-LLM / CaMeL）**：外部文献抓取引流至零权限隔离读手，仅输出强类型字段与带来源污点标签的摘要；特权规划师绝不直读脏 HTML。
   - **计算卸载与硬件安全**：曲线拟合脚本在无网只读容器内运行；所有仪器动作须经 `PhysicalSafetyInterlock` 限幅限位，快回路急停由独立 PLC/光闸在 `<10 ms` 内接管。
   - **分级审批**：L0 自动检索与只读采集；L1 在隔离沙箱跑拟合与受限微步；L2 对外发邮件、激光功率调节或复位急停强制 `interrupt()` 挂起人工确认。

</details>

<details><summary>综合挑战 2（多工位异步故障复盘改造）：某自动化实验平台同时调度 4 套物理独立光路与 1 台共享激光源，上线后偶发三类事故：① 某工位传感器每毫秒推数据导致主控内存飙升；② 共享激光源持锁协程崩溃后全部工位挂死；③ 1 号工位报错重启后，2 号工位耗时 8 秒的正常扫描回报竟被错误丢弃。请逐一给出精确架构修法。</summary>

1. **内存飙升（缺少背压）**：在事件总线入口加入时间窗口事件合并（Coalescing）与有界队列，仅向慢回路 LLM 推送窗口最新值、极值与方差摘要，原始高频流直接旁路落盘至 HDF5/Parquet（Bluesky Tiled）。
2. **全部挂死（缺少 TTL 与急停旁路）**：将共享资源的普通 `asyncio.Lock` 替换为带自动过期时间（TTL）的异步租约锁，持锁异常或超时即强制取消任务并回收租约；同时把急停与只读健康检测完全旁路化，绝不等待业务锁。
3. **跨工位误杀（全局 `epoch` 粒度过粗）**：拆分为按独立资源域维护的版本向量（`epochs["station_1"]`、`epochs["station_2"]`、`epochs["shared_laser"]`），仅当 1 号工位自身或其共同依赖发生变化时才递增对应版本号，消除跨无关工位误杀活锁。

</details>

<details><summary>综合挑战 3（从离线评测到 Agentic RL 的迭代决策）：某团队使用开源 8B 模型搭建实验与工具智能体，当前私有 100 题锁定留出集通过率为 `62%`（`pass^5 = 9%`），主管想立刻拨款启动大规模 GRPO 强化学习。作为架构师，你会按怎样的证据顺序推进决策并设定启动门槛？</summary>

1. **先做 Trace 死因归因与解耦评测**：用 OpenTelemetry Trace 把 38 道失败按“工具参数报错 / 检索漏召 / 上下文腐烂 / 状态机假通过 / 模型推理极限”分类统计，并对 RAG 跑 `No-RAG / Standard / Oracle` 对照；用 `p50/p95/p99` Span 定位延迟瓶颈。
2. **优先完成低成本 Harness 迭代**：针对前三类工程缺陷优化 ACI 报错、动态工具检索、四层上下文排版与双哈希状态机；每次改动在 100 题开发集上跑 **Paired Bootstrap 95% CI** 确认显著性（注意 `CI` 是否跨 0）并重算 `pass^5` 与精度-成本帕累托前沿。
3. **达门槛后才启动后训练**：仅当确认外部护栏与检索已接近饱和、主要瓶颈来自模型多步规划本身，且备好**只读隔离的可验证奖励环境**时，再按 `SFT/RFT → RLVR（Dr.GRPO/DAPO 过滤零方差组 + Observation Loss Masking + TIS 修正精度错配）` 稳步推进，最后在从未参与调参的锁定留出集上以 `pass^k` 与零安全违规门验收。

</details>

:::summary 结语
可靠的自主智能体工程建立在三条长期有效的底座之上：对概率模型能力边界保持清醒认知、以确定性软件护栏与硬件互锁兜底运行风险、以可复现评测与真实开源视野驱动系统演进。祝你在 `labs/` 与 `labs_ecosystem/` 的双轨实践中，亲手搭出属于自己的下一代科研与工程自主智能体！
:::
