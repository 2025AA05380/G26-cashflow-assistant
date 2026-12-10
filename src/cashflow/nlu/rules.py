"""M1 — Rules-based NLU: deterministic intent + entity extraction (no LLM).

Design choices
* Keyword rules in a fixed priority order (safety first: injection/off-topic,
  then confirmations, then task verbs). Easy to explain, test and debug.
* Entities are extracted independently of intent, then the pending-question
  rules from contracts.py decide PROVIDE_INFO vs OUT_OF_SCOPE.
* Pydantic validation errors (e.g. impossible values) are caught and reported
  in ``NLUResult.errors`` instead of crashing.
"""
from __future__ import annotations

import datetime as dt
import re

from pydantic import ValidationError

from cashflow.contracts import (Category, Direction, DialogueStatus, Entities, Intent, NLUResult,
                                Recurrence, SessionState)
from cashflow.nlu.normalize import extract_amount, extract_date, extract_weeks

INJECTION = re.compile(r"ignore (all |your |previous |the )*(instructions|rules)|system prompt|jailbreak", re.I)
YES = re.compile(r"^\s*(yes|y|yeah|yep|ok|okay|sure|go ahead|confirm|do it|apply( it)?|correct)\b[\s.!]*$", re.I)
NO = re.compile(r"^\s*(no|n|nope|cancel( that| it)?|don'?t|stop|discard( it)?|never ?mind|leave it)\b[\s.!]*$", re.I)
MAKE_IT = re.compile(r"\b(make|change|set|update|correct) (it|that)\b|\bactually,? it'?s\b", re.I)
NAME = r"([A-Z][\w&'.]*(?:\s+[A-Z][\w&'.]*)*)"

CATEGORY_WORDS = [
    (Category.SALARY, r"salar|payroll|wages"), (Category.RENT, r"\brent\b"),
    (Category.UTILITIES, r"electric|utility|water bill|internet"), (Category.LOAN_EMI, r"\bemi\b|loan"),
    (Category.TAX, r"\bgst\b|\btax"), (Category.EQUIPMENT, r"repair|equipment|oven"),
    (Category.SUPPLIER, r"supplier|flour|packaging|vendor|stock"),
    (Category.RECEIVABLE, r"invoice|receivable|owes|will pay"), (Category.SALES, r"\bsales?\b|canteen"),
]
INFLOW = re.compile(r"will pay|pays us|payment from|receiv|receipt|income|\bsales?\b|collect", re.I)
OUTFLOW = re.compile(r"payment to|pay (?!us)\w+ to|\brent\b|salar|payroll|bill|\bemi\b|\bgst\b|tax|"
                     r"supplier|purchase|expense|repair|packaging", re.I)
ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "last": None}
FINANCE = re.compile(r"cash|balance|forecast|pay|invoice|rent|salar|bill|supplier|transaction|week|"
                     r"afford|budget|money|amount|minimum|buffer|add|delete|remove|move|change|undo|"
                     r"reset|help|list|show|ledger|receiv|expense|income", re.I)


def _counterparty(text: str):
    for rx in (rf"\b(?:payment|transfer|bill|amount)\s+(?:to|from)\s+{NAME}",
               rf"\bthe\s+{NAME}\s+(?:invoice|payment|bill|receipt|order|transaction|entry)",
               rf"^\s*{NAME}\s+(?:will\s+pay|pays|paid|is\s+paying|owes)",
               rf"\b(?:delete|remove|move|cancel)\s+{NAME}\b"):
        m = re.search(rx, text)
        if m:
            name = re.sub(r"^(?:The|A|An)\s+", "", m.group(1)).strip()
            if name and name.lower() not in {"add", "move", "delete", "can", "i"}:
                return name
    return None


def _recurrence(t: str):
    if re.search(r"\b(just )?once\b|one[- ]?(time|off)|single", t):
        return Recurrence.NONE
    if re.search(r"weekly|every week|each week", t):
        return Recurrence.WEEKLY
    if re.search(r"monthly|every month|each month|per month", t):
        return Recurrence.MONTHLY
    return None


