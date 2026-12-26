---
title: 大模型引擎（上）：概率采样、2026 推理模型、受限解码与分词
part: 第一篇 · 零障碍起跑：工程底座、闭环思维与大模型引擎
subtitle: Token Probabilities, Sampling, Reasoning Models, Constrained Decoding, and BPE
intro: 面向具备基础 Python 与常规数学知识的读者，用直觉算例与手算表格彻底拆解大语言模型作为“智能体策略引擎”的前半程机理：概率分布、条件概率、自回归接龙、Logits/Softmax 温度采样与香农熵、2026 原生推理模型（含 API 参数陷阱）、FSM/CFG 受限解码边界与 BPE 分词带来的计算卸载铁律。
tldr_pain: 如果把大模型当成“天生会心算、总能吐出合法 JSON、同一问题永远答得一样”的神秘黑盒，做智能体时就会被随机调错工具、推理模型报错 400、浮点数算错等问题反复折磨。
tldr_idea: 大语言模型本质是一台“条件概率逐词接龙机”——理解它如何把打分变成概率、推理模型如何用草稿纸换正确率、受限解码如何用负无穷掩码锁死语法、BPE 为何切碎长小数，就能打通所有工具与提示工程的因果链。
tldr_gain: 亲手推演 Softmax/温度/Top-p/香农熵，避开 2026 推理模型温度参数坑与受限解码截断坑，并在交互采样器中直观验证参数对策略稳定性的影响。
lab: true
workbench: false
---

在编写更复杂的工具协议与多轮状态机之前，我们需要掀开大语言模型（LLM）的引擎盖。因为原版单章内容极其庞大，我们把大模型底层原理科学拆成**上下两章**：本章聚焦**外部行为与解码引擎**（概率采样、2026 推理模型、受限解码与分词），下一章（第 03 章）再深入**内部计算与记忆账本**（零线代直觉看 Transformer、KV Cache 与长上下文腐烂）。

带着三个贯穿实战的问题来读这一章：
1. 为什么同一个工具调用请求跑两次，大模型偶尔会选错参数？温度系数 `T` 和 `top_p` 到底在改什么？
2. 2026 年的“推理模型”为什么更擅长复杂规划，却既不能全程滥用，还常常禁止你改 `temperature`？
3. 为什么大模型写诗和写 Python 很厉害，却经常算错一串实验浮点数的均值？

---

## 2.1 从高中概率看“文字接龙”：大模型到底在算什么？

手机输入法在你敲下“今天天气真”之后会推荐“好”“冷”“热”。大语言模型（DeepSeek、GPT、Claude、Qwen 等）做的本质上是同一件事，只不过它的词表 $\mathcal{V}$ 有 10 万至 20 万个词片，且能同时参考前面数万字上下文，**一个词片接一个词片地往后预测**。

用两句话复习核心记号：
- **概率分布**：一张各项非负（$p_i \ge 0$）且总和恰好等于 `1`（$\sum p_i = 1$）的可能性分配表；
- **条件概率 $P(B \mid A)$**：竖线 `|` 读作“在已知……的条件下”，即“已知前文 $A$ 出现的前提下，下一个词片是 $B$ 的概率”。

所谓**自回归（Autoregressive）**生成，就是每吐出一个新词片 $y_t$，就立刻把它拼回上文末尾作为预测下一个词片的新条件。输入为 $x$ 时，一口气生成序列 $y_{1:L} = (y_1, \dots, y_L)$ 的联合概率就是每步条件概率连乘（$\prod$ 类似连加号 $\sum$，代表连乘）：

$$P(y_{1:L} \mid x) = \prod_{t=1}^{L} P(y_t \mid x, y_{<t})$$

:::example 手算一遍“文字接龙”的联合概率
假设模型依次预测 `print`（`0.80`）→ `("hello")`（`0.50`）→ 结束符 `<EOS>`（`0.75`），则整句联合概率为 $0.80 \times 0.50 \times 0.75 = 0.30$。注意：每生成 1 个词片都要完整走一遍神经网络前向计算，因此 600 个词片的回复必须串行推演 600 步。
:::

![Token 采样机制与上下文腐烂注意力稀释示意图](../assets/diagrams/02-llm-context-budget.svg)

