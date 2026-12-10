"""Wiring: builds the full pipeline from Settings (implements contracts.ChatApp).

Owner: M2. Tests depend on the attributes repo, dialogue, responder and guard."""
from __future__ import annotations

from dataclasses import dataclass

from cashflow.config import Settings
from cashflow.contracts import BotReply


@dataclass
class CashFlowApp:
    repo: object
    dialogue: object
    responder: object
    guard: object

    def chat(self, text: str, session_id: str = "default") -> BotReply:
        plan = self.dialogue.handle(text, session_id)
        return self.responder.render(plan)


def build_app(settings: Settings | None = None) -> CashFlowApp:
    from cashflow.dialogue import CashFlowDialogueManager
    from cashflow.forecast import CashFlowForecastEngine
    from cashflow.nlu import build_nlu
    from cashflow.response import RupeeGuard, TemplateResponder
    from cashflow.store import SQLiteLedgerRepository

    settings = settings or Settings.from_env()
    repo = SQLiteLedgerRepository(settings.db_path)
    dm = CashFlowDialogueManager(build_nlu(settings), repo, CashFlowForecastEngine(), settings)
    guard = RupeeGuard()
    return CashFlowApp(repo=repo, dialogue=dm, responder=TemplateResponder(guard), guard=guard)
