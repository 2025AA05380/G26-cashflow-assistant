"""M4 — Response generation and numeric-consistency guard.

Responsibilities
* ``TemplateResponder``: one template per ``ResponseKind``; numbers are formatted
  from the ``ResponsePlan`` only (Indian grouping: ₹2,51,500).
* Optional LLM phrasing in lab/local mode: the LLM may rephrase the template text,
  but the phrased text is accepted only if (a) the guard passes AND (b)
  [abs(a) for a in extract_amounts(phrased)] == [abs(a) for a in extract_amounts(template)],
  i.e. the same amounts in the same order, compared by magnitude (consistent with
  the guard). Otherwise use the template text. Rule (b) catches swapped
  before/after values, which an allow-list cannot detect.
* ``RupeeGuard``: extract every rupee amount from the reply text and verify each
  one appears in the plan's allow-list (by magnitude). Any unexpected amount ->
  guard fails. Scope and allow-list are defined in contracts.py.

Contracts: ``ResponseGenerator`` and ``NumericGuard`` in cashflow.contracts.
"""


def extract_amounts(text: str) -> list[int]:
    """Return every rupee amount in ``text`` as int, in order of appearance.

    An amount is: a number marked with ₹ / Rs / INR; a comma-grouped number
    (2,51,500 or 251,500); a number with lakh / crore / k (1.2 lakh -> 120000);
    or any BARE number of 4+ digits that is not a plausible year (1900-2100),
    so an unmarked "9500" in LLM text is still checked.
    Negatives: -₹8,000, ₹-8,000 and the Unicode minus (−₹8,000) give -8000.
    Ignored (not amounts): identifiers such as INV-101 or T004, years such as 2027,
    day numbers ("30 Dec", "the 30th") and week numbers ("week 5").
    See the RupeeGuard scope note in contracts.py.
    """
    raise NotImplementedError("M4: implement amount extraction")


class TemplateResponder:
    def __init__(self, guard=None):
        self.guard = guard  # render() must run guard.check and set BotReply.guard_passed

    def render(self, plan):
        raise NotImplementedError("M4: implement responder")


class RupeeGuard:
    def check(self, text, plan):
        raise NotImplementedError("M4: implement numeric guard")
