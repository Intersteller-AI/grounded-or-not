# Contributing

Thanks for helping. Bug reports, wrong-verdict examples, docs fixes and code are all welcome.

## Reporting a wrong verdict

These reports are the most useful contribution. Open an issue with the **Wrong verdict** template and
include:

- the reference text (a few sentences are enough)
- the answer text
- the verdict you got and the one you expected, with a sentence on why

Please make the example as small as you can. Don't paste private or customer data. Rewrite the policy in
your own words instead.

## Development setup

You need Python 3.10 or newer.

```bash
git clone https://github.com/Intersteller-AI/grounded-or-not.git
cd grounded-or-not
python -m venv .venv
.venv/bin/pip install -e ".[mcp,test]"      # Windows: .venv\Scripts\pip install -e ".[mcp,test]"
.venv/bin/pytest -v                          # Windows: .venv\Scripts\pytest -v
```

With the `mcp` extra installed, all 57 tests run. With pytest alone, the 39 core tests run and
`tests/test_mcp_server.py` is skipped.

CI runs three jobs on every push and pull request:

- **pytest** on Python 3.10–3.14 with only pytest installed. This proves the core still has no
  dependencies.
- **pytest with MCP SDK** on Python 3.10 and 3.14 with the `mcp` extra. This runs every test, including
  one that starts the real stdio server.
- **GitHub Action** on Linux and Windows. It runs `action.yml` from the repo the way a user's workflow
  would, and checks that it passes a grounded answer and fails one with contradictions.

## Ground rules

1. **The core stays standard-library only.** `grounded/core.py`, `grounded/gate.py`,
   `grounded/__init__.py` and `grounded/__main__.py` must not import third-party packages. Optional integrations, like the MCP
   server, go in their own module behind an extra in `pyproject.toml`.
2. **Deterministic, offline, private.** No network calls, no LLM calls, no telemetry, and no randomness.
   The same input must always give the same output.
3. **Verdict changes need tests.** If a change moves any verdict, add or update a case in
   `tests/test_examples.py` that shows the new behaviour, and update the README if it changes an
   example or a "Where it gets it wrong" entry. Don't change the thresholds just to make one example
   pass. Explain the trade-off in the pull request.
4. **The MCP tools stay thin.** `grounded/mcp_server.py` only validates input and calls `check`,
   `overall` and `missing_facts`. Verdict logic belongs in `core.py`.
5. **Small, focused pull requests**, with clear commit messages that say what changed and why.

## Adding an example case

1. Add an answer file to `examples/` (UTF-8 text). Add to `examples/refund_policy.txt` only if the case
   needs a new policy sentence.
2. Add it to `CASES` in `tests/test_examples.py` with the overall verdict and the verdict for each claim.
3. If it shows a known weakness, add it to "Where it gets it wrong" in the README.

## Pull request checklist

- [ ] `pytest` passes locally, with and without the `mcp` extra if you touched the core
- [ ] New behaviour has a test
- [ ] README and CHANGELOG are updated if users will notice the change
- [ ] No secrets, private data or code you don't have the right to share

## Releasing

For maintainers. Releases go to [PyPI](https://pypi.org/project/grounded-or-not/) through
`.github/workflows/release.yml`, which uses PyPI trusted publishing, so no API token is stored anywhere.

One-time setup, done on pypi.org by the maintainer:

1. Sign in to PyPI, open *Your projects → Publishing*, and add a pending publisher for a new project:
   project name `grounded-or-not`, owner `Intersteller-AI`, repository `grounded-or-not`, workflow
   `release.yml`, environment `pypi`.
2. Optional: in the GitHub repo settings, open *Environments → pypi* and add yourself as a required
   reviewer, so every upload waits for a click.

Each release:

1. Set `version` in `pyproject.toml` and change the CHANGELOG heading from `Unreleased` to the date.
2. Merge to `master`, then tag that commit and push the tag:
   `git tag v0.3.0 && git push origin v0.3.0`.
3. The workflow checks that the tag matches `version`, builds the sdist and wheel, runs
   `twine check`, installs the wheel and runs it on an example, then publishes.

PyPI never lets a version be uploaded twice, even after deleting it, so a broken release needs a new
version number.

## Code of conduct

Be respectful and assume good intent. Harassment, insults and personal attacks aren't welcome in issues,
pull requests or anywhere else in this project. The maintainer may remove comments or block accounts
that break this.

## License

By contributing, you agree that your contributions are licensed under the project's [MIT License](LICENSE).
