# Agent Forge · 自主智能体工程

假设你交给助手一项简单的任务：“帮我看看第 17 批的三条记录收齐了没有？”它从工具里读到了 `[1, 1, 3]`，数一数，正好三条。你一眼就能看出漏了 2 号。那怎样让助手也发现问题，自己去查一次存档，查不到时如实说明还缺什么？

这套教程从这样的小问题讲起，带你用 Python 搭一个能调用工具、根据结果调整行动、在权限和预算内独立完成任务的 Agent。全书 22 章，配有 38 张图、16 个概念模拟器、9 个随文推演、44 道两两关联的判断题、22 次复述自查和 66 道展开式练习。

**会写 Python 函数、循环、列表和字典，有高中数学基础即可开始。** 第 03 章从点积和矩阵乘法讲起，第 11、15 章用小样本解释波动与抽样，第 16 章从曲线斜率讲到梯度。第 18–21 章以实验室为应用场景，先读工具契约，再按需补光学和统计。全书使用本地合成数据与模拟设备。完成软件练习不代表取得了真机操作许可。

## 从第一条记录到一套系统

打开[在线教材](https://makerY666.github.io/agent-forge/)或解压项目后双击 `index.html`。按 Ctrl+K 或 / 查小节、函数和实验编号，点 Aa 调整字号。代码默认自动换行，关闭或开启时正文和实验台一起切换，复制保留原始换行和缩进。进度分为已读、自测和项目自评，只保存在本浏览器。图示可点按放大，支持触屏平移和键盘的 +、−、0 与方向键。

全书围绕[双站实验助手](station.html)展开。把 [station/student.py](station/student.py) 留在编辑器里，每读完一组章节就给同一个程序增加一项本领。第一次遇到机制时先手写最小实现。等接口变多、工具跑在别的进程里、报告要交给同事时，再接入 SDK 来解决这些问题。

| 读到这里 | 动手做什么 | 怎样知道能继续了 |
|---|---|---|
| 00 的前两节、01 | 区分缺测和 0，写出能根据回执继续的循环 | 打乱记录、重复发一条，仍能找出漏掉的编号 |
| 02–05 | 回到 0.3 跟一次模型请求。给提议加参数约束，用 Pydantic 和 MCP 接通另一个进程 | 错误批次和越权请求都不会变成动作 |
| 06–07 | 写持久化申请记录，用 LangGraph 观察审批节点重入 | 重启后能辨别已受理、未执行和查不清三种情况 |
| 08–12 | 让助手查阅手册、找证据、撤回结论、选择复测 | 撤销一条回执，只有受它影响的报告需要重做 |
| 13–17 | 协调两站，借助 Agents SDK 观察交接，用 pytest 和跟踪记录定位失败 | 换一组乱序回包，能解释哪个工位必须等待 |
| 18–21 | 在模拟环境里完成双站闭环，把同一份复核包送入 SDK 审批 | 别人能复算你的结果。换成新任务后，你能独立写出策略并验收 |

每章先做自测，再按反馈回看相应段落。不会写某个函数时，翻到[编程手册](practicum/README.md)做对应的小题。需要把模型、工具和验收接起来时，用[补查记录](practicum/loop/README.md)练一次。独立迁移时再挑战[自习室查询](practicum/transfer/README.md)。

## 第一次动手

在含 `index.html` 的目录打开终端。全书统一使用 **Python 3.11 或更高版本**。从手写函数到接入 SDK，始终使用项目根目录的同一份 `.venv`。先做标准库练习，无需安装第三方包。

第一次在 Windows 运行 `py -3 --version`，在 macOS 或 Linux 运行 `python3 --version`。确认至少为 3.11，再用 `py -3 -m venv .venv` 或 `python3 -m venv .venv` 创建。已有合适的 `.venv` 就直接使用。

每次新开终端只需激活这份环境。PowerShell 用 `.\.venv\Scripts\Activate.ps1`，命令提示符用 `.venv\Scripts\activate.bat`，bash 或 zsh 用 `source .venv/bin/activate`。编辑器也选项目里的同一个解释器。用 `python -c "import sys; print(sys.executable)"` 核对路径，再运行下面的命令。详见[环境准备](chapters/00-engineering-launchpad.html#environment)。

```bash
python --version
python labs/01_minimal_agent_loop.py --offline
python -m station demo --case accepted
```

第一条实验命令应显示 `Stage 01 PASS`。找出第一版为何没通过，第二版补上了什么。接着看双站演示的 `通过 1/1`。一条申请已经被服务受理，助手却没有收到回执。在重启后的记录里找一找它如何确认申请状态。

### 双站工程

打开[项目手册](station/README.md)，从一条记录开始写。前五次提交各有公开单测，第六次要把接收任务、查询手册、执行提议、存储证据、故障恢复和报告复核接起来。两项独立验收分别覆盖 30 个班次情境和 8 个参照通道决策题。

```bash
python -m station check 1 --student
```

空模板应提示 `NotImplementedError`。从第一站开始实现。等主循环写好，再交给独立进程。下面的指令使用你的文件，可换成个人项目入口。导出时选择尚不存在的文件名。

```bash
python -m station grade station/student.py --fresh --export my-shift.json
python -m station verify my-shift.json
python -m station exam station/student.py --seed 17 --trace
```

验收程序给出通过班次中的有效报告与正确暂停数，也列出待查报告和超时。用 `python -m station verify my-shift.json --withdraw night:r1` 演练交付后撤回一项证据。对照同一批任务的结果时，比较调用记录、受理次数、课堂成本和总耗时。更换种子会改变数据，不会产生新的任务类型。正式验收请评审人另留样本。子进程用于隔开评审逻辑和模拟崩溃，只运行自己写的或已审阅的文件。

完成第六站后，用[报告交接](station.html#handoff)把 SDK 接在刚才的 `my-shift.json` 后面。先运行 `python -m station.handoff my-shift.json` 查看只读摘要，再写 [station/signoff.py](station/signoff.py) 的审批节点。用 `python -m station.handoff --check --student` 验证它。试着拒绝一次，再同意一次，确认只有批准且再次复核一致才归档。

### 需要分步练习时

`python practicum/run.py --agent` 演示八个函数如何在不同输入下工作。把自己要练的函数写进 [practicum/student.py](practicum/student.py)，运行 `python practicum/run.py --task 1 --student` 检查第一题。完成八项后用 `--agent --student` 一起检查。另有四项计算练习，完成后可用 `--all --student` 检查全部。

### 工具循环

试试下面两条命令。两次助手查到的读数都是 42，为什么第二次不能提交？

```bash
python practicum/loop/run.py
python practicum/loop/run.py --case wrong-batch
```

看清工具的回执后，打开 [practicum/loop/student.py](practicum/loop/student.py)。这次你负责写出整段循环。运行 `python practicum/loop/run.py --student --check`，验收程序会检查每轮消息、工具调用、剩余预算和报告内容。打开[项目讲解](practicum/loop/README.md)可以逐行对照。

独立迁移题另给一组查询接口。你要自己决定先查哪个馆、什么情况下值得花一次机会问导航、什么时候证据足够。写好仓库根目录的 `agent.py` 后，执行 `python practicum/transfer/grade.py agent.py --trace`，把你的策略与固定顺序逐题比较。

## 12 阶代码实验

网页实验台先读源码、运行实验，遇到工程问题再点“接入 SDK”。例如 S04 先固定入口比较通道 1 和 9，再保持通道 1，切换 `server/discover` 和 `initialize`。最后用 SDK 探针连接单独的进程，核对两次成功连接分别怎样发现工具。

| 实验 | 章节 | 要验证的问题 | 接下来用到的工具或章节 |
|---|---|---|---|
| [S01](labs/01_minimal_agent_loop.py) | 01 | 候选测试通过，进度消息可以代替提交吗？ | [Responses + Pydantic](labs_ecosystem/01_openai_responses_agent.py) |
| [S02](labs/02_async_resilient_client.py) | 00、02、03 | 中文跨字节、流式分帧、超时与重试 | [httpx](labs_ecosystem/02_httpx_async_client.py) |
| [S03](labs/03_tool_gateway_aci.py) | 04 | 同一操作重试、异参冲突和预算 | [Pydantic 网关](labs_ecosystem/03_pydantic_gateway.py) |
| [S04](labs/04_mcp_a2a_skills.py) | 05 | MCP 发现与业务错误、A2A 消息、技能加载 | [真实 stdio 双版本探针](labs_ecosystem/04_fastmcp_server_client.py) |
| [S05](labs/05_state_machine_harness.py) | 06 | 交付终态、快照与回执校验 | [LangGraph 审批](labs_ecosystem/05_langgraph_state_machine.py) |
| [S06](labs/06_security_defense.py) | 07 | 外部文本的权限、缺测和单位 | 见第 07 章 |
| [S07](labs/07_context_engineering.py) | 08 | 三次压缩后重新核对原始证据 | 见第 08 章 |
| [S08](labs/08_hybrid_agentic_rag.py) | 09 | 混合检索与证据版本校验 | 见第 09 章 |
| [S09](labs/09_memory_governance.py) | 10 | 记忆更新、多层依赖撤回 | 见第 10 章 |
| [S10](labs/10_planning_exploration.py) | 11、12 | 树搜索、进展判断与可落实的复盘 | 见第 12 章 |
| [S11](labs/11_async_multi_agent.py) | 13、14 | 乱序、故障隔离、盲测与独立验收 | [Agents SDK](labs_ecosystem/06_openai_agents_sdk_handoff.py) |
| [S12](labs/12_eval_and_mzi_agent.py) | 15–20 | 拟合、复测、停止、隐含参数盲评与策略比较 | [pytest + OpenTelemetry](labs_ecosystem/07_pytest_edd_and_otel.py) |

### 离线、联机和计算费用

网页离线回放展示构建时采集的固定结果。执行 `python server.py` 后打开 [本机工作台](http://127.0.0.1:3000/)，可在服务端重跑 Python。无需密钥即可完成离线实验。静态网页直连模型只作单轮文字推演，无法验证本地 Python 执行结果。

只有主动联网才使用模型服务。建议使用本机环境变量：DeepSeek 使用 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL`，OpenAI 使用 `OPENAI_API_KEY`、`OPENAI_MODEL` 和 `OPENAI_BASE_URL`。若同时配置两套，本地客户端优先选 OpenAI。模型、端点和账户权限须匹配。测试连接同样可能计费。本地实验台在临时错误时，每轮普通请求最多尝试三次。页面超时后，后台请求仍可能在处理，重新提交前先核对服务商的记录。不要在请求里放入实验室凭证或未获授权的数据。

选用本地环境密钥时，目标端点和模型由服务端配置决定。双站工程只有 `python -m station demo --live` 会使用本地环境配置请求模型，每班最多 6 次。手填密钥只在当前标签页会话中保留，关闭共享设备前请清除密钥。网页实验台明确选联网运行后才会发送任务。命令行单阶加 `--live`，整套为 `python labs/run_all.py --live`，会产生多次模型请求。S01、S05 和 S11 只允许模型选择受控候选或提供结构化数据，勿将陌生代码直接交给本机解释器。

## 复测和构建

```bash
python labs/run_all.py --offline
python -m unittest discover -s practicum/tests -v
python -m unittest discover -s station/tests -v
python -m station check all
python -m station exam station/reference.py --seed 17
python labs/12_eval_and_mzi_agent.py --challenge
python labs/12_eval_and_mzi_agent.py --blind
```

学到 SDK 时再安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。请确认仍在本项目激活的 `.venv` 中，用锁文件给它补装依赖。若终端不认识 `uv`，可在激活项目环境后用 `python -m pip install uv` 安装它。如果提示 `No module named pip`，在同一个环境中执行 `python -m ensurepip --upgrade` 再重试。安装可能需要网络，下面的实验无需调用付费模型。

```bash
uv sync --locked --active --inexact
python labs_ecosystem/04_fastmcp_server_client.py --probe
python labs_ecosystem/05_langgraph_state_machine.py
python -m pytest -q
python tests/snippets.py
```

网页已在仓库中生成。编辑章节后再构建，需 Node.js、Python 与本机 Chrome 或 Edge。其他 Chromium 可通过 `CHROMIUM_PATH` 指定可执行文件。

```bash
npm ci
npm run diagrams
npm run build
npm test
```

修改正文请编辑 `chapters/*.md`。图示来源为 `assets/draw_diagrams.py`，实验台导读为 `labs/workbench_meta.json`。构建时会重跑离线阶段、检查导读行号并生成本地搜索索引与实训手册。站点回归检查图中文字边界、实际控件、四种视口与双主题 axe 规则。也可以单独运行 `npm run test:reading`，用键盘和触屏走一遍续读、查找和实验流程。`npm run test:upgrade` 检查旧缓存、资源加载失败和断网阅读。

修改贯穿工程时同步更新 `station/README.md` 与 `station/tests`。章末判断、变式和逐项反馈保存在 `checks.json`。每次发布前运行离线模型契约测试，并核对[课程维护表](MAINTENANCE.md)中的接口、提交和反例。
