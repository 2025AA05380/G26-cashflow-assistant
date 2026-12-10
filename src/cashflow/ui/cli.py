"""Terminal chat (M4). Run: python -m cashflow.ui.cli"""
from cashflow.app import build_app


def main() -> None:
    app = build_app()
    print("Cash-Flow Assistant (type 'quit' to exit)")
    while True:
        text = input("you> ").strip()
        if text.lower() in {"quit", "exit"}:
            break
        print("bot>", app.chat(text, session_id="cli").text)


if __name__ == "__main__":
    main()
