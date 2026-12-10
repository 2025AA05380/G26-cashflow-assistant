"""M1 — NLU and normalization.

Responsibilities
* ``LLMAdapter``: one OpenAI-compatible client, three modes (rules | local | lab).
* ``RulesNLU``: regex + dateparser intent/entity extraction. No LLM. Default for tests.
* ``LLMNLU``: prompt -> JSON -> Pydantic ``NLUResult``; retry once on invalid JSON,
  then fall back to ``RulesNLU``. Unknown / adversarial input -> ``Intent.OUT_OF_SCOPE``.
* Dates without a year resolve to the NEXT occurrence on/after the reference date.
* ``normalize``: Indian amounts (50k, 1.2 lakh, 1.2 crore, 2,50,000, ₹/Rs) and
  dates relative to ``Settings.reference_date`` (never the system clock).

Contract: implements ``cashflow.contracts.NLU``.
"""
from cashflow.contracts import NLU, NLUResult, SessionState


class RulesNLU:
    def __init__(self, reference_date):
        """``reference_date`` decides the year: "4 Jan" after 1 Dec 2026 -> 2027-01-04."""
        self.reference_date = reference_date

    def parse(self, text: str, session: SessionState) -> NLUResult:
        raise NotImplementedError("M1: implement rules-based NLU")


def build_nlu(settings) -> NLU:
    """Return RulesNLU when settings.llm_mode == 'rules', else LLMNLU with fallback."""
    return RulesNLU(settings.reference_date)
