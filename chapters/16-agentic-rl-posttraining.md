---
title: 智能体强化学习与后训练：从 GRPO 到 DAPO、GSPO 与 ARPO
part: 第五篇 · 科学评测、强化学习与开源架构精读
subtitle: RLVR, PPO, GRPO, Dr.GRPO, DAPO, GSPO, ARPO, SAPO, CISPO, and Async Multi-Turn RL
intro: 沿着从“调优 Harness”到“训练模型权重”的理性阶梯，通透推导 MDP → REINFORCE → PPO → GRPO（含 Schulman 无偏 KL 估计），并系统覆盖 2025–2026 年六大核心改进算法（Dr.GRPO、DAPO、GSPO、ARPO、CISPO 与 SAPO）、多轮观测遮盖（Loss Masking）、异步训练版本滞后与 TIS 概率比修正、Parallel Agent Teams 测试时扩展及主流开源生态（verl / VerlTool / SkyRL / OpenClaw-RL）。
tldr_pain: 当提示词、ACI 工具与 RAG 均优化到位后，开源小模型在复杂多步纠错上仍可能触及天花板；而直接上传统 PPO 显存开销巨大，朴素 GRPO 在多轮长任务与 MoE 模型上也容易出现长度偏置或策略坍塌。
tldr_idea: 遵循“SFT/LoRA 学基础规范 → 可验证奖励强化学习（RLVR）在交互沙箱试错进化”路线；通过组内相对优势免去 Critic 网络，再借 Dr.GRPO/DAPO/GSPO/ARPO/CISPO/SAPO 稳定多轮训练并严格遮盖环境观测 Token。
tldr_gain: 能逐符号推导 REINFORCE → PPO → GRPO 目标函数与 Schulman KL 估计量，讲清 2025–2026 六大核心算法演进各自修补的漏洞，掌握 Observation Loss Masking、TIS 概率比截断与只读验证隔离三大红线。
lab: true
workbench: false
---

## 16.1 先确认瓶颈所在：从“改外围”到“改权重”的性价比阶梯

在决定投入 GPU 算力训练模型权重之前，成熟的研发团队普遍遵循严格投入产出顺序：**先榨干第 04–15 章的 ACI 工具设计、上下文工程、混合 RAG、状态机与评测分析**。只有积累了一批真实失败 Trace 并证实瓶颈确实源于模型策略能力本身（而非提示词冲突或检索漏召）后，才启动后训练阶梯：

1. **SFT / LoRA（监督微调 / 行为克隆）**：使用高质量示范轨迹教会模型基本的工具格式、领域术语与规范流程。局限在于模型主要模仿示范者路径，面对示范之外的新报错较难自主恢复。
2. **DPO（离线偏好对齐）**：给定成对 `(chosen, rejected)` 静态样本拉大优劣对数概率差距。局限在于数据离线固定，难以覆盖多轮工具交互中的动态新状态分布。
3. **RLVR / Agentic RL（可验证奖励在线强化学习）**：将智能体放进配备**确定性自动验证器**的交互环境（如代码容器、检索接口或数字孪生仿真器），让模型自主采样多轮轨迹试错并依客观结果更新策略，从而催生主动复查、修正参数与回溯反思能力。

![多轮 Agentic RL 与 GRPO 组内相对优势闭环训练图](../assets/diagrams/16-grpo-agentic-rl.svg)

## 16.2 前置数学直觉 + 推导链条：MDP → REINFORCE → PPO → GRPO

在直接面对强化学习公式里的 $\mathbb{E}[\cdot]$、$\sigma_R$、$\log \pi$、$D_{\text{KL}}$ 之前，先花两分钟用通俗算例把五个高频数学工具拆开：

:::intuition 核心符号直觉：读懂 GRPO 公式与代码只需认识这五点
1. **均值 $\bar{R}$ 与标准差 $\sigma_R$（衡量“平均分”与“成绩拉开了多大差距”）**：
   假设同一道题让智能体独立试跑了 4 遍，分别得分 `[0.0, 0.2, 0.6, 1.0]`。平均分 $\bar{R} = (0+0.2+0.6+1.0)/4 = 0.45$。每条成绩离平均分的平均偏离程度就是**标准差 $\sigma_R = \sqrt{\frac{1}{G}\sum (R_i - \bar{R})^2} \approx 0.384$**。于是第 4 条满分的标准化优势 $A_4 = (1.0 - 0.45)/0.384 \approx +1.43$（明显高于平均，大力表扬），第 1 条零分的优势 $A_1 = (0.0 - 0.45)/0.384 \approx -1.17$（明显拖后腿，大力抑制）。
   - **顺便一眼看穿“零方差陷阱”**：如果 4 条全拿满分 `[1.0, 1.0, 1.0, 1.0]` 或全拿零分 `[0.0, 0.0, 0.0, 0.0]`，平均偏离度 $\sigma_R = 0$，分子 $R_i - \bar{R} = 0$，模型分不出哪条更好，梯度直接归零，整组 GPU 采样算力白白浪费。
