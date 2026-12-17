"""Tests that need no API key or internet: python test_offline.py"""
import json
from types import SimpleNamespace as NS

from agent import triage
from tools import check_refund_eligibility, classify_ticket_category, run_tool


class Call:
    def __init__(self, name, args):
        self.id, self.function = "call_1", NS(name=name, arguments=json.dumps(args))

    def model_dump(self, **_):
        return {"id": self.id, "type": "function",
                "function": {"name": self.function.name, "arguments": self.function.arguments}}


class FakeClient:
    """Stands in for the LLM. next_message() decides what the 'model' does."""
    def __init__(self, next_message):
        self.calls = 0

        def create(**_):
            self.calls += 1
            return NS(choices=[NS(message=next_message(self.calls))])

        self.chat = NS(completions=NS(create=create))


TICKET = {"id": "TEST"}

# 1. A model that never stops calling tools must be stopped by the cap.
stuck = FakeClient(lambda n: NS(content=None, tool_calls=[Call("lookup_order_status", {"order_id": "ORD-0000"})]))
result = triage(stuck, "fake", TICKET, "prompt", max_rounds=5)
assert result["hit_cap"] and result["rounds"] == 5 and stuck.calls == 6
print("PASS safety cap stops a looping model after 5 tool rounds")


# 2. A normal two-tool conversation ends with a parsed answer.
def two_tools(n):
    if n == 1:
        return NS(content=None, tool_calls=[Call("lookup_order_status", {"order_id": "ORD-1001"})])
    if n == 2:
        return NS(content=None, tool_calls=[Call("check_refund_eligibility", {"order_id": "ORD-1001"})])
    return NS(content="CATEGORY: billing\nREPLY: Your order is eligible for review.", tool_calls=None)


result = triage(FakeClient(two_tools), "fake", TICKET, "prompt")
assert result["category"] == "billing" and len(set(result["tools_called"])) == 2 and not result["hit_cap"]
print("PASS multi-round loop runs two different tools, then answers")

# 3. Tool rules.
assert check_refund_eligibility("ORD-1001")["eligible"]
assert not check_refund_eligibility("ORD-1003")["eligible"]
assert "error" in run_tool("no_such_tool", "{}")
assert "error" in run_tool("lookup_order_status", "not json")
print("PASS refund rules and bad tool calls")

# 4. Known weakness of keyword matching: this is a bug, but 'pay' says billing.
text = "The app crashes every time I press the pay button. I have not been charged."
assert classify_ticket_category(text)["category"] == "billing"
print("PASS reproduced classifier mistake on T09 (prompt v2 addresses it; confirm with a live run)")
