import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def expected():
    return json.loads((ROOT / "tests/fixtures/expected_forecasts.json").read_text())


def call_or_skip(fn, *args, **kwargs):
    """Run a module function; skip the test if the module is still a stub."""
    try:
        return fn(*args, **kwargs)
    except NotImplementedError as e:
        pytest.skip(f"not implemented yet: {e}")