这条朴素机制直接推导出三条自主智能体底层规律：
1. **暴露偏差（Exposure Bias）**：因为后续每一步都以自己刚写过的内容为条件，一旦第 3 步拼错文件名或漏了负号，后面几十步往往会顺着错前提圆谎——这正是必须用外部确定性验证工具打断幻觉的数学根源。
2. **串行吐字决定输出延迟（以及现代加速利器 MTP / 投机解码）**：传统自回归每吐 1 词都要完整搬运一次模型权重，因此让工具调用输出紧凑 JSON、省去客套话可立减延迟。这里衡量吐字快慢的核心速度指标叫 **TPS（Tokens Per Second，每秒生成的词元数）**——例如 `60 TPS` 代表每秒大约吐出 60 个词片（约三四十个汉字）。你若测出云端 API 达到 `200–300+ TPS`，并非违背了自回归原理，而是推理引擎（vLLM / SGLang 等）启用了**投机解码（Speculative Decoding）**或 **多词元预测（MTP，Multi-Token Prediction，由 DeepSeek 等现代大模型内置轻量草稿头普及）**——一次并行草拟并验证多个后续词片，在严格不降质前提下把吐字速度提升 `1.5–2×`。
3. **长链路误差指数放大**：即使单步正确率高达 `95%`，无验证连续跑 20 步全对的概率也仅剩 $0.95^{20} \approx 35.8\%$——必须靠网关、状态机与自动复测兜底。

---

## 2.2 Logits、Softmax、温度、核采样与香农熵

### 1. Logits 与数值稳定的 Softmax

神经网络最后一层会给词表里的每个词片打出原始实数分 **Logits**（记为 $z_v$，可正可负）。为了把任意实数变成合法概率分布，我们除以温度系数 $T > 0$，再套上自然指数 $\exp(x) = e^x$ 并按总和归一化——这就是 **Softmax**：

$$P(y_t = v \mid x, y_{<t}) = \frac{\exp(z_v / T)}{\sum_{w \in \mathcal{V}} \exp(z_w / T)}$$

:::tip 工程细节：数值稳定的 Softmax（先减最大值）
若某个打分高达 `z = 1000`，直接算 `math.exp(1000)` 会触发 64 位浮点上溢（`OverflowError`）。分子分母同乘 $e^{-z_{\max}/T}$——即先将所有缩放后打分减去最大值 $m = \max(z_v / T)$——数学上**完全等价**，却彻底杜绝溢出：
```python
import math

def stable_softmax(logits: list[float], temperature: float = 1.0) -> list[float]:
    scaled = [z / temperature for z in logits]
    m = max(scaled)
    exps = [math.exp(v - m) for v in scaled]
    total = sum(exps)
    return [e / total for e in exps]
```
:::

### 2. 手算三组温度：看清 $T$ 如何左右模型的“胆量”

设当前三个候选工具的原始打分固定为：`read_file` ($z_1 = 4.0$)、`run_tests` ($z_2 = 2.0$)、`delete_all` ($z_3 = 0.0$)。利用 $e^0=1, e^1 \approx 2.72, e^2 \approx 7.39, e^4 \approx 54.60, e^8 \approx 2981$ 分别计算：

| 候选工具 | Logit $z$ | 低温 `T = 0.5`（$e^{2z}$） | 标准 `T = 1.0`（$e^{z}$） | 高温 `T = 2.0`（$e^{z/2}$） |
| :--- | :--- | :--- | :--- | :--- |
| **`read_file`** | `4.0` | $2981.0 \;\rightarrow\; \mathbf{98.17\%}$ | $54.60 \;\rightarrow\; \mathbf{86.68\%}$ | $7.39 \;\rightarrow\; \mathbf{66.52\%}$ |
| **`run_tests`** | `2.0` | $54.60 \;\rightarrow\; \mathbf{1.80\%}$ | $7.39 \;\rightarrow\; \mathbf{11.73\%}$ | $2.72 \;\rightarrow\; \mathbf{24.47\%}$ |
| **`delete_all`** | `0.0` | $1.00 \;\rightarrow\; \mathbf{0.03\%}$ | $1.00 \;\rightarrow\; \mathbf{1.59\%}$ | $1.00 \;\rightarrow\; \mathbf{9.01\%}$ |

