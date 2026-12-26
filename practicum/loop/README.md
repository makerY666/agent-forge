# 亲手写一个会补查记录的 Agent

你负责核对第 17 批报告。名单上有 1、2、3 号，收到的三行却是 `[1, 60]`、`[1, 60]`、`[3, 71]`。如果助手说“我去查查 2 号”，谁真的去查？查回来的 42 又是怎样出现在下一次模型请求里的？

这次你来写中间那段 Python。只改 [practicum/loop/student.py](student.py)，不用先做其他练习。在含有 `index.html` 的仓库根目录打开终端，激活全书共用的 [Python 3.11 及以上环境](../../chapters/00-engineering-launchpad.html#environment)。默认使用本地数据和本地策略，无需安装依赖或配置密钥。

## 先看它做两次不同的决定

```bash
python practicum/loop/run.py
python practicum/loop/run.py --case complete
```

第一条命令运行参考版。下面把每轮输出缩成一行，左边是模型**请求**的动作，右边是 Python 真正执行后给它的**回执**。

| 调用 ID | 请求 | 回执里最重要的信息 |
|---|---|---|
| r1 | `read_batch(batch=17)` | 无报警。1 号的两份读数都是 60，3 号是 71 |
| r2 | `lookup(batch=17, number=2)` | 存档返回 `[17, 2, 42]`，依次为批号、编号、读数 |
| r3 | `submit(batch=17, rows=[[1,60],[2,42],[3,71]])` | 宿主核对通过，回执带有 `READY` |

第二次还是核对第 17 批。这回 2 号已经在名单里，助手少调用了哪个工具？再试一次 `python practicum/loop/run.py --case alarm`，看看第二轮换成了什么。

**为什么同一个循环能走三条路？** 每次把包括工具回执在内的对话交给模型，由它决定用哪个工具。离线时，[model.py](model.py) 用普通 Python 函数读这段对话。它拿不到场景名或存档，只能从回执里找到 42。若你把第一张回执换成报警，下一步就会变成 `hold`。固定回放会照着预先写好的顺序继续走。

## 现在轮到你

```bash
python practicum/loop/run.py --student
```

第一次应看到 `FAIL  missing  NotImplementedError`。打开 [practicum/loop/student.py](student.py)，删掉函数末尾的 `raise`，在原来缩进的位置写代码。下面的片段都放在同一个函数里。先让一轮跑起来，再写循环。

前面三步都在写同一个函数，见到 `FAIL` 别急着从头改。第 1 步只有模型提议，函数还没有返回值，因此会看到 `None`。第 2 步刚执行工具，还没把结果写回，验收器会说“消息不匹配”。第 3 步补齐了消息，函数末尾仍然没有 `return`，所以又会看到 `None`。第 4 步才把这几段接成完整程序。

```python 函数签名
def run_agent(client, messages, tools, execute, budget):
```

| 你收到的参数 | 怎么用 |
|---|---|
| `client` | 调用它的 `chat` 方法问一次模型 |
| `messages` | 已含任务规则和用户要求的列表。用 `append` 在原列表末尾接着写 |
| `tools` | 四个工具的名称、用途和参数格式，随每次请求一起发给模型 |
| `execute` | 一段可以直接调用的 Python 函数。传入模型提出的动作，取回一张回执 |
| `budget` | 本次最多问几次模型。正常有 3 次，有时只有 2 次，甚至 0 次 |

### 1. 问模型，先别动工具

```python 写入函数内
reply = client.chat(messages=messages, tools=tools)
print(reply.tool_calls)
```

保存后重新运行带 `--student` 的命令。你应该能看到类似下面的列表。此时验收还会失败，先观察里面的三个字段。

```python 输出示例
[ToolCall(call_id='r1', name='read_batch', arguments={'batch': 17}, raw_arguments='')]
```

`name` 是要用的工具，`arguments` 是本次要传的参数。想象模型连续两次都要查存档，光看工具名，怎么知道某张回执在回答哪一次？为此每个请求都带着一张独有的号码牌 `call_id`。这个字符串由模型服务给出，可能长得像 `q7`，不能自己按轮数生成。

现在给这段代码加两个判断。约定每轮恰好一个调用，列表长度不等于 1 就返回 `"HOLD"`。通过检查才取出 `call = reply.tool_calls[0]`。如果 `call.call_id` 为空，或者已经用过，也直接返回 `"HOLD"`。可以在循环外建一个空集合 `seen = set()`，在执行前用 `seen.add(call.call_id)` 记下新号码。

### 2. 保存模型请求，执行一次

```python 接在函数内
messages.append(reply.to_assistant_message())
receipt = execute(call)
print(receipt.call_id, receipt.tool, receipt.stage, receipt.data)
```

再次运行。现在才应该看到第 17 批的原始记录。如果只保存 `reply.content`，它可能恰好是空字符串。调用的名字、参数、ID 以及有些服务要求保留的原始内容，都由 `to_assistant_message()` 一并保存。

为什么传整个 `call`？[desk.py](desk.py) 中的宿主需要检查批号、调用 ID 和权限。比如即使模型猜中了 42，宿主也会先查本轮是否真的取回过 2 号存档。模型不能把自己的猜测当成回执。

### 3. 把执行结果写回去

先比较 `receipt.call_id` 和 `call.call_id`，再比较 `receipt.tool` 和 `call.name`。有任何一项不相等就返回 `"HOLD"`，别把别人的回执写进来。相符时，追加这一条字典。

```python 接在函数内
messages.append({
    "role": "tool",
    "tool_call_id": call.call_id,
    "content": receipt.to_message_content(),
})
print([m["role"] for m in messages])
```

你现在应该看到 `['system', 'user', 'assistant', 'tool']`。前两条是规则和任务，后两条是一问一答。试着打印 `messages[-1]`，找出模型下一轮会看见的编号。只在终端 `print(receipt)`，下一轮模型能看到它吗？

### 4. 决定要不要再问

把从 `client.chat` 开始的代码放进 `for _ in range(budget):`，将去重集合留在循环外。每次回写完回执，按下面的顺序决定是否结束。

| 条件 | 你的函数应做什么 |
|---|---|
| `receipt.ok` 为假 | 宿主拒绝了请求，返回 `"HOLD"` |
| `receipt.stage` 为 `"READY"` 或 `"HOLD"` | 返回这个状态，不再问模型 |
| `receipt.stage` 为 `"RUNNING"` | 带着刚补全的消息进入下一轮 |
| 循环走完仍未收到终态 | 在循环外返回 `"HOLD"` |

**一张回执的 `ok=True` 只表示这次工具执行成功。** 第一轮读到报警时，读取操作本身很成功，报告当然还不能交。此时再问一次模型，由它调用 `hold` 并给出具体原因。若调用协议已出错或预算耗尽，循环直接停下，此时没有获得新的终态回执。

## 检查自己写的循环

```bash
python practicum/loop/run.py --student
python practicum/loop/run.py --student --case changed
python practicum/loop/run.py --student --case wrong-batch
python practicum/loop/run.py --student --check
```

`changed` 换成了第 81 批，应到的编号是 8、3、5。这里的读数可以是带符号的差值，−2 和 0 都有效。八道练习中的 `quality` 检查的是脉冲个数，才要求非负。看看它补查了谁，有没有把读数 0 弄丢。`wrong-batch` 返回了同样的 42，却来自第 18 批。这一题应该显示 `PASS  wrong-batch  HOLD`。**PASS 表示你的判断符合要求，HOLD 表示这份报告必须暂停。**

[run.py](run.py) 里的验收器另存一份对话，检查每次发给模型的消息和传给工具的调用，再把实际执行顺序、报告数值或暂停原因与预先列出的答案比较。始终返回 `"HOLD"` 也会失败。全部通过应显示 `PASS  22/22`。可以去掉 `--student` 跑参考版，或打开 [reference.py](reference.py) 逐行比对。

| 卡住的位置 | 优先观察哪里 |
|---|---|
| `missing` 的第二轮 | 模型请求和工具回执都追加到同一个 `messages` 了吗？ |
| `conflict`、`alarm`、`absent` | 是否把成功读取误当成了任务完成？ |
| `opaque-id`、`replay`、`empty-id` | 是否原样使用服务给出的新 ID，在执行前检查重复和空值？ |
| `short`、`zero` | 循环前是否偷偷多问了一次模型？ |
| `oral`、`multiple` | 取第一个调用之前，是否先检查列表长度？ |
| `mixed-id`、`mixed-tool` | 是否在回写前核对回执的 ID 和工具名？ |
| `denied` | 被拒的回执也要写回，随后立刻停下 |

想验证自己真的理解了，可以故意删掉追加 `tool` 消息的那一段，再跑同一条命令。先猜验收会在哪轮失败，观察输出，再把代码改回来。其他可单独演示的场景见 `python practicum/loop/run.py --help`。要检查验收器本身，可运行 `python -m unittest discover -s practicum/loop -v`。

完成本项目后，到[双站工程第二站](../../station.html#step-2)把相同的提议检查用在两个工位上。

## 选做 · 换成真实模型

想观察真实模型怎样选工具，可以再换掉 `client`。入口连接的是仓库已有的 [OpenAICompatClient](../../labs/agent_builder/llm_client.py)，调用和回执类型见 [types.py](../../labs/agent_builder/types.py)。你写的函数仍调用同一个 `client.chat(messages=messages, tools=tools)`。

只在你愿意发送这组模拟数据并承担可能的费用时使用 `--live`。在本机环境变量中配置一组匹配的密钥、模型和端点，选择支持函数工具调用的模型。不要把密钥写进代码或报告。

| 服务 | 密钥 | 模型 | 端点 |
|---|---|---|---|
| DeepSeek | `DEEPSEEK_API_KEY` | `DEEPSEEK_MODEL` | `DEEPSEEK_BASE_URL` |
| OpenAI | `OPENAI_API_KEY` | `OPENAI_MODEL` | `OPENAI_BASE_URL` |

两套密钥都有时，客户端优先使用 OpenAI。模型和端点省略时使用客户端默认配置，请先核对你的账户是否可用。程序仅发送当前场景的规则、任务、工具说明和后续对话，工具仍在本机运行。

```bash
python practicum/loop/run.py --student --live --case complete
```

这条命令只跑一个场景，上限为三次模型调用，不自动重试。未配置密钥时会报错。`--check` 只允许离线运行。若真实模型只回答“已完成”，先看它有没有提出工具调用，再看宿主有没有收到一份通过核验的报告。
