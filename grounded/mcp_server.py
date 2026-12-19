"""MCP server that exposes the groundedness checker as tools, over stdio.

Run it with `python -m grounded.mcp_server` or the `grounded-mcp` script.
Needs the optional extra: pip install "grounded-or-not[mcp]". The core package
does not import this module, so it stays dependency-free.

The tools are thin wrappers over check(), overall() and missing_facts(): no
verdict logic lives here. No network, no LLM calls, no telemetry. Nothing is
printed to stdout, because stdout carries the MCP protocol.
"""
import os
from pathlib import Path
from typing import Annotated, Literal

try:
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    from pydantic import BaseModel, Field
except ModuleNotFoundError as e:
    if (e.name or "").split(".")[0] not in ("mcp", "pydantic"):
        raise
    # A plain `pip install grounded-or-not` has no MCP SDK: say how to get it, without a traceback.
    raise SystemExit('grounded-mcp needs the MCP SDK. Install it with: pip install "grounded-or-not[mcp]"\n'
                     'or run the server with: uvx --from "grounded-or-not[mcp]" grounded-mcp') from None

from .core import check, missing_facts, overall

MAX_TEXT_BYTES = 200_000    # limit per text (reference or answer), in UTF-8 bytes
ROOT_ENV = "GROUNDED_ROOT"  # check_answer_files only reads files inside this folder


class ClaimResult(BaseModel):
    claim: str = Field(description="One claim split out of the answer.")
    verdict: Literal["SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTS"]
    evidence: str | None = Field(description="Best-matching reference sentence, or null if none matched.")
    reason: str = Field(description="Why the checker gave this verdict.")


class CheckReport(BaseModel):
    overall: Literal["SUPPORTED", "PARTIAL", "UNSUPPORTED"] = Field(
        description="SUPPORTED if every claim is, UNSUPPORTED if none is supported or partial, else PARTIAL.")
    claims: list[ClaimResult]
    missing_required: list[str] = Field(
        description="Required reference facts (lines starting 'MUST:') that no claim covered.")


server = MCPServer(
    "grounded-or-not",
    instructions=(
        "Deterministic groundedness checker. Before sending an answer that is based on a policy or "
        "other document, check it with check_answer (texts) or check_answer_files (files under "
        f"{ROOT_ENV}), then fix or drop claims marked CONTRADICTS or UNSUPPORTED."
    ),
)
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False,
                            idempotent_hint=True, open_world_hint=False)


# ---- Input checks -----------------------------------------------------------
def _validate(name, text):
    if not text or not text.strip():
        raise ToolError(f"{name} is empty: pass the full text to check.")
    size = len(text.encode("utf-8"))
    if size > MAX_TEXT_BYTES:
        raise ToolError(f"{name} is {size:,} bytes; the limit is {MAX_TEXT_BYTES:,} bytes per text.")
    return text


def _root():
    raw = os.environ.get(ROOT_ENV, "").strip()
    if not raw:
        raise ToolError(f"{ROOT_ENV} is not set, so reading files is disabled. Set it to the folder "
                        "this server may read, or pass the texts to check_answer instead.")
    root = Path(raw).expanduser().resolve()
    if not root.is_dir():
        raise ToolError(f"{ROOT_ENV} ({root}) is not a folder.")
    return root


def _read(name, path):
    """Read a UTF-8 file, refusing anything that resolves outside GROUNDED_ROOT."""
    if not path or not path.strip() or "\x00" in path:
        raise ToolError(f"{name} is empty or invalid: pass a file path inside {ROOT_ENV}.")
    root = _root()
    try:
        target = (root / path).resolve()  # follows symlinks and "..", so they can't escape
        if not target.is_relative_to(root):
            raise ToolError(f"{name} {path!r} is outside {ROOT_ENV} ({root}); only files inside it can be read.")
        if not target.is_file():
            raise ToolError(f"{name} {path!r} is not a file inside {root}.")
        size = target.stat().st_size
        if size > MAX_TEXT_BYTES:
            raise ToolError(f"{name} {path!r} is {size:,} bytes; the limit is {MAX_TEXT_BYTES:,} bytes per file.")
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ToolError(f"{name} {path!r} is not UTF-8 text.") from None
    except OSError as exc:
        raise ToolError(f"{name} {path!r} could not be read: {exc.strerror or exc}.") from None


def _report(reference, answer):
    reference, answer = _validate("reference", reference), _validate("answer", answer)
    results = check(reference, answer)
    return CheckReport(overall=overall(results), claims=results,
                       missing_required=missing_facts(reference, results))


# ---- Tools ------------------------------------------------------------------
@server.tool(annotations=READ_ONLY)
def check_answer(
    reference: Annotated[str, Field(description="Full text of the policy or document the answer must rely on.")],
    answer: Annotated[str, Field(description="Full text of the answer to check.")],
) -> CheckReport:
    """Check which claims in an answer are supported by a reference document.

    Before sending an answer that is based on a policy or other document, check it here.
    Also use it when asked whether an answer is grounded in, or consistent with, a document.

    Each claim gets a verdict: SUPPORTED (the reference says it), PARTIAL (some of its words
    are not in the matching sentence), UNSUPPORTED (no reference sentence covers it), or
    CONTRADICTS (the matching sentence has a different number or the opposite negation).
    Fix or drop CONTRADICTS and UNSUPPORTED claims before sending. missing_required lists
    required facts (reference lines starting "MUST:") the answer left out.

    The check is lexical and deterministic: a correct paraphrase or synonym can come out
    UNSUPPORTED, so read evidence and reason before calling an answer wrong.
    Each text is limited to 200 KB.
    """
    return _report(reference, answer)


@server.tool(annotations=READ_ONLY)
def check_answer_files(
    reference_path: Annotated[str, Field(description=f"Reference file, relative to {ROOT_ENV}.")],
    answer_path: Annotated[str, Field(description=f"Answer file, relative to {ROOT_ENV}.")],
) -> CheckReport:
    """Same check as check_answer, reading the reference and the answer from local text files.

    Use it when the user points at files, e.g. "check examples/answer_unsupported.txt against
    the refund policy in examples/". Paths are relative to the folder in the GROUNDED_ROOT
    environment variable; anything outside that folder is refused. Files must be UTF-8 text
    of at most 200 KB each.
    """
    return _report(_read("reference_path", reference_path), _read("answer_path", answer_path))


def main():
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
