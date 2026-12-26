---
title: Tool Calling 与 ACI：给智能体装上可靠的“手脚”
part: 第二篇 · 智能体骨架：工具、协议、状态机与安全
subtitle: Function Calling, Execution Gateways, Idempotency and Agent-Computer Interfaces
intro: 你说了一句“按校准表调一下”，模拟转台就转到了 22.5°。从一行 Python 函数调用出发，看看中间究竟发生了什么。
tldr_pain: 你只吩咐转一次，转台却动了两次。翻查记录，模型只提议了一次，哪一步出了问题？
tldr_idea: 跟着一条请求往返，分清谁提议、谁批准、谁真正执行。遇到重试，先核对旧收据，再决定要不要动。
tldr_gain: 读懂一轮工具调用，亲手验证五道检查的次序，写出能帮模型改正参数的错误提示。
lab: true
workbench: true
---

## 4.1 大模型是怎么调用 Python 函数的？

读完前两章，你可能已经有了一个疑问。既然大模型是在一个词片接一个词片地生成内容，那它写出 `set_actuator("stage_a", 22.5)`，和你在聊天框里敲出这一行字，到底有什么区别？转台为什么会动？

不妨先把运行智能体的 Python 主程序关掉。现在让模型把那行字写上十遍，转台也不会动一下。要让它动，得有一个程序接过这句话，认出要调用的函数，检查参数、权限，再去执行。我们把这个负责接应的程序叫作**宿主**。模型与宿主约好怎样传递函数名和参数，便有了本章要讲的**工具调用（Tool Calling）**。

:::intuition 把一次工具调用想成给实验室值班的同学递一张操作单
你在纸上写“把转台 A 调到校准表推荐的角度”。值班同学看了一眼，问你“哪张表？多少度？”你答“先帮我查一下 `calib.cfg`。”他翻到 22.5°，把数字写在单子背面交给你，你才有依据填好第二张调节单。

这里就藏着一个重要的先后关系。即使查表和调角度两个函数都已经写好了，也得先拿到查表结果，才能填第二张单子。若查不到，碰巧猜对角度也不能算按要求完成。
:::

接下来我们就把这两张操作单和两张**收据**逐一拆开。收据记录执行器接到了什么、做了什么、结果如何。本章的“转台”只是内存里一个数，允许的 0–360° 也只是课堂约定。真机上，收到请求、写入目标值、传感器读回已经到位，是三件要分别确认的事。平台代为执行的搜索等工具也有自己的回执与权限规则，本节先用你能逐行查看的本地函数。

**第一次读，先追着 22.5 这个数字走。** 看它在哪一行第一次出现，又是怎么传到第二次调用里的。接着试 4.2 的重复投递和 4.6 的离线实验。等你要接入更多工具时，再回读不同模型的字段约定和 4.4 的批处理。

### 先用一个字典传张纸条

下面只用 Python 标准库。请在运行前猜一猜，既然 `message["content"]` 里装的是一段文字，最后一行怎么能取出一个能做加减法的数？

```python
import json

# 假设这是模型回复中的一个调用。arguments 仍然是字符串。
call = {"id": "r1", "function": {
    "name": "read_config", "arguments": '{"path":"calib.cfg"}'
}}
args = json.loads(call["function"]["arguments"])
files = {"calib.cfg": {"calibration_target_deg": 22.5}}
if call["function"]["name"] != "read_config" or args != {"path": "calib.cfg"}:
    raise ValueError("本例只支持读取指定的模拟配置")
receipt = {"ok": True, "data": files[args["path"]]}
message = {"role": "tool", "tool_call_id": call["id"],
           "content": json.dumps(receipt)}
print(message["tool_call_id"], type(message["content"]).__name__)
print(json.loads(message["content"])["data"]["calibration_target_deg"])
```