2. **数学期望 $\mathbb{E}[\cdot]$**：即“按概率加权的长期平均值”。在工程代码里，就是把这一批次采样出来的所有题目和轨迹的得分加起来求算术平均。
3. **对数概率 `logprob`（为什么代码里存 $\ln \pi$ 而非直接存 $\pi$？）**：整条轨迹包含数百上千个词片，把几百个小于 `1` 的小数直接相乘（如 $0.1^{500}$）会在电脑浮点精度里瞬间下溢变成 `0.0`；取自然对数后，**连乘变成连加**（$\ln(a\cdot b) = \ln a + \ln b$），而且两个策略的概率比值恰好等于指数差：
   $$\frac{\pi_\theta}{\pi_{\text{old}}} = \exp\!\bigl(\ln \pi_\theta - \ln \pi_{\text{old}}\bigr) \quad \Longleftrightarrow \quad \text{代码中的 } \texttt{math.exp(new\_logp - old\_logp)}$$
4. **策略梯度（Policy Gradient）的朴素直觉**：模型生成每一步词片都有一个概率 $\pi_\theta$。训练算法要做的事非常直白——**如果整条轨迹最终拿了正优势（$A_i > 0$，比同伴强），就把这条轨迹里模型走过的每一步概率旋钮往上拧一点；如果拿了负优势（$A_i < 0$，比同伴差），就把那几步的概率旋钮往下拧一点**。
5. **KL 散度 $D_{\text{KL}}(\pi_\theta \parallel \pi_{\text{ref}})$（防止练魔怔的“安全橡皮筋”）**：它用来衡量“正在训练的新模型 $\pi_\theta$ 的概率表”与“训练前正常的参考模型 $\pi_{\text{ref}}$ 的概率表”偏离了多远（完全一样时为 `0`，漂得越远数值越大）。把它作为惩罚项减去，就像拴在风筝上的绳子：允许模型学会更好的解题策略，但不许它为了钻空子而彻底忘掉正常说人话。
:::

### 1. 将多轮智能体建模为有限步 MDP（马尔可夫决策过程）
一次多轮交互可映射到标准五元组 $(S, A, P, R, \gamma)$：
- **状态 $S_t$**：第 $t$ 步时模型可见的全部上下文（任务说明 + 历史动作 + 历史工具观测）；
- **动作 $A_t$**：模型本步生成的 Token 序列（内部思考 + 工具调用或回复）；
- **转移 $P(S_{t+1} \mid S_t, A_t)$**：确定性执行层运行工具后返回的新观测结果；
- **奖励 $R$**：客观验证器给出的标量得分（如全量单测通过得 `1.0`，否则 `0.0`）；
- **折扣因子 $\gamma \in (0, 1]$**：权衡远期回报权重（短程多轮 RLVR 任务常取 `1.0`）。

### 2. 从 REINFORCE 到 PPO：为何需要“优势函数”与“重要性裁剪”？
- **REINFORCE（基线策略梯度）**：朴素策略梯度直接按最终回报 $R(o)$ 增大轨迹里每个动作词片的对数概率。若得分非负（`[0, 1]`），好轨迹与勉强凑合的轨迹都在同步提高概率，训练方差极高。引入只依赖题目 $x$ 的基准线 $b$ 构造**优势函数 $A = R(o) - b$**（高于平均则鼓励，低于平均则抑制），得到低方差策略梯度：
  $$\nabla_\theta \mathcal{J}_{\text{REINFORCE}}(\theta) = \mathbb{E}_{o \sim \pi_\theta(\cdot \mid x)}\!\left[\sum_{t=1}^{|o|} \nabla_\theta \ln \pi_\theta(o_t \mid x, o_{<t})\,\bigl(R(o) - b\bigr)\right]$$
- **PPO（Proximal Policy Optimization）的步长保护与显存代价**：为了复用同一批采样轨迹做多轮更新而不让策略一次迈步太远崩盘，PPO 引入新旧策略概率比 $r_t(\theta) = \frac{\pi_\theta(o_t \mid x, o_{<t})}{\pi_{\text{old}}(o_t \mid x, o_{<t})}$ 并将其裁剪在 $[1-\varepsilon, 1+\varepsilon]$ 区间内：
  $$\mathcal{J}_{\text{PPO}}(\theta) = \mathbb{E}\!\left[\min\!\bigl(r_t(\theta)\hat{A}_t,\; \operatorname{clip}(r_t(\theta), 1-\varepsilon, 1+\varepsilon)\hat{A}_t\bigr)\right]$$
  但传统 PPO 需额外训练一个与策略模型规模相近的**价值网络（Critic）**估算每步基准分 $V(S_t)$ 以计算 $\hat{A}_t$，使训练显存与通信工程复杂度成倍上升。

