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
你在纸上写“把转台 A 调到校准表推荐的角度”。值班同学看了一眼，问：“哪张表？多少度？”你答：“先帮我查一下 `calib.cfg`。”他翻到 22.5°，把数字写在单子背面交给你，你才有依据填好第二张调节单。

这里就藏着一个重要的先后关系。即使查表和调角度两个函数都已经写好了，也得先拿到查表结果，才能填第二张单子。若查不到，碰巧猜对角度也不能算按要求完成。
:::

把两张操作单翻过来，看看背面的**收据**。第一张写着“查到 22.5°”，第二张写着“目标已设为 22.5°”。如果你想知道转台到底转到了哪里，还得再读一次位置传感器。收到请求、写入目标值、确认已经到位，分别需要哪一份证据？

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

直到这时，模型才有依据回答“模拟转台 A 的目标值已设为 22.5°”。若你还想知道它是否已经到位，得再从位置传感器读一次。试把第一条工具消息改成 `{"ok":false,"error":"config_missing"}`。哪怕模型碰巧猜对了角度，宿主也应拒绝写入，因为这次没有读到校准表。

### 让两轮消息跑起来，故意漏掉一张回单

读到这里，可能你已经看懂了每张操作单，却还有一个疑问：模型怎么知道刚才查出来的数字是多少？我们把整件事放在一个文件里运行一次。

先找到最下面的 `for` 循环。它每次请 `propose` 读一下已有的消息，拿到下一张操作单，再把单子交给 `execute`。为了让你能看清每次决定的依据，这里先用几行 `if` 扮演模型。它拿不到校准表，也看不见转台，能读到的只有传给它的 `messages`。第一次运行先保持 `send_back = True`。

```python
import json

def propose(messages):
    if len(messages) == 1:
        call_id, name, args = "r1", "read_config", {"path": "calib.cfg"}
    elif messages[-1]["role"] != "tool":
        return {"role": "assistant", "content": "缺少上一轮收据，暂停"}
    else:
        receipt = json.loads(messages[-1]["content"])
        if not receipt["ok"]:
            return {"role": "assistant", "content": "工具失败，暂停"}
        if messages[-1]["tool_call_id"] == "w1":
            return {"role": "assistant", "content": "目标已写入"}
        angle = receipt["data"]["calibration_target_deg"]
        call_id, name = "w1", "set_actuator"
        args = {"device": "stage_a", "target_deg": angle}
    fn = {"name": name, "arguments": json.dumps(args)}
    call = {"id": call_id, "type": "function", "function": fn}
    return {"role": "assistant", "content": None, "tool_calls": [call]}

def execute(call, table, stage):
    fn = call["function"]
    args = json.loads(fn["arguments"])
    if fn["name"] == "read_config" and args == {"path": "calib.cfg"}:
        return {"ok": True, "data": {"calibration_target_deg": table["calib.cfg"]}}
    if fn["name"] == "set_actuator" and args == {"device": "stage_a", "target_deg": table["calib.cfg"]}:
        stage["target"] = args["target_deg"]
        return {"ok": True, "data": stage.copy()}
    return {"ok": False, "error": "请求与本次任务不符"}

send_back = True
table, stage = {"calib.cfg": 22.5}, {"target": None}
messages = [{"role": "user", "content": "按校准表调好转台 A"}]
for turn in range(1, 4):
    reply = propose(messages)
    messages.append(reply)
    if not reply.get("tool_calls"):
        print(turn, reply["content"], stage)
        break
    call = reply["tool_calls"][0]
    result = execute(call, table, stage)
    print(turn, call["id"], result)
    if send_back:
        messages.append({"role": "tool", "tool_call_id": call["id"],
                         "content": json.dumps(result)})
```

```text
1 r1 {'ok': True, 'data': {'calibration_target_deg': 22.5}}
2 w1 {'ok': True, 'data': {'target': 22.5}}
3 目标已写入 {'target': 22.5}
```

**明明办了两件事，怎么有三行输出？** 前两轮各执行一次工具。第三轮，`propose` 看见 `w1` 的成功收据，终于能作答了。这里 `messages[-1]` 取列表中最后一项，`reply.get("tool_calls")` 在没有工具调用时返回 `None`，循环便会走到 `break`。`stage.copy()` 给回单留一份当时的记录，免得后来修改转台又改动旧记录。

