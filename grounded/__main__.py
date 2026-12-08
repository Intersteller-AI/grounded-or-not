"""CLI: python -m grounded REFERENCE ANSWER [--json]"""
import argparse
import json
import shutil
import sys
import textwrap
from itertools import zip_longest
from pathlib import Path

from .core import check, missing_facts, overall


def render_table(results, width):
    narrow = [("#", 2), ("VERDICT", 11)]
    wide = max(16, (width - sum(w for _, w in narrow) - 3 * 4) // 3)
    cols = narrow + [("CLAIM", wide), ("EVIDENCE", wide), ("REASON", wide)]
    rule = "-+-".join("-" * w for _, w in cols)

    def row(cells):
        wrapped = [textwrap.wrap(str(c), w) or [""] for c, (_, w) in zip(cells, cols)]
        return "\n".join(" | ".join(part.ljust(w) for part, (_, w) in zip(line, cols)).rstrip()
                         for line in zip_longest(*wrapped, fillvalue=""))

    lines = [row([name for name, _ in cols]), rule]
    for i, r in enumerate(results, 1):
        lines += [row([i, r["verdict"], r["claim"], r["evidence"] or "-", r["reason"]]), rule]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="grounded", description=__doc__)
    parser.add_argument("reference", help="policy / reference text file")
    parser.add_argument("answer", help="AI answer text file")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)

    reference = Path(args.reference).read_text(encoding="utf-8")
    results = check(reference, Path(args.answer).read_text(encoding="utf-8"))
    verdict, missing = overall(results), missing_facts(reference, results)

    if args.json:
        print(json.dumps({"overall": verdict, "claims": results, "missing_required": missing}, indent=2))
        return 0
    print(render_table(results, shutil.get_terminal_size((120, 20)).columns))
    counts = ", ".join(f"{v}: {sum(r['verdict'] == v for r in results)}"
                       for v in dict.fromkeys(r["verdict"] for r in results))
    print(f"\nOverall: {verdict}  ({counts})")
    if missing:
        print("Required facts the answer left out:")
        print("\n".join(f"  - {m}" for m in missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
