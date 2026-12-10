"""M1 — Normalization of Indian amounts and relative dates.

Design choices
* Dates are parsed BEFORE amounts and removed from the text, so "on the 5th"
  or "4 Jan" can never be mistaken for an amount.
* A date without a year takes the next occurrence on/after the reference date
  ("4 Jan" after 1 Dec 2026 -> 4 Jan 2027). The reference date is injected,
  never read from the clock, so tests are reproducible.
* "X, not Y" keeps X: dates directly after "not" are ignored.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"

DATE_PATTERNS = [
    ("day_month", re.compile(rf"\b{_DAY}\s+(?:of\s+)?{_MON}(?:\s*,?\s*(\d{{4}}))?", re.I)),
    ("month_day", re.compile(rf"\b{_MON}\s+{_DAY}\b(?:\s*,?\s*(\d{{4}}))?", re.I)),
    ("day_only", re.compile(r"\bthe\s+(\d{1,2})(?:st|nd|rd|th)\b", re.I)),
    ("relative", re.compile(r"\b(today|tomorrow)\b", re.I)),
]
WEEKS_RE = re.compile(r"\b(\d{1,2})\s*weeks?\b", re.I)
WEEK_IDX_RE = re.compile(r"\bweek\s*(\d{1,2})\b", re.I)
ID_RE = re.compile(r"\b[A-Za-z]{1,5}-\d+\b|\bT\d{3}\b")
AMOUNT_RE = re.compile(
    r"(?P<neg>[-−])?\s*(?P<cur>₹|\brs\.?|\binr)?\s*(?P<neg2>[-−])?\s*"
    r"(?P<num>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>lakhs?|lacs?|crores?|cr|k)?\b", re.I)
UNITS = {"k": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000,
         "crore": 10_000_000, "crores": 10_000_000, "cr": 10_000_000}


def _build(kind: str, m: re.Match, ref: dt.date) -> tuple[Optional[dt.date], Optional[str]]:
    try:
        if kind == "relative":
            return ref + dt.timedelta(days=0 if m.group(1).lower() == "today" else 1), None
        if kind == "day_only":
            day = int(m.group(1))
            y, mo = ref.year, ref.month
            if day < ref.day:
                mo = mo + 1 if mo < 12 else 1
                y = y if mo != 1 else y + 1
            return dt.date(y, mo, day), None
        if kind == "day_month":
            day, mon, year = int(m.group(1)), MONTHS[m.group(2).lower()[:3]], m.group(3)
        else:
            mon, day, year = MONTHS[m.group(1).lower()[:3]], int(m.group(2)), m.group(3)
        if year:
            return dt.date(int(year), mon, day), None
        d = dt.date(ref.year, mon, day)
        return (d if d >= ref else dt.date(ref.year + 1, mon, day)), None
    except ValueError:
        return None, f"invalid date: {m.group(0).strip()}"


def extract_date(text: str, ref: dt.date) -> tuple[Optional[dt.date], list[str], str]:
    """Return (date, errors, text_with_dates_removed). Dates after 'not' are skipped."""
    found, errors, spans = [], [], []
    for kind, rx in DATE_PATTERNS:
        for m in rx.finditer(text):
            if any(a <= m.start() < b for a, b in spans):
                continue
            spans.append((m.start(), m.end()))
            negated = re.search(r"\bnot\s*$", text[:m.start()], re.I) is not None
            d, err = _build(kind, m, ref)
            if err:
                errors.append(err)
            elif not negated:
                found.append((m.start(), d))
    cleaned = text
    for a, b in sorted(spans, reverse=True):
        cleaned = cleaned[:a] + " " + cleaned[b:]
    found.sort()
    return (found[0][1] if found else None), errors, cleaned


def extract_weeks(text: str) -> tuple[Optional[int], Optional[int], str]:
    """Return (horizon_weeks, week_index, cleaned_text)."""
    h = WEEKS_RE.search(text)
    i = WEEK_IDX_RE.search(text)
    cleaned = WEEK_IDX_RE.sub(" ", WEEKS_RE.sub(" ", text))
    return (int(h.group(1)) if h else None), (int(i.group(1)) if i else None), cleaned


def extract_amount(text: str) -> tuple[Optional[int], list[str]]:
    """First amount in text (dates/weeks/ids must already be removed). Negative/zero -> error."""
    text = ID_RE.sub(" ", text)
    for m in AMOUNT_RE.finditer(text):
        raw = m.group("num").rstrip(",")
        if not raw or not any(ch.isdigit() for ch in raw):
            continue
        value = float(raw.replace(",", "")) * UNITS.get((m.group("unit") or "").lower(), 1)
        amount = int(round(value))
        if m.group("neg") or m.group("neg2"):
            return None, ["amounts must be positive (no minus sign)"]
        if amount <= 0:
            return None, ["amount must be greater than zero"]
        return amount, []
    return None, []
