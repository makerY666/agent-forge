# Agent Forge · 自主智能体从零到精通（2026 权威工程教材与真实 API 实战平台）

> **在线阅读（GitHub Pages）**：https://makerY666.github.io/agent-forge/

面向希望系统掌握自主智能体（Autonomous Agents）架构设计、协议工程、上下文治理、异步协作、科学评测与强化学习后训练的中文交互式工程教材。**第 01–16 章为通用自主智能体核心工程（不预设任何量子光学背景），第 17–19 章为面向零光学基础智能体工程师的科研实验闭环应用专篇。**

全书包含：
- **20 章、6 大篇、26.3 万字**系统精讲（面向大一零概率论基础与 Python 初学者，概念先定义后使用、覆盖 2025–2026 前沿共识与核验论文）
- **28 张自绘无重叠矢量原理图**（自动化几何重叠/裁切/溢出校验）
- **16 个浏览器端概念交互模拟器**（采样、自注意力与因果掩码、KV Prefix Cache、asyncio 时间轴、执行网关、状态机、上下文预算、二维语义向量、RRF、记忆衰减、UCT、异步甘特图、pass^k、GRPO、MZI 干涉仪等）
- **12 阶内嵌网页的真实 OpenAI-Compatible API 渐进式 Python Agent 实验台**（零第三方依赖，预设 DeepSeek，共享 `labs/agent_builder/` 核心内核，全宽引导式代码解剖 + Python 初学者语法导读 + 实时多轮运行 + 12 阶架构图谱）
- **60 道深度思考练习**（含定量推导、隐蔽缺陷诊断、架构权衡与收官综合设计）
- **103 个教学专栏 & 793 条离线 KaTeX 公式**

## 快速体验

### 方式一：在线阅读或纯离线静态阅读（无需 Python / Node / API Key）
直接访问上方 **GitHub Pages** 在线地址，或双击本地 `index.html`，即可完整阅读全部 20 章、操作 16 个交互模拟器、浏览 12 阶 Python 源码解剖与离线录制轨迹，支持 `Ctrl+K` / `/` 全书搜索、浅色 / 深色主题与本地进度保存。

### 方式二：启动本地交互工作台（推荐：可在网页内直接运行真实 API 多轮 Python Agent）
```bash
# 兼容 Python 3.8+，纯标准库零依赖
python server.py
```
浏览器打开 `http://127.0.0.1:3000/` 后，点击右上角 **「API」** 按钮填入任意 OpenAI-Compatible Key（如 DeepSeek、OpenAI、OpenRouter 或本地 Ollama）；若启动前已设置环境变量 `DEEPSEEK_API_KEY` 或 `OPENAI_API_KEY`，可直接勾选使用本地环境变量运行（密钥不会暴露给浏览器）。

## 12 阶渐进式真实 Agent 工程（`labs/`）

所有阶段共享 `labs/agent_builder/types.py` 与 `labs/agent_builder/llm_client.py`（支持原生 Function Calling、增量 UTF-8 SSE 流式读取、Full Jitter 重试与 KV Prefix Cache 命中统计）：

```bash
# 离线确定性回归验证（零 API 成本，秒级跑通）
python labs/run_all.py --offline

# 使用本机 DEEPSEEK_API_KEY / OPENAI_API_KEY 端到端实测全部 12 阶
python labs/run_all.py --live
```

| 阶段 | 文件 | 对应章节 | 核心新增工程能力 |
| :--- | :--- | :--- | :--- |
| S01 | `labs/01_minimal_agent_loop.py` | Ch 01 | 最小闭环 Agent、受限单测验证器与客观验收门 |
| S02 | `labs/02_async_resilient_client.py` | Ch 02–03 | 增量 UTF-8 SSE 分帧、`Semaphore + wait_for` 隔离与前缀缓存探针 |
| S03 | `labs/03_tool_gateway_aci.py` | Ch 04 | 五道执行网关、路径穿越防护、ACI 自纠与幂等 `call_id` 缓存 |
| S04 | `labs/04_mcp_a2a_skills.py` | Ch 05 | MCP JSON-RPC 2.0（`isError`）、A2A `AgentCard`/`Task` 与 `SKILL.md` |
| S05 | `labs/05_state_machine_harness.py` | Ch 06 | 双哈希（代码+测试集）状态机、`fsync + os.replace` 原子快照恢复 |
| S06 | `labs/06_security_defense.py` | Ch 07 | 工具描述哈希钉死防 Rug-Pull 与 Dual-LLM / CaMeL 防注入隔离 |
| S07 | `labs/07_context_engineering.py` | Ch 08 | 四层缓存友好排版、Pointer-over-Payload 与四槽位诚实压缩 |
| S08 | `labs/08_hybrid_agentic_rag.py` | Ch 09 | Contextual Retrieval + BM25 + Dense + RRF 与 Agentic 溯源检索 |
| S09 | `labs/09_memory_governance.py` | Ch 10 | 巩固衰减模型、ACE 增量整理器与血缘 DAG 撤回降级 |
| S10 | `labs/10_planning_exploration.py` | Ch 11–12 | UCT 分叉、实质状态指纹空转熔断器与三要素 Reflexion |
| S11 | `labs/11_async_multi_agent.py` | Ch 13–14 | `PriorityQueue` 抢占、域隔离 `epoch` 与 Blind-Verifier 盲测双智能体 |
| S12 | `labs/12_eval_and_mzi_agent.py` | Ch 15–19 | 无偏 `pass@k` / Bootstrap / GRPO、5,000 点计算卸载与 MZI 数字孪生闭环 |

## 构建与自动化验收

```bash
npm install
npm run diagrams   # 重新生成全部 28 张矢量原理图
npm run build      # 编译 20 章 HTML、同步 workbench-data.js、执行零裸露 Markdown/Math 门禁
npm run labs       # 运行全部 12 阶离线实验断言
npm test           # 运行 Playwright 全站审计（SVG 零重叠 + 16 模拟器 + 12 实验台 + 4 视口零溢出 + 双主题 WCAG AA）
```
