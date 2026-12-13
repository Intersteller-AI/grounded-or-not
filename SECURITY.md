# Security

## What this project can access

- **The core checker and the CLI** only read the two files you name on the command line. They make no
  network calls and write nothing.
- **The MCP server** (`grounded-mcp`) talks to its client over stdio only. It opens no network port and
  makes no network or LLM calls. Its `check_answer_files` tool can read files inside the folder in
  `GROUNDED_ROOT` and nothing else:
  - paths are resolved first, following `..` and symlinks, and refused if they end up outside that folder
  - with `GROUNDED_ROOT` unset, file reading is turned off
  - each file is limited to 200 KB of UTF-8 text

Set `GROUNDED_ROOT` to the narrowest folder that holds your reference documents. Don't point it at your
home folder or the root of a drive. Any file in that folder can be read by the model through the tool.

## Supported versions

Security fixes go into the latest release on the `master` branch.

## Reporting a vulnerability

Please don't open a public issue for a security problem. Report it privately through GitHub: open the
repository's **Security** tab and choose **Report a vulnerability**. A way to read files outside
`GROUNDED_ROOT` is an example of something to report.

Include the version or commit, the steps to reproduce, and what an attacker could do. You'll get a reply
acknowledging the report, and a fix or an explanation will follow.
