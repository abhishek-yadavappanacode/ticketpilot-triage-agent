# Support Triage Agent (Week 2)

An LLM agent that reads a support ticket, decides which tools to call, and drafts a reply with a category.
Works with Groq or Gemini through their OpenAI-compatible APIs.

## Setup (Windows PowerShell)

    pip install -r requirements.txt
    Copy-Item .env.example .env    # then add your API key
    python test_offline.py         # no key needed
    python agent.py                # run all tickets

## Toolset

| Tool | Input | Purpose |
|---|---|---|
| `lookup_order_status` | order_id | Status, dates, total, owner email |
| `classify_ticket_category` | text | Keyword guess: billing, shipping, bug, other |
| `check_refund_eligibility` | order_id | 30-day window, duplicate charge, already refunded |
| `escalate_to_human` | reason | Hands off risky or unclear tickets |

## Multi-round tool-calling loop

1. Send the system prompt, ticket and tool schemas to the model.
2. If the model requests tools, run each one, log it, and append the results to the conversation.
3. Call the model again.
4. Stop when it replies without a tool call.

A cap of 5 tool rounds prevents endless loops. On hitting it, the agent logs a warning and marks the ticket for human review.

## Testing the safety cap

- `python test_offline.py` uses a fake model that never stops calling tools.
- `python agent.py --ticket T13 --max-rounds 1` forces the cap on the confusing ticket with the real model.

## Fixing a wrong category

T09 (app crashes on the pay button) is a **bug**, but the keyword classifier returns **billing** because of "pay" and "charged".
Prompt v1 tells the model to trust the classifier. Prompt v2 treats it as a hint and defines categories by the main problem.

    python agent.py --ticket T09 --prompt v1
    python agent.py --ticket T09 --prompt v2
