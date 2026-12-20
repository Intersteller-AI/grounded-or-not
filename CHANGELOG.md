# Changelog

All notable changes to this project are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-12-21

### Added

- `--fail-on` for the CLI: exit with code 1 when any answer has a CONTRADICTS, UNSUPPORTED or PARTIAL
  claim, or leaves out a required fact (MISSING). Bad arguments and unreadable files exit with code 2.
- Batch mode: check several answer files, a folder of `.txt` files, or a `.jsonl` file of answers in one
  run, with a one-line-per-answer report and a JSON summary.
- `assert_grounded(reference, answer, fail_on=...)` for pytest and other test runners.
- A GitHub Action (`action.yml`) that runs the check and writes the report to the job summary, plus a CI
  job that tests it on Linux and Windows.
- `grounded` and `grounded-or-not` console commands, installed with the package, so
  `uvx grounded-or-not POLICY ANSWER` runs it without a manual install.
- A release workflow that publishes to PyPI with trusted publishing when a `v*` tag is pushed.

### Changed

- Missing files now give a short error with exit code 2 instead of a Python traceback.

## [0.2.0] - 2026-12-14

### Added

- MCP server (`grounded/mcp_server.py`, `grounded-mcp` command) with two read-only tools,
  `check_answer` and `check_answer_files`, so Claude Code and Claude Desktop can call the checker.
- `GROUNDED_ROOT` limits which folder `check_answer_files` may read. Empty input and texts over 200 KB
  return a readable error.
- `pyproject.toml`, so the project can be installed with pip, with an optional `mcp` extra. The core
  still has no dependencies.
- A CI job that runs every test with the MCP SDK installed.
- CONTRIBUTING, SECURITY, issue and pull request templates.

### Changed

- The README was reorganised as user documentation: quick start, CLI, Python, Claude, how to write a
  reference document, and what each verdict means.
- Python 3.10 or newer is required. CI tests 3.10–3.14.

## [0.1.0] - 2026-12-08

### Added

- `check(reference, answer)`: splits an answer into claims and gives each one SUPPORTED, PARTIAL,
  UNSUPPORTED or CONTRADICTS, with the evidence sentence and a reason. It uses token overlap plus number
  and negation checks.
- `overall()` and `missing_facts()` for whole-answer verdicts and required (`MUST:`) facts.
- Command-line tool, `python -m grounded REFERENCE ANSWER [--json]`.
- Four example answers with tests, and a README section on known failure cases.

[0.3.0]: https://github.com/Intersteller-AI/grounded-or-not/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/Intersteller-AI/grounded-or-not/compare/a70f7ac...v0.2.0
[0.1.0]: https://github.com/Intersteller-AI/grounded-or-not/commit/a70f7ac
