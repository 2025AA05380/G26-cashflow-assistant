"""
Shared interface contracts for the Cash-Flow Assistant (Group 26).

THIS FILE IS THE AGREEMENT BETWEEN ALL FOUR MODULES.
Owner: M2 (Vinay). Change it only through a pull request that all four
members approve, because every module and contract test depends on it.

Conventions
-----------
* Money is stored as whole rupees in ``int`` (no floats, no paise), so that
  forecast arithmetic is exact and the numeric-consistency guard can match
  numbers in replies exactly.
* Dates are ``datetime.date`` (imported as ``dt.date``). "Today" is never read from the system clock
  inside a module; it comes from ``Settings.reference_date``.
* Week ``i`` (1-based) covers ``reference_date + 7*(i-1)`` to
  ``reference_date + 7*(i-1) + 6`` inclusive.
"""
from __future__ import annotations

import datetime as dt  # NOT `from datetime import date`: a field named `date` would shadow the type
from enum import Enum
from typing import Annotated, Literal, Optional, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

# ---------------------------------------------------------------------------
# Single source of truth for defaults. Settings, SessionState, ForecastRequest
# and the seed all read these; never repeat the literal values elsewhere.
# ---------------------------------------------------------------------------
DEFAULT_MIN_BALANCE_INR = 50_000
DEFAULT_HORIZON_WEEKS = 8

# Money is a STRICT int: no "5000" strings, no 12.0 floats, no True/False.
# Text-to-number conversion is M1's normalizer's job, before Entities is built.
PositiveRupees = Annotated[int, Field(strict=True, gt=0)]
Rupees = Annotated[int, Field(strict=True)]  # balances may be negative
NonNegativeRupees = Annotated[int, Field(strict=True, ge=0)]  # thresholds, shortfalls
WeekCount = Annotated[int, Field(strict=True, ge=1, le=26)]   # horizons and week indices


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------
class Direction(str, Enum):
    INFLOW = "inflow"
    OUTFLOW = "outflow"


class Category(str, Enum):
    SALES = "sales"
    RECEIVABLE = "receivable"
    RENT = "rent"
    SALARY = "salary"
    SUPPLIER = "supplier"
    UTILITIES = "utilities"
    LOAN_EMI = "loan_emi"
    TAX = "tax"
    EQUIPMENT = "equipment"
    OTHER = "other"


class Recurrence(str, Enum):
    NONE = "none"
    WEEKLY = "weekly"    # every 7 days from Transaction.date
    MONTHLY = "monthly"  # same day-of-month as Transaction.date, clamped to month end


class Intent(str, Enum):
    SET_OPENING_BALANCE = "set_opening_balance"
    SET_MIN_BALANCE = "set_min_balance"
    ADD_TRANSACTION = "add_transaction"
    UPDATE_TRANSACTION = "update_transaction"
    DELETE_TRANSACTION = "delete_transaction"
    SHOW_FORECAST = "show_forecast"
    QUERY_WEEK = "query_week"              # "what's week 6 now?"
    CHECK_AFFORDABILITY = "check_affordability"  # "can I pay salaries on the 30th?"
    LIST_TRANSACTIONS = "list_transactions"
    PROVIDE_INFO = "provide_info"  # bare answer to a pending question: "2.4 lakh", "just once", "the 50k one"
    CONFIRM = "confirm"
    DENY = "deny"
    UNDO = "undo"
    RESET = "reset"
    HELP = "help"
    OUT_OF_SCOPE = "out_of_scope"


class DialogueStatus(str, Enum):
    IDLE = "idle"
    COLLECTING_SLOTS = "collecting_slots"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    CLARIFYING = "clarifying"


