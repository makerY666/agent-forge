# Agent Forge · 自主智能体从零到精通（2026 权威工程教材与双轨实战平台）

> **在线阅读（GitHub Pages）**：https://makerY666.github.io/agent-forge/

面向**具备基础 Python 语法（`if/for/def`）的读者及自主智能体开发者**的系统化交互式工程教材。全书以**自主智能体工程本身为核心**（**第 00–17 章**覆盖现代通用 Agent 架构、主流 2026 生态与六大开源项目源码精读），并在 **第 18–21 章** 面向**无需量子光学背景的读者**无缝衔接实验仪器抽象、信号处理与物理安全互锁实战（不陷入深奥物理理论推导）。

全书包含：
- **22 章、6 大篇**系统精讲（第 00 章工程起跑先行，大模型拆分为采样推理与 Transformer/KV Cache 两章，新增第 17 章六大主流开源 Agent 源码精读与 GUI 智能体）
- **38 张自绘无重叠矢量原理图**（含因果注意力热力图、FSM 掩码图、六类仪器噪声真实信号曲线、正交 MZI 光路与开源架构全景图，全量通过 Chrome 几何重叠/裁切/溢出校验）
- **16 个浏览器端交互模拟器**（采样、自注意力与因果掩码、KV Prefix Cache、asyncio 时间轴、执行网关、状态机、上下文预算、二维语义向量、RRF、记忆衰减、UCT、异步甘特图、`pass^k`、GRPO、MZI 干涉仪等）
- **12 阶双轨内嵌网页真实 API 实验台**：**轨道 A（`labs/`）** 零第三方依赖纯标准库剖析核心原理；**轨道 B（`labs_ecosystem/`）** 同步展示 2026 真实主流生态 SDK（`openai` Responses API、`pydantic` v2、`httpx`、`mcp` v2 `MCPServer`、`LangGraph`、`OpenAI Agents SDK`、`pytest` + `OpenTelemetry`）
- **66 道深度思考练习**（每章 3 题，含定量推导、故障诊断、架构权衡与综合设计）

## 快速体验

### 方式一：在线阅读或纯离线静态阅读（无需 Python / Node / API Key）
直接访问上方 **GitHub Pages** 在线地址，或双击本地 `index.html`，即可完整阅读全部 22 章、操作 16 个交互模拟器、浏览 12 阶双轨源码解剖与离线录制轨迹，支持 `Ctrl+K` / `/` 全书搜索、浅色 / 深色主题与本地进度保存。

### 方式二：启动本地交互工作台（轨道 A：Python 3.8+ 纯标准库零依赖）
```bash
# Windows PowerShell / macOS / Linux 均可直接运行
python server.py
```
浏览器打开 `http://127.0.0.1:3000/` 后，点击右上角 **「API」** 按钮填入任意 OpenAI-Compatible Key（支持 DeepSeek-V4、OpenAI `gpt-6.2-sol` / `gpt-6.3-astra`、OpenRouter、Kimi K3.1 Pro / MiniMax M4 / GLM-5.4 或本地 Ollama `qwen4`）；若启动前已设置环境变量（PowerShell: `$env:DEEPSEEK_API_KEY="sk-..."`，Bash: `export DEEPSEEK_API_KEY="sk-..."`），可直接勾选使用本地环境变量运行（密钥不会暴露给浏览器）。

### 方式三：运行 2026 真实主流生态实战（轨道 B：Python 3.11+ 与 `uv`）
```bash
# 安装 uv（若未安装）：https://docs.astral.sh/uv/
uv sync

# 离线零成本运行 EDD 回归门 + OpenTelemetry Span 追踪
uv run pytest labs_ecosystem/07_pytest_edd_and_otel.py

# 运行 LangGraph 持久化状态机与人工审批挂起/恢复
uv run python labs_ecosystem/05_langgraph_state_machine.py
```

## 双轨渐进式真实 Agent 工程

### 轨道 A：`labs/`（12 阶零依赖内核，共享 `labs/agent_builder/`）
```bash
# 离线确定性回归验证（零 API 成本，秒级跑通全部 12 阶）
python labs/run_all.py --offline

# 使用本机 DEEPSEEK_API_KEY / OPENAI_API_KEY 端到端实测全部 12 阶
python labs/run_all.py --live
```

| 阶段 | 内核脚本（`labs/`） | 对应章节 | 主流生态对照（`labs_ecosystem/`） | 核心工程能力 |
| :--- | :--- | :--- | :--- | :--- |
| S01 | `01_minimal_agent_loop.py` | Ch 01 | `01_openai_responses_agent.py` | 最小闭环 Agent、受限验证器与 Responses API |
| S02 | `02_async_resilient_client.py` | Ch 00 / 02–03 | `02_httpx_async_client.py` | 增量 UTF-8 SSE、`TaskGroup` 并发与前缀缓存探针 |
| S03 | `03_tool_gateway_aci.py` | Ch 04 | `03_pydantic_gateway.py` | 五道执行网关（幂等先于预算）、Pydantic v2 严格校验 |
| S04 | `04_mcp_a2a_skills.py` | Ch 05 | `04_fastmcp_server_client.py` | `mcp` v2 `MCPServer`、A2A `AgentCard`/`SendMessage` 与 `SKILL.md` |
| S05 | `05_state_machine_harness.py` | Ch 06 | `05_langgraph_state_machine.py` | 双哈希状态机、原子快照与 `LangGraph` `interrupt()` 审批 |
| S06 | `06_security_defense.py` | Ch 07 | — | 工具描述 SHA-256 钉死防 Rug-Pull 与 Dual-LLM / CaMeL |
| S07 | `07_context_engineering.py` | Ch 08 | — | 四层缓存友好排版、Pointer-over-Payload 与迟滞压缩 |
| S08 | `08_hybrid_agentic_rag.py` | Ch 09 | — | Contextual Retrieval + 中英 BM25 + Dense + RRF 多跳 |
| S09 | `09_memory_governance.py` | Ch 10 | — | 巩固衰减、ACE 增量整理器、防投毒写入门与血缘 DAG |
| S10 | `10_planning_exploration.py` | Ch 11–12 | — | UCT 树搜索、含进展键空转熔断与三要素 Reflexion |
| S11 | `11_async_multi_agent.py` | Ch 13–14 | `06_openai_agents_sdk_handoff.py` | `PriorityQueue` 抢占、域隔离 `epoch` 与 Agents SDK 交接护栏 |
| S12 | `12_eval_and_mzi_agent.py` | Ch 15–20 | `07_pytest_edd_and_otel.py` | 无偏 `pass@k` / Bootstrap / `pytest`+OTel 与 MZI 闭环（1,200× 卸载） |

## 构建与自动化验收

```bash
npm install
npm run diagrams   # 重新生成全部 38 张矢量原理图
npm run build      # 编译 22 章 HTML、校验 walkthrough 行号与生态代码、执行零裸露 Markdown/Math 门禁
npm run labs       # 运行全部 12 阶离线实验断言
npm test           # 运行 Playwright 全站审计（38 SVG 零重叠 + 16 模拟器 + 12 双轨实验台 + 4 视口零溢出 + 双主题 WCAG AA）
```
