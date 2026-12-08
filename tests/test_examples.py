from pathlib import Path

import pytest

from grounded import check, missing_facts, overall
from grounded.core import negated, numbers, split_claims

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
REFERENCE = (EXAMPLES / "refund_policy.txt").read_text(encoding="utf-8")

S, P, U, C = "SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTS"
CASES = [
    ("answer_supported.txt", S, [S, S, S, S]),
    ("answer_unsupported.txt", U, [C, C, U]),
    ("answer_partial.txt", P, [S, S, P]),
    ("answer_offtopic.txt", U, [U, U]),
]


@pytest.mark.parametrize("filename, expected_overall, expected_claims", CASES)
def test_example_cases(filename, expected_overall, expected_claims):
    results = check(REFERENCE, (EXAMPLES / filename).read_text(encoding="utf-8"))
    assert [r["verdict"] for r in results] == expected_claims
    assert overall(results) == expected_overall
    for r in results:
        assert set(r) == {"claim", "verdict", "evidence", "reason"}


def test_number_mismatch_beats_high_overlap():
    [r] = check("Returns are accepted within 14 days.", "Returns are accepted within 30 days.")
    assert r["verdict"] == C and "number mismatch" in r["reason"]


def test_number_words_and_units_normalize():
    assert numbers("within fourteen days") == {"14 day"}
    assert numbers("a 14-day window, $25.00 fee, 10% off") == {"14 day", "$25", "10%"}


@pytest.mark.parametrize("ref, ans", [
    ("Gift cards are non-refundable.", "Gift cards are refundable."),
    ("You cannot return opened software.", "You can return opened software."),
])
def test_negation_mismatch(ref, ans):
    [r] = check(ref, ans)
    assert r["verdict"] == C and "negation" in r["reason"]


def test_negation_detection():
    assert negated("non-refundable") and negated("can't") and negated("cannot")
    assert not negated("refundable")


def test_and_split_only_between_real_clauses():
    assert len(split_claims("Digital products and gift cards are non-refundable.")) == 1
    assert len(split_claims("Items can be returned within 14 days and refunds go to the original card.")) == 2


def test_unrelated_claim_has_no_evidence():
    [r] = check(REFERENCE, "Our warehouse ships orders from Ohio.")
    assert r["verdict"] == U and r["evidence"] is None


def test_number_the_reference_never_mentions_is_unsupported_not_contradiction():
    [r] = check("Refunds go back to the original card.", "Refunds go back to the original card in 3 days.")
    assert r["verdict"] == U and "no numbers" in r["reason"]


@pytest.mark.parametrize("filename, n_missing", [
    ("answer_supported.txt", 0), ("answer_partial.txt", 1), ("answer_unsupported.txt", 2),
])
def test_missing_required_facts(filename, n_missing):
    results = check(REFERENCE, (EXAMPLES / filename).read_text(encoding="utf-8"))
    assert len(missing_facts(REFERENCE, results)) == n_missing
