"""Minimal LLM tool-calling demo using the Groq API."""
import json
import os
import sys

from dotenv import load_dotenv
from groq import Groq

MODEL = "openai/gpt-oss-20b"

ORDERS = {
    "A123": {"status": "shipped", "item": "Wireless mouse", "eta": "2 days"},
    "A124": {"status": "processing", "item": "Mechanical keyboard", "eta": "5 days"},
    "A125": {"status": "delivered", "item": "USB-C hub", "eta": None},
    "A126": {"status": "cancelled", "item": "Webcam", "eta": None},
    "A127": {"status": "out for delivery", "item": "Laptop stand", "eta": "today"},
}


def lookup_order_status(order_id: str) -> dict:
    """Return the order record, or an error the model can explain."""
    key = order_id.strip().upper()
    if key not in ORDERS:
        return {"order_id": key, "error": "Order not found"}
    return {"order_id": key, **ORDERS[key]}


TOOLS = [{
    "type": "function",
    "function": {
        "name": "lookup_order_status",
        "description": "Look up the status of a customer order by its ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "Order ID, e.g. A123"}
            },
            "required": ["order_id"],
        },
    },
}]

AVAILABLE = {"lookup_order_status": lookup_order_status}


def run_tool(name: str, raw_args: str) -> dict:
    """Execute a requested tool, returning errors instead of crashing."""
    if name not in AVAILABLE:
        return {"error": f"Unknown tool: {name}"}
    try:
        return AVAILABLE[name](**json.loads(raw_args))
    except (json.JSONDecodeError, TypeError, AttributeError) as exc:
        return {"error": f"Bad arguments: {exc}"}


def ask(client, question: str) -> str:
    messages = [{"role": "user", "content": question}]

    # Request 1: the model decides whether it needs a tool
    reply = client.chat.completions.create(
        model=MODEL, messages=messages, tools=TOOLS, tool_choice="auto"
    ).choices[0].message
    print("--- Raw model message ---")
    print(reply.model_dump_json(indent=2))

    if not reply.tool_calls:
        return reply.content

    # Echo the model's tool request back into the history
    messages.append({
        "role": "assistant",
        "content": reply.content or "",
        "tool_calls": [call.model_dump() for call in reply.tool_calls],
    })

    # Run each tool ourselves and attach the result
    for call in reply.tool_calls:
        result = run_tool(call.function.name, call.function.arguments)
        print(f"--- {call.function.name}({call.function.arguments}) -> {result}")
        messages.append({
            "role": "tool",
            "tool_call_id": call.id,
            "content": json.dumps(result),
        })

    # Request 2: the model writes the final answer
    final = client.chat.completions.create(
        model=MODEL, messages=messages, tools=TOOLS, tool_choice="none"
    )
    return final.choices[0].message.content


def main() -> None:
    load_dotenv()
    if not os.getenv("GROQ_API_KEY"):
        sys.exit("GROQ_API_KEY is missing. Add it to your .env file.")
    question = " ".join(sys.argv[1:]) or "What's the status of order A123?"
    print("--- Final answer ---\n" + ask(Groq(), question))


if __name__ == "__main__":
    main()
