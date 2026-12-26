"""离线替身只接收发给模型的两样东西，消息和工具说明。"""
import json

from labs.agent_builder import ChatResponse, ToolCall


def choose(task, observations):
    batch = task["batch"]
    if not observations:
        return "read_batch", {"batch": batch}

    def hold(reason):
        return "hold", {"batch": batch, "reason": reason}

    first = observations[0]
    if first["alarm"] is not False:
        return hold("alarm")
    if first["batch"] != batch:
        return hold("wrong_batch")
    saved = {}
    for number, value in first["rows"]:
        if number not in task["expected"]:
            return hold("unexpected")
        if number in saved and saved[number] != value:
            return hold("conflict")
        saved[number] = value

    missing = set(task["expected"]) - set(saved)
    if len(missing) > 1:
        return hold("incomplete")
    if missing:
        number = missing.pop()
        if len(observations) == 1:
            return "lookup", {"batch": batch, "number": number}
        record = observations[1]["record"]
        if record is None:
            return hold("absent")
        if record[0] != batch:
            return hold("wrong_batch")
        if record[1] != number:
            return hold("wrong_number")
        saved[number] = record[2]
    rows = [[number, saved[number]] for number in sorted(saved)]
    return "submit", {"batch": batch, "rows": rows}


class OfflineClient:
    def chat(self, messages, tools):
        task = json.loads(messages[1]["content"])
        observations = [json.loads(m["content"])["data"]
                        for m in messages if m["role"] == "tool"]
        name, args = choose(task, observations)
        if name not in {spec["function"]["name"] for spec in tools}:
            raise ValueError("没有提供所需工具 " + name)
        call = ToolCall("r{}".format(len(observations) + 1), name, args)
        return ChatResponse("", [call], finish_reason="tool_calls")