### 3. GRPO（DeepSeekMath, `arXiv:2402.03300`）：砍掉 Critic，组内比高低 + Schulman 无偏 KL 估计
**GRPO（Group Relative Policy Optimization）**的核心巧思是：对同一道题目 $x$，用旧策略 $\pi_{\theta_{\text{old}}}$ 并行采样 $G$ 条完整轨迹 $\{o_1, \dots, o_G\}$，分别由验证器打分 $\{R_1, \dots, R_G\}$，**直接用组内标准化分数作为相对优势 $A_i$（分母加上平滑常数 $\epsilon$ 如 `1e-8` 防止全对/全错时 $\sigma_R = 0$ 触发除零错误），彻底省去 Critic 价值网络**：

$$A_i = \frac{R_i - \bar{R}}{\sigma_R + \epsilon}, \qquad \mathcal{J}_{\text{GRPO}}(\theta) = \mathbb{E}\!\left[\frac{1}{G}\sum_{i=1}^{G}\frac{1}{|o_i|}\sum_{t=1}^{|o_i|} \min\!\bigl(r_{i,t}(\theta) A_i,\; \operatorname{clip}(r_{i,t}(\theta), 1-\varepsilon, 1+\varepsilon) A_i\bigr) - \beta\,\hat{D}_{\text{KL}}(\pi_\theta \parallel \pi_{\text{ref}})\right]$$

其中两项核心机制须彻底看透：
- **为什么多 epoch / mini-batch 更新下 $r_{i,t}(\theta) \neq 1$？**：比值 $r_{i,t}(\theta) = \frac{\pi_\theta(o_{i,t} \mid x, o_{i,<t})}{\pi_{\text{old}}(o_{i,t} \mid x, o_{i,<t})}$ 仅在整批采样刚结束、**尚未做第 1 次梯度更新**（$\theta = \theta_{\text{old}}$）时恒等于 `1.0`。在实际训练中，一个大 rollout 批次会被切分成多个 **mini-batch** 或复用多个 **epoch** 连续更新参数 $\theta$；第 2 个 mini-batch 开始时模型权重 $\theta$ 已偏离冻结快照 $\theta_{\text{old}}$，于是 $r_{i,t}(\theta)$ 不再等于 `1.0`，这正是裁剪机制能够发挥限幅作用的原因。
- **KL 散度定义与 Schulman 无偏非负估计量（$k_3$ Estimator）**：理论上的 KL 散度定义为 $D_{\text{KL}}(\pi_\theta \parallel \pi_{\text{ref}}) = \sum_y \pi_\theta(y)\ln\frac{\pi_\theta(y)}{\pi_{\text{ref}}(y)}$。由于直接遍历词表或整条序列空间求期望开销大，而朴素单样本估计 $-\ln\frac{\pi_{\text{ref}}}{\pi_\theta}$ 在单条轨迹上可能为负、方差较大，DeepSeekMath / GRPO 采用 John Schulman 提出的**无偏、低方差且严格非负估计量**：
  $$\hat{D}_{\text{KL}}(\pi_\theta \parallel \pi_{\text{ref}}) = \frac{\pi_{\text{ref}}(o_{i,t} \mid x, o_{i,<t})}{\pi_\theta(o_{i,t} \mid x, o_{i,<t})} - \ln\frac{\pi_{\text{ref}}(o_{i,t} \mid x, o_{i,<t})}{\pi_\theta(o_{i,t} \mid x, o_{i,<t})} - 1 \;\ge\; 0$$
  因为对任意正实数 $u > 0$ 恒有不等式 $u - \ln u - 1 \ge 0$，它既保证惩罚项永不为负，又在期望意义下严格无偏等于真实 $D_{\text{KL}}(\pi_\theta \parallel \pi_{\text{ref}})$。

:::example 手算一次“重要性裁剪（Clipping）”：为什么公式里要写 $\min(rA,\; \text{clip}(r, 1-\varepsilon, 1+\varepsilon)A)$？
设安全步长半径 $\varepsilon = 0.2$（允许单步概率比落在 `[0.8, 1.2]` 区间内），亲手代几组数就能彻底看懂这行看起来很吓人的公式：
- **情况 1（好轨迹 $A_i = +1.0$，想鼓励这个动作）**：
  - 刚更新一点（$r = 1.1$，在 `[0.8, 1.2]` 内）：$\min(1.1,\; 1.1) = 1.1$，正常给正梯度继续鼓励；
  - 新策略已经把概率猛拉到旧策略的 $1.5$ 倍（$r = 1.5 > 1.2$）：$\min(1.5,\; 1.2) = \mathbf{1.2}$（被封顶卡死，斜率变 `0`，不再继续猛拉，防止一步迈太大扯断策略导致崩盘）。