# ---------------------------------------------------------------------------
# M1 -> M2 : NLU output
# ---------------------------------------------------------------------------
class Entities(BaseModel):
    """Everything NLU could extract. All fields optional; M2 decides what is missing.

    For UPDATE/DELETE, ``counterparty``/``reference``/``tx_id`` identify the
    target, and ``amount_inr``/``date``/``recurrence`` are the NEW values.
    """
    model_config = ConfigDict(extra="forbid")

    amount_inr: Optional[PositiveRupees] = None
    date: Optional[dt.date] = None
    direction: Optional[Direction] = None
    category: Optional[Category] = None
    counterparty: Optional[str] = None
    description: Optional[str] = None
    recurrence: Optional[Recurrence] = None
    horizon_weeks: Optional[WeekCount] = None
    week_index: Optional[WeekCount] = None
    tx_id: Optional[str] = None
    reference: Optional[str] = None  # pronoun / deictic text, e.g. "it", "that one"
    choice_index: Optional[Annotated[int, Field(strict=True, ge=1, le=10)]] = None  # "the first one" -> 1


# Intent rules for pending questions (M1 produces, M2 consumes):
#  * If session.status is COLLECTING_SLOTS or CLARIFYING and the text yields entities
#    but no new task verb, M1 returns PROVIDE_INFO. It must NEVER return OUT_OF_SCOPE
#    when entities were extracted.
#  * If session.status is AWAITING_CONFIRMATION, yes/no-like text is CONFIRM / DENY.
#  * Off-script reply at confirmation (M2 rule):
#      - an UPDATE that targets the SAME pending transaction ("make it 1.1 lakh")
#        REVISES the pending change and shows a new preview; nothing is written;
#      - any other new task DISCARDS the pending change (ledger unchanged), says so
#        in the reply, and starts the new task.
#  * "make it X" / "change it to X" is UPDATE_TRANSACTION with reference "it",
#    never PROVIDE_INFO, in any status.
#  * Entity extraction: counterparty is the NAME only, without document words
#    ("the Sharma invoice" -> "Sharma"; "Hotel Lumbini will pay" -> "Hotel Lumbini").
#    Direction is inferred: "payment to X", rent, salaries, bills -> outflow;
#    "X will pay", "payment from X", receipts -> inflow.
#  * M2 merges PROVIDE_INFO entities into session.pending: a bare amount fills the
#    first missing amount-like slot (e.g. opening_balance_inr); amount_inr or
#    choice_index selects among pending.candidates when CLARIFYING.
#  * A new task verb ("add", "delete", "forecast") starts a new task even mid-flow.
class NLUResult(BaseModel):
    intent: Intent
    entities: Entities = Field(default_factory=Entities)
    confidence: float = Field(ge=0.0, le=1.0)
    source: Literal["llm", "rules"]
    raw_text: str
    errors: list[str] = Field(default_factory=list)  # e.g. "invalid date: 31 Feb"


# ---------------------------------------------------------------------------
# Ledger (M3 owns storage; everyone reads)
# ---------------------------------------------------------------------------
class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tx_id: str
    direction: Direction
    category: Category
    amount_inr: PositiveRupees
    date: dt.date                      # first (or only) occurrence
    recurrence: Recurrence = Recurrence.NONE
    end_date: Optional[dt.date] = None  # last allowed occurrence for recurring items
    counterparty: Optional[str] = None
    description: str = ""

    @model_validator(mode="after")
    def _end_after_start(self) -> "Transaction":
        if self.end_date is not None and self.end_date < self.date:
            raise ValueError("end_date must be on or after date")
        return self


class Occurrence(BaseModel):
    """One dated cash movement after recurring rules are expanded."""
    tx_id: str
    date: dt.date
    signed_amount_inr: int  # +inflow, -outflow
    label: str


# ---------------------------------------------------------------------------
# M3 : forecast inputs / outputs
# ---------------------------------------------------------------------------
class ForecastRequest(BaseModel):
    start_date: dt.date
    horizon_weeks: WeekCount = DEFAULT_HORIZON_WEEKS
    opening_balance_inr: Rupees
    min_balance_inr: NonNegativeRupees = DEFAULT_MIN_BALANCE_INR


