import json
from pathlib import Path

import pytest

from grounded import assert_grounded
from grounded.__main__ import main
from grounded.gate import parse_fail_on

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
REF = str(EXAMPLES / "refund_policy.txt")
REFERENCE = (EXAMPLES / "refund_policy.txt").read_text(encoding="utf-8")


def ex(name):
    return str(EXAMPLES / name)


def run_json(capsys, *argv):
    code = main([*argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


# ---- exit codes ---------------------------------------------------------------
def test_without_fail_on_exit_code_is_always_zero(capsys):
    assert main([REF, ex("answer_unsupported.txt")]) == 0


@pytest.mark.parametrize("answer, fail_on, code", [
    ("answer_unsupported.txt", "CONTRADICTS", 1),
    ("answer_supported.txt", "CONTRADICTS,UNSUPPORTED,PARTIAL,MISSING", 0),
    ("answer_partial.txt", "CONTRADICTS,UNSUPPORTED", 0),   # only a PARTIAL claim and a MISSING fact
    ("answer_partial.txt", "PARTIAL", 1),
    ("answer_partial.txt", "MISSING", 1),
    ("answer_offtopic.txt", "contradicts", 0),              # values are case-insensitive
])
def test_fail_on_sets_exit_code(capsys, answer, fail_on, code):
    assert main([REF, ex(answer), "--fail-on", fail_on]) == code


def test_fail_on_text_output_says_pass_or_fail(capsys):
    main([REF, ex("answer_unsupported.txt"), "--fail-on", "CONTRADICTS"])
    assert "Result: FAIL (--fail-on CONTRADICTS: 2 problems)" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    [REF, "does-not-exist.txt"],
    [REF, ex("answer_supported.txt"), "--fail-on", "WRONG"],
    [REF, ex("answer_supported.txt"), "--fail-on", ""],
])
def test_bad_input_exits_with_usage_code_2(capsys, argv):
    with pytest.raises(SystemExit) as exc:
        main(argv)
    assert exc.value.code == 2
    assert "grounded: error:" in capsys.readouterr().err


# ---- single-answer JSON stays the same shape ----------------------------------
def test_single_answer_json_shape_is_unchanged_without_fail_on(capsys):
    code, data = run_json(capsys, REF, ex("answer_unsupported.txt"))
    assert code == 0 and set(data) == {"overall", "claims", "missing_required"}


def test_single_answer_json_gets_a_gate_block_with_fail_on(capsys):
    code, data = run_json(capsys, REF, ex("answer_unsupported.txt"), "--fail-on", "CONTRADICTS")
    assert code == 1
    assert data["gate"]["passed"] is False and data["gate"]["fail_on"] == ["CONTRADICTS"]
    assert len(data["gate"]["problems"]) == 2


# ---- batch mode ---------------------------------------------------------------
def test_folder_checks_every_txt_except_the_reference(capsys):
    code, data = run_json(capsys, REF, str(EXAMPLES), "--fail-on", "CONTRADICTS,UNSUPPORTED,MISSING")
    ids = [Path(a["id"]).name for a in data["answers"]]
    assert ids == ["answer_offtopic.txt", "answer_partial.txt", "answer_supported.txt",
                   "answer_unsupported.txt"]
    assert code == 1
    assert data["summary"] == {
        "total": 4, "overall": {"UNSUPPORTED": 2, "PARTIAL": 1, "SUPPORTED": 1},
        "fail_on": ["CONTRADICTS", "UNSUPPORTED", "MISSING"], "failed": 3,
    }


def test_several_files_use_batch_output(capsys):
    code = main([REF, ex("answer_supported.txt"), ex("answer_partial.txt"), "--fail-on", "CONTRADICTS"])
    out = capsys.readouterr().out
    assert code == 0
    assert "Checked 2 answers" in out and "Result: PASS" in out and "0 of 2 answers failed" in out


def test_jsonl_answers_use_ids_or_line_numbers(tmp_path, capsys):
    jsonl = tmp_path / "transcripts.jsonl"
    jsonl.write_text(
        json.dumps({"id": "t-1", "answer": "Gift cards are refundable."}) + "\n\n"
        + json.dumps({"answer": "Digital products and gift cards are non-refundable."}) + "\n",
        encoding="utf-8")
    code, data = run_json(capsys, REF, str(jsonl), "--fail-on", "CONTRADICTS")
    assert code == 1
    assert [a["id"] for a in data["answers"]] == ["t-1", f"{jsonl}:3"]
    assert [a["gate"]["passed"] for a in data["answers"]] == [False, True]


@pytest.mark.parametrize("content, message", [
    ("not json\n", "not valid JSON"),
    ('{"id": "x"}\n', 'needs an "answer" string'),
    ("\n\n", "no answers in"),
])
def test_bad_jsonl_is_a_usage_error(tmp_path, capsys, content, message):
    jsonl = tmp_path / "bad.jsonl"
    jsonl.write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main([REF, str(jsonl)])
    assert exc.value.code == 2 and message in capsys.readouterr().err


def test_empty_folder_is_a_usage_error(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main([REF, str(tmp_path)])
    assert exc.value.code == 2 and "no .txt answer files" in capsys.readouterr().err


# ---- Python gate --------------------------------------------------------------
def test_parse_fail_on_normalizes_and_dedupes():
    assert parse_fail_on(" contradicts, Missing ,CONTRADICTS") == ("CONTRADICTS", "MISSING")
    with pytest.raises(ValueError):
        parse_fail_on("SUPPORTED")


def test_assert_grounded_passes_and_returns_the_report():
    report = assert_grounded(REFERENCE, (EXAMPLES / "answer_supported.txt").read_text(encoding="utf-8"))
    assert report["overall"] == "SUPPORTED" and report["missing_required"] == []


def test_assert_grounded_lists_every_problem():
    with pytest.raises(AssertionError) as exc:
        assert_grounded(REFERENCE, (EXAMPLES / "answer_unsupported.txt").read_text(encoding="utf-8"))
    message = str(exc.value)
    assert message.count("CONTRADICTS:") == 2 and message.count("MISSING:") == 2
    assert "number mismatch" in message


def test_assert_grounded_accepts_a_custom_fail_on():
    answer = (EXAMPLES / "answer_partial.txt").read_text(encoding="utf-8")
    assert_grounded(REFERENCE, answer, fail_on=["contradicts", "unsupported"])
    with pytest.raises(AssertionError):
        assert_grounded(REFERENCE, answer, fail_on="PARTIAL")
