"""Tools for the support triage agent, plus the schemas the model sees."""
import json
import re
from datetime import date

# Fixed "today" so refund results stay the same every time you run the project.
TODAY = date(2026, 12, 17)
REFUND_WINDOW_DAYS = 30

# Fake order database. Replace with your Week 1 data if you prefer.
ORDERS = {
    "ORD-1001": {"email": "sita@example.com", "status": "delivered", "delivered_on": "2026-12-05", "total": 2499},
    "ORD-1002": {"email": "ram@example.com", "status": "in_transit", "eta": "2026-12-19", "total": 1200},
    "ORD-1003": {"email": "anita@example.com", "status": "delivered", "delivered_on": "2026-10-02", "total": 5600},
    "ORD-1004": {"email": "bikash@example.com", "status": "processing", "total": 899},
    "ORD-1005": {"email": "maya@example.com", "status": "delivered", "delivered_on": "2026-12-10", "total": 3150, "charged_twice": True},
    "ORD-1006": {"email": "hari@example.com", "status": "delayed", "eta": "2026-12-22", "total": 1750},
    "ORD-1007": {"email": "nisha@example.com", "status": "refunded", "total": 450},
    "ORD-1008": {"email": "owner@example.com", "status": "delivered", "delivered_on": "2026-12-12", "total": 9900},
}

# Checked in this order: the first category with a matching keyword wins.
KEYWORDS = {
    "billing": ["refund", "charged", "charge", "payment", "pay", "invoice", "money"],
    "shipping": ["shipping", "delivery", "delivered", "package", "parcel", "track", "arrive", "arrived"],
    "bug": ["bug", "crash", "crashes", "error", "broken link", "not loading", "login", "freezes"],
}


def lookup_order_status(order_id: str) -> dict:
    order = ORDERS.get(order_id.strip().upper())
    if not order:
        return {"found": False, "order_id": order_id}
    return {"found": True, "order_id": order_id.strip().upper(), **order}


def classify_ticket_category(text: str) -> dict:
    lowered = text.lower()
    for category, words in KEYWORDS.items():
        matched = [w for w in words if re.search(rf"\b{re.escape(w)}\b", lowered)]
        if matched:
            return {"category": category, "matched_keywords": matched}
    return {"category": "other", "matched_keywords": []}


def check_refund_eligibility(order_id: str) -> dict:
    order = ORDERS.get(order_id.strip().upper())
    if not order:
        return {"eligible": False, "reason": "Order not found."}
    if order["status"] == "refunded":
        return {"eligible": False, "reason": "Order has already been refunded."}
    if order.get("charged_twice"):
        return {"eligible": True, "reason": "Duplicate charge on record; the extra payment can be refunded."}
    if order["status"] != "delivered":
        return {"eligible": False, "reason": f"Order is '{order['status']}', not delivered yet."}
    days = (TODAY - date.fromisoformat(order["delivered_on"])).days
    if days <= REFUND_WINDOW_DAYS:
        return {"eligible": True, "reason": f"Delivered {days} days ago, within {REFUND_WINDOW_DAYS} days."}
    return {"eligible": False, "reason": f"Delivered {days} days ago, past the {REFUND_WINDOW_DAYS}-day window."}


def escalate_to_human(reason: str) -> dict:
    return {"escalated": True, "reason": reason}


TOOL_FUNCTIONS = {
    "lookup_order_status": lookup_order_status,
    "classify_ticket_category": classify_ticket_category,
    "check_refund_eligibility": check_refund_eligibility,
    "escalate_to_human": escalate_to_human,
}


def _schema(name, description, param, param_description):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {param: {"type": "string", "description": param_description}},
                "required": [param],
            },
        },
    }


TOOL_SCHEMAS = [
    _schema("lookup_order_status",
            "Get an order's status, delivery date, total and owner email. Use whenever the ticket has an order ID.",
            "order_id", "Order ID such as ORD-1001"),
    _schema("classify_ticket_category",
            "Keyword-based first guess of the category (billing, shipping, bug, other). It can be wrong.",
            "text", "Ticket subject and body"),
    _schema("check_refund_eligibility",
            "Check whether an order can be refunded. Required before saying anything about a refund.",
            "order_id", "Order ID such as ORD-1001"),
    _schema("escalate_to_human",
            "Hand the ticket to a human agent. Use for legal threats, account security, email mismatch, "
            "missing information you cannot work around, or when you are unsure.",
            "reason", "One sentence explaining why"),
]


def run_tool(name: str, raw_args: str) -> dict:
    """Run a tool safely. Errors go back to the model instead of crashing the program."""
    if name not in TOOL_FUNCTIONS:
        return {"error": f"Unknown tool: {name}"}
    try:
        return TOOL_FUNCTIONS[name](**json.loads(raw_args or "{}"))
    except (json.JSONDecodeError, TypeError, AttributeError) as exc:
        return {"error": f"Bad arguments for {name}: {exc}"}