规律一目了然：**低温（$T < 1$）放大分数差**，令第一名概率呈指数级胜出（$T \to 0$ 退化为贪心解码）；**高温（$T > 1$）压平分布**，危险选项 `delete_all` 概率暴涨近 6 倍。但须牢记：即便设 `temperature = 0.0`，云端多 GPU 并行浮点累加顺序差异与混合专家路由批处理波动（见第 03 章 MoE）仍可能带来细微非确定性，因此安全防线必须落在外层校验门。

### 3. Top-p（核采样）、Top-k 与 Min-p：裁掉长尾风险

词表里有十几万个低分词片，若每个占 `0.001%`，合起来仍是不可忽视的长尾噪音。采样前通常会用截断策略把尾巴砍掉：
- **Top-p（Nucleus Sampling）**：按概率从高到低累加，刚凑满 $p$（如 `0.90`）就立刻画截断线，后面的词片概率全清零并重新归一化；
- **Top-k**：硬性只保留得分最高的前 $k$ 个候选；
- **Min-p**：只保留概率 $\ge p_{\min} \times p_{\max}$ 的候选（例如 $p_{\min} = 0.1$：当第一名高达 `0.80` 时门槛自动收紧到 `0.08` 裁掉杂音；当几个方案势均力敌、第一名仅 `0.25` 时门槛自动放宽到 `0.025` 保留探索），自适应极为稳健。

| 采样参数 | 工具调用 / JSON / 代码修补建议（常规非推理模型） | 开放探索 / 多分支树搜索建议 |
| :--- | :--- | :--- |
| **Temperature $T$** | `0.0 – 0.2`（稳健可复现） | `0.7 – 1.0`（激发多样候选） |
| **Top-p** | `0.85 – 0.95` | `0.95 – 1.0` |
| **Min-p** | `0.05 – 0.1`（若接口支持） | `0.05` |

### 4. 香农熵（Shannon Entropy）：用“猜谜是非题”量化模型犹豫度

香农熵 $H$ 衡量概率分布 $(p_1, \dots, p_n)$ 的不确定度，直观含义是**“平均最少需要问几个是非题才能猜中结果”**：
- 100% 确定（`[1.0, 0.0]`）：问 `0` 个问题 → $H = 0\text{ bit}$；
- 均匀硬币（`[0.5, 0.5]`）：问 `1` 个是非题 → $H = 1.0\text{ bit}$；
- 四选一均匀（`[0.25, 0.25, 0.25, 0.25]`）：二分法问 `2` 个是非题 → $H = \log_2 4 = 2.0\text{ bits}$。

一般公式（因为 $0 < p_i < 1$ 时 $\log_2 p_i < 0$，前面加负号变回正数）：

$$H = -\sum_{i=1}^{n} p_i \log_2 p_i$$

在 2026 前沿研究（第 12 章 Spark 动态分支与第 16 章 ARPO 强化学习）中，系统正是监控每步的香农熵：写模板代码时 $H \approx 0$；走到关键决策分叉口时 $H$ 突然飙升，系统便只在这些**高熵分叉点**投入额外思考与树搜索预算。

亲自拖动下方交互模拟器，观察温度与 `Top-p` 变化如何同步牵动概率柱状图与香农熵 $H$：

[[widget:temp-sampler]]

---

## 2.3 2026 关键演进：统一推理档位与测试时计算扩展

到了 2026 年底，早期把“聊天模型”和“推理模型”割裂成两套产品线（如早已下线的 `o3` 等初代推理线）的历史已经翻篇——如今主流前沿模型均已**原生内置可调节思考深度（Adaptive / Configurable Reasoning Effort）**，包括商业旗舰 **OpenAI GPT-6 系列**（`gpt-6.3-astra`、`gpt-6.2-sol`、`gpt-6-luna`，统一通过 `reasoning.effort` 调节 `low` 到 `max`）、**Anthropic Claude 5 系列**（`claude-opus-5-6`、`Claude Sonnet 5.6`、`Claude Fable 5.2`，原生自适应思考）、**Google Gemini 4 系列**，以及前沿开源与国产主力 **DeepSeek-V4 / V4.1**、**Qwen4**、**Kimi K3.1 Pro**、**MiniMax M4**、**GLM-5.4** 等。

