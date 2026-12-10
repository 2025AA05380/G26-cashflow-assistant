"""Terminal chat. Run from the repo root:  python chat.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from cashflow.ui.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
