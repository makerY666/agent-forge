"""对照自己的实现，找出两次 chat 之间传递的信息。"""


def run_agent(client, messages, tools, execute, budget):
    seen = set()
    for _ in range(budget):
        reply = client.chat(messages=messages, tools=tools)
        if len(reply.tool_calls) != 1:
            return "HOLD"
        call = reply.tool_calls[0]
        if not call.call_id or call.call_id in seen:
            return "HOLD"
        seen.add(call.call_id)

        messages.append(reply.to_assistant_message())
        receipt = execute(call)
        if receipt.call_id != call.call_id or receipt.tool != call.name:
            return "HOLD"
        messages.append({
            "role": "tool",
            "tool_call_id": call.call_id,
            "content": receipt.to_message_content(),
        })
        if not receipt.ok:
            return "HOLD"
        if receipt.stage in ("READY", "HOLD"):
            return receipt.stage
    return "HOLD"