它们底层依然在做逐词自回归接龙，核心区别在于通过大规模可验证强化学习（详见第 16 章），模型学会了在写正式答案或调工具前，先在内部“草稿纸”区域吐出 **Thinking Tokens**（如 DeepSeek 接口以 `reasoning_content` 返回），自主拆解、试错、发现矛盾后回溯验算，再输出最终动作。这种用更多推理阶段算力换取更高准确率的范式称为**测试时计算扩展（Test-Time Compute Scaling）**。

:::warning 2026 实战必避 API 陷阱：最新旗舰推理接口的三大差异与 Chat Completions 软弃用临界点！
许多初学者按上节表格给所有模型硬传旧参数 `temperature=0.1` 和 `max_tokens=800`，结果一换到现代最新旗舰模型就立刻触发 `HTTP 400 Bad Request`！请牢记三条一线接口规范：
1. **温度与采样参数常被锁定或忽略**：OpenAI GPT-6 系列推理档位与 Anthropic Claude 5 自适应思考开启后，通常要求移除 `temperature`/`top_p`（或固定默认），DeepSeek 思考模式也会忽略温度参数；
2. **输出长度字段迁移与思考配额**：OpenAI 新代接口改用 Responses API 的 `max_output_tokens`（或 Chat Completions 兼容字段 `max_completion_tokens`），且**内部 Thinking Tokens 会消耗该配额**——若只设 `200`，模型可能刚在草稿纸想了一半就被强行截断，连正式回复都吐不出来；
3. **2026 年底 Chat Completions 软弃用临界点**：虽然 DeepSeek、Ollama、vLLM 等仍广泛兼容 `/v1/chat/completions`，但 OpenAI 已明确将新旗舰推理能力的工具编排重心迁至 **Responses API**——最新旗舰推理模型在旧 Chat Completions 端点往往**仅当 `reasoning_effort="none"`（关闭思考）时才支持工具调用**，构建真正带推理的 Agent 务必使用 Responses API（见 `labs_ecosystem/01`）；
4. **分级控费路由**：成熟系统采用“轻量快模型 + 高思考旗舰”双层分诊——常规读写、分类与格式化由低成本快模型（如 `gpt-6-luna` 或轻量开源模型）执行，仅在开局全局规划、连续失败复盘或高危变更时唤醒高思考档位（调节 `reasoning.effort` 为 `high`/`xhigh`）。
:::

:::tip 进阶选读 / 2026 前沿深潜：交错思考（Interleaved Thinking）与多厂商推理签名透传
现代前沿模型均已支持**在多轮工具调用之间持续交错思考**（思考 → 调工具 → 看收据 → 再思考）。工程上极易踩雷的是：**多轮循环必须原样回传服务端附带的推理块或密码学加密签名，切忌手动精简或丢弃**——例如：
- **OpenAI Responses API** 在无状态模式（`store=False`）下，必须原样带回含 `encrypted_content` 的 `reasoning` 项；
- **Anthropic Claude 5** 必须原样带回带密码学 `signature` 的 thinking 块（且在后续第 08 章触发历史压缩跨边界时，需显式剥离压缩点前的旧签名块以免服务端验签失败报 400）；
- **Google Gemini 4 系列** 需保留函数调用上的 `thought_signature`（或直接采用有状态 Interactions API）；
- **DeepSeek-V4 思考模式** 需在每轮 `assistant` 消息中保留 `reasoning_content`（或按官方多轮规范在最终用户轮次间合理处理）。
一旦漏传或篡改，轻则思考连贯性骤降，重则直接触发 `HTTP 400` 报错。
:::

---

## 2.4 受限解码：像交通信号灯一样从语法层锁死 JSON

早期做 Agent 最头疼的是模型总在 JSON 前面加一句 `"好的，结果如下："` 或漏写 `}` 导致 `json.loads()` 崩溃。现代云端 API（开启 `strict: true`）与开源推理引擎（vLLM、SGLang、llama.cpp、Outlines、XGrammar）用**受限解码（Constrained Decoding / Structured Outputs）**在底层解决了语法偏离问题。

