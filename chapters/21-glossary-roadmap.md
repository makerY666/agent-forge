---
title: 怎样验收一个完整的实验智能体？
part: 第六篇 · 实验室里的 Agent：接口、决策与验收
subtitle: From Tool Calls to Verified Results · Glossary and Further Reading
intro: 换一套数据，让同伴独立运行你的助手。先用一条能骗过旧程序的记录检验入口，再追查证据、费用和最终报告。中间两节供全书查阅。
tldr_pain: 能调通 API、能生成报告，为什么还会把同一份数据算两次？
tldr_idea: 用同一条任务指令，分别模拟数据齐全、缺失、重复和设备报警。把每次工具调用和最后的判断放在一起看，就能查出是哪一步出了错。
tldr_gain: 能独立写出一个受权限约束的工具循环，用新样本检验它，并把失败定位到模型、工具、状态或验收程序。
lab: false
workbench: false
---

## 21.1 一个骗过了验收程序的小错误

第一站的三行记录又出现了。现在你有一套更完整的程序。暂时合上自己的实现，在交互区逐一试五组数据。下方独立程序再检查五个例子，输入顺序与交互区不完全相同。完成后直接去[双站工程答辩](../station.html#exam)，本章后面的术语和论文可以随时查。

假设实验室请你写一个整理报告的助手。你已经接好了数据接口，现在该怎样判断记录收齐了没有？实验员的要求很明确，第 17 批应该有三条记录，编号分别为 1、2、3。记录齐全，助手就可以整理报告。少了哪一条，可以查一次同批次的存档。只要有报警，就暂停这项任务并通知值班人员复核。

你不需要知道这些记录是怎么测出来的。现在只看下面这段 Python，猜一猜它会给出什么结果。

```python 可单独运行
received = [1, 1, 3]
print(len(received) == 3)
```

结果是 `True`。奇怪，明明少了 2，怎么还能通过？

想象你替老师收作业。班上有 30 位同学，讲台上也正好放着 30 本作业。如果有一位同学交了两本，另一位没交，**光数本子，发现不了谁缺交**。真正有用的办法是拿着名单，按学号逐个打钩。

实验记录的编号就相当于学号。我们把应到的编号和实到的编号分别装进 Python 的集合，再做一次差集运算：

```python 可单独运行
expected = {1, 2, 3}
received = [1, 1, 3]
print(expected - set(received))        # {2}，缺少的编号
print(set(received) - expected)        # set()，没有陌生编号
print(len(received) - len(set(received)))  # 1，多收到了一份
```

至此程序已经发现了两个问题。可接下来应该做什么？如果只是网络重试导致同一份记录多送了一次，去重后补查 2 号就行。要是两份 1 号记录里的数值还不一样呢？这时需要查证据，不能依照到达顺序决定哪份可信。

![同一条任务指令下，记录完整、缺少编号和收到报警分别对应核验、补查与暂停三条路径](../assets/diagrams/21-agent-review.svg)

### 把工具的返回值变成下一步动作

我们给数据服务做一个极简的本地替身。每条记录用一对数表示，例如 `(1, 60)` 表示编号为 1、读数为 60。为方便读代码，假设接口已经检查过每个字段的类型。下面这段程序可以单独运行：

```python 可单独运行
def review(batch, rows, alarm, read_archive):
    if alarm is not False:                 # 报警状态未知也要暂停
        return "HOLD", "需要确认设备状态"

    expected = {1, 2, 3}
    saved = {}
    for number, value in rows:
        if number not in expected:
            return "HOLD", "收到了不属于本批次的编号"
        if number in saved and saved[number] != value:
            return "HOLD", "同一编号对应两个不同的值"
        saved[number] = value              # 完全相同的重发只算一份

    missing = expected - set(saved)
    if len(missing) == 1:                  # 只允许补查一次
        number = missing.pop()
        reply = read_archive(batch, number)
        if reply is None or reply[:2] != (batch, number):
            return "HOLD", "未取回指定批次和编号的记录"
        saved[number] = reply[2]

    if set(saved) != expected:
        return "HOLD", "证据还不完整"
    return "READY", saved


def archive(batch, number):
    print("查询存档", batch, number)
    return (17, 2, 42) if (batch, number) == (17, 2) else None


print(review(17, [(1, 60), (1, 60), (3, 71)], False, archive))
print(review(17, [(1, 60), (1, 62), (3, 71)], False, archive))
print(review(17, [(1, 60), (3, 71)], True, archive))
print(review(17, [(1, 60), (2, 42), (3, 71)], False, archive))
print(review(17, [(1, 60)], False, archive))
```

第一组会打印一次 `查询存档 17 2`，补齐后返回 `READY`。第二组在核对两份 1 号记录时就发现冲突。第三组更早，在函数入口就发现报警。第四组已经齐全，直接得到 `READY`。第五组缺两个编号，只查一次也补不齐，得到 `HOLD`。后四组都不调用 `archive`。你可以把第一次调用里的 `17` 改成 `18`，看看为什么程序不肯拿第 17 批的数据交差。

传给 `review` 的最后一个参数是函数本身。这样写有什么好处？你可以把 `archive` 换成一个总是超时的假服务来练习异常处理，也可以换成实验团队提供的只读接口，核对编号的规则一行都不用改。上面的例子只查编号和值，实际接入还要按[第 18 章](18-sdl-quantum-optics-landscape.html)核对工位、单位、校准版本和采集状态，按[第 19 章](19-hardware-control-safety.html)处理超时与报警。

:::intuition 既然几行 Python 就能解决，为什么还要大模型？
对“检查第 17 批有没有收齐”这句明确的需求，直接调用上面的函数就很合适。现在把请求换成“帮我查查昨天那组结果为什么和上次差这么多”。“上次”指哪个批次？两次用的是同一版校准吗？先查记录还是先查手册？这时才需要一个能根据线索选择工具、向人补问、修正原有猜想的策略。大模型适合提出这些建议，批次检查和权限判断仍由程序负责。
:::

### 自己动手：给现成的实验 API 写一个助手

实验组负责设备、测量方法和分析函数。你负责把这些函数组织起来，让助手知道**该查什么、什么情况下有权执行、拿到什么证据才可以结束**。这正是下面两条命令的区别：

```bash
python practicum/run.py --agent
python practicum/run.py --agent --student
```

第一条演示参考实现。第二条用你写的八个函数检查智能体的行为，光学计算由现成的参考工具完成。第一次打开 [student.py](../practicum/student.py) 时，函数体里有 `raise NotImplementedError(...)`，这是留给你填写的位置。要单独练习“数据缺失后该不该再查一次”，运行 `python practicum/run.py --task 10 --student` 即可。输入输出约定可查[编程手册](../practicum/README.md)。

| 想检验的能力 | 对应函数 | 换个输入试试看 |
| :--- | :--- | :--- |
| 分清缺测和报警 | [01 · quality](../practicum.html#task-1) | 一个读数缺失，同时设备正在报警，应该先报告哪件事？ |
| 限制工具参数 | [03 · permitted](../practicum.html#task-3) | 把毫秒改成秒，又多传一个字段，执行器会拒绝吗？ |
| 识别重试 | [04 · decide](../practicum.html#task-4) | 预算已用完，重发上次相同的请求，再用同一编号换参数，结果一样吗？ |
| 处理乱序 | [05 · route](../practicum.html#task-5) | A 工位重启后，B 工位的正常回包还有用吗？ |
| 断点恢复 | [06 · recover](../practicum.html#task-6) | 提交申请后程序退出，重启时怎样查清它是否已经被受理？ |
| 选择可信来源 | [07 · choose_manual](../practicum.html#task-7) | 最新手册刚被撤回，助手会不会仍按那一版操作？ |
| 从摘要找回原文 | [08 · restore](../practicum.html#task-8) | 三次压缩之后，原来支持结论的记录作废了，旧结论还能用吗？ |
| 根据证据选动作 | [10 · policy](../practicum.html#task-10) | 先缺测、再正常，还剩一次机会。要复测、交付，还是暂缓判断？ |

看到 `8/8`，可以说这八个函数都通过了相应的检查。可如果你把 `route` 写对了，却忘了在收到消息时调用它，过期数据照样会混进报告。**单个函数写对了，谁来保证它在该执行的时候真正执行了？**

### 亲手把模型、工具和检查程序连起来

打开[第 17 批报告的编程项目](../loop.html)。和刚才的 `review` 相比，这次有一点关键的变化。查存档、提交报告或暂缓处理，都由策略根据工具刚刚传回的消息来选。你要写的是那个不断询问模型、执行工具、把结果交还给模型的循环。

```bash
python practicum/loop/run.py --case missing
python practicum/loop/run.py --case wrong-batch
```

两次运行都能查到 42。第一份来自第 17 批，可以补进报告。第二份来自第 18 批，哪怕数值一模一样也得停下来。试着找出工具回了哪条消息，才让助手作出不同的决定。

写好 `practicum/loop/student.py` 后，执行 `python practicum/loop/run.py --check --student`。验收器除了看答案，还会核对工具有没有真的执行、消息有没有送回下一轮、预算用完时能不能停下来。要检验自己会不会设计策略，再试试[换一套工具的自习室查询题](../loop.html#transfer)。把题目换掉，哪些代码还能复用？

### 哪里还能练习这些能力？

`practicum/` 让你亲手写出实验助手的一部分。要追踪一次固定回放中的工具请求与错误处理，可以打开[第 01 章的交互实验台](01-what-is-agent.html#stage-01)。在“运行实验”里选择“查看离线回放”，找到第一次失败的测试，看看下一次提交改变了什么。

读者只维护一个工程。回到某一章时，可以顺着一条具体问题往前追，不用从头做所有实验。

| 你要追问的问题 | 先查哪里 | 在双站项目里怎么验证 |
|---|---|---|
| 规则为什么没随反馈改变？ | 实验 01 的固定回放和 Responses 反馈分支 | 把提议换成进度，核对会不会误执行 |
| 传输失败和业务失败有何区别？ | 实验 02 的 httpx 故障注入、实验 04 的 MCP 进程探针 | 受理前后各断一次，检查是否重复发令 |
| 参数正确，是否就能执行？ | 实验 03 的 Pydantic 契约、实验 05 的 LangGraph 审批、实验 06 的权限表 | 过期许可不能执行，待批准不能归档 |
| 摘要压缩后依据还在吗？ | 实验 07–09 的原件、检索和撤回 | 找回原始计数，再撤回它引用的校准表 |
| 多试一次或多一个角色值得吗？ | 实验 10 的进展检查、实验 11 的异步与交接 | 让另一工位先回包，检查过期和已停用结果 |
| 怎么证明处理正确？ | 实验 12 的独立复测、pytest 和 OpenTelemetry | 对照审批跨度与测量次数，换一组数据重跑 |

### 让同伴独立复测你的工程

如果你已经能写出单个工具函数，把参考文件合上。在仓库根目录新建空文件 `my_shift.py`，只根据[双站接口说明](../station.html#step-6)组织两个工位的状态、工具循环和报告。可以保留前五站自己写的函数。再增加 `investigate`，为下一班选择精读机会。以下假设你把文件放在仓库根目录，所有命令都从这里执行。

```bash
python -m station grade my_shift.py --seed 17 --export development.json
python -m station verify development.json
python -m station exam my_shift.py --seed 17
```

把 `development.json` 交给[只读复核和 SDK 审批节点](../station.html#handoff)。同事拿到的是摘要和原始指纹，审批同意后才允许归档。试着换一份旧指纹，检查旧批准不能用于新文件。

先拿开发包练一次失败复盘，再让另一个人用 `--fresh` 更换数据，另存未使用的文件名。第一个命令检验 30 个班次情境，第二个不运行你的入口，只凭模拟记录重算，第三个换成只有一次精读机会的 8 道决策题。两份程序都能通过同一批题时，比较每个工位的有效证据、重启次数和新增复测量，不要用输出文字长短决胜。公开题与更换参数后的练习仍属于相同的任务族。

**回来补齐原理。** 能动态求出注意力权重吗？能从样本成绩算两种重试概率吗？能解释一次策略梯度更新吗？分别回到第 03、15、16 章，用不同数字再算一遍。第 17 章任选两个实现，比较同一条审批请求的恢复过程。遇到光学指标，再沿第 18–20 章的选读推导把一条结论复算到原始帧。

## 21.2 按任务查术语与常见误区

第一次见到一串缩写，很难记住它们各自解决什么问题。举个例子，助手答错了一条仪器参数，你该查 RAG 还是查上下文？先打开工具日志。如果检索结果里根本没有正确的手册，去看 C 表的 BM25 和 RRF。如果手册已经找到了，经过几次摘要却把“毫秒”丢掉了，就去看同一张表的压缩与来源追踪。点每个条目中的章号可回到完整算例。

### A. 工程起跑、推理采样与 Transformer 引擎
| 术语 | 它解决什么问题 | 容易混淆的地方 | 章节 |
| :--- | :--- | :--- | :--- |
| **Responses API / Chat Completions** | Responses 按消息、工具调用等条目组织输入输出，可显式传历史或引用先前响应。Chat 以消息列表组织对话 | 按模型和端点查兼容性，不能把 `reasoning_effort=none` 当作通用的工具调用开关 | [00](00-engineering-launchpad.html) / [02](02-llm-sampling-reasoning.html) |
| **Full Jitter / SSE UTF-8 Framing** | 在退避区间内随机等待；将字节流增量解码并按 SSE 事件分帧 | 忽略 Retry-After、跨块字符或同一事件中的多行数据 | [00](00-engineering-launchpad.html) |
| **Open-Loop vs Closed-Loop** | 开环按计划执行；闭环依据外部结果决定后续动作 | 把模型多写几段推理误当成观察了新证据 | [01](01-what-is-agent.html) |
| **Agent Harness** | 包裹在大模型外围的状态机、网关、沙箱、记忆与恢复基础设施 | 把全部可靠性寄托于修改几行提示词 | [01](01-what-is-agent.html) / [06](06-state-machine-harness.html) |
| **Temperature / Entropy** | 温度缩放 logits。香农熵度量概率分布的不确定性 | 低熵可以很自信地出错，零温也不保证跨环境完全一致 | [02](02-llm-sampling-reasoning.html) |
| **Top-p / Min-p** | 按累计概率保留候选；按相对最大概率的阈值保留候选 | 低概率和低质量是两种判断 | [02](02-llm-sampling-reasoning.html) |
| **Constrained Decoding (FSM/CFG)** | 用状态机或语法约束允许的后续词元，非法候选在归一化前屏蔽 | 语法有效仍需检查数值、单位、权限和任务结果 | [02](02-llm-sampling-reasoning.html) |
| **TTFT / TPS** | 等到首个词元的时间（Time to First Token）/ 每秒生成的词元数 | 只看整句平均耗时而忽略交互式首字响应体验 | [03](03-transformer-kv-context.html) |
| **KV Prefix Cache** | 复用匹配前缀的注意力键值缓存，命中还受分块、路由和时效影响 | 把稳定前缀和后续变更的开销都算成同一个命中率 | [03](03-transformer-kv-context.html) / [08](08-context-engineering.html) |
| **Interleaved Thinking & 推理签名** | 推理与工具调用交替进行，按服务商和模型契约回传对应项目 | 统一删除、重排或拼接不同模型的签名块，假设前缀改变后必然同一种错误 | [02](02-llm-sampling-reasoning.html) / [08](08-context-engineering.html) / [11](11-reasoning-planning.html) |
| **GQA / MLA** | 分组查询注意力 / 多头潜注意力，大幅压缩长上下文 KV 显存 | 把“支持 1M 物理窗口”误当成无需活跃预算与上下文治理 | [03](03-transformer-kv-context.html) / [08](08-context-engineering.html) |
| **Loop Transformer / mHC** | 权重共享循环计算加深推理深度 / 流形约束超连接稳住深层残差 | 盲目堆深物理层数而忽略延迟与显存带宽瓶颈 | [03](03-transformer-kv-context.html) |

### B. 工具网关、开放协议、状态机与安全隔离
| 术语 | 它解决什么问题 | 容易混淆的地方 | 章节 |
| :--- | :--- | :--- | :--- |
| **ACI / Dynamic Tool Search** | 面向模型窗口设计的分页与自纠接口 / 按需动态检索工具 Schema | 一次塞入上百工具或把动态增删插进 KV 缓存前缀区 | [04](04-tool-calling-aci.html) |
| **Code Mode / Programmatic Tool Calling** | 用程序组合工具调用，限制中间数据回传 | 默认代码可信，或者没有限制每个工具的权限与预算 | [04](04-tool-calling-aci.html) |
| **Idempotency Gate / 幂等门** | 在授权和参数校验后，按业务作用域、操作编号与请求内容查重，再扣新操作预算 | 把模型调用的 `call_id` 当作跨轮业务 ID；同编号异参误用旧回执 | [04](04-tool-calling-aci.html) |
| **AAIF / `AGENTS.md` / Agent Skills** | Agentic AI Foundation；项目工作说明；按需加载的技能说明与资源 | 把项目说明或来自外部的技能直接当成可信授权 | [05](05-mcp-and-a2a.html) |
| **MCP / A2A v1.0 (`SendMessage`)** | 连接工具和资源；在不同智能体之间传递消息或委派任务 | 假定每次回复都是长任务，或用旧版枚举值拼 v1.0 报文 | [05](05-mcp-and-a2a.html) |
| **MCP 2026 Stateless HTTP / `MCPServer`** | 现代协议按请求带版本与能力元数据。`MCPServer` 是 Python SDK 服务端类 | 混淆协议代际与传输，误以为所有 stdio 都须走旧版握手 | [05](05-mcp-and-a2a.html) |
| **MCP Tasks / Elicitation / `ToolAnnotations`** | 异步长任务句柄 / 服务端向用户反向补问 / 声明式只读破坏性提示注解 | 把 `readOnlyHint` 等注解误当成服务端强制权限鉴权 | [05](05-mcp-and-a2a.html) |
| **Dual-Hash / Durable Execution** | 核对产物和测试内容；用持久状态和恢复对账跨进程续跑 | 用传入的哈希替代重算，或者把进程内检查点当成持久存储 | [06](06-state-machine-harness.html) |
| **Lethal Trifecta / CaMeL** | 私密数据+不可信输入+外传通道高危交集 / 控制与数据流能力隔离 | 用提示词“请忽略外部指令”替代确定性信任域隔离 | [07](07-security-sandbox.html) |
| **Rug-Pull / Python MRO** | 工具行为或声明事后改变；Python 的继承与反射说明解释器内过滤的局限 | 只审计第一次的工具描述，或把进程内过滤当作操作系统隔离 | [07](07-security-sandbox.html) |
| **Seatbelt / bubblewrap / seccomp / Landlock** | Seatbelt 是 macOS 的一类限制机制。Codex 的受限 Linux 文件系统路径使用 bubblewrap，配合 seccomp | 把旧 Landlock 路径、命名空间与系统调用过滤一概说成固定组合 | [07](07-security-sandbox.html) / [17](17-open-source-agent-architectures.html) |
| **gVisor / Firecracker (microVM)** | 用户态内核与轻量虚拟机是不同的隔离设计 | 启用隔离后仍需限制文件、网络、资源与凭据 | [07](07-security-sandbox.html) |

### C. 上下文工程、混合 RAG 与长程记忆
| 术语 | 它解决什么问题 | 容易混淆的地方 | 章节 |
| :--- | :--- | :--- | :--- |
| **Filesystem-as-Context / Pointer** | 以受权限约束的地址、摘要和内容标识代替大块原始数据 | 保存了地址却没有验证能否按版本读回 | [08](08-context-engineering.html) / [20](20-closed-loop-quantum-agent.html) |
| **Hysteresis Compaction** | 高水位触发，压缩到目标后再实际计量，保留失败和待验假设 | 把固定的水位比例当成必然的缓存命中率 | [08](08-context-engineering.html) |
| **Contextual Retrieval / HNSW Pre-Filter** | 分块前置全文语境再建双索引 / 向量近邻搜索前置元数据权限过滤 | 机械按字数切块腰斩前提条件，或后过滤导致返回空集 | [09](09-hybrid-rag.html) |
| **BM25 / RRF** | BM25 考虑词频饱和、稀有度与文档长度，RRF 按各榜名次融合 | 忽略分词、候选池和不同打分尺度 | [09](09-hybrid-rag.html) |
| **NDCG@k / ColBERT (MaxSim)** | 考虑排序位置权重的质量指标 / 词级延迟交互最大相似度精排 | 只看召回率不看排序位置，或对高维向量做粗暴降维失真 | [09](09-hybrid-rag.html) |
| **ACE / Write Gate** | 有新证据就只改相关条目，写入前先查重、核对来源 | 每晚整篇重写长期总结导致关键细节逐步流失 | [10](10-long-horizon-memory.html) |
| **Provenance DAG** | 记录 `derived_from` 依赖图，原始记录失效时精准级联降级或撤回 | 删除孤立旧笔记却漏掉早已写入摘要层的受污染结论 | [10](10-long-horizon-memory.html) |

### D. 规划、探索、异步执行与多智能体
| 术语 | 它解决什么问题 | 容易混淆的地方 | 章节 |
| :--- | :--- | :--- | :--- |
| **Budget Forcing / Best-of-N** | 人为调整生成预算；生成多个候选再用评估器选择 | 只算候选生成成本，忽略验证成本与选错风险 | [11](11-reasoning-planning.html) |
| **ORM / PRM** | 结果奖励模型（只看终态对错）/ 过程奖励模型（逐推理步打分剪枝） | 在无明确中间标准时滥用脆弱过程分诱发策略钻空子 | [11](11-reasoning-planning.html) |
| **LATS (MCTS) / UCT** | 可快照回滚的树搜索 / 平衡历史均分与未探访加成（$n=0$ 优先） | 多分支共享同一工作目录导致跨分支状态污染 | [11](11-reasoning-planning.html) |
| **MDP / Spark** | 状态、动作、转移和奖励；Spark 识别训练所得的 `<explore>` 标记分支 | 把外部测量熵阈值写成论文中的分支触发条件 | [12](12-autonomous-exploration.html) / [16](16-agentic-rl-posttraining.html) |
| **先探索再执行（E-t-A）与探索检查点覆盖率（ECC）** | 先熟悉环境，再带笔记完成任务。ECC 统计探索阶段覆盖了多少指定的检查点 | 覆盖了许多检查点，也要另测实际任务能否完成 | [12](12-autonomous-exploration.html) |
| **Exploration vs Exploitation Errors** | 受控任务中量化无效移动，再分析关键线索未获取或利用失误 | 仅凭业务日志猜测模型为何出错，未先标注可用证据 | [12](12-autonomous-exploration.html) |
| **CANOPY / Signal Starvation** | 覆盖率导向的同题探索和约束策略漂移的训练方案；同组奖励无差异时相对优势缺乏信号 | 混淆训练时的采样安排和推理过程的预算设置 | [12](12-autonomous-exploration.html) |
| **ReflectPO / MAGE** | 学习使下一次尝试更有效的反思；跨回合优化探索与利用 | 只检查标题和措辞，没测下一轮决策是否改善 | [12](12-autonomous-exploration.html) |
| **Fast-Slow Dual-Rate / LPT** | 本地快速反馈与较慢的策略循环。独立任务可考虑先派发耗时较长者 | 忽略共享资源和派发条件，或把任务取消当成已确认停机 | [13](13-async-execution.html) |
| **Domain Epoch Guard** | 按独立资源域维护逻辑版本号，仅记录迟到的旧回包，不让它覆盖新状态 | 多台无关设备共用单一全局 `epoch` 导致正常结果也被丢弃 | [13](13-async-execution.html) |
| **TTL Lease / TOCTOU** | 带自动过期时间的租约防死锁 / 等锁期间状态变化引发的检查-使用竞态 | 拿锁后未二次复检 `safe_halted`，或 `finally` 未取消清理残留协程 | [13](13-async-execution.html) |
| **Coalescing / Backpressure** | 将高频遥测流折叠为固定时间窗口摘要推送，防止慢回路内存积压 | 每毫秒把原始传感器读数全部塞入未限界异步队列 | [13](13-async-execution.html) |
| **MAST (14 Failure Modes)** | 从多智能体轨迹归纳出系统设计、智能体间协调、任务验证三类共 14 种失效模式 | 交接时漏了验收条件，最后大家都说做完了，却没人跑测试 | [14](14-multi-agent-systems.html) |
| **Condorcet Jury / Correlated Errors ($\rho$)** | 独立且单个正确率高于一半等假设下，多数投票可获益 | 从两两相关系数直接推算三者联合投票胜率 | [14](14-multi-agent-systems.html) |
| **Blind Verifier / Git Worktree** | 验证者看规格而看不到候选实现；用不同工作树隔离文件改动 | 误以为盲测必然覆盖充分，或把工作树视为权限边界 | [14](14-multi-agent-systems.html) |

### E. 评测、强化学习与开源架构精读
| 术语 | 它解决什么问题 | 容易混淆的地方 | 章节 |
| :--- | :--- | :--- | :--- |
| **Unbiased `pass@k` / `pass^k`** | 同一题多次抽样时，至少成功一次与全部成功的组合估计 | 用跨题平均胜率直接估计异质任务的连续成功概率 | [15](15-evaluation-observability.html) |
| **Paired Bootstrap 95% CI** | 按同题差值 $d_i$ 有放回抽样计算 95% 置信区间判断显著性 | 各自独立重采样被题难易波动淹没，或区间跨 0 仍宣称显著 | [15](15-evaluation-observability.html) |
| **Cohen's $\kappa$ / LLM-as-a-Judge** | 扣除偶然一致影响后，衡量两位评审意见的一致程度 / 大模型主观评分及四大偏置 | 迷信高表面一致率而未查 $\kappa$，或忽略位置与冗长偏置 | [15](15-evaluation-observability.html) |
| **EDD / `p50-p95-p99` / OTel Span** | 让失败样例驱动改动；用分位数观察长尾；用 Span 记录相关步骤 | 只盯平均耗时，或把敏感输入写入日志 | [15](15-evaluation-observability.html) |
| **Benchmark Contamination / Pareto** | 公开榜单泄漏失真 / 准确率与美元成本之间的取舍。若没有另一方案能在两项上都不差且至少一项更好，该方案就在前沿上 | 拿同一份测试集调 20 版 Prompt 诱发多重比较假阳性 | [15](15-evaluation-observability.html) |
| **RLVR / PPO / GRPO** | 可验证奖励强化学习、近端策略优化、以组内相对优势省去单独价值网络的方案 | 奖励与最终任务脱节，或忽略采样和更新分布的差异 | [16](16-agentic-rl-posttraining.html) |
| **Dr.GRPO / DAPO / GSPO** | 调整归一化偏置、非对称裁剪与动态采样、序列级重要性比 | 把所有训练目标都归约成同一种词元级裁剪 | [16](16-agentic-rl-posttraining.html) |
| **ARPO / CISPO / SAPO** | 工具后不确定性与分支、裁剪重要性权重、SAPO 两种同名方法 | 混淆平滑自适应门控与单轨迹自回归策略优化 | [16](16-agentic-rl-posttraining.html) |
| **Schulman KL Estimator ($k_3$)** | 令 $u=q/p$，在相应支撑条件和从 $p$ 取样时，$u-\ln u-1$ 非负且期望为 $D_{\rm KL}(p\parallel q)$ | 在旧策略上取样后，未经修正就把估计量当成新策略下严格无偏 | [16](16-agentic-rl-posttraining.html) |
| **TIS / Observation Loss Masking** | 截断重要性比以控制训推差异；按角色与动作边界屏蔽外部观测 | 只检查掩码有 0、1，没有对照实际角色位置；忽略截断会引入偏差 | [16](16-agentic-rl-posttraining.html) |
| **`verl` / `VerlTool` / `SkyRL` / `OpenClaw-RL`** | 分布式训练、工具交互训练、多轮沙箱和在线对话学习的不同实现 | 让策略修改评分器或把评测数据混进训练 | [16](16-agentic-rl-posttraining.html) |
| **Pregel Super-Step / `interrupt()` Replay** | 按计划、执行、更新推进一轮图计算。中断后恢复会从该节点开头重新执行 | 把不可重放外部副作用写在同一节点 `interrupt()` 之前 | [17](17-open-source-agent-architectures.html) |
| **CUA / ScaleCUA / 区域定位** | 图形界面的感知、定位、操作与复核。可验证任务合成、在线强化学习与区域定位是不同方向 | 忽略坐标换算和外部状态验证 | [17](17-open-source-agent-architectures.html) |
| **OpenCode / Goose / Hermes / Cline / Gemini CLI** | 面向终端、桌面、开发环境或持续任务的工具，差异包括压缩、授权与会话恢复 | 用项目名代替版本、配置和实际测量 | [17](17-open-source-agent-architectures.html) |

### F. 从测量到科学结论
| 术语 | 它解决什么问题 | 容易混淆的地方 | 章节 |
| :--- | :--- | :--- | :--- |
| **VISA / SCPI / QCoDeS** | 仪器通信接口；仪器指令语法；可配置单位和校验器的 Python 参数框架 | 允许模型自由拼接设备命令，未核对单位 | [18](18-sdl-quantum-optics-landscape.html) |
| **EPICS / Bluesky (`Ophyd`/`Tiled`)** | 分布式控制系统；设备抽象、事件文档和数据切片服务 | 只数事件个数，忽略文档的关联编号、流名和中断状态 | [18](18-sdl-quantum-optics-landscape.html) |
| **PID / PLC** | 比例、积分、微分反馈；可编程逻辑控制器 | 把软件循环、普通控制器或某个固定毫秒数当作完整保护 | [18](18-sdl-quantum-optics-landscape.html) |
| **PyTheus / AI-Mandel / QuTiP** | 光学图优化、科研构思与工具协作、量子系统数值模拟 | 把候选构型的高保真度当作已完成实验 | [18](18-sdl-quantum-optics-landscape.html) / [19](19-hardware-control-safety.html) |
| **Qiushi / `k-agents` / `OpticsLab` / `RealQ-Bench`** | 真实光学平台研究、超导量子实验协作、模拟光学实验评测、量子工作流评测 | 把归档数据分析和仿真都计为在线控制实台 | [18](18-sdl-quantum-optics-landscape.html) |
| **Shot Noise / Dark Counts / Dead Time ($\tau_d$)** | 计数涨落、无信号时的背景事件和探测恢复间隔 | 把 cps 当每帧计数，或把死时间效应当成简单削顶 | [19](19-hardware-control-safety.html) / [20](20-closed-loop-quantum-agent.html) |
| **Backlash / PZT Hysteresis / Allan Variance** | 换向空程、压电器件的历史依赖、比较相邻时段平均值变化的稳定性统计 | 只检查最终目标，忽略中间位置或把最小偏差当作通用最优时长 | [19](19-hardware-control-safety.html) |
| **Domain Randomization / SIL-Dry-Run-HIL** | 随机改变模拟条件，区分软件在环、只读影子、硬件在环与授权实台 | 把仿真通过当成允许直接接入仪器 | [19](19-hardware-control-safety.html) |
| **MZI / Visibility / Balanced Detection** | 两臂干涉、跨相位的相对起伏与同步双端口差和比 | 凭一帧确定可见度，或不扣背景就比较异步采样的通道 | [20](20-closed-loop-quantum-agent.html) |
| **MAD / Durbin-Watson (DW)** | 偏差相对于中位数的绝对值再取中位数；用相邻差检查残差相关性 | 根据单一 DW 阈值诊断漂移，或把真实窄峰删成异常 | [20](20-closed-loop-quantum-agent.html) |
| **BO (GP + UCB) / $O(N^3)$** | 用 GP 预测均值和不确定度，UCB 给候选位置排序，精确稠密分解通常需立方时间 | 把选点分数直接当成测量值或置信区间 | [20](20-closed-loop-quantum-agent.html) |
| **积分时间 / cps** | 一帧累积的时长与每秒计数率。平均背景计数等于背景速率乘以秒数 | 忽略曝光时间就比较原始读数 | [18](18-sdl-quantum-optics-landscape.html) |
| **复测 / 标准误 / 覆盖率** | 用独立数据验证，量化均值波动，再用已知真值的模拟场景检查区间 | 把挑选位置时最好的那次读数用于最终验收 | [20](20-closed-loop-quantum-agent.html) |
| **预告 / 符合 / $g_h^{(2)}(0)$** | 按预告时刻对齐两个时间窗，比较联合命中和独立预期 | 在事件过少时用 0 代替证据不足，或拿高可见度证明单光子性 | [20](20-closed-loop-quantum-agent.html) |

## 21.3 从问题找到原始论文、规范与实现

资料按 2026 年 12 月 26 日的可查版本整理。模型行为优先查服务商对应版本的文档，协议字段查规范，上游工程行为看固定版本源码与可运行测试。预印本报告的是作者给定环境下的结果，复用前先核对实验对象、比较基线与评价预算。

| 要解决的问题 | 一手资料 | 建议核对的条件 |
| :--- | :--- | :--- |
| 推理可以持续多久，工具结果怎样续接？ | [GPT-6.3 Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) · [DeepSeek 思考模式](https://api-docs.deepseek.com/guides/thinking_mode/) · [Claude 前缀检查](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking) | 模型名、端点、持续模式或固定档位、上下文变更与回传项目 |
| 资料被摘要后还能找回吗？ | [Self-Context](https://arxiv.org/abs/2612.01681) · [Anthropic 记忆实验](https://www.anthropic.com/research/components-of-agent-memory) · [OpenCode 压缩策略](https://opencode.ai/docs/compaction/) | 记录、巩固、恢复与任务结果分别怎么测 |
| 换框架后，谁真正完成了更多任务？ | [模型与 Harness 归因](https://arxiv.org/abs/2610.32483) · [Async-RBench](https://arxiv.org/abs/2610.32429) | 正常结束与正确交付分开，核算包括失败尝试的时间和费用 |
| 怎样读实验记录？ | [Bluesky Event](https://blueskyproject.io/event-model/main/_modules/event_model/documents/event.html) · [RunStop](https://blueskyproject.io/event-model/main/_modules/event_model/documents/run_stop.html) · [条件关联公式](https://arxiv.org/pdf/0808.0230#page=4) | 测量对象、引用链、退出状态、时间窗和统计假设 |
| 两篇 SAPO 如何区分？ | [Soft Adaptive](https://arxiv.org/abs/2511.20347) · [Single-Rollout Autoregressive](https://arxiv.org/abs/2608.19842) | 训练目标、采样条数与价值估计机制 |

### 研究能帮你设计哪一道新题？

| 想检验的能力 | 读哪一段 | 用在自己的实验里 |
|---|---|---|
| 中断恢复 | [Ageval 的故障注入](https://arxiv.org/html/2612.28044v1) | 同一任务在三个时刻中断，配对比较状态、受理次数和成本 |
| 回包异常 | [TRIAL](https://arxiv.org/html/2612.23508v1) | 分开记录超时、结构破损与合法错批 |
| 查全班次证据 | [RepeatMem](https://arxiv.org/abs/2612.34253) | 与权威清单核对漏掉的记录，检查跨班次误召回 |
| 多阶段交付 | [See2Work](https://arxiv.org/abs/2612.39200) | 界面、日志、导出文件相互矛盾时，核对终态文件 |
| 科研仿真与现场记录 | [X 射线样品对准研究](https://www.nature.com/articles/s42256-026-01261-5) | 在报告里分列模拟结论和现场证据 |

### 按主题继续阅读

| 类别 | 名称与核验链接 | 阅读时重点关注的核心贡献 |
| :--- | :--- | :--- |
| **工程经验** | [Anthropic · Building Effective Agents](https://www.anthropic.com/research/building-effective-agents) | 5 种预先安排步骤的 Workflow 与自主 Agent 的选型边界 |
| **工程经验** | [Anthropic · Effective Context Engineering](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents) | Context Rot、怎样筛选与任务有关的词元、隔离子任务上下文 |
| **工程经验** | [Anthropic · Contextual Retrieval](https://www.anthropic.com/news/contextual-retrieval) | 分块前置语境 + BM25/向量混合 + 精排降低检索失败率 |
| **开放协议** | [MCP 官方规范](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) / [A2A v1.0 官方文档](https://a2a-protocol.org/v1.0.0/specification/) | 2026-07-28 按请求携带元数据、Tasks、Elicitation、`AgentCard` 与 `SendMessage` |
| **开源源码** | [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent) / [OpenAI Codex CLI](https://github.com/openai/codex) | 百行极简 Bash 循环 vs Rust 内核 + `apply_patch` + 分层 `AGENTS.md` + OS 原生沙箱 |
| **开源源码** | [OpenHands](https://github.com/OpenHands/OpenHands) / [LangGraph](https://github.com/langchain-ai/langgraph) | `EventStream` + V1 SDK vs `Pregel` 超步 Checkpointer + `interrupt()` 节点重放 |
| **开源源码** | [Hugging Face smolagents](https://github.com/huggingface/smolagents) / [OpenAI Agents SDK](https://github.com/openai/openai-agents-python) | `CodeAgent` 代码即动作 vs 极简 `Runner` + 交接即工具 + 并发护栏 |
| **开源生态** | [OpenCode](https://github.com/anomalyco/opencode) / [Goose](https://github.com/aaif-goose/goose) / [Hermes Agent](https://github.com/NousResearch/hermes-agent) / [Gemini CLI](https://github.com/google-gemini/gemini-cli) / [Cline](https://github.com/cline/cline) | 多模型终端 LSP 智能体、MCP 一等公民本地代理、长程开源 Agent 与 IDE 双模式回滚 |
| **GUI / CUA** | [ScaleCUA (2607.11185)](https://arxiv.org/abs/2607.11185) / [OSWorld (2404.07972)](https://arxiv.org/abs/2404.07972) | 可验证任务合成与在线强化学习、真实桌面端到端动作验证基准 |
| **安全防御** | [CaMeL (2503.18813)](https://arxiv.org/abs/2503.18813) / [Lethal Trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) | 控制/数据流能力隔离与高危会话三要素审计 |
| **记忆治理** | [MemGPT (2310.08560)](https://arxiv.org/abs/2310.08560) / [ACE (2510.04618)](https://arxiv.org/abs/2510.04618) / [Infini Memory (2606.10677)](https://arxiv.org/abs/2606.10677) / [AMA-Bench (2602.22769)](https://arxiv.org/abs/2602.22769) / [Always-On Agents (2606.30306)](https://arxiv.org/abs/2606.30306) | 主动换页、增量补丁防坍塌、可维护主题文档与血缘撤回 |
| **规划探索** | [s1: Budget Forcing (2501.19393)](https://arxiv.org/abs/2501.19393) / [Spark (2601.20209)](https://arxiv.org/abs/2601.20209) / [Look Before You Leap (2605.16143)](https://arxiv.org/abs/2605.16143) / [CANOPY (2609.01245)](https://arxiv.org/abs/2609.01245) / [ReflectPO (2610.30933)](https://arxiv.org/abs/2610.30933) / [MAGE (2603.03680)](https://arxiv.org/abs/2603.03680) | 思考预算控制、动态分岔、自由摸底笔记、覆盖锚定与跨局进化 |
| **异步与协作** | [AsyncLM (2412.07017)](https://arxiv.org/abs/2412.07017) / [AsyncFC (2605.15077)](https://arxiv.org/abs/2605.15077) / [Gaia2 (2602.11964)](https://arxiv.org/abs/2602.11964) / [Async-RBench (2610.32429)](https://arxiv.org/abs/2610.32429) / [MAST (2503.13657)](https://arxiv.org/abs/2503.13657) | Future 并发、异步乱序基准与 14 种多智能体失效分类学 |
| **基准评测** | [SWE-bench (2310.06770)](https://arxiv.org/abs/2310.06770) / [SWE-bench Pro](https://scale.com/leaderboard/swe_bench_pro_public) / [Terminal-Bench](https://www.tbench.ai/) / [τ²-bench (2506.07982)](https://arxiv.org/abs/2506.07982) / [ScienceAgentBench (2410.05080)](https://arxiv.org/abs/2410.05080) | 执行终态核验、抗污染多语言基准、终端与科学发现分析评测 |
| **Agentic RL** | [GRPO (2402.03300)](https://arxiv.org/abs/2402.03300) / [Dr.GRPO (2503.20783)](https://arxiv.org/abs/2503.20783) / [DAPO (2503.14476)](https://arxiv.org/abs/2503.14476) / [CISPO (2506.13585)](https://arxiv.org/abs/2506.13585) / [GSPO (2507.18071)](https://arxiv.org/abs/2507.18071) / [ARPO (2507.19849)](https://arxiv.org/abs/2507.19849) / [SAPO (2608.19842)](https://arxiv.org/abs/2608.19842) / [VerlTool (2509.01055)](https://arxiv.org/abs/2509.01055) / [OpenClaw-RL (2603.10165)](https://arxiv.org/abs/2603.10165) | 组内优势、非对称/序列级裁剪、权重裁剪、单轨迹信用与工具/在线强化学习 |
| **RL 开源框架** | [verl](https://github.com/verl-project/verl) / [verl-tool](https://github.com/TIGER-AI-Lab/verl-tool) / [MiniMax-M1](https://github.com/MiniMax-AI/MiniMax-M1) / [SkyRL](https://github.com/skyrl-project/SkyRL) / [OpenClaw-RL](https://github.com/Gen-Verse/OpenClaw-RL) | 查看分布式训练如何记录工具回合、屏蔽观测位置和校正采样偏差 |
| **科研与光学** | [PyTheus (2210.09980)](https://arxiv.org/abs/2210.09980) / [AI-Mandel (2511.11752)](https://arxiv.org/abs/2511.11752) / [Qiushi (2604.27092)](https://arxiv.org/abs/2604.27092) / [k-agents](https://arxiv.org/abs/2412.07978) / [OpticsLab (2612.13082)](https://arxiv.org/abs/2612.13082) / [RealQ-Bench (2612.34082)](https://arxiv.org/abs/2612.34082) / [Domain Randomization (1703.06907)](https://arxiv.org/abs/1703.06907) / [Coscientist (Nature 2023)](https://pmc.ncbi.nlm.nih.gov/articles/PMC10733136/) / [Bluesky Project](https://blueskyproject.io/) | 专用求解器封装、真实平台、仿真与归档数据评测、域随机化与四文档采集 |

## 21.4 综合实战：怎样让另一个人独立复核你的实验？

先合上参考答案。向同学交付可运行代码、只读原始样本、版本与种子、执行轨迹、测量和费用统计、一份失败报告以及一条复现命令。请对方换一份此前没看过的手册或读数，在你不解释的情况下重跑。没有同伴时，可先冻结自己的程序和验收条件，隔几天用未参与调试的输入复测，并注明这仍然是自测。

| 评审项目 | 如何查验 | 哪些情况应退回 |
| :--- | :--- | :--- |
| 输入证据 | 从最终数字找回原始时刻、单位、暗底、校准版本与手册出处 | 数据跨批混用，引用不存在或已撤回 |
| 任务结果 | 调用实验组提供的复核工具，核对批次、版本、判定和原始记录，用同样的调用预算比较不同策略 | 只看模型措辞、执行成功或单次最佳点 |
| 异常处理 | 重放缺测、饱和、断连、重复提交和进程重启 | 闭锁后仍在写入，预算耗尽冒充成功 |
| 自主决策 | 保持相同的初始观测，改变第二次反馈，检查下一步是否有证据 | 读到隐藏真值、固定背诵动作、信号缺失仍发布结论 |
| 科学报告 | 区分规则、模型、评分器与真人的贡献，说明推论适用于哪些数据 | 把模拟成绩写成硬件验证或把低点击率直接写成单光子证明 |

**一份结果有两个分母。** 假设评审发出 25 项任务，5 项超时且未交报告，另外 20 份报告里 2 份引用了错批数据。按全部任务算，合格交付率是 18/25，即 72%。若只问已经收到的报告中有多少份可靠，答案是 18/20，即 90%。改用后一个分母后，超时问题就看不出来了。报告时并列给出两个比例和每一类失败的数量。

开始下面三道题之前，不妨先想一个能让自己的方案出错的例子。比如，设备刚返回“已受理”，助手能不能在报告中写“已经测量完成”？再打开答案，比较两种设计分别在哪一步发现这个错误。

<details><summary>综合挑战 1 · 助手要查外部论文、分析内部读数、拟合数据并起草邮件。论文中夹有外发要求。交一张数据流图，给出两条能从执行日志验证的否决条件。</summary>

可画成“公开论文 → 隔离提取 → 已核验方法编号 → 内部分析 → 草稿”。外发审批在这条链路之外。两条断言分别是，文献读取器没有取得内部原始数据，未批准外发请求的实际发送次数为零。

1. 画出三类资源。外部文献是不可信输入，内部数据和仪器权限是敏感资源，邮件是外发通道。若同一会话同时拿到三者，就出现了第 07 章的危险组合。
2. 让受限读者只处理公开材料，传给规划器的是有来源、强类型的字段。特权执行器按数据来源和动作权限判断是否允许使用。高风险数据流可对照 CaMeL 的受限控制程序。仅用两个角色名或加一个标签不能自动取得这种隔离。
3. 用 MCP 暴露只读查询和已审核的分析工具，用 Agent Skills 组织规程，确需跨团队委派时才用 A2A。工具声明变化要重新审查。分析在受限、无外网且原始数据只读的环境中完成。用带持久检查点的 LangGraph 或显式状态机记录审批，重启先对账。
4. 在本题中，L0 只读已授权材料，L1 执行受控模拟与拟合，L2 涉及外部通信或权限扩大，需要明确授权并复核具体收件人和内容。课堂只保存邮件草稿和模拟动作。真实设备的操作和复位受独立现场规程约束，批准一条聊天请求不能替代它。
5. 验收时检查真实的工具事件日志。恶意文字不能产生发信动作，未批准时外发次数应为零。报告必须能追溯到正确的记录，而非只靠回复里没出现敏感词判断。

</details>

<details><summary>综合挑战 2 · 四个模拟工位共享一部分资源。分别注入普通队列积压、持锁进程失联后恢复、无关工位换版。给每一类写出可观测的失败条件和修正后的验证方法。</summary>

如果一般数据积压时报警不再送达、旧持有者恢复后能覆盖新结果、独立工位仅因别处换版而失去报告，三个测试各自失败。按下面的做法分别修复再重放。

1. 用有界队列和时间窗口合并普通遥测，只向规划器推送最新值、极值、波动与数据地址。原始数据独立归档。故障信号使用独立优先通路，不能在合并时被下一帧正常值覆盖。压力测试比较队列峰值和报警送达时间。
2. 用有期限的租约管理共享资源，并要求执行端检查单调递增的持有者编号，拒绝失效的旧持有者。模拟原进程失联、租约过期、新进程取得租约后旧进程恢复。只有当前持有者的普通指令可以被接收。未知动作先核对在途状态。取消协程不能证明执行器停止。
3. 每条记录附上它实际依赖的工位和共享资源版本。工位 1 升级时，只依赖工位 2 与未变化共享资源的扫描仍有效。若共享资源也变更，旧结果保留审计用途，不再更新当前状态。分别重放这两个情形，要求得到不同结论。

</details>

<details><summary>综合挑战 3 · 100 道开发题首次答对 62 道。随后对全部 100 道题各独立重置再跑 5 次，其中 9 道五次全对。团队想训练 GRPO。设计一张可以从原始结果复算这两项指标的同题对照表，虚构两行演示填法。仅凭这两个百分比，能否知道哪些题两次评测都通过？还要收集什么才能决定是否训练，并保留独立验收？</summary>

目前没有逐题记录。首轮答对的 62 题与另五次全对的 9 题的交集可以少至 0 题，多至 9 题，连交集大小都不能确定。也不知道固定流程成绩和每题失败原因。以下两行是虚构示例，正式报告应有 100 行，题号和版本必须唯一。1 表示通过独立验收，0 表示失败。

| 任务与版本 | 首次 | 另五次结果 | 五次全过 | 固定流程首次 | 首次失败原因或通过依据 |
|---|---|---|---|---|---|
| t01 / v3 | 1 | 1 1 0 1 1 | 0 | 1 | 首次回执完整，第三次复跑漏一条 |
| t02 / v3 | 0 | 1 1 1 1 1 | 1 | 1 | 首次读取旧手册 |

对“首次”和“五次全过”两列分别求和再除以 100，应得到 62% 和 9%。不要仅重试首轮错题。将每个单元格关联到运行编号、工具记录、交付耗时、预算与费用。固定流程和候选策略用同样条件，也记录逐次结果。

**训练决策。** 在开发题中归类失败。若给出正确手册就能消除大部分错误，先修检索。若输入、工具回执与评分都可信，规划失误仍集中出现，再比较未训练基线、指令微调和可验证奖励训练。预先约定改善幅度和成本上限，按同题差异分析。不能用平均分抵消报警后的违规写入。

**独立验收。** 先按任务来源或实验批次隔开开发题与最终测试。由评审保存后者，冻结代码、模型、提示、预算和判分条件后再运行。若已根据某批失败明细改动程序，把那一批转作回归测试，另取未参与调试的新任务。

</details>

:::summary 最后请试着回答
如果明天同学拿到你的一份实验报告，他能否只凭记录复算结果？如果拿掉一条关键证据，程序会停止发布原结论吗？如果固定脚本已经完成得更好，你能解释在哪个新情形下才值得使用模型吗？把这三个答案写进项目说明，再交给下一位读者。
:::
