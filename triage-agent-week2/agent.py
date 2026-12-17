"""Multi-round support triage agent.

Usage:
  python agent.py                      # all tickets
  python agent.py --ticket T09         # one ticket
  python agent.py --prompt v1          # compare with the naive prompt
  python agent.py --max-rounds 1       # force the safety cap
"""
import argparse
import json
import logging
import os
import re
import sys
from pathlib import Path

from prompts import PROMPTS
from tools import TOOL_SCHEMAS, run_tool

MAX_TOOL_ROUNDS = 5
CATEGORIES = {"billing", "shipping", "bug", "other"}
HERE = Path(__file__).parent
log = logging.getLogger("triage")

PROVIDERS = {
    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.8-flash"),
}


def make_client():
    """Return (client, model) for whichever API key is set."""
    from dotenv import load_dotenv
    from openai import OpenAI

    load_dotenv(HERE / ".env")
    wanted = os.getenv("LLM_PROVIDER")
    for name, (key_var, base_url, default_model) in PROVIDERS.items():
        key = os.getenv(key_var)
        if key and wanted in (None, "", name):
            # max_retries makes the client wait and retry on free-tier rate limits.
            client = OpenAI(api_key=key, base_url=base_url, max_retries=8)
            return client, os.getenv("LLM_MODEL") or default_model
    sys.exit("No API key found. Copy .env.example to .env and add GROQ_API_KEY or GEMINI_API_KEY.")


def parse_final(text: str):
    category = re.search(r"CATEGORY:\W*(\w+)", text, re.IGNORECASE)
    reply = re.search(r"REPLY:\**\s*(.*)", text, re.IGNORECASE | re.DOTALL)
    name = category.group(1).lower() if category else "other"
    return (name if name in CATEGORIES else "other"), (reply.group(1) if reply else text).strip()


def triage(client, model, ticket, system_prompt, max_rounds=MAX_TOOL_ROUNDS):
    """Call the model repeatedly, running its tools, until it answers or hits the cap."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "Ticket:\n" + json.dumps(ticket, indent=2)},
    ]
    tools_called, escalated, rounds = [], False, 0

    while True:
        response = client.chat.completions.create(
            model=model, messages=messages, tools=TOOL_SCHEMAS, temperature=0
        )
        message = response.choices[0].message

        if not message.tool_calls:  # final answer
            category, reply = parse_final(message.content or "")
            hit_cap = False
            break

        if rounds >= max_rounds:  # safety cap
            log.warning("%s hit the safety cap of %d tool rounds; stopping.", ticket["id"], max_rounds)
            category, reply, hit_cap = "other", "[No draft: needs human review]", True
            escalated = True
            break

        rounds += 1
        messages.append({
            "role": "assistant",
            "content": message.content or "",
            # model_dump keeps provider extras (Gemini thought signatures)
            "tool_calls": [c.model_dump(exclude_none=True) for c in message.tool_calls],
        })
        for call in message.tool_calls:
            name, args = call.function.name, call.function.arguments
            result = run_tool(name, args)
            log.info("[%s round %d] %s(%s) -> %s", ticket["id"], rounds, name, args, json.dumps(result))
            tools_called.append(name)
            escalated = escalated or bool(result.get("escalated"))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    return {
        "id": ticket["id"], "category": category, "tools_called": tools_called,
        "rounds": rounds, "escalated": escalated, "hit_cap": hit_cap, "reply": reply,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticket", help="run a single ticket ID")
    parser.add_argument("--prompt", choices=PROMPTS, default="v2")
    parser.add_argument("--max-rounds", type=int, default=MAX_TOOL_ROUNDS)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    log.setLevel(logging.INFO)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # avoids Windows console errors

    tickets = json.loads((HERE / "tickets.json").read_text(encoding="utf-8"))
    if args.ticket:
        tickets = [t for t in tickets if t["id"] == args.ticket.upper()]
        if not tickets:
            sys.exit(f"No ticket called {args.ticket}")

    client, model = make_client()
    print(f"Model: {model} | prompt: {args.prompt}")
    results, failed = [], []
    for ticket in tickets:
        print(f"\n=== {ticket['id']}: {ticket['subject']} ===")
        try:
            r = triage(client, model, ticket, PROMPTS[args.prompt], args.max_rounds)
        except Exception as exc:  # one failed API call should not stop the batch
            log.error("%s failed: %s", ticket["id"], exc)
            failed.append(ticket["id"])
            continue
        results.append(r)
        print(f"Category : {r['category']}")
        print(f"Tools    : {', '.join(r['tools_called']) or 'none'}")
        print(f"Escalated: {r['escalated']}")
        print(f"Reply    : {r['reply']}")

    if not args.ticket:
        (HERE / f"results_{args.prompt}.json").write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    multi = sum(len(set(r["tools_called"])) >= 2 for r in results)
    print(f"\nDone: {len(results)}/{len(tickets)} | used 2+ tools: {multi} | "
          f"escalated: {sum(r['escalated'] for r in results)} | hit cap: {sum(r['hit_cap'] for r in results)}")
    if failed:
        print("Failed (re-run with --ticket):", ", ".join(failed))


if __name__ == "__main__":
    main()
