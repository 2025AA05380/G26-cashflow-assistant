"""M1 — NLU and normalization.

* ``RulesNLU`` (rules.py): regex intent + entity extraction. No LLM. Default and used by tests.
* ``LLMNLU`` (llm.py): OpenAI-compatible LLM labels the intent; numbers/dates still come
  from our normalizer; invalid JSON -> one retry -> RulesNLU fallback.
* ``normalize.py``: Indian amounts (50k, 1.2 lakh, 1.2 crore, 2,50,000, ₹/Rs) and dates
  relative to ``Settings.reference_date`` (never the system clock).

Contract: implements ``cashflow.contracts.NLU``.
"""
from cashflow.contracts import NLU
from cashflow.nlu.rules import RulesNLU

__all__ = ["RulesNLU", "build_nlu"]


def build_nlu(settings) -> NLU:
    rules = RulesNLU(settings.reference_date)
    if settings.llm_mode == "rules":
        return rules
    from cashflow.nlu.llm import LLMNLU
    return LLMNLU(settings, fallback=rules)