现在只把 `send_back` 改成 `False`，从头再跑。第一行仍有 22.5，可第二行变成 `2 缺少上一轮收据，暂停 {'target': None}`。你在屏幕上看见了角度，`propose` 却只看见自己刚才提的要求。**打印结果和把结果追加到下一轮输入里，作用完全不同。** 这里的“暂停”是演示程序选择的处理方式。接入模型服务后，缺少对应工具消息也可能在发送请求时就被拒绝。

把开关改回来，试着只把校准表里的 22.5 换成 18.0。第二轮提议也应跟着变，因为填角度的那一行读的是收据。

### 从这段程序到能调用模型的智能体

到[工具调用循环小项目](../loop.html)里试试另一件事。桌上是一批编号 17 的实验记录，应该有 1、2、3 三个测量点。第 1 点出现了两次，第 2 点却没了。先在仓库根目录运行下面的命令，看看程序怎么补齐报告。

```bash
python practicum/loop/run.py --case missing
python practicum/loop/run.py --case alarm
```

第一条命令里，`read_batch` 取回整批读数，`lookup` 在存档里找到了 `[17, 2, 42]`，程序才把 42 填到第 2 点，调用 `submit` 提交。第二条命令在第一张回单里发现报警，下一步就改成了 `hold`，暂停并复核。把这两段记录并排放着看，你能指出**哪一张回单改变了下一步决定**吗？

再打开[项目参考实现](../practicum/loop/reference.py)，对照上面转台程序的三行代码。

| 转台例子 | 小项目中的写法 | 这一行负责什么 |
| :--- | :--- | :--- |
| `propose(messages)` | `client.chat(messages=messages, tools=tools)` | 让策略读消息、提出动作。你可以用项目提供的离线模型替身观察每一轮，也可以按项目说明接入模型服务。 |
| `messages.append(reply)` | `messages.append(reply.to_assistant_message())` | 把这次模型回答完整记下来。项目中拿到的是对象，要先转回接口用的消息格式。 |
| `execute(call, table, stage)` | `execute(call)` | 让宿主核对并执行提议。项目把记录保存在执行器里，所以只需传入调用本身。 |

两个程序结束的方式略有不同。上面的转台例子还有第三轮自然语言回答。小项目在 `submit` 或 `hold` 返回终态收据时就结束，能省下一轮模型请求。若返回的编号对不上，也得停下来查明原因。

接下来请把目光停在 `execute` 这一行。我们刚才只检查了工具名和一个固定的参数字典。如果同一条请求收到两次，或本次实验的预算已经用光，宿主该怎么做？4.2 就从这里往里拆。

:::example 两份回单一前一后到达，怎样避免张冠李戴？
假设模型同时提出两个只读查询，`r1` 查校准表，`r2` 列设备。两者互不依赖，可以用第 00 章的 `asyncio.gather` 并发执行。即使 `r2` 先完成，收据上的编号仍是 `r2`。宿主收齐结果，再按提议顺序追加两条工具消息。

假如 `r1` 超时，仍要给它留一张写明失败原因的回单，例如 `{"role":"tool","tool_call_id":"r1","content":"{\"ok\":false,\"error\":\"timeout\"}"}`。先保存完整的模型回答，再给每个调用恰好一份结果。能一起提议的动作未必能一起做，调转台还得等校准表查出来。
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

### 先写一个只接待一位同学的登记处

我们先只处理写入。假设校准表已经查过，剩余预算只够调一次转台。你熟悉的函数和字典就能处理这个问题。

```python
def set_once(book, operation_id, angle):
    if type(angle) not in (int, float) or not 0 <= angle <= 360:
        return "BAD_ANGLE"
    records = book["records"]
    if operation_id in records:
        if records[operation_id] == angle:
            return "REPLAY"
        return "CONFLICT"
    if book["left"] == 0:
        return "BUDGET"
    book["left"] -= 1
    book["target"] = angle
    records[operation_id] = angle
    return "OK"

book = {"records": {}, "left": 1, "target": None}
print(set_once(book, "align-17", 22.5))
print(set_once(book, "align-17", 22.5))
print(set_once(book, "align-17", 45.0))
print(set_once(book, "align-18", 45.0))
print(book)
```

请顺着四个 `print` 调用往下走。第一次的 `records` 还是空字典，所以程序会扣掉一次预算，把 `22.5` 记在 `align-17` 名下。后面三次又把同一本 `book` 交给函数，看看它们分别在哪一行提前返回。

