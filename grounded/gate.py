"""Pass/fail gates on top of check(): for CI jobs, scripts and tests.

A gate fails when any claim gets a verdict listed in fail_on, or when fail_on
includes MISSING and the answer leaves out a required (MUST:) fact.
"""
from .core import CONTRADICTS, PARTIAL, UNSUPPORTED, check, missing_facts, overall

MISSING = "MISSING"  # not a claim verdict: a required fact the answer left out
FAIL_CHOICES = (CONTRADICTS, UNSUPPORTED, PARTIAL, MISSING)
DEFAULT_FAIL_ON = (CONTRADICTS, UNSUPPORTED, MISSING)


def parse_fail_on(value):
    """Turn "contradicts, unsupported" into ("CONTRADICTS", "UNSUPPORTED"). Raises ValueError."""
    names = [v.strip().upper() for v in value.split(",") if v.strip()]
    unknown = [n for n in names if n not in FAIL_CHOICES]
    if unknown or not names:
        raise ValueError(f"unknown --fail-on value {', '.join(unknown) or repr(value)}: "
                         f"use a comma-separated list of {', '.join(FAIL_CHOICES)}")
    return tuple(dict.fromkeys(names))


def gate_failures(results, missing, fail_on):
    """Return one readable line per problem that fail_on counts. Empty list means pass."""
    problems = [f"{r['verdict']}: {r['claim']} [{r['reason']}]"
                for r in results if r["verdict"] in fail_on]
    if MISSING in fail_on:
        problems += [f"MISSING: {m}" for m in missing]
    return problems


def assert_grounded(reference, answer, fail_on=DEFAULT_FAIL_ON):
    """Raise AssertionError, listing each problem, if the answer fails the gate.

    For pytest and other test runners. Returns the full report when the answer passes:
    {"overall": ..., "claims": [...], "missing_required": [...]}.
    """
    fail_on = parse_fail_on(fail_on if isinstance(fail_on, str) else ",".join(fail_on))
    results = check(reference, answer)
    missing = missing_facts(reference, results)
    problems = gate_failures(results, missing, fail_on)
    if problems:
        raise AssertionError("answer is not grounded in the reference:\n"
                             + "\n".join(f"  - {p}" for p in problems))
    return {"overall": overall(results), "claims": results, "missing_required": missing}