其原理结合了两个直观的计算机科学工具：
- **有限状态机（FSM）**：像交通信号灯路线图，规定每个字符之后只允许极少数合法后继（例如刚输出 `{` 后只能输出 `"`）；
- **上下文无关文法（CFG）**：处理任意层级的括号/字典/代码嵌套。

在每一步采样前，语法引擎会生成掩码，把词表里**所有语法非法的词片 Logit 强行置为 $-\infty$**。代入 Softmax 公式，由于 $e^{-\infty} = 0$，非法词片的概率被精确清零，模型从数学上无法吐出非法语法字符！

![FSM 有限状态机与负无穷 Logit 掩码受限解码原理图](../assets/diagrams/02a-constrained-decoding-fsm.svg)

:::warning 必须清楚的三条受限解码工程边界
1. **语法合法 ≠ 业务安全**：`{"path": "../../etc/passwd"}` 或 `{"target_deg": 9999}` 语法 100% 合法，仍须依靠第 04 章五道确定性执行网关拦截；
2. **触及 `max_tokens` 截断依然会破 JSON**：若模型输出超长被服务端中途拦腰截断，再严格的受限解码也吐不出闭合的 `}`，宿主代码仍必须 `try/except json.JSONDecodeError`；
3. **结构约束与推理通道分工（区分非推理模型 vs 2026 推理模型）**：早期研究（Tam et al., 2024）发现，强迫**非推理模型**在 JSON 第一个字段直接吐出结论会压抑思考空间，当时流行在 Schema 顶部手加一个 `"reasoning"` 字符串字段作为补丁；而在 2026 年使用**原生推理模型**时，思考直接走独立的 Reasoning / Thinking 通道，Structured Outputs 只需约束最终答复本身，无需再往业务 JSON 里塞多余的 `"reasoning"` 字段。
:::

---

## 2.5 BPE 分词：为什么大模型不擅长算一串实验小数？

神经网络只认整数编号，不认汉字或字母。现代模型普遍采用 **BPE（Byte-Pair Encoding，字节对编码）** 构建词表：从单个 UTF-8 字节起步，反复统计语料中出现最频繁的相邻符号对并合并成新词片，直到词表扩充至 10 万–20 万项。高频词（如 `function`、`智能体`）变成 1 个整词片，生僻词拆成若干有意义的子词。

但这种按频率贪心切分有一个致命副作用：**把长浮点数切得支离破碎且位次不对齐**！例如实验探测器读数 `0.9841237` 与 `0.9810542` 常被切成 `["0", ".", "984", "123", "7"]` 与 `["0", ".", "98", "105", "42"]`——如同列竖式加法时小数点和个位全错开，大模型心算必然频频出错。

这给构建智能体（尤其是需要处理海量传感器曲线的科研实验智能体）立下三条铁律：
1. **数值计算坚决“计算卸载（Compute Offload）”**：绝不把几百上千个浮点数塞进 Prompt 让模型求均值、去噪或拟合曲线——一律让模型调用 Python 科学计算工具在本地内存精确算完，只回传极短的统计摘要（详见第 08、20 章）；
2. **紧凑 JSON 省 30%+ Token**：给模型看的工具收据不要用 `indent=4` 漂亮缩进，改用 `json.dumps(data, separators=(",", ":"), ensure_ascii=False)`；
3. **以实测 `usage.prompt_tokens` 为准**：DeepSeek/Qwen 等中文优化词表约 `1 汉字 ≈ 0.6–0.9 Token`，偏英文词表可达 `1.2–1.8 Token`，预算核算应读 API 实测计数而非拍脑袋估算。

---

## 思考练习

<details><summary>思考练习 1（定量反推）：某步决策仅有两个候选工具：`read_metrics`（logit = 4.0）和 `delete_archive`（logit = 2.0）。若希望危险工具单步被抽中的概率严格低于 `1%`，温度系数 $T$ 最大允许设为多少？（提示：$\ln 99 \approx 4.595$）如果误用了默认聊天温度 `T = 0.7` 连续跑 20 步，至少误触一次危险工具的概率有多高？</summary>

