# Grounded or not

[![tests](https://github.com/Intersteller-AI/grounded-or-not/actions/workflows/tests.yml/badge.svg)](https://github.com/Intersteller-AI/grounded-or-not/actions/workflows/tests.yml)

Repository: https://github.com/Intersteller-AI/grounded-or-not

A small, deterministic checker for AI support answers. Give it a reference document (e.g. a refund
policy) and an AI-written answer. It splits the answer into claims and reports, for each claim, whether
the document supports it, along with the reference sentence it matched and the reason.

It uses only the Python standard library: no network calls, LLMs or models.

```text
#  | VERDICT     | CLAIM                        | EVIDENCE                     | REASON
---+-------------+------------------------------+------------------------------+-----------------------------
1  | CONTRADICTS | You can return items within  | Items can be returned within | number mismatch: claim says
   |             | 30 days of delivery          | 14 days of delivery.         | 30 day, evidence has 14 day
---+-------------+------------------------------+------------------------------+-----------------------------
2  | CONTRADICTS | Gift cards are refundable    | Digital products and gift    | negation mismatch: only the
   |             |                              | cards are non-refundable.    | evidence is negated
---+-------------+------------------------------+------------------------------+-----------------------------
3  | UNSUPPORTED | Every refund includes a 10%  | -                            | no reference sentence covers
   |             | loyalty bonus                |                              | this (best overlap 0.20)
---+-------------+------------------------------+------------------------------+-----------------------------

Overall: UNSUPPORTED  (CONTRADICTS: 2, UNSUPPORTED: 1)
Required facts the answer left out:
  - Items can be returned within 14 days of delivery.
  - Returned items must be unused and in their original packaging.
```

## How to run it

Requires Python 3.10 or newer; CI runs the tests on 3.10–3.14. pytest is the only dependency, and only the
tests need it.

```bash
git clone https://github.com/Intersteller-AI/grounded-or-not.git && cd grounded-or-not
python -m grounded examples/refund_policy.txt examples/answer_partial.txt          # table
python -m grounded examples/refund_policy.txt examples/answer_partial.txt --json   # JSON
pytest                                                                             # 15 tests (+18 with mcp)
```

As a library:

```python
from grounded import check, overall, missing_facts

results = check(reference_text, answer_text)  # [{claim, verdict, evidence, reason}, ...]
overall(results)                              # SUPPORTED / PARTIAL / UNSUPPORTED for the whole answer
missing_facts(reference_text, results)        # "MUST:" lines the answer never covered
```

The `examples/` folder holds a policy and four answers:

| File | Per-claim verdicts | Overall |
|---|---|---|
| `answer_supported.txt` | 4 × SUPPORTED | SUPPORTED |
| `answer_unsupported.txt` | 30 vs 14 days, "refundable" vs "non-refundable", an invented bonus | UNSUPPORTED |
| `answer_partial.txt` | 2 × SUPPORTED, 1 × PARTIAL (adds "or a cash refund") | PARTIAL |
| `answer_offtopic.txt` | warehouse and delivery talk, nothing matches | UNSUPPORTED |

## Use it from Claude

`grounded/mcp_server.py` is an MCP server (stdio) that lets Claude Code or Claude Desktop call the checker
as a tool. It wraps the same functions: no network or LLM calls, and no telemetry. It needs the optional
`mcp` extra; the core above stays dependency-free.

```bash
git clone https://github.com/Intersteller-AI/grounded-or-not.git && cd grounded-or-not
python -m venv .venv && .venv/bin/pip install -e ".[mcp]"        # Windows: .venv\Scripts\pip
# or without cloning: pip install "grounded-or-not[mcp] @ git+https://github.com/Intersteller-AI/grounded-or-not"
```

It provides two read-only tools, both returning `{overall, claims: [{claim, verdict, evidence, reason}],
missing_required}`:

- `check_answer(reference, answer)` checks two texts.
- `check_answer_files(reference_path, answer_path)` reads two files. Paths are relative to the folder in
  `GROUNDED_ROOT`, and anything outside that folder is refused. If `GROUNDED_ROOT` is unset, file access
  is off.

Empty input, and texts or files over 200 KB, come back as readable tool errors.

**Claude Code.** Run this from the repo folder; it uses absolute paths, so it works from anywhere after that:

```bash
claude mcp add grounded -e GROUNDED_ROOT="$(pwd)" -- "$(pwd)/.venv/bin/grounded-mcp"
claude mcp list        # should show: grounded: ... - ✔ Connected
```

On Windows, use `.venv\Scripts\grounded-mcp.exe` instead. `python -m grounded.mcp_server` also works as the
command.

**Claude Desktop.** Add this to `claude_desktop_config.json` and restart the app:

```json
{
  "mcpServers": {
    "grounded": {
      "command": "/absolute/path/to/grounded-or-not/.venv/bin/grounded-mcp",
      "args": [],
      "env": { "GROUNDED_ROOT": "/absolute/path/to/grounded-or-not" }
    }
  }
}
```

On Windows, escape the backslashes, e.g. `"C:\\path\\to\\grounded-or-not\\.venv\\Scripts\\grounded-mcp.exe"`.

**Example.** Ask Claude to *"check examples/answer_unsupported.txt against the refund policy in examples/"*. It
calls:

```json
{
  "name": "check_answer_files",
  "arguments": {
    "reference_path": "examples/refund_policy.txt",
    "answer_path": "examples/answer_unsupported.txt"
  }
}
```

and gets back this structured result:

```json
{
  "overall": "UNSUPPORTED",
  "claims": [
    {
      "claim": "You can return items within 30 days of delivery",
      "verdict": "CONTRADICTS",
      "evidence": "Items can be returned within 14 days of delivery.",
      "reason": "number mismatch: claim says 30 day, evidence has 14 day"
    },
    {
      "claim": "Gift cards are refundable",
      "verdict": "CONTRADICTS",
      "evidence": "Digital products and gift cards are non-refundable.",
      "reason": "negation mismatch: only the evidence is negated"
    },
    {
      "claim": "Every refund includes a 10% loyalty bonus",
      "verdict": "UNSUPPORTED",
      "evidence": null,
      "reason": "no reference sentence covers this (best overlap 0.20)"
    }
  ],
  "missing_required": [
    "Items can be returned within 14 days of delivery.",
    "Returned items must be unused and in their original packaging."
  ]
}
```

## How the verdict logic works

1. **Split:** the answer is split into sentences, then on `;`. It is split on `and` only when both sides
   have at least 3 content words, so "digital products and gift cards" stays one claim.
2. **Normalize:** text is lowercased and punctuation removed. Stopwords are dropped, but negation words
   are kept. Suffixes are stripped lightly, `non-refundable` becomes `non refundable`, and `can't` becomes
   `can not`.
3. **Match:** the evidence is the reference sentence that contains the largest share of the claim's
   content words ("coverage"). Jaccard similarity breaks ties.
4. **Hard checks override the overlap score.** Every number+unit in the claim (`14 day`, `$25`, `10%`;
   number words are converted to digits) must appear in the evidence. The claim and evidence must also
   agree on negation. If a check fails against a sentence with its own conflicting value, the verdict is
   **CONTRADICTS**. If the evidence just has no number, it is **UNSUPPORTED**.
5. **Threshold:** coverage of at least `SUPPORTED_MIN` (0.75) gives **SUPPORTED**. Coverage of at least
   `PARTIAL_MIN` (0.40) gives **PARTIAL**, and the reason lists the missing words. Anything lower is
   **UNSUPPORTED**, with evidence `null`.
6. **Required facts:** reference lines starting with `MUST:` are required facts. Any that no
   SUPPORTED or PARTIAL claim used as evidence are reported as left out.

All thresholds are named constants at the top of `grounded/core.py`.

## Where it gets it wrong

These are real outputs from the current code against `examples/refund_policy.txt`:

- **Paraphrases and synonyms.** "You'll get your money back on the card you paid with" →
  UNSUPPORTED (overlap 0.17), although the policy says exactly this. "Two weeks" vs "14 days" →
  UNSUPPORTED, because units aren't converted.
- **Shared words, different meaning.** "We offer free return shipping on every order" → PARTIAL
  against the *receipt* sentence, because "return", "order" and "every" overlap. In fact the policy says
  customers pay return shipping, so this should be a contradiction.
- **Negation is a bag-of-words flag.** "Gift cards cannot be refunded" → PARTIAL, not SUPPORTED,
  because `refunded` and `refundable` stem differently. "You can swap it for the same product" →
  CONTRADICTS, because the evidence contains "at **no** cost", an unrelated negation.
- **Restrictive words are stopwords.** "Sale items can be returned for store credit" → SUPPORTED,
  dropping the policy's "*only*". The same happens with "all", "every" and "any".
- **Multi-sentence reasoning.** Each claim is matched to a single sentence. A claim that needs two policy
  sentences together (e.g. "damaged sale items get a free exchange") can't be fully supported.
- **Bad splits.** "If your item arrived damaged, return shipping is free and you can swap it" splits
  into a claim that has lost its condition ("you can swap it for the same product"). Splitting
  on `and` also misfires on lists of long noun phrases.
- **Threshold sensitivity.** One extra or missing content word in a short claim can move it across 0.75 or
  0.40. "Free return shipping" lands exactly on 0.40. Coverage also favours short claims, which are
  easy to cover.

## What I'd change with more time

I would put an NLI (entailment/contradiction) or embedding model behind the same `check()` interface.
Overlap would still pick the candidate sentences and the number and negation checks would stay as cheap
guards, but a model would make the final call. I'd turn the examples plus the failure cases above into a
small labelled set (claim, gold verdict) and report accuracy for both backends. Thresholds would then be
tuned on that set, not by eye.

## License

MIT. See [LICENSE](LICENSE).
