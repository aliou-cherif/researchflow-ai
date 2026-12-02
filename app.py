"""Batch 01 CLI. Reuse a database and thread ID to continue a conversation."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from agent.persistence import open_session


def main() -> int:
    if not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", help="Public research topic or follow-up")
    parser.add_argument("--thread", default="default", help="Conversation ID (default: default)")
    parser.add_argument("--db", type=Path, default=Path(__file__).parent / ".runtime" / "research.sqlite")
    parser.add_argument("--mode", choices=["offline", "groq"], default="offline")
    parser.add_argument("--trace", action="store_true", help="Show structured execution events")
    args = parser.parse_args()
    try:
        with open_session(args.db, groq=args.mode == "groq") as session:
            state = session.ask(args.question, args.thread)
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(f"ResearchFlow could not run this turn. {exc}", file=sys.stderr)
        return 2
    print(f"Mode: {state['mode']} | Thread: {args.thread} | Messages: {len(state['messages'])}")
    print(f"Research rounds: {state['rounds']} | Decision: {state['reason']}")
    print(f"Resolved question: {state['resolved']}")
    for error in state["errors"]:
        print(f"Recovery: {error}")
    print("\n" + state["answer"])
    if args.trace:
        for entry in state["events"]:
            print(json.dumps(entry, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