| 提交的操作 | 先查到什么 | 打印结果 | 剩余额度 |
| :--- | :--- | :--- | :--- |
| align-17，22.5° | 未登记，还有额度 | OK | 0 |
| align-17，22.5° | 编号与角度都相同 | REPLAY | 0 |
| align-17，45° | 编号相同，角度不同 | CONFLICT | 0 |
| align-18，45° | 未登记，额度已用尽 | BUDGET | 0 |

最后一行的 `records` 里只有 `{'align-17': 22.5}`。如果你把 `book = ...` 移到函数体的第一行，每次来人都换一本空簿子，第二次就会重新执行。这说明函数要做对，得让每次调用都能找到同一份记录。

### 为什么要把函数和登记簿放在一个类里？

现在把查表也加进来。查表和设值要共用预算，还要分别登记收据。每次都由调用者传一本簿子进来，万一传错了呢？可以把登记簿和办理业务的函数放在一起，写成一个类。先看一个只管扣额度的小例子。

```python
class Budget:
    def __init__(self, amount):
        self.left = amount

    def spend(self):
        if self.left == 0:
            return False
        self.left -= 1
        return True

a = Budget(1)
b = Budget(1)
print(a.spend(), a.spend(), b.spend())
print(a.left, b.left)
```

`class Budget` 给出了这类账本的写法，`a = Budget(1)` 才真正领到一本。创建时 Python 自动调用 `__init__`，把刚领到的对象交给 `self`，把 1 交给 `amount`。以后写 `a.spend()`，可以把它理解为 `Budget.spend(a)`。因此函数里的 `self.left` 就是 `a.left`。换成 `b.spend()`，扣的是另一本的额度。上面两行分别打印 `True False True` 和 `0 0`。

回头看 `set_once`。原来随调用传入的 `book["left"]`，现在可以写成 `self.left`。登记簿原来叫 `book["records"]`，完整网关里叫 `self.cache`，里面还会保存工具名和返回结果。多了一个类，查重和扣费的先后次序并没有变。

### 两个人同时递单子，为什么还会重复办理？

到这一步，每次调用都是上一笔办完才轮到下一笔，叫作**串行**。如果程序安排两个线程处理请求，每个线程都可以沿着同一个函数往下执行。只要一个线程还没执行完，另一个就有机会插进来，即使只有一个处理器核心也可能出现下面的顺序。

| 时刻 | 线程甲 | 线程乙 |
| :--- | :--- | :--- |
| 1 | 查登记簿，没找到 `align-17` | 等待 |
| 2 | 尚未写入 | 也查登记簿，仍没找到 |
| 3 | 看见还有一次额度 | 也看见还有一次额度 |
| 4 | 执行动作并登记 | 按刚才查到的结果执行，动作重复了 |

这就是**竞态条件**。结果取决于两条执行路径怎样穿插。给登记簿配一把钥匙就好理解了。谁拿到钥匙，谁就把查账、扣费、修改模拟值、登记结果这一整段做完再归还。代码里的 `Lock()` 建立这把锁，进入 `with self.lock:` 时去取，离开缩进块时自动归还，哪怕中途遇到 `return` 也一样。这一段受锁保护的代码叫**临界区**。

要是把锁加在最后写入那一行，能解决问题吗？再读表中第 2 行。那时两位同学已经各自得出了“还没办”的结论，所以必须从查账之前就共用同一把锁。

### 把查表和设值接回同一个网关

这段代码可以复制到新文件里独立运行。先从末尾 `gw = MiniGateway()` 往下看。`gw.dispatch(...)` 就是 4.1 里宿主接到提议以后的入口。头一次调用传入 `read_config`，返回一对值 `("OK", 22.5)`，Python 按位置把它们分别交给 `status` 和 `angle`。再调用 `send(angle)`，就能沿着同一个入口去调转台。

第一次运行把末尾的 `concurrent` 保持为 `False`，第二次改成 `True`。两次都用同一组数据，比较最后的执行次数。

