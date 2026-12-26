# 课程维护与试教

## 发布前用学生入口验收

在仓库根目录激活唯一的 Python 3.11 及以上项目环境 `.venv`。标准库实验不需要第三方包。完整验收先按 [README](README.md) 给同一环境补装 SDK 和测试依赖。网站从本机生成，浏览器端无需安装 Python。每次独立复测用新文件名，参考程序不会覆盖已经存在的复核包。

```bash
python -m station check all --export reference-shift.json
python -m station verify reference-shift.json
python -m station verify reference-shift.json --withdraw night:r1
python -m station.handoff --check
python -m station.handoff reference-shift.json --decision decline
python -m station exam station/reference.py --fresh
python tests/snippets.py
python -m pytest -q
npm run diagrams
npm run build
npm test
```

- 提交原始 Markdown、题库、图源或程序时，同步提交生成的网页和相应数据文件。构建会在本地启动参考程序，采集 10 条班次轨迹和 12 阶离线实验。固定的展示数据与个人运行结果分别标记。
- 给正文 Python 围栏写运行方式，例如 `python 可单独运行`、`python 接在上一段之后` 或 `python 3.11+ · Pydantic`。示例只用受信任的本地代码。检查程序以临时文件单独执行，接续片段先拼接，服务端只加载定义，不启动长驻服务。终端命令、接口报文、故意错误的学生片段另行检查。
- 保持书内旧链接可达。逐条检查 Markdown 的标题、交互控件与答案引用。首题要能仅靠已学内容作答，变式改变一个决定性条件。每个干扰项都要对应一种具体误解。检查首次作答、复做、禁用脚本时的回退和使用键盘的顺序。
- 按 320、390、768 和 1440 px 检查正文与目录，另用最大字号和触屏检查横滑、代码复制、公式和图解缩放。暗色模式、动态效果减弱、脚本未加载和离线文件版都要能阅读。自动规则扫描不能替代实际读屏、低视力与键盘使用者的试读。

## 易变接口与源码记录

以下为 2026-12-26 的核查点。建议每周筛查原始来源中影响运行行为的更改，发布前必须复查教程实际使用的端点和提交。若实现与文档不一致，分别记录包版本、上游提交、适用模式和离线实测结果。只有会改变示例、验收或选择依据的论文才进入主线。

| 位置 | 首要依据 | 更新时的反例 |
|---|---|---|
| 00、01、02 | [Responses](https://developers.openai.com/api/docs/guides/reasoning)、[持续推理](https://developers.openai.com/api/docs/guides/persistent-reasoning)、[DeepSeek](https://api-docs.deepseek.com/guides/thinking_mode/)、[Claude](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking) | 已通过测试但仅收到进度。空结果、拒绝、截断、工具后续接与期限到达分列。当前单元测试用合成响应，不是付费验证。 |
| 03 | [Qwen4](https://huggingface.co/docs/transformers/model_doc/qwen4)、[DeepSeek-V4](https://huggingface.co/deepseek-ai/DeepSeek-V4-Flash)、[Kimi K3](https://huggingface.co/moonshotai/Kimi-K3) | 分开核算逐层状态、缓存精度和实际命中，不能从窗口反推部署结构。 |
| 05 | [MCP 稳定规范](https://modelcontextprotocol.io/specification/latest)及 [A2A](https://a2a-protocol.org/latest/specification/) | 本机 SDK 双代探针。区分版本错误、参数错误、工具失败和等待输入的任务。 |
| 08–10 | [Self-Context](https://arxiv.org/abs/2612.01681)、[RepeatMem](https://arxiv.org/abs/2612.34253) | 三次交接后撤回原件，丢失指定范围中的最后一条记录。 |
| 15–16 | [Ageval](https://arxiv.org/html/2612.28044v1)、[TRIAL](https://arxiv.org/html/2612.23508v1) | 比较受理前后中断，分别记录重启、重发、内容错误和额外步骤。 |
| 17 | [六个项目及固定版本](chapters/17-open-source-agent-architectures.md) | 重新定位动作执行、状态恢复和输出验收的实际调用点。检查依赖中锁定的版本，不能只改章节日期。 |
| 18–21 | [OpticsLab](https://arxiv.org/html/2612.13082v2)、[RealQ-Bench](https://arxiv.org/html/2612.34082v1) | 分开评估策略与底层优化器，固定用量规则，复核区间宽度、覆盖、正确停止和有效报告。仿真与现场验证各自记录。 |

本次源码复核抽取每个仓库的一个文件，固定提交与当时默认分支的文件标识一致。变动时先读相关差异，再判断是否调整示例。

| 项目 | 位置 | 对照的文件标识（前七位） |
|---|---|---|
| mini-SWE-agent | [default.py](https://github.com/SWE-agent/mini-swe-agent/blob/eea7bc9f9c5eed05a176203c4eb8734c95d26e1e/src/minisweagent/agents/default.py#L92-L161) | 3888e21 |
| Codex | [compact.rs](https://github.com/openai/codex/blob/f8cc658d4616a071489aa0d2d67a04b57cb20412/codex-rs/core/src/compact.rs#L437-L471) | d86fac4 |
| OpenHands | [local_conversation.py](https://github.com/OpenHands/software-agent-sdk/blob/a0ff958f9174a54133fcf6d9684913f7809cb5cf/openhands-sdk/openhands/sdk/conversation/impl/local_conversation.py#L991-L1028) | cdfa914 |
| LangGraph | [types.py](https://github.com/langchain-ai/langgraph/blob/b792412387b682fae4e5468f39e197d6bafccd52/libs/langgraph/langgraph/types.py#L976-L1005) | 17cb5dc |
| smolagents | [agents.py](https://github.com/huggingface/smolagents/blob/e31bf18292d54d7708759a6b026f88f7cf06b6cc/src/smolagents/agents.py#L1641-L1767) | e609c6b |
| Agents SDK | [run.py](https://github.com/openai/openai-agents-python/blob/a5c9c90380becbdc8f5a882e08f911b6a845918f/src/agents/run.py#L345-L428) | 4f2c457 |

## 怎样判断新生能否独学

建议先邀请 6–10 位只会基本 Python、尚未系统学过微积分和线性代数的新生试读。以下是试教方案，尚无真人完课率。

1. 只提供教材和解压后的仓库，记录到首次离线通过的时间、遇到的首个报错和求助点。要求解释为什么先出现一次失败。
2. 遮住参考答案，交换编号、单位和数据次序。分别记录选择正确、能解释证据、写出可运行测试。只选择正确不能代表能实现。
3. 用未参与调试的实验班次，把审批、断线和撤回组合起来。请同伴独立重跑。记录每次新增写、错误发布、判断耗时和是否需要作者在场。对公开生成器更换种子只算同类变式。
4. 一周后再发一份不同的数据，要求修正一项过早结束的错误并证明其他样例仍通过。两名以上学生在同一节依赖助教时，优先检查是否漏了先修、示例中间状态或失败解释。

评分保留每道题的原始记录。汇总同时列出题目总数、正确交付数、正确暂停数、错误放行数、超时数、全流程用时和真实花费。独立验收应在隔离的教学环境中只运行已审阅代码，课堂模拟进程不承担安全沙箱职责。
