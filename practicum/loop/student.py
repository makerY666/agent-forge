"""从仓库根目录运行 python practicum/loop/run.py --student。"""


def run_agent(client, messages, tools, execute, budget):
    """原地补全 messages，返回 "READY" 或 "HOLD"。接口示例见本目录 README.md。"""
    # 1. 最多问模型 budget 次。把已有的 messages 和 tools 交给 client.chat。
    # 2. 每轮只接受一个有新 ID 的调用。把模型原话追加到 messages。
    # 3. 用 execute(call) 执行。确认收据属于本次调用，再追加 tool 消息。
    # 4. 收到终态就返回。协议出错、执行被拒或预算用尽都返回 "HOLD"。
    raise NotImplementedError("请在 practicum/loop/student.py 编写 run_agent。先试着打印第一轮回复。")