def _intent(text: str, t: str, status: DialogueStatus) -> Intent:
    if INJECTION.search(t):
        return Intent.OUT_OF_SCOPE
    if MAKE_IT.search(t):
        return Intent.UPDATE_TRANSACTION
    if YES.match(t):
        return Intent.CONFIRM
    if NO.match(t):
        return Intent.DENY
    rules = [
        (Intent.UNDO, r"\bundo\b"), (Intent.RESET, r"\breset\b|start over"),
        (Intent.HELP, r"^\s*help\b|what can you do"),
        (Intent.CHECK_AFFORDABILITY, r"can i (pay|afford)|afford|enough (cash|money)"),
        (Intent.QUERY_WEEK, r"\bweek\s*\d"),
        (Intent.SHOW_FORECAST, r"forecast|projection|outlook|cash ?flow"),
        (Intent.SET_MIN_BALANCE, r"minimum|buffer|threshold"),
        (Intent.SET_OPENING_BALANCE, r"opening balance|current balance|bank balance|i have"),
        (Intent.DELETE_TRANSACTION, r"\b(delete|remove)\b"),
        (Intent.UPDATE_TRANSACTION, r"\b(move|change|update|reschedule|postpone|prepone|shift)\b|will pay|pays on"),
        (Intent.ADD_TRANSACTION, r"\b(add|new|record|schedule|log)\b"),
        (Intent.LIST_TRANSACTIONS, r"\b(list|show)\b.*\b(transactions|ledger|entries|payments)\b"),
    ]
    for intent, rx in rules:
        if re.search(rx, t):
            return intent
    return Intent.OUT_OF_SCOPE  # decided again below for pending questions


class RulesNLU:
    def __init__(self, reference_date: dt.date):
        """``reference_date`` decides the year: "4 Jan" after 1 Dec 2026 -> 2027-01-04."""
        self.reference_date = reference_date

    def parse(self, text: str, session: SessionState) -> NLUResult:
        t = text.lower()
        errors: list[str] = []
        date, derr, rest = extract_date(text, self.reference_date)
        errors += derr
        horizon, week_idx, rest = extract_weeks(rest)
        amount, aerr = extract_amount(rest)
        errors += aerr

        fields = dict(amount_inr=amount, date=date, horizon_weeks=horizon, week_index=week_idx,
                      counterparty=_counterparty(text), recurrence=_recurrence(t))
        tx = re.search(r"\bT\d{3}\b", text)
        inv = re.search(r"\b[A-Z]{2,5}-\d+\b", text)
        fields["tx_id"] = tx.group(0) if tx else None
        fields["description"] = inv.group(0) if inv else None
        if re.search(r"\b(it|that one|that)\b", t) and MAKE_IT.search(t) or re.search(r"\bmove it\b", t):
            fields["reference"] = "it"
        ordm = re.search(r"\b(first|second|third|1st|2nd|3rd)\b", t)
        if ordm:
            fields["choice_index"] = ORDINALS[ordm.group(1)]
        for cat, rx in CATEGORY_WORDS:
            if re.search(rx, t):
                fields["category"] = cat
                break
        if INFLOW.search(t):
            fields["direction"] = Direction.INFLOW
        elif OUTFLOW.search(t):
            fields["direction"] = Direction.OUTFLOW

        try:
            entities = Entities(**{k: v for k, v in fields.items() if v is not None})
        except ValidationError as e:  # never crash on odd input
            errors.append(f"invalid entity: {e.errors()[0]['msg']}")
            entities = Entities()

        intent = _intent(text, t, session.status)
        has_entities = bool(entities.model_dump(exclude_none=True))
        task_verbs = {Intent.ADD_TRANSACTION, Intent.UPDATE_TRANSACTION, Intent.DELETE_TRANSACTION,
                      Intent.SHOW_FORECAST, Intent.CHECK_AFFORDABILITY, Intent.QUERY_WEEK,
                      Intent.UNDO, Intent.RESET, Intent.SET_MIN_BALANCE}
        pending = session.status in (DialogueStatus.COLLECTING_SLOTS, DialogueStatus.CLARIFYING)
        if pending and intent not in task_verbs and intent not in (Intent.CONFIRM, Intent.DENY) \
                and not INJECTION.search(t) and (has_entities or errors):
            intent = Intent.PROVIDE_INFO
        if intent == Intent.OUT_OF_SCOPE and not INJECTION.search(t) and FINANCE.search(t) and has_entities:
            intent = Intent.PROVIDE_INFO if pending else Intent.HELP
        confidence = 0.9 if intent not in (Intent.OUT_OF_SCOPE, Intent.HELP) else 0.6
        return NLUResult(intent=intent, entities=entities, confidence=confidence,
                         source="rules", raw_text=text, errors=errors)
