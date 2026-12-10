"""Runtime settings, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from datetime import date
from typing import Literal

from cashflow.contracts import DEFAULT_HORIZON_WEEKS, DEFAULT_MIN_BALANCE_INR

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # dotenv is optional at runtime
    pass

LLMMode = Literal["rules", "local", "lab"]
VALID_LLM_MODES = ("rules", "local", "lab")
REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve(path: str) -> str:
    """Relative paths are resolved from the repo root, not the working directory."""
    p = Path(path)
    return str(p if p.is_absolute() else REPO_ROOT / p)


@dataclass(frozen=True)
class Settings:
    llm_mode: LLMMode
    llm_base_url: str
    llm_model: str
    llm_api_key: str = field(repr=False)  # never printed in logs
    llm_temperature: float
    reference_date: date
    min_balance_default_inr: int
    horizon_weeks_default: int
    db_path: str

    @staticmethod
    def from_env() -> "Settings":
        mode = os.getenv("LLM_MODE", "rules").strip().lower()
        if mode not in VALID_LLM_MODES:
            raise ValueError(f"LLM_MODE={mode!r} is invalid; use one of {VALID_LLM_MODES}")
        return Settings(
            llm_mode=mode,  # type: ignore[arg-type]
            llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434/v1"),
            llm_model=os.getenv("LLM_MODEL", "qwen2.5:3b"),
            llm_api_key=os.getenv("LLM_API_KEY", "ollama"),  # placeholder; Ollama ignores it
            llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0")),
            # Fixed demo date: makes "next Friday" and tests deterministic.
            reference_date=date.fromisoformat(os.getenv("REFERENCE_DATE", "2026-12-01")),
            min_balance_default_inr=int(os.getenv("MIN_BALANCE_DEFAULT_INR", str(DEFAULT_MIN_BALANCE_INR))),
            horizon_weeks_default=int(os.getenv("HORIZON_WEEKS_DEFAULT", str(DEFAULT_HORIZON_WEEKS))),
            db_path=_resolve(os.getenv("DB_PATH", "data/cashflow.db")),
        )