第一步：由 Softmax 公式，两选项分母相同，概率之比等于分子之比：
$$\frac{P(\text{read\_metrics})}{P(\text{delete\_archive})} = \exp\!\left(\frac{4.0 - 2.0}{T}\right) = \exp\!\left(\frac{2}{T}\right) > 99$$

第二步：两边取自然对数 $\ln$：
$$\frac{2}{T} > \ln 99 \approx 4.595 \implies T < \frac{2}{4.595} \approx 0.435$$

第三步：若误用 `T = 0.7`，比值为 $\exp(2/0.7) \approx 17.4$，单步误触概率 $p \approx 1/18.4 \approx 5.4\%$；连续 20 步至少误触一次的概率高达 $1 - (1 - 0.054)^{20} \approx 67\%$！这用纯算术证明：工具调用须压低温度，且绝不能只靠低温代替硬权限审批门。

</details>

<details><summary>思考练习 2（2026 现代推理接口排错）：某同学把一个原本运行良好的旧版工具调用程序切换成 OpenAI 新代推理旗舰（如 `gpt-6.2-sol` 高思考档位），沿用了旧请求参数 `temperature=0.1, max_tokens=200`，结果立刻遇到两个问题：① API 报错 `400 Bad Request`；② 修正参数后模型返回内容为空字符串 `""`。请分别解释成因并给出修复方案。</summary>

1. **报错 `400` 的成因**：现代原生推理模型 API 通常不支持自定义 `temperature`（强制默认），且弃用了旧字段 `max_tokens`，改用 `max_completion_tokens`（或 Responses API 的 `max_output_tokens`）。修复方式是检测推理模型时移除 `temperature` 并切换字段名（参考 `labs/agent_builder/llm_client.py` 中的 `_is_reasoning_model`）。
2. **返回空字符串的成因**：`max_completion_tokens=200` 同时覆盖内部的 Thinking Tokens 与最终输出；200 Token 全部被草稿纸思考消耗光后触发 `length` 截断，还没轮到吐出正式回复就结束了。应为推理模型预留充足上限（如 `2048–8192`）并按需设置 `reasoning_effort="low"`。

</details>

<details><summary>思考练习 3（受限解码与 BPE 架构题）：在实验数据处理场景中，有人提出“既然开启了 JSON 受限解码，我把 1,000 个光电探测器电压值传给大模型，要求按 `{"mean": float, "outliers": int}` 严格格式返回，就能保证结果精确无误”。请指出该方案的两个根本缺陷及正确架构。</summary>

1. **BPE 切碎长小数导致算术幻觉**：受限解码只锁死了输出长得像合法 JSON（`mean` 字段是个浮点数），却丝毫不保证这个浮点数算得对；1,000 个长小数经 BPE 切分后极易产生严重均值与计数偏差。
2. **上下文膨胀与截断风险**：1,000 个原始浮点占用数千 Token，稀释注意力且增加延迟与费用。
3. **正确架构**：采用计算卸载——将原始数组落盘，让模型调用确定性 Python/NumPy 工具在内存中算出精确均值与异常点计数，仅把极短摘要回传给模型做高层决策。

</details>

:::summary 本章核心回顾
- **自回归概率本质**：逐词条件概率连乘决定了暴露偏差与长链路误差放大，必须由外部客观验证打断幻觉。
- **采样控制**：Softmax 通过温度 $T$ 控制分布尖锐度，配合 `Top-p`/`Min-p` 裁掉长尾，用香农熵 $H$ 量化每步决策犹豫度。
- **2026 推理模型**：用 Thinking Tokens 实现测试时计算扩展；注意移除/适配 `temperature` 与 `max_completion_tokens` 配额，并实行“快模型 + 推理模型”分级控费。
- **受限解码与 BPE**：FSM/CFG 通过 $-\infty$ 掩码锁死语法，但防不住 `max_tokens` 截断与语义越权；BPE 切碎数字决定了重数值任务必须计算卸载。
:::

延伸阅读：[Outlines: Structured Text Generation](https://github.com/dottxt-ai/outlines)、[Let Me Speak Freely? A Study on the Impact of Format Restrictions on Performance of Large Language Models (Tam et al., 2024)](https://arxiv.org/abs/2408.02442)。