class WeekProjection(BaseModel):
    week_index: int
    week_start: dt.date
    week_end: dt.date
    opening_inr: int
    inflows_inr: int
    outflows_inr: int
    closing_inr: int
    lowest_daily_inr: int
    lowest_daily_date: dt.date
    below_min: bool  # True if lowest_daily_inr < min_balance_inr


class ForecastResult(BaseModel):
    request: ForecastRequest
    weeks: list[WeekProjection]
    first_breach_date: Optional[dt.date] = None
    lowest_balance_inr: int
    lowest_balance_date: dt.date
    ledger_version: int


class WeekDelta(BaseModel):
    week_index: int
    before_closing_inr: int
    after_closing_inr: int
    delta_inr: int


class ForecastDiff(BaseModel):
    changed_tx_ids: list[str]
    weeks: list[WeekDelta]  # only weeks whose closing changed
    breach_before: Optional[dt.date] = None
    breach_after: Optional[dt.date] = None


class AffordabilityResult(BaseModel):
    """Answer to "can I pay X on date D?".

    If the payment is already in the ledger (e.g. salaries, T007), M2 passes
    ``scheduled_tx_id`` and ``extra_amount_inr=0``. For a hypothetical new
    payment, ``extra_amount_inr`` is added on ``on_date`` without saving it.
    """
    on_date: dt.date
    scheduled_tx_id: Optional[str] = None
    extra_amount_inr: int = Field(default=0, ge=0)
    balance_before_inr: int  # end of the previous day
    balance_after_inr: int   # end of on_date, after every movement that day
    affordable: bool         # balance_after_inr >= 0
    above_min: bool          # balance_after_inr >= min_balance_inr
    shortfall_to_min_inr: NonNegativeRupees  # max(0, min_balance_inr - balance_after_inr); computed by M3


# ---------------------------------------------------------------------------
# M2 : dialogue state (persisted by M3's repository)
# ---------------------------------------------------------------------------
class PendingAction(BaseModel):
    intent: Intent
    collected: Entities = Field(default_factory=Entities)
    missing_slots: list[str] = Field(default_factory=list)
    target_tx_id: Optional[str] = None
    proposed: Optional[Transaction] = None        # what will be written on "yes"
    preview: Optional[ForecastDiff] = None         # shown before confirmation
    candidates: list[str] = Field(default_factory=list)  # tx_ids when CLARIFYING


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str


class SessionState(BaseModel):
    session_id: str
    status: DialogueStatus = DialogueStatus.IDLE
    pending: Optional[PendingAction] = None
    last_referenced_tx_id: Optional[str] = None
    opening_balance_inr: Optional[Rupees] = None  # REQUIRED slot, never defaulted
    min_balance_inr: NonNegativeRupees = DEFAULT_MIN_BALANCE_INR
    horizon_weeks: WeekCount = DEFAULT_HORIZON_WEEKS
    history: list[Turn] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# M2 -> M4 : what the dialogue manager asks the response layer to say
# ---------------------------------------------------------------------------
class ResponseKind(str, Enum):
    ASK_SLOTS = "ask_slots"
    CONFIRM_CHANGE = "confirm_change"
    CHANGE_APPLIED = "change_applied"
    CHANGE_DISCARDED = "change_discarded"
    CLARIFY = "clarify"
    FORECAST = "forecast"
    WEEK_DETAIL = "week_detail"
    AFFORDABILITY = "affordability"
    TRANSACTION_LIST = "transaction_list"
    INVALID_INPUT = "invalid_input"
    NOT_FOUND = "not_found"
    OUT_OF_SCOPE = "out_of_scope"
    HELP = "help"
    INFO = "info"


class ResponsePlan(BaseModel):
    kind: ResponseKind
    session: SessionState
    missing_slots: list[str] = Field(default_factory=list)
    candidates: list[Transaction] = Field(default_factory=list)
    transaction: Optional[Transaction] = None
    forecast: Optional[ForecastResult] = None
    diff: Optional[ForecastDiff] = None
    affordability: Optional[AffordabilityResult] = None
    suggestions: list[Transaction] = Field(default_factory=list)  # ledger items a reply may cite,
    # e.g. a receivable the owner could chase (rule-based, chosen by M2)
    week_index: Optional[WeekCount] = None
    errors: list[str] = Field(default_factory=list)