第一行打印 `r1 str`，说明手里拿到的是一张编号为 `r1` 的回单，内容仍是字符串。接着 `json.loads` 把文字还原成字典，沿 `data` 和 `calibration_target_deg` 两个键往里找，第二行才打印出数值 `22.5`。反方向的操作就是 `json.dumps`。试着删掉参数字符串末尾的 `}`，就会在查文件前遇到 `JSONDecodeError`。如果你在这里替程序补一个“默认 0°”，一处文字格式错误就可能变成一次意外动作。

### 逐轮拆开 Chat Completions 的工具报文

把字典放到网络上，最容易被一层又一层的大括号绕晕。第一遍只看两个 `name`。一个函数负责查表，另一个负责写入。再往下读各自的 `parameters`，你就会发现它和第 00 章讲的表格填写规则一样。`properties` 列出有哪些格子，`required` 指出哪几格不能空，`additionalProperties: false` 表示不要擅自添格子。

以下用支持函数调用的 Chat Completions 风格接口举例，省去 HTTP 请求头、模型名和响应外围的 `choices`，各段都能单独用 JSON 解析器读入。

```json
{
  "messages": [
    {"role":"user","content":"先读取 calib.cfg，再将模拟 stage_a 设置到推荐角度。"}
  ],
  "tools": [
    {"type":"function","function":{
      "name":"read_config",
      "description":"只读查看模拟校准文件",
      "parameters":{
        "type":"object","additionalProperties":false,
        "properties":{"path":{"type":"string","enum":["calib.cfg"]}},
        "required":["path"]
      }
    }},
    {"type":"function","function":{
      "name":"set_actuator",
      "description":"设置模拟转台的绝对目标角度，单位为度",
      "parameters":{
        "type":"object","additionalProperties":false,
        "properties":{
          "device":{"type":"string","enum":["stage_a","stage_b"]},
          "target_deg":{"type":"number","minimum":0,"maximum":360}
        },
        "required":["device","target_deg"]
      }
    }}
  ]
}
```

第一轮，模型给出 `assistant` 消息，宿主执行后追加 `tool` 消息。下列数组表示依次加入 `messages` 的两条记录。外层是 JSON，里面的 `arguments` 又是 JSON 字符串，所以要写成带反斜杠的引号。

```json
[
  {"role":"assistant","content":null,"tool_calls":[
    {"id":"r1","type":"function","function":{
      "name":"read_config","arguments":"{\"path\":\"calib.cfg\"}"
    }}
  ]},
  {"role":"tool","tool_call_id":"r1",
   "content":"{\"ok\":true,\"data\":{\"calibration_target_deg\":22.5}}"}
]
```

第二轮，宿主连同前面的记录重新发请求。模型现在才有依据填写 `22.5`。宿主还要检查设备确实是用户指定的 A、校准版本仍有效、工具调用已经获准。Schema 虽允许 A 和 B，**这次任务只授权 A**。

```json
[
  {"role":"assistant","content":null,"tool_calls":[
    {"id":"w1","type":"function","function":{
      "name":"set_actuator","arguments":"{\"device\":\"stage_a\",\"target_deg\":22.5}"
    }}
  ]},
  {"role":"tool","tool_call_id":"w1",
   "content":"{\"ok\":true,\"data\":{\"device\":\"stage_a\",\"target_deg\":22.5,\"seq\":1}}"}
]
```

下一次请求才让模型据此回答“模拟转台 A 的目标值已设为 22.5°”。要报告到位，还需查独立读回。试把第一条工具消息改成 `{"ok":false,"error":"config_missing"}`。此时即使模型碰巧猜对了角度，宿主也应拒绝写入。

:::example 同一轮出现两个调用，怎样知道谁先结束
若另有只读工具 `list_devices`，可以让 `r1` 读文件、`r2` 列设备。两次读取互不依赖，可以用第 00 章的 `asyncio.gather` 并发执行。即使 `r2` 先完成，收据也按 ID 配对。宿主可按提议顺序回填两条消息，失败也要占一条，例如 `{"role":"tool","tool_call_id":"r1","content":"{\"ok\":false,\"error\":\"timeout\"}"}`。要先保存完整 assistant 消息，再给每个调用恰好一份结果。两个调用同时出现，只说明模型同时提议了它们。若写入依赖读取，仍须先得到有效读数，再决定是否写。
:::