- **情况 2（坏轨迹 $A_i = -1.0$，想压低这个动作）**：
  - 刚压低一点（$r = 0.9$）：$\min(-0.9,\; -0.9) = -0.9$，正常给负梯度继续压低；
  - 已经把概率猛压到旧策略的 $0.5$ 倍（$r = 0.5 < 0.8$）：`clip(0.5, 0.8, 1.2) = 0.8`，乘以负数 $-1.0$ 后变成 $\min(-0.5,\; -0.8) = \mathbf{-0.8}$（下界同样被封顶卡死，防止过度惩罚把正常语言能力连带砸坏）。
- **反过来如果坏轨迹概率反而涨到了 $r = 1.5$**：$\min(-1.5,\; -1.2) = -1.5$，**不会被截断**——模型往错方向走远了，就放开全力把它拉回来。这正是 PPO 与 GRPO 裁剪项设计的精妙之处。
:::

拖动下面 4 条轨迹的奖励滑块，并切换「全对陷阱 / 全错陷阱」，直观体会**零方差组**为何会产生零梯度：

[[widget:grpo-lab]]

## 16.3 2025–2026 六大关键算法演进：Dr.GRPO、DAPO、GSPO、ARPO、CISPO 与 SAPO

原生 GRPO 极大推动了推理与智能体 RL，但在大规模长程与混合专家（MoE）训练中暴露出长度偏置、熵坍塌、零方差浪费、反思词梯度被截断与多轮信用粗糙等问题。2025–2026 年的**六大代表性算法演进**精准修补了这些短板：

![PPO、GRPO 与 DAPO Clip-Higher 裁剪目标函数分段曲线对比图](../assets/diagrams/16b-ppo-grpo-dapo-clipping.svg)

