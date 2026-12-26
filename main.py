"""Command line entry point for the NovaCart groundedness checker."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from groundedness import check_groundedness

PROJECT_DIR = Path(__file__).resolve().parent


def _render(result: dict, title: str, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"case": title, **result}, indent=2))
        return
    print(f"\n{title}: {result['overall_verdict']}")
    for index, item in enumerate(result["claims"], start=1):
        print(f"  {index}. [{item['verdict']}] {item['claim']}")
        if item["evidence"]:
            print(f"     Evidence: {item['evidence']}")
        print(f"     {item['explanation']}")
    print("  Counts: " + ", ".join(f"{key}={value}" for key, value in result["claim_counts"].items()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Check answer claims against a reference document.")
    parser.add_argument("--demo", action="store_true", help="run every example in data/examples.json")
    parser.add_argument("--reference", help="path to the reference text file")
    parser.add_argument("--answer", help="answer text to check")
    parser.add_argument("--answer-file", help="path to a text file containing the answer")
    parser.add_argument("--json", action="store_true", help="print structured JSON")
    args = parser.parse_args()

    if args.demo:
        try:
            reference = (PROJECT_DIR / "data" / "support_policy.txt").read_text(encoding="utf-8")
            examples = json.loads((PROJECT_DIR / "data" / "examples.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            print(f"Could not load demo data: {error}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps([
                {"case": case["id"], **check_groundedness(reference, case["answer"])}
                for case in examples
            ], indent=2))
        else:
            for case in examples:
                _render(check_groundedness(reference, case["answer"]), case["id"], False)
        return 0

    if not args.reference:
        parser.error("--reference is required unless --demo is used")
    if args.answer is not None and args.answer_file:
        parser.error("choose either --answer or --answer-file")
    if args.answer is None and not args.answer_file:
        parser.error("provide --answer or --answer-file")
    try:
        reference = Path(args.reference).read_text(encoding="utf-8")
        answer = args.answer if args.answer is not None else Path(args.answer_file).read_text(encoding="utf-8")
    except OSError as error:
        print(f"Could not read input file: {error}", file=sys.stderr)
        return 2
    if not reference.strip() or not answer.strip():
        print("Reference and answer must both contain text.", file=sys.stderr)
        return 2
    _render(check_groundedness(reference, answer), "Result", args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
