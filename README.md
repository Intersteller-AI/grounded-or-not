# Grounded or not

[![tests](https://github.com/Intersteller-AI/grounded-or-not/actions/workflows/tests.yml/badge.svg)](https://github.com/Intersteller-AI/grounded-or-not/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/grounded-or-not.svg)](https://pypi.org/project/grounded-or-not/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/Intersteller-AI/grounded-or-not/blob/master/LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)

**Check whether an AI answer actually says what your policy says.**

A support assistant answers customers from a policy document, and sometimes it adds things the policy
never says. Grounded or not splits the answer into claims and tells you, for each one, whether the
document supports it, which sentence it matched, and why.

- **Deterministic.** The same input always gives the same verdict. No LLM, no model, no network calls.
- **No dependencies.** The core is the Python standard library only.
- **Fails the build when it should.** `--fail-on CONTRADICTS` gives exit code 1, so you can run it in CI
  over a folder or a JSONL file of answers, or use the [GitHub Action](#use-it-in-ci).
- **Four ways to use it:** a command-line tool, a Python function (with a pytest helper), a GitHub Action,
  and an MCP server so Claude can call it as a tool.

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

## Contents

- [Quick start](#quick-start)
- [Use it from the command line](#use-it-from-the-command-line)
- [Use it from Python](#use-it-from-python)
- [Use it in CI](#use-it-in-ci)
- [Use it from Claude (MCP server)](#use-it-from-claude-mcp-server)
- [Writing your reference document](#writing-your-reference-document)
- [What the verdicts mean](#what-the-verdicts-mean)
- [How it works](#how-it-works)
- [Where it gets it wrong](#where-it-gets-it-wrong)
- [What I'd change with more time](#what-id-change-with-more-time)
- [Contributing](#contributing) · [License](#license)

## Quick start

You need Python 3.10 or newer. The package has no dependencies.

With [uv](https://docs.astral.sh/uv/), run it without installing anything:

```bash
uvx grounded-or-not policy.txt answer.txt
```

Or install it with pip, which gives you the `grounded` command:

```bash
pip install grounded-or-not
grounded policy.txt answer.txt
```

To try it on the examples in this repo:

```bash
git clone https://github.com/Intersteller-AI/grounded-or-not.git
cd grounded-or-not
python -m grounded examples/refund_policy.txt examples/answer_unsupported.txt
```

That prints the table above. To run the tests, install pytest and run it from the repo folder:

```bash
pip install pytest
pytest            # 39 tests; the MCP tests are skipped unless the mcp extra is installed
```

## Use it from the command line

```bash
python -m grounded REFERENCE_FILE ANSWER [ANSWER ...] [--json] [--fail-on LIST]
```

After `pip install grounded-or-not`, the `grounded` command (or `grounded-or-not`) does the same thing.

| Argument | Meaning |
|---|---|
| `REFERENCE_FILE` | The policy or document the answer should rely on (UTF-8 text). |
| `ANSWER` | What to check: an answer text file, a folder (every `.txt` file directly inside it), or a `.jsonl` file. You can give several. |
| `--json` | Print JSON instead of the table, for scripts and pipelines. |
| `--fail-on LIST` | Exit with code 1 if any answer has one of these: `CONTRADICTS`, `UNSUPPORTED`, `PARTIAL`, `MISSING` (a required fact left out). Comma-separated, any case. |

The table wraps to fit your terminal width. It ends with an overall verdict and any [required facts](#writing-your-reference-document)
the answer left out. With `--json` you get the same information:

```json
{
  "overall": "UNSUPPORTED",
  "claims": [
    {
      "claim": "Gift cards are refundable",
      "verdict": "CONTRADICTS",
      "evidence": "Digital products and gift cards are non-refundable.",
      "reason": "negation mismatch: only the evidence is negated"
    }
  ],
  "missing_required": ["Items can be returned within 14 days of delivery."]
}
```

(Shortened; the real output lists every claim.)

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Every answer passed `--fail-on`, or you didn't pass `--fail-on`. |
| `1` | At least one answer has a problem that `--fail-on` lists. |
| `2` | Bad arguments, or a file that can't be read. |

Without `--fail-on` the command always exits with 0, as it did before 0.3.0. With it, the output ends
with a line like `Result: FAIL (--fail-on CONTRADICTS: 2 problems)`, and `--json` adds a `gate` block:
`{"fail_on": [...], "passed": false, "problems": [...]}`.

### Checking many answers at once

Give several files, a folder, or a JSONL file, and you get one line per answer plus the problems under
each one:

```bash
python -m grounded examples/refund_policy.txt examples/ --fail-on CONTRADICTS,UNSUPPORTED,MISSING
```

```text
FAIL  examples/answer_offtopic.txt     UNSUPPORTED  (UNSUPPORTED: 2, MISSING: 2)
        UNSUPPORTED: Our warehouse ships orders from Ohio [no reference sentence covers this (best overlap 0.25)]
        ...
FAIL  examples/answer_partial.txt      PARTIAL      (SUPPORTED: 2, PARTIAL: 1, MISSING: 1)
        MISSING: Returned items must be unused and in their original packaging.
pass  examples/answer_supported.txt    SUPPORTED    (SUPPORTED: 4)
FAIL  examples/answer_unsupported.txt  UNSUPPORTED  (CONTRADICTS: 2, UNSUPPORTED: 1, MISSING: 2)
        CONTRADICTS: You can return items within 30 days of delivery [number mismatch: claim says 30 day, evidence has 14 day]
        ...

Checked 4 answers: UNSUPPORTED: 2, PARTIAL: 1, SUPPORTED: 1
Result: FAIL (--fail-on CONTRADICTS,UNSUPPORTED,MISSING: 3 of 4 answers failed)
```

A folder skips the reference file if it sits in the same folder. In a JSONL file, each line is one
answer, for example exported chat transcripts:

```json
{"id": "ticket-1042", "answer": "You can return it within 30 days."}
{"id": "ticket-1043", "answer": "Gift cards are non-refundable."}
```

`id` is optional; without it the answer is named `file.jsonl:LINE`. With `--json`, batch output is
`{"answers": [{"id", "overall", "claims", "missing_required", "gate"}], "summary": {...}}`.

## Use it from Python

```python
from grounded import check, overall, missing_facts

policy = open("examples/refund_policy.txt", encoding="utf-8").read()
answer = "You can return items within 30 days of delivery. Gift cards are refundable."

results = check(policy, answer)   # one dict per claim: {claim, verdict, evidence, reason}
overall(results)                  # "UNSUPPORTED"
missing_facts(policy, results)    # required ("MUST:") facts the answer didn't cover

for r in results:
    print(r["verdict"], "-", r["claim"], "-", r["reason"])
```

`check` returns a list of plain dicts, so you can log them, store them, or turn them into JSON directly.

### In tests

`assert_grounded` raises `AssertionError` that lists every problem, so a bot's answers can live in your
test suite:

```python
from grounded import assert_grounded

def test_refund_answer_matches_policy():
    answer = my_bot.reply("Can I return a gift card?")      # your bot
    assert_grounded(policy, answer)                          # fails on CONTRADICTS, UNSUPPORTED, MISSING
    assert_grounded(policy, answer, fail_on="CONTRADICTS")   # or only on contradictions
```

On a pass it returns the same report as the CLI's `--json`.

## Use it in CI

The repo is also a GitHub Action. It installs nothing beyond Python, prints the report in the job log
and the job summary, and fails the step when an answer has a problem listed in `fail-on`.

```yaml
# .github/workflows/policy-check.yml
name: policy check
on: [pull_request]
jobs:
  grounded:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: Intersteller-AI/grounded-or-not@master   # pin a release tag or commit SHA
        with:
          reference: policies/refunds.txt
          answers: |
            tests/bot-answers/
            exports/transcripts.jsonl
          fail-on: CONTRADICTS,UNSUPPORTED,MISSING
```

| Input | Default | Meaning |
|---|---|---|
| `reference` | required | The policy file. |
| `answers` | required | Answer files, folders or `.jsonl` files, one per line. |
| `fail-on` | `CONTRADICTS,UNSUPPORTED,MISSING` | What fails the step. Add `PARTIAL` to be stricter. |
| `python-version` | `3.12` | Python used to run the checker. |

Without the action, any CI system can run the CLI directly, since `--fail-on` sets the exit code:

```bash
python -m grounded policies/refunds.txt tests/bot-answers/ --fail-on CONTRADICTS,UNSUPPORTED
```

## Use it from Claude (MCP server)

The repo includes an [MCP](https://modelcontextprotocol.io) server, so Claude Code or Claude Desktop can
call the checker as a tool. You can then ask Claude something like *"check this answer against the refund
policy"*, or have it check its own drafts before showing them to you. The server runs locally over stdio
and makes no network or LLM calls.

### 1. Install with the `mcp` extra

The MCP server needs the official MCP Python SDK. The core checker doesn't, so it is an optional extra.

```bash
pip install "grounded-or-not[mcp]"
```

With uv you can skip this step: the `uvx` command under [Register it](#3-register-it) installs it on first
run. To install from a clone instead, so you can edit the code:

macOS / Linux:

```bash
cd grounded-or-not
python -m venv .venv
.venv/bin/pip install -e ".[mcp]"
```

Windows (PowerShell):

```powershell
cd grounded-or-not
python -m venv .venv
.venv\Scripts\pip install -e ".[mcp]"
```

This installs a `grounded-mcp` command. `python -m grounded.mcp_server` starts the same server.

### 2. Choose which folder it may read

The file-reading tool can only open files inside one folder, set by the `GROUNDED_ROOT` environment
variable. Paths outside it, including `..` tricks and symlinks, are refused. If `GROUNDED_ROOT` is not
set, file reading is off and only the text tool works. Point it at the folder that holds your policies,
or at the repo folder to try the examples.

### 3. Register it

**Claude Code with uv.** No install step, and it works from any folder. Set `GROUNDED_ROOT` to your
policies folder:

```bash
claude mcp add grounded -e GROUNDED_ROOT=/path/to/policies -- uvx --from "grounded-or-not[mcp]" grounded-mcp
```

**Claude Code from a clone.** Run this in the repo folder:

```bash
# macOS / Linux
claude mcp add grounded -e GROUNDED_ROOT="$(pwd)" -- "$(pwd)/.venv/bin/grounded-mcp"
```

```powershell
# Windows (PowerShell)
claude mcp add grounded -e GROUNDED_ROOT="$PWD" -- "$PWD\.venv\Scripts\grounded-mcp.exe"
```

Then check that it connected:

```bash
claude mcp list        # should show: grounded: ... - ✔ Connected
```

By default the server is only available in the folder where you ran the command. Add `-s user` to make it
available in every project. Start a new Claude Code session after adding it.

**Claude Desktop.** Open the config file from *Settings → Developer → Edit Config*. It lives at
`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS and
`%APPDATA%\Claude\claude_desktop_config.json` on Windows. Add this, then restart the app:

```json
{
  "mcpServers": {
    "grounded": {
      "command": "/absolute/path/to/grounded-or-not/.venv/bin/grounded-mcp",
      "args": [],
      "env": { "GROUNDED_ROOT": "/absolute/path/to/your/policies" }
    }
  }
}
```

On Windows, use the `.exe` path and escape the backslashes, for example
`"C:\\Users\\you\\grounded-or-not\\.venv\\Scripts\\grounded-mcp.exe"`.

### 4. Ask Claude

Ask in plain words, and Claude picks the tool:

- *"Check examples/answer_unsupported.txt against the refund policy in examples/"*
- *"Is this answer grounded in this policy? Policy: … Answer: …"*
- *"Using examples/refund_policy.txt, draft a reply about gift card refunds and check it before showing me."*

### Tools

Both tools are read-only and return the same result:
`{overall, claims: [{claim, verdict, evidence, reason}], missing_required}`.

| Tool | Arguments | Use it for |
|---|---|---|
| `check_answer` | `reference`, `answer` (text) | Text you paste, or a draft Claude just wrote. |
| `check_answer_files` | `reference_path`, `answer_path` | Files, with paths relative to `GROUNDED_ROOT`. |

Limits: empty input is rejected, and each text or file can be at most 200 KB. Problems come back as a
readable tool error, for example `answer is empty: pass the full text to check.`, not a crash.

A tool call and its result:

```json
{
  "name": "check_answer_files",
  "arguments": {
    "reference_path": "examples/refund_policy.txt",
    "answer_path": "examples/answer_unsupported.txt"
  }
}
```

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

## Writing your reference document

The reference is plain UTF-8 text. The checker compares each claim with one reference sentence at a time,
so the way you write the policy affects the results.

- **One fact per sentence.** Sentences are split at `.`, `!` or `?` followed by a space, and at line
  breaks. A fact spread over two sentences can't be fully matched.
- **Mark required facts with `MUST:`.** A line that starts with `MUST:` holds a fact every answer should
  include. Any that an answer leaves out are listed under "required facts the answer left out".
- **Comments start with `#`.** Lines starting with `#` are ignored.
- **Write numbers with their unit**, e.g. `14 days`, `$25`, `10%`. The number check compares number and
  unit together. It converts number words ("fourteen" → 14) but not units ("two weeks" is not "14 days").

```text
# Example Store refund policy
MUST: Items can be returned within 14 days of delivery.
Digital products and gift cards are non-refundable.
Sale items can only be returned for store credit.
```

See [examples/refund_policy.txt](https://github.com/Intersteller-AI/grounded-or-not/blob/master/examples/refund_policy.txt) for a complete example.

## What the verdicts mean

| Verdict | Meaning | What to do |
|---|---|---|
| **SUPPORTED** | A reference sentence covers at least 75% of the claim's words, and the numbers and negation agree. | Nothing. |
| **PARTIAL** | A sentence covers between 40% and 75% of the claim's words. The `reason` lists the words that are missing. | Check the missing words: they are often an added detail. |
| **UNSUPPORTED** | No sentence covers 40% of the claim, or the claim adds a number the matching sentence doesn't have. | Remove the claim, or add the fact to the policy. |
| **CONTRADICTS** | The matching sentence has a different number, or the opposite negation ("refundable" vs "non-refundable"). | Fix the claim: it states something the policy says differently. |

The **overall** verdict is SUPPORTED if every claim is supported, UNSUPPORTED if no claim is supported or
partial, and PARTIAL otherwise.

## How it works

1. **Split.** The answer is split into sentences, then on `;`. It is split on `and` only when both sides
   have at least 3 content words, so "digital products and gift cards" stays one claim.
2. **Normalize.** Text is lowercased and punctuation removed. Stopwords are dropped, but negation words
   are kept. Suffixes are stripped lightly, `non-refundable` becomes `non refundable`, and `can't` becomes
   `can not`.
3. **Match.** The evidence is the reference sentence that contains the largest share of the claim's
   content words ("coverage"). Jaccard similarity breaks ties.
4. **Hard checks override the overlap score.** Every number+unit in the claim (`14 day`, `$25`, `10%`;
   number words are converted to digits) must appear in the evidence. The claim and evidence must also
   agree on negation. If a check fails against a sentence with its own conflicting value, the verdict is
   **CONTRADICTS**. If the evidence just has no number, it is **UNSUPPORTED**.
5. **Threshold.** Coverage of at least `SUPPORTED_MIN` gives **SUPPORTED**, at least `PARTIAL_MIN` gives
   **PARTIAL**, and anything lower is **UNSUPPORTED** with evidence `null`.
6. **Required facts.** `MUST:` lines that no SUPPORTED or PARTIAL claim used as evidence are reported as
   left out.

### Tuning

All the knobs are named constants at the top of [grounded/core.py](https://github.com/Intersteller-AI/grounded-or-not/blob/master/grounded/core.py):

| Constant | Default | Effect |
|---|---|---|
| `SUPPORTED_MIN` | `0.75` | Coverage needed for SUPPORTED. Raise it to be stricter. |
| `PARTIAL_MIN` | `0.40` | Below this, a sentence doesn't count as evidence at all. |
| `MIN_SPLIT_WORDS` | `3` | Content words needed on each side of "and" before it splits a claim. |
| `MIN_STEM_LEN` | `3` | Stemming never shortens a word below this many letters. |
| `KEY_PREFIX` | `"MUST:"` | Prefix that marks a required fact in the reference. |

The MCP server's limits are in [grounded/mcp_server.py](https://github.com/Intersteller-AI/grounded-or-not/blob/master/grounded/mcp_server.py): `MAX_TEXT_BYTES`
(200,000) and `ROOT_ENV` (`GROUNDED_ROOT`).

### Examples

The `examples/` folder holds a policy and four answers. The tests assert these exact verdicts.

| File | Per-claim verdicts | Overall |
|---|---|---|
| `answer_supported.txt` | 4 × SUPPORTED | SUPPORTED |
| `answer_unsupported.txt` | 30 vs 14 days, "refundable" vs "non-refundable", an invented bonus | UNSUPPORTED |
| `answer_partial.txt` | 2 × SUPPORTED, 1 × PARTIAL (adds "or a cash refund") | PARTIAL |
| `answer_offtopic.txt` | warehouse and delivery talk, nothing matches | UNSUPPORTED |

## Where it gets it wrong

The checker compares words, not meaning. These are real outputs from the current code against
`examples/refund_policy.txt`:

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

So treat UNSUPPORTED as "the policy doesn't say this in these words" rather than "this is false", and read
the `evidence` and `reason` before acting on it.

## What I'd change with more time

I would put an NLI (entailment/contradiction) or embedding model behind the same `check()` interface.
Overlap would still pick the candidate sentences and the number and negation checks would stay as cheap
guards, but a model would make the final call. I'd turn the examples plus the failure cases above into a
small labelled set (claim, gold verdict) and report accuracy for both backends. Thresholds would then be
tuned on that set, not by eye.

## Contributing

Contributions are welcome, especially wrong-verdict reports with a reference and an answer that show the
problem. See [CONTRIBUTING.md](https://github.com/Intersteller-AI/grounded-or-not/blob/master/CONTRIBUTING.md) for setup, tests and guidelines,
[SECURITY.md](https://github.com/Intersteller-AI/grounded-or-not/blob/master/SECURITY.md) for reporting vulnerabilities, and [CHANGELOG.md](https://github.com/Intersteller-AI/grounded-or-not/blob/master/CHANGELOG.md) for what changed.

## License

MIT. See [LICENSE](https://github.com/Intersteller-AI/grounded-or-not/blob/master/LICENSE).