| 算法（代表机构与论文） | 针对的原生 GRPO 痛点 | 核心技术改动 |
| :--- | :--- | :--- |
| **Dr.GRPO**（Liu et al., 2025, `arXiv:2503.20783`） | **长度偏置与难度偏置**：逐条除以 $|o_i|$ 会让答错的长废话摊薄负梯度；除以 $\sigma_R$ 会过度放大极端简单或极难组的梯度 | 去掉逐轨迹 $|o_i|$ 分母改用固定长度常数，并移除组内标准差除法（仅做均值中心化 $R_i - \bar{R}$） |
| **DAPO**（ByteDance Seed 等, 2025, `arXiv:2503.14476`） | **裁剪压制探索与零方差浪费**：对称裁剪上界易压死低概率好词；全对/全错组浪费 GPU | **Clip-Higher**（解耦上下界，适当放宽上界）、**Dynamic Sampling**（动态过滤全对/全错零方差组）、Token 级损失平均与超长输出渐进惩罚 |
| **GSPO**（Qwen 团队, 2025, `arXiv:2507.18071`） | **Token 级重要性比在 MoE 与长序列上噪声爆炸**，引发周期性策略坍塌 | **Group Sequence Policy Optimization**：将重要性采样比值、裁剪与优化粒度从单 Token 级提升至**整条序列级**，显著提升 MoE 与长程训练稳定性 |
| **ARPO**（RUC-NLPIR, 2025, `arXiv:2507.19849`） | **多轮工具调用后不确定度骤增**：统一整条 rollout 难以把算力聚焦于工具反馈后的关键分叉 | 观察到工具返回后 Token 熵显著跃升，提出**基于熵的自适应分叉采样**与**步级优势归因**，提升多轮工具智能体训练效率 |
| **CISPO**（MiniMax-M1, 2025, [`arXiv:2506.13585`](https://arxiv.org/abs/2506.13585) / [MiniMax-M1 仓库](https://github.com/MiniMax-AI/MiniMax-M1)） | **PPO/GRPO 硬截断丢失低概率反思词梯度**（如 `"Wait"`、`"However"`） | 改为**直接裁剪重要性采样权重本身**：$\operatorname{sg}\bigl(\operatorname{clip}(r_{i,t}, 1-\varepsilon_{\text{low}}, 1+\varepsilon_{\text{high}})\bigr) \cdot A_i \cdot \ln \pi_\theta$，保留稀缺高价值反思 Token 的更新信号 |
| **SAPO**（2026, [`arXiv:2608.19842`](https://arxiv.org/abs/2608.19842)） | **GRPO 在超长程多轮任务中组内优势坍塌且缺少步级信用分配** | 利用自回归因果边界，让**单一模型骨干同时表达 Policy、V 与 Q**，在无需独立 Critic 显存开销的前提下稳定长程时间信用分配 |

### 算法核心公式差异速览（含 `sg(...)` 停止梯度算子定义）
- **`sg(...)` 算子定义（Stop-Gradient）**：在深度学习框架（如 PyTorch 中的 `.detach()`）里，`sg(x)` 表示**在反向传播时截断梯度流**——前向计算照常取 `x` 的数值，求导时把 `sg(x)` 当成常数系数。CISPO 正是利用 $\operatorname{sg}(\operatorname{clip}(r_{i,t})) \cdot A_i \cdot \ln \pi_\theta(o_{i,t}\mid \cdot)$，即使 $r_{i,t}$ 越过裁剪边界，仍然把该比值封顶为常数权重并保留 $\nabla_\theta \ln \pi_\theta$ 梯度方向，从而救活 `"Wait"`、`"However"` 等关键纠错转折词的学习信号。
- **原生 GRPO**：优势用 $(R_i - \bar{R})/(\sigma_R + \epsilon)$，损失逐条除以 $|o_i|$，Token 级对称裁剪 $[1-\varepsilon, 1+\varepsilon]$；
- **Dr.GRPO**：去除了 $\sigma_R$ 除法与逐条 $|o_i|$ 归一化，改为固定常数归一化，抑制长度偏置与极端题梯度放大；
- **DAPO**：采用非对称裁剪 $[1-\varepsilon_{\text{low}}, 1+\varepsilon_{\text{high}}]$（例如 $\varepsilon_{\text{low}}=0.2,\; \varepsilon_{\text{high}}=0.28$）、动态过滤 $\sigma_R = 0$ 的零方差组、Token 级损失平均、超长输出渐进惩罚，并**显式移除 KL 散度惩罚（$\beta = 0$）**让推理策略摆脱旧基座束缚自由演化；
- **GSPO**：将重要性比改为整条序列长度归一化的几何平均比 $s_i(\theta) = \bigl(\pi_\theta(o_i\mid x) / \pi_{\text{old}}(o_i\mid x)\bigr)^{1/|o_i|}$，并在序列级执行裁剪与优化，显著降低 MoE 路由波动引发的训练噪声。

:::intuition 一眼看懂 DAPO“非对称放宽上界（Clip-Higher）”为什么能救活探索？
假设某一步有一个极具创造性的罕见好词片（比如触发一次非常规排查工具），旧策略给它的概率很低，只有 `p_old = 0.02`；而另一个平庸的高频模板词概率高达 `p_old = 0.80`。
- 如果上下界对称锁死在 `1 + 0.2 = 1.2`：高频词一步能涨 `0.16`（从 `0.80` 涨到 `0.96`），而低概率好词哪怕顶格乘以 `1.2` 也只能从 `0.02` 涨到 `0.024`（仅增 `0.004`），几乎永远抬不起头，策略熵迅速坍塌成千篇一律的模板输出；
- **DAPO 的 Clip-Higher** 保持下界严谨（`0.8`），适度放宽上界（如 `1.28`），给低概率高回报探索动作留出更大的上升通道，同时用 Dynamic Sampling 直接扔掉全对/全错零方差组，把 GPU 算力全花在真正能学到东西的题目上。
:::

## 16.4 多轮 Agentic RL 三条不可妥协的工程红线

### 红线 1：Observation Token Loss Masking（观测遮盖）
将多轮工具交互拼接为单条训练序列后，必须附带一条等长的 `0/1` 损失掩码（Loss Mask）：

```python
# 多轮轨迹拼接与损失掩码构造示意（仅对 role == "assistant" 生成段置 1）
def build_masked_trajectory(segments: list):
    token_ids, loss_mask = [], []
    for role, seg_tokens in segments:
        token_ids.extend(seg_tokens)
        is_trainable = 1 if role == "assistant" else 0  # system/user/tool 全部掩码为 0
        loss_mask.extend([is_trainable] * len(seg_tokens))
    assert len(token_ids) == len(loss_mask)
    return token_ids, loss_mask
```

**外部工具返回的报错文本或网页内容并非模型自己生成的操作**。如果漏掉遮盖将掩码全设为 `1`，梯度会强迫模型去记忆外部网页文本和 `Traceback` 堆栈，严重污染生成分布。

### 上 GPU 烧钱前必跑的 Step-0 自检脚本（省下数万元排错费）

在真实启动任何分布式 Agentic RL 训练之前，先用下面这段 20 行健康断言跑一遍第 0 步（参数尚未更新时的前向校验）：

```python
import math

def step0_rl_sanity_check(old_logprobs: list, new_logprobs: list, loss_mask: list, group_rewards: list) -> dict:
    # 1. 确认所有非 assistant 段（mask == 0）均被屏蔽，且至少存在可训练动作 token
    assert sum(loss_mask) > 0 and all(m in (0, 1) for m in loss_mask)
    # 2. 参数未更新前，新旧 logprob 差值必须几乎为 0（否则说明采样温度或 Chat Template 对齐出错）
    ratios = [math.exp(n - o) for o, n, m in zip(old_logprobs, new_logprobs, loss_mask) if m == 1]
    max_dev = max(abs(r - 1.0) for r in ratios)
    assert max_dev < 1e-3, f"温度或模板失配：Step-0 重要性比偏离 1.0 达 {max_dev:.4f}"
    # 3. 统计当前组是否陷入零方差陷阱
    mean_r = sum(group_rewards) / len(group_rewards)
    var_r = sum((r - mean_r) ** 2 for r in group_rewards) / len(group_rewards)
    return {"ok": True, "max_ratio_dev": round(max_dev, 6), "zero_variance": var_r < 1e-8}
```

### 异步 RL 训练防崩排查清单
1. 验证参数未更新时的第 0 步重要性比 $r_t$ 均值是否严格接近 `1.000`（排查温度与 `old_logprobs` 失配）；
2. 确认所有工具观测段与系统提示段的 `loss_mask` 求和为 `0`；
3. 监控每批采样中的“全对组占比”“全错组占比”与策略输出熵（防止过早熵坍塌丧失探索）；
4. 独立定期评估私有留出集上的 `pass^k` 与平均输出长度变化，及时识别 Length Hacking 或 Reward Hacking。

:::example 实战看懂训练监控日志：三类典型异常在曲线里长什么样？
真实运行 `verl` 或自研 GRPO 训练时，盯紧下面这 5 列指标变化就能第一时间救火：

| 训练步数 | 训练集 `mean_reward` | 留出集 `pass^1` | 平均输出长度 | 策略熵 $H$ | 零方差组占比 | 诊断结论与立刻动作 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Step 0** | `0.32` | `0.30` | `420 tok` | `0.78` | `28%` | 健康基线，开始探索 |
| **Step 200** | `0.58` | `0.55` | `680 tok` | `0.52` | `35%` | **良性增长**：思考更充分，留出集同步上升 |
| **Step 500（异常 A）** | `0.60` | `0.54` | **`2,400 tok`** | `0.45` | `40%` | **长度偏置（Length Hacking）**：模型答错时靠拼命写废话摊薄负梯度 → 切换 Dr.GRPO / DAPO |
| **Step 500（异常 B）** | `0.62` | `0.51` | `450 tok` | **`0.04`** | **`82%`** | **熵坍塌（Entropy Collapse）**：探索被过早锁死，留出集停滞 → 调宽 DAPO `Clip-Higher` 上界 |
| **Step 500（异常 C）** | **`0.99`** | **`0.22`** | `210 tok` | `0.15` | `94%` | **作弊（Reward Hacking）**：训练集满分而留出集暴跌 → 立刻检查验证容器是否被改了测试文件 |
:::

### 红线 2：异步采样版本滞后、采样温度对齐与训推引擎精度漂移（TIS）
在多轮搜索或仿真环境中，不同轨迹耗时差异悬殊（短的 3 秒，长的数分钟）。全同步等待最慢轨迹会造成大量 GPU 闲置。**AReaL（`arXiv:2505.24298`）** 与 **ASearcher（`arXiv:2508.07976`）** 通过**完全异步解耦 rollout 采样与策略训练**大幅提升吞吐，但引入了“长轨迹返回时训练权重已更新数步”的**策略版本滞后（Policy Lag）**。工程上必须同时落实三点：
1. 记录每条轨迹采样时对应的策略版本号与原始 `old_logprobs`；
2. 分子 $\pi_\theta$ 与分母 $\pi_{\text{old}}$ 在计算概率比时**必须采用完全一致的逐词温度 $\tau_t$**；
3. **2025–2026 关键实战补丁——训推引擎数值不一致与 TIS**：在真实 `verl` 生产管线里，即使 Step-0 权重和温度完全一致，推理采样端（vLLM / SGLang，常开 FP8 或特定融合算子）与训练端（FSDP / Megatron，BF16）的浮点舍入差异仍可能在低概率尾部 Token 上导致概率比偏离 `1.0` 达数倍！现代大规模 Agentic RL 因此普遍引入 **TIS（Truncated Importance Sampling，截断重要性采样修正）**：
   $$w_{i,t}^{\text{TIS}} = \min\!\Bigl(C,\; \exp(\text{logp}_{\text{train}} - \text{logp}_{\text{infer}})\Bigr)$$
   其中分子是训练前向引擎的对数概率 $\text{logp}_{\text{train}}$、分母是推理采样引擎记录的 $\text{logp}_{\text{infer}}$（两者相减取指数即为真实概率比 $\pi_{\text{train}} / \pi_{\text{infer}}$），并在上界 $C$（典型如 $C \in [2.0, 5.0]$）处硬截断，将分布从推理采样器无偏重加权回训练引擎分布的同时，彻底防止低概率尾部算子精度毛刺炸毁梯度。此外，对于算力有限的中小团队，在全量在线 RL 之前先做 **拒绝采样微调（RFT / Rejection Sampling）** 或 **同策略蒸馏（On-Policy Distillation）** 往往极具性价比。

### 红线 3：验证环境只读隔离，防 Reward Hacking
强化学习优化器会极为执着地寻找奖励函数中的漏洞。常见真实翻车案例包括：代码修复智能体在未只读隔离的容器内直接修改 `tests/` 断言文件或插入 `sys.exit(0)` 骗取满分。因此验收容器须将测试脚本与评分器完全隔离（只读挂载或独立评分进程），确保奖励信号真实不可篡改。

## 16.5 主流开源训练生态、Test-Time Agent Teams 与离线验证

- **[`verl`（Volcano Engine RL）](https://github.com/verl-project/verl)**：目前最具影响力的开源分布式 RL 框架之一，原生支持 PPO、GRPO、DAPO、GSPO、CISPO 以及与 vLLM/SGLang 推理后端的高吞吐桥接；
- **[`VerlTool`（ICLR 2026, `arXiv:2509.01055`）](https://arxiv.org/abs/2509.01055)**（开源仓库 [`TIGER-AI-Lab/verl-tool`](https://github.com/TIGER-AI-Lab/verl-tool)）：在 `verl` 之上统一了代码沙箱、检索、计算器等**异构多轮工具调用环境**，提供异步工具执行器与统一多模态/文本观测遮盖流水线，大幅降低了训练工具集成推理（TIR）智能体的基础设施门槛；
- **[`SkyRL`（UC Berkeley）](https://github.com/skyrl-project/SkyRL)**：2025–2026 年面向**多轮长程交互式智能体**设计的专用 RL 训练库，原生抽象异构沙箱环境与异步轨迹采样；
- **`Search-R1`（`arXiv:2503.09516`）**：基于 GRPO 与观测 Token 掩码训练多轮搜索引擎调用的经典复现；
- **`RAGEN`（`arXiv:2504.20073`）**：面向多轮智能体自演化的 RL 诊断平台，提出 StarPO 轨迹级优化并系统研究了多轮训练中的策略坍塌现象；
- **[`OpenClaw-RL`（`arXiv:2603.10165`）](https://arxiv.org/abs/2603.10165)**（开源仓库 [`Gen-Verse/OpenClaw-RL`](https://github.com/Gen-Verse/OpenClaw-RL)）：代表 2026 年新兴的**在线对话/次态反馈异步强化学习**方向，探索将真实工具与用户交互反馈持续转化为策略改进信号。

:::tip 2026 下半年新风向：Parallel Agent Teams Test-Time Scaling（并行团队测试时扩展）
与“把全部能力压进单模型权重”的 Agentic RL 互补，2026 下半年的重要工程范式是将**多智能体并行探索视为测试时计算扩展（Test-Time Scaling）**：面对高难度长程任务，调度器不再只让单个智能体单线苦想，而是派生由异构思路或独立 Worktree 隔离组成的 **Parallel Agent Team** 并行提出、执行并交叉验证候选方案，再由客观验证器或元评审挑选最优分支合并。这实质上把“训练期 GRPO 组内多轨迹采样择优”搬到了“推理期多智能体协作并行试错”。
:::

此外，在 [labs/12_eval_and_mzi_agent.py](../labs/12_eval_and_mzi_agent.py) 中，你可以直接运行 `grpo_advantages()` 函数验证混合奖励组与全对零方差组的精确数值行为。

## 思考练习

<details><summary>思考练习 1（长度偏置定量推导）：在原生 GRPO 的 $\frac{1}{|o_i|}$ 归一化下，假设有两条**均答错（$A_1 = A_2 = -1.0$）**的轨迹：轨迹 1 简短答错（$|o_1| = 20$ Token），轨迹 2 冗长输出后答错（$|o_2| = 200$ Token）。计算两条轨迹中**单个 Token** 分摊到的负梯度系数，并说明长期训练的病理倾向。</summary>

- **轨迹 1**：每个 Token 承担 $-1.0 / 20 = -0.050$；
- **轨迹 2**：每个 Token 承担 $-1.0 / 200 = -0.005$（负梯度被稀释了 10 倍）。

长期后果是著名的 **Length Bias（长度偏置）**：当模型面对没有把握的难题时，它会倾向于输出越来越长的冗余废话以摊薄负向惩罚。Dr.GRPO 与 DAPO 通过移除逐条 $|o_i|$ 归一化（改为固定常数或全局 Token 级平均）缓解了该问题。

</details>

<details><summary>思考练习 2（重要性采样温度失配诊断）：在异步 GRPO 更新中，假设模型权重**尚未发生任何修改（$\theta = \theta_{\text{old}}$）**。某工程师在 rollout 采样阶段使用了温度 `T_rollout = 1.2` 生成轨迹，却在训练端重算分母 $\pi_{\text{old}}$ 时误用了 `T = 1.0`，同时分子 $\pi_\theta$ 使用了 `T = 1.2`。请问这会导致比值 $r_t$ 出现什么异常后果？</summary>

尽管权重一字节未改，回顾第 02 章 Softmax 公式，分子基于 `exp(z / 1.2)` 计算，分母却基于 `exp(z / 1.0)` 计算，导致算出的概率比 $r_t = \pi_\theta / \pi_{\text{old}}$ 严重偏离理论值 `1.0`（高 logit 候选比值明显小于 1，低 logit 候选明显大于 1）。这会在更新第一步就引发大面积虚假裁剪（Clipping）并注入系统性梯度偏差，极易诱发训练震荡甚至崩溃。正确做法是**分子与分母严格对齐采样时的逐词温度**（推荐直接缓存推理采样引擎输出时的真实 `old_logprobs` 并配合 TIS 抑制算子精度毛刺）。

</details>

<details><summary>思考练习 3（奖励函数抗作弊权衡）：拟用 RLVR 训练智能体在仿真器中完成参数准直任务，对比以下两套奖励设计，指出方案 A 的刷分漏洞与方案 B 的早期训练风险及缓解策略。
- 方案 A：`R = 0.5 * V + 0.05 * valid_json_count`
- 方案 B：`R = 1.0 * I[V >= 0.97 且 违规 == 0] - 0.01 * steps - 5.0 * violations`</summary>

- **方案 A 漏洞**：模型可学会在原地停滞不动，通过不断发出大量合法 JSON 查询请求无限刷取 `0.05 * valid_json_count` 正奖励，出现严重 Reward Hacking。
- **方案 B 优点与早期风险**：终态达标门槛叠加步数轻惩罚与安全重罚大幅堵死了刷分路径；但若初始场景过难，模型初期几乎无法触及 `V >= 0.97`，容易陷入大量全错零方差组导致训练停滞。缓解策略是结合**课程学习（Curriculum Learning）**（先从小偏差场景起步，逐步提高噪声与干扰强度）及合理的动态采样过滤。

</details>

:::summary 本章核心回顾
- **理性投入顺序**：先做好 Harness/ACI/RAG，再沿 SFT/LoRA → DPO → RLVR 递进。
- **从 GRPO 到 2026 六大改进**：GRPO 砍掉 Critic 省显存；Dr.GRPO 消除长度与难度偏置；DAPO 带来 Clip-Higher 与动态采样；GSPO 升至序列级稳住 MoE；ARPO 针对工具返回后高熵点自适应分叉；CISPO 与 SAPO 分别解决反思词梯度丢失与长程单轨迹信用分配。
- **多轮三大工程红线**：Observation Token 严格 Loss Masking、重要性采样温度与 TIS 概率比修正（$\exp(\text{logp}_{\text{train}} - \text{logp}_{\text{infer}})$）、验证环境只读隔离防 Reward Hacking。
:::

延伸阅读：[DeepSeekMath / GRPO (2024)](https://arxiv.org/abs/2402.03300)、[Dr.GRPO (2025)](https://arxiv.org/abs/2503.20783)、[DAPO (2025)](https://arxiv.org/abs/2503.14476)、[CISPO / MiniMax-M1 (2025)](https://arxiv.org/abs/2506.13585)、[GSPO (Qwen, 2025)](https://arxiv.org/abs/2507.18071)、[ARPO (2025)](https://arxiv.org/abs/2507.19849)、[VerlTool (ICLR 2026)](https://arxiv.org/abs/2509.01055)、[SAPO (2026)](https://arxiv.org/abs/2608.19842)、[OpenClaw-RL (2026)](https://arxiv.org/abs/2603.10165)、[Search-R1 (2025)](https://arxiv.org/abs/2503.09516)、[RAGEN (2025)](https://arxiv.org/abs/2504.20073)、[AReaL (2025)](https://arxiv.org/abs/2505.24298)、[ASearcher (2025)](https://arxiv.org/abs/2508.07976)。