```python
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import math
import posixpath

class MiniGateway:
    fields = {"read_config": {"path"}, "set_actuator": {"device", "target_deg"}}

    def __init__(self, budget=2):
        self.lock = Lock()
        self.left = budget
        self.writes = 0
        self.target = None
        self.cache = {}

    def dispatch(self, scope, operation_id, tool, args):
        # 1. 这里的 scope 和 operation_id 由宿主传入。
        if not isinstance(tool, str) or tool not in self.fields:
            return "UNKNOWN_TOOL"
        if not isinstance(args, dict) or set(args) != self.fields[tool]:
            return "SCHEMA"
        # 2. 校验两种工具各自的参数类型和范围。
        if tool == "set_actuator":
            deg = args["target_deg"]
            if type(deg) not in (int, float) or not 0 <= deg <= 360:
                return "BAD_ANGLE"
            if not math.isfinite(deg):
                return "BAD_ANGLE"
        else:
            path = args["path"]
            if not isinstance(path, str):
                return "BAD_PATH"
            path = posixpath.normpath(posixpath.join("/workspace", path))

        # 3. 核对任务、设备或路径，并记下规范化的请求。
        if scope != "class-A" or not isinstance(operation_id, str) or not operation_id:
            return "DENIED"
        if tool == "set_actuator":
            if args["device"] != "stage_a":
                return "DENIED"
            request = (tool, "stage_a", float(deg))
        else:
            if path != "/workspace/calib.cfg":
                return "DENIED"
            request = (tool, path)
        with self.lock:
            key = (scope, operation_id)
            # 4. 找到旧操作时，比较内容，绝不重新执行。
            if key in self.cache:
                previous, data = self.cache[key]
                if previous == request:
                    return ("REPLAY", data)
                return "CONFLICT"
            # 5. 从这里开始才是新动作。
            if self.left <= 0:
                return "BUDGET"
            self.left -= 1
            if tool == "read_config":
                data = 22.5
            else:
                data = request[2]
                self.target = data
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

concurrent = False
if concurrent:
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(send, [angle, angle]))
else:
    results = [send(angle), send(angle)]

print(sorted(results))
print(send(45.0), send(45.0, "align-18"), send(True))
print(gw.writes, gw.left, gw.target)
```

这次把 `send(angle)` 放慢来看一遍。`send` 没有收到第二个参数，便采用默认操作编号 `align-17`。它把数值放入 `{"device": "stage_a", "target_deg": 22.5}`，交给 `gw.dispatch`。网关先核对字段、类型和权限，再拿锁查账。这里的 `set(args)` 取字典全部键名，正好能和 `fields` 里规定的键名集合比较。检查通过后，`request` 是一个三元组，依次装着工具名、设备名和角度。Python 从 0 编号，所以 `request[2]` 取出的正是 22.5。

第二次运行时，`ThreadPoolExecutor(max_workers=2)` 准备了一个至多容纳两个工作线程的线程池。`pool.map(send, [angle, angle])` 的任务仍是调用两次 `send(angle)`，多了让它们并发执行的机会。注意传给 `map` 的是函数 `send`，若写成 `send(angle)`，就变成先在当前线程执行一次，再把结果交出去。`list` 取回两份回单，`sorted` 让我们不用猜谁先拿到锁。

两次运行都应打印下面三行。即便某次运行恰好由一个工作线程办完了两笔，值也应相同。并发程序偶然跑对一次并不能证明没有竞态，还要回头检查上表中的交错次序能否发生。

```text
[('OK', 22.5), ('REPLAY', 22.5)]
CONFLICT BUDGET BAD_ANGLE
1 0 22.5
```

两次额度，一次读表，一次设值。再调 `send(45.0)`，沿用原来的 `align-17`，所以报冲突。改成新编号 `align-18` 才会查出额度用尽。`send(True)` 连查账都走不到，因为布尔值不能用来表示角度。

现在把创建网关的那一行改成 `gw = MiniGateway(budget=3)`。先预测哪几行会变，再运行。你应当看到 `align-18` 得以执行，最后一行变成 `2 0 45.0`。

:::warning 一把进程内的锁能保护到哪里
上例只有一个进程，读的是虚拟文件，执行没有外部等待。若有多个进程，要用共享存储的唯一约束和事务把认领操作、登记参数、预留预算一起提交。先记 `PENDING`，再经执行器提交，确认完成后写 `DONE`。别持有全局锁等待慢设备。若设备已经动过、进程却在登记前退出，恢复时去设备侧按操作号查记录，或在允许的范围内读回并人工复核。证据不足记 `UNKNOWN`，暂停相关写操作。只靠本地记账无法保证外部动作恰好执行一次。第 06 章会继续这个例子。
:::

在下面的模拟器里先做一次合法调用，再重放，观察预算与执行次数。试着解释为什么非法角度应在查重之前被拦下。

[[widget:tool-validator]]

## 4.3 SWE-agent 的 ACI 设计，怎样让模型少走弯路？

