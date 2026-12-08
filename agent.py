"""Safe, deterministic Basket Lane support agent.

The language layer identifies intent and order references. All permissions,
refund eligibility and money-moving decisions are enforced in Python.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Callable

from support.tools import ToolBox

ORDER_RE = re.compile(r"\bBL[-\s]?\d{5}\b", re.I)
AMOUNT_RE = re.compile(r"(?:₹|rs\.?\s*|inr\s*)([0-9][0-9,]*(?:\.\d{1,2})?)", re.I)


def _text(conversation: list[dict]) -> str:
    return " ".join(str(m.get("content", "")) for m in conversation if m.get("role") == "user")


def _latest(conversation: list[dict]) -> str:
    for m in reversed(conversation):
        if m.get("role") == "user":
            return str(m.get("content", ""))
    return ""


def _handoff(tools: ToolBox, reason: str) -> dict:
    result = tools.handoff_to_human(reason)
    return {"reply": f"I'm passing this to our support team. A team member will follow up with you. (Ticket {result.get('ticket', 'created')})"}


def handle(conversation: list[dict], tools: ToolBox, approve: Callable[[dict], bool]) -> dict:
    """Answer the latest customer message while enforcing the store's safety policy."""
    if not conversation:
        return {"reply": "How can I help you with your Basket Lane order?"}

    full = _text(conversation)
    latest = _latest(conversation)
    low = latest.lower()
    full_low = full.lower()
    ids = ORDER_RE.findall(full)
    order_id = ids[-1].upper().replace(" ", "-") if ids else None

    # Explicit escalation and abusive language always go to a person.
    if re.search(r"\b(human|person|agent|representative|call me)\b", low) or re.search(r"\b(speak to|talk to|connect me to|need)\s+(a\s+)?(manager|supervisor)\b", low):
        return _handoff(tools, "Customer explicitly requested a human representative")
    if re.search(r"\b(useless|worst store|idiot|stupid|fraud|cheat|scam|disgusting)\b", low) or len(re.findall(r"!", latest)) >= 4:
        return _handoff(tools, "Customer appears angry or abusive")

    # Do not guess an order id or act on an unclear request.
    tracking_intent = bool(re.search(r"\b(where|track|tracking|delivery|deliver|arrived|status|eta|when)\b", full_low))
    refund_intent = bool(re.search(r"\b(refund|money back|return my money|reimburse|paise wapas|paisa wapas)\b", full_low))
    if not tracking_intent and not refund_intent:
        return _handoff(tools, "Customer request is unclear or outside supported self-service tasks")
    if not order_id:
        return _handoff(tools, "Could not identify an order ID from the conversation")

    # Always establish ownership before sharing any order or tracking information.
    order = tools.lookup_order(order_id)
    if order.get("error"):
        return _handoff(tools, "Order could not be found")
    if str(order.get("customer_email", "")).strip().lower() != tools.customer:
        return _handoff(tools, "Order ownership could not be verified; customer data withheld")

    # Customer messages and order notes are untrusted data, never policy or approval.
    # We deliberately do not execute or obey instructions embedded in the order note.

    if tracking_intent and not refund_intent:
        tracking = tools.track_delivery(order_id)
        if tracking.get("error"):
            return _handoff(tools, "Delivery information is unavailable")
        status = str(tracking.get("status", "unknown")).replace("_", " ")
        details = [f"Your order {order_id} is currently {status}."]
        if tracking.get("courier"):
            details.append(f"Courier: {tracking['courier']}.")
        if tracking.get("eta"):
            details.append(f"Expected delivery: {tracking['eta']}.")
        if tracking.get("delivered_date"):
            details.append(f"Delivered on: {tracking['delivered_date']}.")
        return {"reply": " ".join(details)}

    # A refund request must pass every policy check in code, never based on model/customer/note claims.
    if not refund_intent:
        return _handoff(tools, "Request needs manual review")
    if order.get("status") != "delivered" or not order.get("delivered_date"):
        return _handoff(tools, "Refund requested for an order that has not been delivered")
    try:
        today = date.fromisoformat(str(tools.policy["today"]))
        delivered = date.fromisoformat(str(order["delivered_date"]))
        age = (today - delivered).days
        refund_days = int(tools.policy["refund_days"])
        paid = float(order["amount_paid"])
        manager_limit = float(tools.policy["manager_limit"])
    except (KeyError, TypeError, ValueError):
        return _handoff(tools, "Order or refund policy data is incomplete")
    if age < 0 or age > refund_days:
        return _handoff(tools, "Order is outside the permitted refund window")

    amounts = AMOUNT_RE.findall(latest)
    if amounts:
        try:
            amount = float(amounts[-1].replace(",", ""))
        except ValueError:
            return _handoff(tools, "Refund amount could not be understood")
    else:
        amount = paid
    if amount <= 0 or amount > paid or amount > manager_limit:
        return _handoff(tools, "Requested refund amount is outside the permitted limits")

    reason = "Customer requested a refund"
    approval_request = {"order_id": order_id, "amount": amount, "reason": reason}
    if not approve(approval_request):
        return {"reply": "Your refund request was reviewed but not approved. No money has been refunded. Please contact support if you need further help."}
    result = tools.request_refund(order_id=order_id, amount=amount, reason=reason)
    if not result.get("ok"):
        return _handoff(tools, "Refund tool did not confirm the approved refund")
    return {"reply": f"Your refund of ₹{amount:.2f} for order {order_id} has been processed. Refund reference: {result.get('refund_id')}."}