class BotReply(BaseModel):
    text: str
    plan: ResponsePlan
    numbers_in_text: list[int] = Field(default_factory=list)  # filled by M4's guard
    guard_passed: bool = False  # fail-safe: the responder must run the guard and set this


# ---------------------------------------------------------------------------
# Module interfaces (structural typing; implementations need not inherit)
# ---------------------------------------------------------------------------
@runtime_checkable
class NLU(Protocol):  # M1
    def parse(self, text: str, session: SessionState) -> NLUResult: ...


@runtime_checkable
class LedgerRepository(Protocol):  # M3
    def add(self, tx: Transaction) -> int: ...            # returns new ledger version
    def update(self, tx: Transaction) -> int: ...
    def delete(self, tx_id: str) -> int: ...
    def get(self, tx_id: str) -> Optional[Transaction]: ...
    def list_all(self) -> list[Transaction]: ...
    def find(self, counterparty: Optional[str] = None,
             category: Optional[Category] = None) -> list[Transaction]: ...
    # find(): counterparty matches case-insensitively as a SUBSTRING of
    # Transaction.counterparty OR Transaction.description ("sharma" -> T002, T003;
    # "hotel lumbini" -> T004; "INV-101" -> T002). Filters combine with AND.
    # Results are sorted by date, then tx_id. No match -> [].
    def version(self) -> int: ...
    def undo(self) -> int: ...                            # revert to previous version
    def reset(self) -> int: ...                           # restore the seeded ledger
    def load_session(self, session_id: str) -> SessionState: ...
    def save_session(self, session: SessionState) -> None: ...


@runtime_checkable
class ForecastEngine(Protocol):  # M3
    def expand(self, txs: list[Transaction], start: dt.date, end: dt.date) -> list[Occurrence]: ...
    def project(self, txs: list[Transaction], req: ForecastRequest,
                ledger_version: int = 0) -> ForecastResult: ...
    def diff(self, before: ForecastResult, after: ForecastResult,
             changed_tx_ids: list[str]) -> ForecastDiff: ...
    def affordability(self, txs: list[Transaction], req: ForecastRequest,
                      on_date: dt.date, extra_amount_inr: int = 0,
                      scheduled_tx_id: Optional[str] = None) -> AffordabilityResult: ...


@runtime_checkable
class DialogueManager(Protocol):  # M2
    def handle(self, text: str, session_id: str) -> ResponsePlan: ...


@runtime_checkable
class ResponseGenerator(Protocol):  # M4
    def render(self, plan: ResponsePlan) -> BotReply: ...


# RupeeGuard scope (Phase I): RUPEE AMOUNTS ONLY.
#   An amount is a number marked with ₹ / Rs / INR, a comma-grouped number (2,51,500),
#   or a number with lakh / crore / k. Identifiers (INV-101, T004), years, day numbers
#   and week numbers are NOT checked by the guard; the scenario tests check those.
#   Comparison is by magnitude: "drops by ₹12,000" matches delta -12000. Signs are
#   checked by the scenario tests on the plan, not by the guard.
# Allow-list, all taken from the plan: session opening/min balance; amounts of
#   transaction, candidates and suggestions; every int field of forecast, diff and
#   affordability (including derived fields such as shortfall_to_min_inr, delta_inr).
@runtime_checkable
class ChatApp(Protocol):  # cashflow.app.build_app() returns this (owner: M2)
    repo: LedgerRepository
    dialogue: DialogueManager
    responder: ResponseGenerator
    guard: "NumericGuard"

    def chat(self, text: str, session_id: str = "default") -> BotReply: ...


class GuardResult(BaseModel):
    passed: bool
    numbers_found: list[int]
    unexpected: list[int]  # numbers in text that the plan does not contain


@runtime_checkable
class NumericGuard(Protocol):  # M4
    def check(self, text: str, plan: ResponsePlan) -> GuardResult: ...