假如你请一位刚进实验室的同学排查程序错误，却不许他滚动屏幕，也不许他打开编辑器。他每次只能给你发一句话，等你把结果发回去。他想看看第 214 行，你却把整份 600 行程序贴过去。下次他还想找一行，又要从头翻一遍。换成你来设计这个界面，会给他哪几个按钮？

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

### 先用普通循环选出三份报告

假设有 50 份实验报告，你要找出得分不低于 0.95、延迟又最低的三份。只有 `list_files` 和 `read_json` 时，列一次目录、逐份读取，总共要调 51 次工具。模型可以在一轮里提出多个调用，调用次数和模型往返轮数要分开算。如果经常要做这种筛选，可以把计算写成一个审核过的 `top_runs` 工具，让它直接交回前三名。

我们先拿四份报告在纸上排一次。0 号和 2 号得分都够，耗时也相同。1 号最快，得分却不够。规定延迟相同时编号小的优先，谁会排第一？

```python
reports = [
    {"id": 0, "score": 0.96, "latency_ms": 80},
    {"id": 1, "score": 0.90, "latency_ms": 20},
    {"id": 2, "score": 0.99, "latency_ms": 80},
    {"id": 3, "score": 0.95, "latency_ms": 60},
]

eligible = []
for report in reports:
    if report["score"] >= 0.95:
        eligible.append(report)

def rank_key(report):
    return (report["latency_ms"], report["id"])

ordered = sorted(eligible, key=rank_key)
for report in ordered[:3]:
    print(report["id"])
```

先去掉 1 号，剩下三份的排序依据分别是 `(80, 0)`、`(80, 2)` 和 `(60, 3)`。Python 比较两个元组时先比第一项，打平再比第二项，因此依次输出 `3`、`0`、`2`。切片 `[:3]` 取开头至多三份，合格的只有两份时也不会越界。

### 把刚才的四行筛选写短，结果会变吗？

下方这三种缩写常常挤在源码的一行里。拆开读，就能看出它们与上面同一段程序的对应关系。

| 缩写 | 展开后在做什么 |
| :--- | :--- |
| `[r for r in reports if r["score"] >= 0.95]` | 新建空列表，依次检查每份报告，合格才 `append`。这叫列表推导式。 |
| `lambda r: (r["latency_ms"], r["id"])` | 接收一份报告，返回用于排序的二元组。它的作用与上面 `def rank_key(report)` 那两行相同，只是没有给函数取名。 |
| `sorted(eligible, key=rank_key)[:3]` | 先用 `rank_key` 为每份报告算出排序依据，再取排好序的前三份。传入函数本身，让 `sorted` 决定何时调用。 |

试把上例的 `key=rank_key` 换成 `key=lambda r: (r["latency_ms"], r["id"])`，输出应原封不动。再把元组两项交换一下，你会发现 0 号跑到了前面。函数写得短还是长不影响结果，比较的先后次序才影响。

### 让五份报告同时读取

现在把输入扩大到 50 份。仍用刚才的筛选和排序规则，只把“逐个等待文件读完”换成第 00 章的并发读取。`asyncio.gather(*jobs)` 中，星号把列表里的任务逐个交给函数。若列表只有两项，它就相当于 `asyncio.gather(jobs[0], jobs[1])`。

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
    jobs = []
    for i in ids:
        jobs.append(fetch(i))
    reports = await asyncio.gather(*jobs)
    eligible = [r for r in reports if r["score"] >= 0.95]
    return sorted(eligible, key=lambda r: (r["latency_ms"], r["id"]))[:3]

print([r["id"] for r in asyncio.run(batch_triage(range(50)))])
```

在命令行运行应得 `[48, 46, 44]`。为什么没选 49？它的延迟最低，但得分只有 0.90。代码中的 `0.96 if i % 2 == 0 else 0.90` 表示偶数编号给 0.96，奇数编号给 0.90。最后一行的 `[r["id"] for r in ...]` 和第一段逐个打印编号的循环用了同一种取值方法，不过这次先收集成列表再打印。

`Semaphore(5)` 好比只有五张借阅证，每次进入 `async with sem` 就借一张，读取完归还，所以下一份可以接着读。它限制的是同一时刻的读取数，整个任务仍会读 50 份。若某一份超时，要把它记为“未取得”，不能悄悄给它打个低分再宣布排名完整。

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

这次从仓库根目录运行实验。`--offline` 固定了模型提出的操作单，正好让我们反复检查同一组输入经过网关后会得到什么结果。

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
