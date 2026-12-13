"""MCP server tests. Skipped when the optional mcp extra is not installed."""
import os
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters  # noqa: E402

from grounded import check, missing_facts, overall  # noqa: E402
from grounded.mcp_server import MAX_TEXT_BYTES, server  # noqa: E402

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
REPO = EXAMPLES.parent
REFERENCE = (EXAMPLES / "refund_policy.txt").read_text(encoding="utf-8")

S, P, U, C = "SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTS"
CASES = [  # the overall verdicts are the ones in the README's examples table
    ("answer_supported.txt", S, [S, S, S, S]),
    ("answer_unsupported.txt", U, [C, C, U]),
    ("answer_partial.txt", P, [S, S, P]),
    ("answer_offtopic.txt", U, [U, U]),
]

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    async with Client(server, raise_exceptions=True) as c:
        yield c


@pytest.fixture
def root(monkeypatch):
    monkeypatch.setenv("GROUNDED_ROOT", str(REPO))


def verdicts(result):
    return [c["verdict"] for c in result.structured_content["claims"]]


def expected_report(answer):
    results = check(REFERENCE, answer)
    return {"overall": overall(results), "claims": results,
            "missing_required": missing_facts(REFERENCE, results)}


def error_text(result):
    assert result.is_error and result.structured_content is None
    return result.content[0].text


@pytest.mark.parametrize("filename, expected_overall, expected_claims", CASES)
async def test_check_answer_matches_library(client, filename, expected_overall, expected_claims):
    answer = (EXAMPLES / filename).read_text(encoding="utf-8")
    result = await client.call_tool("check_answer", {"reference": REFERENCE, "answer": answer})
    assert not result.is_error
    assert result.structured_content["overall"] == expected_overall
    assert verdicts(result) == expected_claims
    assert result.structured_content == expected_report(answer)  # thin wrapper, no new logic


@pytest.mark.parametrize("filename, expected_overall, expected_claims", CASES)
async def test_check_answer_files(client, root, filename, expected_overall, expected_claims):
    result = await client.call_tool("check_answer_files", {
        "reference_path": "examples/refund_policy.txt", "answer_path": f"examples/{filename}"})
    assert not result.is_error
    assert result.structured_content["overall"] == expected_overall
    assert verdicts(result) == expected_claims


@pytest.mark.parametrize("path", ["../README.md", str(REPO / "README.md"), "examples/../../README.md"])
async def test_paths_outside_root_are_refused(client, monkeypatch, path):
    monkeypatch.setenv("GROUNDED_ROOT", str(EXAMPLES))
    result = await client.call_tool("check_answer_files",
                                    {"reference_path": "refund_policy.txt", "answer_path": path})
    assert "outside GROUNDED_ROOT" in error_text(result)


async def test_files_refused_when_root_unset(client, monkeypatch):
    monkeypatch.delenv("GROUNDED_ROOT", raising=False)
    result = await client.call_tool("check_answer_files", {
        "reference_path": "examples/refund_policy.txt", "answer_path": "examples/answer_partial.txt"})
    assert "GROUNDED_ROOT is not set" in error_text(result)


@pytest.mark.parametrize("args, message", [
    ({"reference": REFERENCE, "answer": "   "}, "answer is empty"),
    ({"reference": "", "answer": "Gift cards are refundable."}, "reference is empty"),
    ({"reference": REFERENCE, "answer": "x" * (MAX_TEXT_BYTES + 1)}, "the limit is 200,000 bytes"),
])
async def test_bad_text_gives_readable_error(client, args, message):
    result = await client.call_tool("check_answer", args)
    assert message in error_text(result)


async def test_oversized_and_missing_files_give_readable_error(client, monkeypatch, tmp_path):
    monkeypatch.setenv("GROUNDED_ROOT", str(tmp_path))
    (tmp_path / "ref.txt").write_text(REFERENCE, encoding="utf-8")
    (tmp_path / "big.txt").write_text("x" * (MAX_TEXT_BYTES + 1), encoding="utf-8")
    big = await client.call_tool("check_answer_files", {"reference_path": "ref.txt", "answer_path": "big.txt"})
    assert "the limit is 200,000 bytes" in error_text(big)
    gone = await client.call_tool("check_answer_files", {"reference_path": "ref.txt", "answer_path": "nope.txt"})
    assert "is not a file" in error_text(gone)


async def test_tools_are_listed_read_only_with_descriptions(client):
    tools = {t.name: t for t in (await client.list_tools()).tools}
    assert set(tools) == {"check_answer", "check_answer_files"}
    assert "Before sending an answer that is based on a policy" in tools["check_answer"].description
    for tool in tools.values():
        assert tool.annotations.read_only_hint is True
        assert "claims" in tool.output_schema["properties"]


async def test_stdio_entry_point():
    """Start the real server as a subprocess, exactly as Claude would, and call a tool."""
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "grounded.mcp_server"], cwd=str(REPO),
        env={**os.environ, "GROUNDED_ROOT": str(REPO)})
    async with Client(params) as c:
        result = await c.call_tool("check_answer_files", {
            "reference_path": "examples/refund_policy.txt", "answer_path": "examples/answer_unsupported.txt"})
    assert verdicts(result) == [C, C, U]