### 进阶回读 · 换个模型，为什么同一段代码又报错了？

| 场景 | 宿主需要保存和回传什么 |
| :--- | :--- |
| 本节 Chat 风格 | 从 `tool_calls[i].id` 取 ID，写回 `role: "tool"` 的 `tool_call_id`。流式参数必须先按调用聚合完整片段，确认未截断再解析。 |
| OpenAI Responses | 将 `function_call.call_id` 填入 `function_call_output.call_id`，不要误用输出项自身的 `id`。可以用 `previous_response_id` 续接，手工组装历史时要按文档保留相应推理项和工具结果。[调用指南](https://developers.openai.com/api/docs/guides/function-calling) |
| DeepSeek 思考模式 | 使用 `tools` 时按接口说明回传各轮 `reasoning_content`。不带工具时规则不同。通用字典若只保留正文和函数名，会丢失接口需要的字段。[思考模式](https://api-docs.deepseek.com/guides/thinking_mode/) |
| 带签名的模型 | Gemini 的 `thought_signature` 等随原返回部分保存，按该接口规定的顺序送回。不要将一个厂商的字段拼进另一个厂商的报文。[Gemini 签名说明](https://ai.google.dev/gemini-api/docs/thought-signatures) |

支持多模态结果的接口还可附上波形或光斑图片。第 05 章的 MCP 工具可用 `image` 内容块和 `structuredContent` 一起传递。遇到只接受文本的适配器，要显式转换成摘要和受控的图像引用。让模型看图发现疑点，再用原始数值重算。例如，曲线顶端是否连续 8 点达到量程上限，应由程序检查。

![一次调用的提议、检查、执行与结果返回。重放旧收据和拒绝请求都不产生新动作。](../assets/diagrams/04-tool-calling-pipeline.svg)

## 4.2 五道执行网关，为什么连顺序都有讲究？

先别急着把模型给出的字典整个传给函数。比如它把 `22.5` 写成 `"22.5°"`，你一看就懂，Python 读到的却是字符串。再比如它把 A 写成 B，参数类型、数值范围样样合格，动的却是另一台设备。

若每个工具各写一套检查，很容易有一个忘记查权限，另一个忘记记账。所以我们在所有工具前面设一个共同入口，叫作**执行网关**。沿着下面五道检查走一遍，特别留意哪几步可以直接返回，连工具函数都不用进。我们把写文件、扣费、改变角度这些函数返回值以外的变化统称为**副作用**。

| 次序 | 关心的问题 | 拒绝或分流的例子 |
| :--- | :--- | :--- |
| 1 结构 | 工具有定义吗？参数是字典吗？必填字段与多余字段呢？ | 把 `target_deg` 拼成 `target`，不能私自猜测字段对应关系。 |
| 2 类型与单位 | 角度是有限的数吗？在教学区间内吗？ | `"22.5°"` 是字符串。Python 的 `True` 也会通过普通整数检查。无穷大、非数值 NaN 一并拒绝。 |
| 3 权限与路径 | 当前用户、本次任务有权访问这个对象吗？ | 这次只许写转台 A、读指定文件。权限撤销后，旧收据也不可直接泄露。 |
| 4 幂等与冲突 | 这次业务操作此前做过吗？参数一致吗？ | 同操作同参返回原收据。同操作换参报冲突。未确定是否完成时先对账。 |
| 5 新动作预算 | 还有调用次数、时间和费用吗？ | 没有预算就拒绝新的执行。本节小程序只计算新动作次数。 |

**幂等**的直觉是重复同一操作，最终状态不再发生额外变化。例如把变量赋为 22.5 两次，结果仍为 22.5。把它加 5 两次，结果比原来大 10。设备可能每接收一次设置都重新运动，因此我们还想避免第二次真正下发。

:::intuition 先查旧收据，再为新动作扣费
设初始预算为 3，已经执行了 3 个不同操作。最后一次回包丢失，调用者重发相同操作。此时剩余额度是 $3-3=0$，但正确答复应是原收据。若先拒绝预算为零的请求，调用者就分不清“没执行”和“执行成功但回包丢失”。若预算仍有余量，先扣费也会给重放多记一次。这里的预算针对工具新动作。模型请求、读取缓存和网络流量仍有成本，应单独限额。
:::

### 换了一张快递单，算不算又买了一件东西？

你在网上买了一本书，物流途中换了一张运单。快递单号变了，订单号却没变，书店当然不能再扣一次钱。工具调用也有这两种编号。

- `tool_call_id` 像快递单号，回答“这份回包属于模型的哪次提议”。
- 宿主分配的 `operation_id` 像订单号，回答“这是不是同一件获准的事”。

例如超时后模型重新提议，调用 ID 从 `w1` 变到 `w2`，原来的业务操作仍叫 `align-17`。反过来，明天有意再做一次同样的测量，即使参数完全相同，也得领一个新操作号。

还有个容易忽略的细节。假如你拿着同一订单号，第二次却要求店家寄另一本书，合理的答复是什么？旧发货单证明不了新书已寄出，直接再寄一本又会重复发货。这时要明确报“编号与内容冲突”。

所以查账分两步。先用 `(scope, operation_id)` 找原记录，`scope` 把不同项目、用户和任务的账分开。找到了，再比对工具名和按统一规则整理过的参数。若一开始就拿“编号加全部参数”去找，换过参数的请求会像一笔全新的订单，恰恰漏掉了冲突。

### 亲手让两个线程同时重发

假设有两个值班同学，各拿到一份相同的调节单。两人先后翻过登记簿，都看见“还没人办”，接着各自执行一次，再把结果写进去。即使每个人都遵守了“先查后做”，最后还是办了两次。

解决办法是给这本登记簿配一把钥匙。谁拿到钥匙，谁就把查询、扣费、修改模拟值和登记结果这一整段做完再归还。代码里的 `Lock` 就是这把钥匙，`with` 结束时自动归还。放在同一把锁保护下的这一段叫**临界区**。第一次读代码可以先从末尾的 `send` 看起，再回头找 `with self.lock`，看看第二个线程进来时账本上已经多了什么。

```python
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import math
import posixpath

class MiniGateway:
    fields = {"read_config": {"path"}, "set_actuator": {"device", "target_deg"}}

    def __init__(self, budget=2):
        self.lock = Lock()
        self.left, self.writes, self.target = budget, 0, None
        self.cache = {}

    def dispatch(self, scope, operation_id, tool, args):
        # 1. 这里的 scope 和 operation_id 由宿主传入。
        if not isinstance(tool, str) or tool not in self.fields:
            return "UNKNOWN_TOOL"
        if not isinstance(args, dict) or set(args) != self.fields[tool]:
            return "SCHEMA"
        # 2、3. 先校验，再用不可变的元组记住这次要做的事。
        if scope != "class-A" or not isinstance(operation_id, str) or not operation_id:
            return "DENIED"
        if tool == "set_actuator":
            deg = args["target_deg"]
            if type(deg) not in (int, float) or not 0 <= deg <= 360:
                return "BAD_ANGLE"
            if not math.isfinite(deg) or args["device"] != "stage_a":
                return "DENIED"
            request = (tool, "stage_a", float(deg))
        else:
            path = args["path"]
            if not isinstance(path, str):
                return "BAD_PATH"
            path = posixpath.normpath(posixpath.join("/workspace", path))
            if path != "/workspace/calib.cfg":
                return "DENIED"
            request = (tool, path)
        with self.lock:
            key = (scope, operation_id)
            # 4. 找到旧操作时，比较内容，绝不重新执行。
            if key in self.cache:
                previous, data = self.cache[key]
                return ("REPLAY", data) if previous == request else "CONFLICT"
            # 5. 从这里开始才是新动作。
            if self.left <= 0:
                return "BUDGET"
            self.left -= 1
            if tool == "read_config":
                data = 22.5
            else:
                self.target = data = request[2]
                self.writes += 1
            self.cache[key] = (request, data)
            return ("OK", data)

gw = MiniGateway()
status, angle = gw.dispatch("class-A", "read-1", "read_config", {"path": "calib.cfg"})
if status != "OK":
    raise RuntimeError("缺少校准值，停止")

def send(value, op="align-17"):
    return gw.dispatch("class-A", op, "set_actuator",
                       {"device": "stage_a", "target_deg": value})

with ThreadPoolExecutor(max_workers=2) as pool:
    print(sorted(pool.map(send, [angle, angle])))
print(send(45.0), send(45.0, "align-18"), send(True))
print(gw.writes, gw.left, gw.target)
```

期望得到下面三行。线程先后次序不确定，所以先排序再显示。

```text
[('OK', 22.5), ('REPLAY', 22.5)]
CONFLICT BUDGET BAD_ANGLE
1 0 22.5
```

第一份额度读配置，第二份额度改设定值。换参仍用 `align-17` 命中历史，故返回冲突。`align-18` 才到预算检查。把 `budget` 改为 3，预测哪几行会变化，再运行一次。

:::warning 一把进程内的锁能保护到哪里
上例只有一个进程，读的是虚拟文件，执行没有外部等待。若有多个进程，要用共享存储的唯一约束和事务把认领操作、登记参数、预留预算一起提交。先记 `PENDING`，再经执行器提交，确认完成后写 `DONE`。别持有全局锁等待慢设备。若设备已经动过、进程却在登记前退出，恢复时去设备侧按操作号查记录，或在允许的范围内读回并人工复核。证据不足记 `UNKNOWN`，暂停相关写操作。只靠本地记账无法保证外部动作恰好执行一次。第 06 章会继续这个例子。
:::

在下面的模拟器里先做一次合法调用，再重放，观察预算与执行次数。试着解释为什么非法角度应在查重之前被拦下。

[[widget:tool-validator]]

## 4.3 SWE-agent 的 ACI 设计，怎样让模型少走弯路？

假如你给一位刚进实验室的同学排查程序错误的任务，却不许他滚动屏幕，也不许他打开编辑器，只能每次给你发一句话，你再把结果发回去。他问“第 214 行怎么了”，你把整份 600 行程序贴过去。下次他还想找一行，又要从头翻一遍。换成你来设计这个界面，会给他哪几个按钮？

能按行查看、能在文件中搜索、改错了能看到前后几行，这些对人来说习以为常的操作，对模型同样有用。[SWE-agent 的原始研究](https://arxiv.org/abs/2405.15793)把这类设计称为 **ACI（Agent-Computer Interface，智能体与计算机之间的接口）**。同一个模型面对同一个任务，能看到什么、能做什么、做错后收到什么反馈，都会影响它下一步的判断。

![分页查看、绝对设值与具体错误反馈如何改变下一轮决策。](../assets/diagrams/04b-aci-bad-vs-good.svg)

| 任务 | 不便之处 | 更适合模型的接口 |
| :--- | :--- | :--- |
| 查看文件 | 一次返回数千行，关键信息难找 | 分页给出带行号片段、总行数和下一页入口。 |
| 检索 | 大量重复匹配占用窗口 | 先按文件聚合数量，再让模型缩小范围。 |
| 编辑 | 文件已覆盖，后来才发现语法问题 | 先在临时副本执行语法检查和静态检查，拒绝错误写入，返回原行号及邻近几行。 |
| 读传感器 | 空字符串可能是无数据、断线或无权限 | 用不同错误码说明能否重试、推荐操作和可公开的诊断信息。 |

:::example 从一条反馈判断能否重试
收到 `ValueError`，模型不知道是单位错了，还是用户根本没有写权限。改成 `BAD_ANGLE: target_deg 需要 0 到 360 的数字，例 22.5。未执行。`，模型可以修正参数。若是 `UNKNOWN: 写入后未收到确认`，下一步只能对账。错误消息里也不要夹带凭据、未经处理的外部文本或完整堆栈。

编辑程序也一样。若 `gateway.py` 第 214 行缩进有误，先在内存中用 `ast.parse` 解析候选文本，再返回第 208–220 行和“原文件未变”。这只能说明语法是否可解析，行为正确性还要靠测试。
:::

## 4.4 进阶回读 · 工具有了八十个，还要一次全给模型看吗？

### 动态检索工具说明书

把 80 个工具的说明同时放进模型上下文，若每个平均占 300 个 token，仅定义就占 $80\times300=24{,}000$。现在只常驻检索器和两个基础工具，再按任务找到 3 个工具。加载后单次请求的工具定义占 $(3+3)\times300=1{,}800$，减少 $1-1800/24000=92.5\%$。这只是**该轮定义长度**的估算。若算两次请求，第一轮还有 900 个定义 token，第二轮还会带着检索结果。总费用和速度须计入额外往返、缓存折扣和失败重试。

延迟加载（Deferred Tool Loading）把暂时不用的定义留在目录中。以 [Claude Tool Search](https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool) 为例，客户端仍可提交完整定义，将部分标为 `defer_loading: true`，至少保留一个非延迟工具。自行实现时，先按权限过滤目录，再按任务检索。修改固定工具前缀可能降低缓存命中，能否按需追加取决于接口。**把工具说明当文本读到，不会自动注册可执行函数。**

做一组小对照。选 10 道有明确正确工具的任务，全量、按需各跑一次。记录正确工具有没有被找回、找到后有没有选对、调用成本和最终完成数。检索漏掉关键工具时，模型即使判断正确也无法执行。这个分法将在第 09 章再次用到。

### 模型可以怎么表达一个动作

| 形式 | 例子 | 收益与约束 |
| :--- | :--- | :--- |
| JSON 函数调用 | 传设备名与目标值 | 逐项审计方便。若只有单条读取接口，批量读取可能需要大量结果回传。 |
| 代码即动作 | CodeAct、smolagents 的 CodeAgent | 用循环、变量与条件处理批量数据。运行不可信代码前须有独立隔离和限额，见第 07 章。 |
| 命令行或图形界面 | 受控终端、桌面助手 | 可复用已有软件。需核验当前目录、窗口、目标与执行后状态，界面变化时要停止复查。 |

以 50 份实验报告为例，先找出得分不低于 0.95 的报告，再按延迟升序取前三名。只有 `list_files` 和 `read_json` 时，逐份读取需要 51 次工具调用，但多条提议可合并在同一模型轮，不能直接算成 51 轮。这个任务若经常出现，优先提供审核过的 `top_runs` 函数。下面是可独立运行的批处理示例，输入为合成数据。

```python
import asyncio

async def read_run(i):
    await asyncio.sleep(0)  # 模拟一次只读等待
    return {"id": i, "score": 0.96 if i % 2 == 0 else 0.90, "latency_ms": 100-i}

async def batch_triage(ids):
    sem = asyncio.Semaphore(5)
    async def fetch(i):
        async with sem:
            return await read_run(i)
    reports = await asyncio.gather(*(fetch(i) for i in ids))
    eligible = [r for r in reports if r["score"] >= 0.95]
    return sorted(eligible, key=lambda r: (r["latency_ms"], r["id"]))[:3]

print([r["id"] for r in asyncio.run(batch_triage(range(50)))])
```

在命令行运行应得 `[48, 46, 44]`。49 的延迟最低，但得分不够。`Semaphore(5)` 同时允许至多五次读取，不能限制总读取次数。把输入换成真实服务时，还需逐项处理失败和截止时间，不能将读不到的记录当成低分。

:::tip 进阶阅读 · 编程式工具调用
当筛选规则经常变化，可以让模型在隔离执行环境中编排一组获准函数，只把统计结果放回上下文。对照 [Anthropic Programmatic Tool Calling](https://platform.claude.com/docs/en/agents-and-tools/tool-use/programmatic-tool-calling) 和 [Cloudflare Code Mode](https://developers.cloudflare.com/agents/tools/codemode/api-reference/)，留意谁执行代码、谁接收工具调用、谁能看到原始数据。上面的 Python 示例只说明批处理逻辑。真实系统中每次子调用仍须独立校验权限、预算和输出。脚本只调用一次，内部访问了 50 份数据，账本应记 50 次读取。

第 17 章还会比较 mini-SWE-agent 和 Codex。编程环境可以用少量通用工具组合很多操作。允许任意命令会扩大权限范围，设备侧仍应只开放受限动作。
:::

## 4.5 “转到 15°”和“再转 5°”究竟差在哪里？

回到开头那台转台。假设它现在正好停在 10°，我们想调到 15°。第一条命令发出去了，回包却没收到。你能确定再发一次会停在哪儿吗？

把当前位置记作 $x$，两种写法分别对应 $f(x)=15$ 和 $g(x)=x+5$。把函数再套用一次，就能直接看到差别。

$$f(f(10))=15,\qquad g(g(10))=(10+5)+5=20.$$

看起来第一次效果完全相同的两条命令，重试以后可能相差整整 5°。对于任意允许的 $x$ 都有 $f(f(x))=f(x)$，这就是赋值的幂等性。

设当前位置为 $x$、目标为 $y$、单步限制为 $s$。除范围外还得检查 $\lvert y-x\rvert\le s$。若在排队期间位置发生变化，要在获得设备独占权后重新读取。绝对目标值也不能阻止重复曝光、重复计费或重复启动电机，仍需操作号和读回。

角度是周期量，机械行程却可能有限。`-5 % 360` 得 355，数学上方向相同，设备的行进路径却可能完全不同。拒绝越界值，让调用者确认坐标系与单位。

## 4.6 动手实验 03 · 收到四张回单，转台到底动了几次？

在仓库根目录运行下列命令。`--offline` 使用预录的模型提议，网关判断由本地程序实际执行。即使选择在线模式，转台也仍是模拟对象。

```bash
python labs/03_tool_gateway_aci.py --offline
```

打开[标准库实现](../labs/03_tool_gateway_aci.py)，从 `execute` 追到修改模拟状态的函数，找到哪些分支在扣预算前就返回。再读 [Pydantic 版本](../labs_ecosystem/03_pydantic_gateway.py)，区分数据校验和执行授权。先预测四类无效请求的结果，即带单位字符串、越界值、越出许可目录的路径和未授权工具。再核对回放中合法设值与重放后的执行次数，应只有一次实际设值。

[[workbench:stage-03]]

### 把重试送到恢复后的网关

下面直接复用实验里的 `ExecutionGateway`。文件名以数字开头，普通 `import` 语法不接受这种名字，所以用 `importlib.import_module` 按文件名取出模块。`sys.path.insert` 让解释器在本仓库的 `labs` 目录查找。请在已核对的仓库根目录运行。`TemporaryDirectory` 为本次测试提供临时目录，用完自动清理。

```python
import importlib
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, "labs")
lab = importlib.import_module("03_tool_gateway_aci")
gw = lab.ExecutionGateway(max_budget=1)

def request(call_id, operation, angle):
    tc = lab.ToolCall(call_id, "set_actuator",
                      {"device": "stage_a", "target_deg": angle})
    rc = gw.execute(tc, scope="A/run7", operation_id=operation)
    print(rc.call_id, rc.stage, gw.actuation_count, gw.budget_used)

with tempfile.TemporaryDirectory() as d:
    path = str(Path(d) / "receipts.json")
    request("w1", "align-17", 22.5)
    gw.save_atomic(path)
    gw = lab.ExecutionGateway.load(path)
    request("w2", "align-17", 22.5)
    request("w3", "align-17", 45.0)
    request("w4", "align-18", 45.0)
```

四次调用各自有一个编号。先只看后两列，执行次数和已用预算都应始终为 1。再读中间的处理结果。

```text
w1 executed 1 1
w2 gate4_idempotent_hit 1 1
w3 gate4_idempotent_conflict 1 1
w4 gate5_budget 1 1
```

只在一个进程里换掉网关对象，就可以检查收据是否真的从文件恢复。第 06 章会再进一步，让第一个进程退出，并专门测试收据尚未落盘的情况。本实验在省略 `operation_id` 时沿用本轮调用 ID，便于演示最简单的重放。需要跨模型轮次识别同一意图时，应像上例一样由宿主明确传入业务编号。

**独立练习**　用自己的校准表替换上面的模拟读数。交一张记录表，每行写调用 ID、操作 ID、原参数、执行次数、剩余额度和收据。重发一次，换参数一次，耗尽预算后再重发一次。只看最后的角度，能不能证明从未重复动作？

:::tip 把转台换成探测器
现在试着在[实训手册](../practicum/README.md)的任务 3 中写 `permitted`。模型提议复测 100 毫秒，究竟应该接受 `100`、`"100"`，还是 `True`？再做任务 4 的 `decide`，把同一请求连送两次。运行 `python practicum/run.py --task 4 --student`，看看当预算刚好用完，能不能查回原来的收据。专项实验 03 讲转台，实训任务 3、4 讲复测，二者复用的是同一套判断方法。
:::

## 思考练习

<details><summary>思考练习 1 · 三次操作用完预算，第一次的回包丢失。重发时模型生成了新调用 ID。该如何判断是否执行？</summary>

宿主从持久记录找回原操作 ID，复核当前权限和参数。若已成功，使用新调用 ID 关联原收据，并注明重放。若换了参数则报冲突。若仍在执行或结果未知，先对账。预算为零只拒绝新动作。单靠新调用 ID 无法判断用户是在重试还是另开任务。

</details>

<details><summary>思考练习 2 · 目录为 /workspace。为什么检查字符串开头不足以证明文件在目录内？如何验证只读输入？</summary>

`/workspace` 与 `/workspace_backup` 有相同的字符串开头，但它们是两个同级目录。虚拟路径可先用 `posixpath.join` 和 `normpath` 处理，再按目录边界判断。真实文件有符号链接，应把授权根目录和目标都用 `Path.resolve(strict=True)` 解析，再用 `target.is_relative_to(root)`（Python 3.9 起）或 `target.relative_to(root)` 检查父子关系。限定读取预先登记的文件通常更简单。若目录可能同时被修改，检查与实际打开之间仍有竞态，实际读取还要受系统权限和只读挂载限制。

</details>

<details><summary>思考练习 3 · 一个通用终端工具与八个专用工具，如何比较它们在软件维护和实验控制中的价值？</summary>

通用终端表达灵活，初始说明短，但一次命令能接触的资源多，返回量也难控制。专用工具便于分页、语法检查、按参数审计，代价是维护接口。给相同任务、相同预算，比较产物通过率、参数错误、回传长度和拒绝次数。在隔离的开发环境里可以保留受控终端，在实验控制侧只提供已审核的有限操作，禁止通过通用命令绕过网关。

</details>

:::summary 本章核心回顾
工具调用先看依赖次序，再看调用编号。结构、类型和权限通过后，按业务操作查重，最后才为新动作扣预算。结果未知时先对账。设计工具时，既要让模型能据错误反馈改正，也要让执行器能在模型判断错误时独立拒绝。
:::

下一章把这套只读查询交给另一个进程，观察函数调用怎样变成协议消息。
