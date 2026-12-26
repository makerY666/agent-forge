# Agent Forge · 自主智能体工程

假设你交给助手一项简单的任务：“帮我看看第 17 批的三条记录收齐了没有？”它从工具里读到了 `[1, 1, 3]`，数一数，正好三条。你一眼就能看出漏了 2 号。那怎样让助手也发现问题，自己去查一次存档，查不到时如实说明还缺什么？

这套教程从这样的小问题讲起，带你用 Python 搭一个能调用工具、根据结果调整行动、在权限和预算内独立完成任务的 Agent。全书 22 章，包括 38 张图、16 个概念模拟器、8 个随文推演、22 道即时判断题和 66 道展开式练习。

**读者只需要会简单的 Python，具备高中数学和初步微积分、线性代数基础。无需学过量子光学。** 第 00–17 章讲通用智能体工程。第 18–21 章以实验室为应用场景，假设实验团队已经提供设备、操作规程和分析接口。你只负责智能体软件。涉及具体光学原理的推导和计算练习均可选读。

## 从哪里开始

- **读教材**　[在线阅读](https://makerY666.github.io/agent-forge/)或下载仓库、解压并双击 `index.html`。按 Ctrl+K 或 / 可查到章节和项目中的小节。首页会记住最近读到的小节，点击“继续阅读”即可返回。点图或聚焦后按 Enter 放大，预览中可用 +、−、0 和方向键，也可触屏平移。
- **写出完整的 Agent 循环**　看[补查记录的编程项目](practicum/loop/README.md)，试着自己接通模型请求、工具执行、结果回传与验收。读过第 04 章就可以开始。
- **练习一个具体问题**　打开[编程手册](practicum/README.md)，单独练习参数检查、重试、记忆或复测策略。还可以挑战[自习室查询题](practicum/transfer/README.md)，从空白文件写出另一种助手。
- **深入原理**　从[注意力与缓存](chapters/03-transformer-kv-context.md)、[统计评测](chapters/15-evaluation-observability.md)、[策略梯度与后训练](chapters/16-agentic-rl-posttraining.md)和[六个开源项目的源码](chapters/17-open-source-agent-architectures.md)进入。第 21 章附[术语和论文索引](chapters/21-glossary-roadmap.md)。

## 第一次动手

在含 `index.html` 的目录打开终端。使用 Python 3.8 以上版本即可离线完成下列练习，建议新装 Python 3.11 以上版本。

```bash
python --version
python labs/01_minimal_agent_loop.py --offline
python practicum/run.py --agent
```

第一条实验命令应显示 `Stage 01 PASS`。先看为什么第一次测试失败，再查为何第二次可以交付。下一条演示八个函数在不同输入下怎样工作。想检查自己的答案，把它们写进 `practicum/student.py`，运行 `python practicum/run.py --agent --student`。四项计算练习是选做题，完成后可用 `--all --student` 一起检查。

## 从一份报告写到一个会用工具的 Agent

试试下面两条命令。两次助手查到的读数都是 42，为什么第二次不能提交？

```bash
python practicum/loop/run.py
python practicum/loop/run.py --case wrong-batch
```

看清工具的回信后，打开 [practicum/loop/student.py](practicum/loop/student.py)。这次你负责写出整段循环。运行 `python practicum/loop/run.py --student --check`，验收程序会检查每轮消息、工具调用、剩余预算和报告内容。打开[项目讲解](practicum/loop/README.md)可以逐行对照。

独立迁移题另给一组查询接口。你要自己决定先查哪个馆、什么情况下值得花一次机会问导航、什么时候证据足够。写好仓库根目录的 `agent.py` 后，执行 `python practicum/transfer/grade.py agent.py --trace`，把你的策略与固定顺序逐题比较。

## 12 阶代码实验

| 实验 | 章节 | 要验证的问题 | 生态对照 |
|---|---|---|---|
| [S01](labs/01_minimal_agent_loop.py) | 01 | 提交新候选后，旧收据还能用吗？ | [Responses + Pydantic](labs_ecosystem/01_openai_responses_agent.py) |
| [S02](labs/02_async_resilient_client.py) | 00、02、03 | 中文跨字节、流式分帧、超时与重试 | [httpx](labs_ecosystem/02_httpx_async_client.py) |
| [S03](labs/03_tool_gateway_aci.py) | 04 | 同一操作重试、异参冲突和预算 | [Pydantic 网关](labs_ecosystem/03_pydantic_gateway.py) |
| [S04](labs/04_mcp_a2a_skills.py) | 05 | MCP 发现与业务错误、A2A 消息、技能加载 | [真实 stdio 双版本探针](labs_ecosystem/04_fastmcp_server_client.py) |
| [S05](labs/05_state_machine_harness.py) | 06 | 交付终态、快照与收据校验 | [LangGraph 审批](labs_ecosystem/05_langgraph_state_machine.py) |
| [S06](labs/06_security_defense.py) | 07 | 外部文本的权限、缺测和单位 | 见第 07 章 |
| [S07](labs/07_context_engineering.py) | 08 | 三次压缩后重新核对原始证据 | 见第 08 章 |
| [S08](labs/08_hybrid_agentic_rag.py) | 09 | 混合检索与证据版本校验 | 见第 09 章 |
| [S09](labs/09_memory_governance.py) | 10 | 记忆更新、多层依赖撤回 | 见第 10 章 |
| [S10](labs/10_planning_exploration.py) | 11、12 | 树搜索、进展判断与可落实的复盘 | 见第 12 章 |
| [S11](labs/11_async_multi_agent.py) | 13、14 | 乱序、故障隔离、盲测与独立验收 | [Agents SDK](labs_ecosystem/06_openai_agents_sdk_handoff.py) |
| [S12](labs/12_eval_and_mzi_agent.py) | 15–20 | 拟合、复测、停止、隐含参数盲评与策略比较 | [pytest + OpenTelemetry](labs_ecosystem/07_pytest_edd_and_otel.py) |

### 离线、联机和计算费用

网页离线回放展示构建时采集的固定结果。执行 `python server.py` 后打开 [本机工作台](http://127.0.0.1:3000/)，可在服务端重跑 Python。无需密钥即可完成离线实验。静态网页直连模型只作单轮文字推演，无法验证本地 Python 执行结果。

只有主动联网才使用模型服务。建议使用本机环境变量：DeepSeek 使用 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL`，OpenAI 使用 `OPENAI_API_KEY`、`OPENAI_MODEL` 和 `OPENAI_BASE_URL`。若同时配置两套，本地 A 轨优先选 OpenAI。模型、端点和账户权限须匹配。测试连接同样可能计费。不要在请求里放入实验室凭证或未获授权的数据。

选用本地环境密钥时，目标端点和模型由服务端配置决定。手填密钥只在当前标签页会话中保留，关闭共享设备前请清除密钥。网页实验台明确选联网运行后才会发送任务。命令行单阶加 `--live`，整套为 `python labs/run_all.py --live`，会产生多次模型请求。S01、S05 和 S11 只允许模型选择受控候选或提供结构化数据，勿将陌生代码直接交给本机解释器。

## 复测和构建

```bash
python labs/run_all.py --offline
python -m unittest discover -s practicum/tests -v
python labs/12_eval_and_mzi_agent.py --blind
```

B 轨需要 Python 3.11 以上版本和 [uv](https://docs.astral.sh/uv/)。安装依赖可能需要网络，下面的实验无需调用付费模型。

```bash
uv sync --locked
uv run python labs_ecosystem/04_fastmcp_server_client.py --probe
uv run python labs_ecosystem/05_langgraph_state_machine.py
uv run pytest -q
```

网页已在仓库中生成。编辑章节后再构建，需 Node.js、Python 与本机 Chrome 或 Edge。其他 Chromium 可通过 `CHROMIUM_PATH` 指定可执行文件。

```bash
npm ci
npm run diagrams
npm run build
npm test
```

修改正文请编辑 `chapters/*.md`。图示来源为 `assets/draw_diagrams.py`，实验台导读为 `labs/workbench_meta.json`。构建时会重跑离线阶段、检查导读行号并生成本地搜索索引与实训手册。站点回归检查图中文字边界、实际控件、四种视口与双主题 axe 规则。也可以单独运行 `npm run test:reading`，用键盘和触屏走一遍续读、查找和实验流程。`npm run test:upgrade` 检查旧缓存、资源加载失败和断网阅读。
