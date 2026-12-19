"""CLI: python -m grounded REFERENCE ANSWER [ANSWER ...] [--json] [--fail-on LIST]

Each ANSWER is a text file, a folder (every .txt file directly inside it), or a
.jsonl file with one {"answer": "...", "id": "..."} object per line.

Exit codes: 0 = passed (or no --fail-on given), 1 = --fail-on found a problem,
2 = bad arguments or unreadable input.
"""
import argparse
import json
import shutil
import sys
import textwrap
from collections import Counter
from itertools import zip_longest
from pathlib import Path

from .core import SUPPORTED, check, missing_facts, overall
from .gate import FAIL_CHOICES, MISSING, gate_failures, parse_fail_on

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2


class InputError(Exception):
    """An answer source that can't be read: reported as a usage error, exit code 2."""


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


def _read(path, what):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise InputError(f"can't read {what} {path}: {getattr(e, 'strerror', None) or e}") from None


def _jsonl_answers(path):
    for lineno, line in enumerate(_read(path, "answers file").splitlines(), 1):
        if not line.strip():
            continue
        where = f"{path}:{lineno}"
        try:
            item = json.loads(line)
        except json.JSONDecodeError as e:
            raise InputError(f"{where}: not valid JSON ({e.msg})") from None
        if not isinstance(item, dict) or not isinstance(item.get("answer"), str):
            raise InputError(f'{where}: each line needs an "answer" string, e.g. {{"id": "t1", "answer": "..."}}')
        yield str(item.get("id", where)), item["answer"]


def collect_answers(sources, reference_path):
    """Expand ANSWER arguments into (id, text) pairs, in order. Raises InputError."""
    reference = Path(reference_path).resolve()
    answers = []
    for src in sources:
        path = Path(src)
        if path.is_dir():
            files = sorted(p for p in path.glob("*.txt") if p.is_file() and p.resolve() != reference)
            if not files:
                raise InputError(f"no .txt answer files in folder {src}")
            answers += [(str(p), _read(p, "answer")) for p in files]
        elif path.suffix.lower() == ".jsonl":
            found = list(_jsonl_answers(path))
            if not found:
                raise InputError(f"no answers in {src}")
            answers += found
        else:
            answers.append((str(path), _read(path, "answer")))
    return answers


def _counts(results, missing):
    counts = Counter(r["verdict"] for r in results)
    if missing:
        counts[MISSING] = len(missing)
    return ", ".join(f"{v}: {n}" for v, n in counts.items())


def evaluate(answer_id, reference, answer, fail_on):
    results = check(reference, answer)
    missing = missing_facts(reference, results)
    report = {"id": answer_id, "overall": overall(results), "claims": results, "missing_required": missing}
    if fail_on:
        problems = gate_failures(results, missing, fail_on)
        report["gate"] = {"fail_on": list(fail_on), "passed": not problems, "problems": problems}
    return report


def _failed(report):
    return "gate" in report and not report["gate"]["passed"]


def print_single(report, fail_on):
    results, missing = report["claims"], report["missing_required"]
    print(render_table(results, shutil.get_terminal_size((120, 20)).columns))
    counts = ", ".join(f"{v}: {n}" for v, n in Counter(r["verdict"] for r in results).items())
    print(f"\nOverall: {report['overall']}  ({counts})")
    if missing:
        print("Required facts the answer left out:")
        print("\n".join(f"  - {m}" for m in missing))
    if fail_on:
        problems = report["gate"]["problems"]
        print(f"\nResult: {'FAIL' if problems else 'PASS'} (--fail-on {','.join(fail_on)}: "
              f"{len(problems)} problem{'s' * (len(problems) != 1)})")


def print_batch(reports, fail_on):
    width = max(len(r["id"]) for r in reports)
    for r in reports:
        status = ("FAIL" if _failed(r) else "pass") if fail_on else "-"
        print(f"{status:<4}  {r['id']:<{width}}  {r['overall']:<11}  "
              f"({_counts(r['claims'], r['missing_required'])})")
        if fail_on:
            issues = r["gate"]["problems"]
        else:
            issues = [f"{c['verdict']}: {c['claim']} [{c['reason']}]"
                      for c in r["claims"] if c["verdict"] != SUPPORTED]
            issues += [f"{MISSING}: {m}" for m in r["missing_required"]]
        for issue in issues:
            print(f"        {issue}")
    totals = Counter(r["overall"] for r in reports)
    print(f"\nChecked {len(reports)} answers: " + ", ".join(f"{v}: {n}" for v, n in totals.items()))
    if fail_on:
        failed = sum(_failed(r) for r in reports)
        print(f"Result: {'FAIL' if failed else 'PASS'} (--fail-on {','.join(fail_on)}: "
              f"{failed} of {len(reports)} answers failed)")


def batch_json(reports, fail_on):
    summary = {"total": len(reports), "overall": dict(Counter(r["overall"] for r in reports))}
    if fail_on:
        summary.update(fail_on=list(fail_on), failed=sum(_failed(r) for r in reports))
    return {"answers": reports, "summary": summary}


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="grounded", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", help="policy / reference text file")
    parser.add_argument("answers", nargs="+", metavar="answer",
                        help="answer text file, folder of .txt files, or .jsonl file")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument("--fail-on", metavar="LIST", type=_fail_on_arg,
                        help=f"exit with code 1 if any answer has one of these, comma-separated: "
                             f"{', '.join(FAIL_CHOICES)} (MISSING = a required fact left out)")
    args = parser.parse_args(argv)

    try:
        reference = _read(args.reference, "reference")
        answers = collect_answers(args.answers, args.reference)
    except InputError as e:
        parser.error(str(e))
    fail_on = args.fail_on or ()
    reports = [evaluate(answer_id, reference, text, fail_on) for answer_id, text in answers]

    single = len(args.answers) == 1 and len(reports) == 1 and not Path(args.answers[0]).is_dir() \
        and Path(args.answers[0]).suffix.lower() != ".jsonl"
    if single:
        report = {k: v for k, v in reports[0].items() if k != "id"}
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print_single(report, fail_on)
    elif args.json:
        print(json.dumps(batch_json(reports, fail_on), indent=2))
    else:
        print_batch(reports, fail_on)
    return EXIT_FAILED if any(_failed(r) for r in reports) else EXIT_OK


def _fail_on_arg(value):
    try:
        return parse_fail_on(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


if __name__ == "__main__":
    sys.exit(main())
