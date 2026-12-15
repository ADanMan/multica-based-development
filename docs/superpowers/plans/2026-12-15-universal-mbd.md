# Universal MBD Implementation Plan

> For agentic workers, use superpowers:executing-plans.

**Goal** — Run a plain-language request and preserve useful context across tools.
**Architecture** — Shared Python CLI and one workflow in two native instruction formats. Use Multica CLI and the configured project.

1. Add tests in tests/test_work.py for new, brief and note. Run python3.11 -m unittest tests.test_work and confirm the missing commands. Implement project checks and issue creation in mbd/multica.py, route requests through mbd/cli.py and format work notes in mbd/work.py. Reuse report read-back. Run the suite and commit.
2. Test the OpenCode command and plugin skill for matching instructions and all three routes in tests/test_plugins.py. Replace the report-only instructions and update install docs. Run the full suite. Commit.
3. Build and install in fresh environments. Execute an ordinary request without an ID, follow up from a fresh session and compare saved notes with actual results. Check the original report command. Review the branch.

## Review focus

Wrong project, ambiguous writes, implicit issue selection, sensitive text, false success, incomplete notes, repeated comments, compatibility with existing checkpoints.
