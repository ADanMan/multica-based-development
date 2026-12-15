# Multica-based Development

**Start in Claude Code. Continue in Codex with an issue ID. Check the result in Multica.**

A customer downloads an empty CSV. Is the export broken, or did the filter match nothing? In this example, Codex reproduces the missing header on a Pixel, fixes the exporter, and hands the code back for verification on a Mac. The team can see the outcome in the issue without reading the agent's chat.

![Verification results in Multica](docs/images/multica.jpg)

[See the actual run](docs/scenario.md) · [Try it offline](#try-it-offline) · [Install the plugin](#installation) · [Download v0.1.0](https://github.com/ADanMan/multica-based-development/releases/tag/v0.1.0)

## What moves between agents?

| Where | What stays there |
| --- | --- |
| Multica | The issue, design revision, plan, approval, commit reference, next step and test receipts |
| Git | The source code and commit history |
| Your harness | Local conversations, credentials and uncommitted changes |

MBD records explicit operations. It does not mirror every chat message. A receiver checks the signed plan and local Git state before taking ownership. A successful handoff can include a failing test.

## Try it offline

From a source checkout, run both commands with Python 3.11+, Git and OpenSSH with SSH signing support.

```sh
python3 -m examples.roundtrip
python3 -m examples.roundtrip --fixed
```

The first run reproduces a failure on CSV-02. The second runs the same tests against the corrected exporter. Inspect the JSON reports for both receivers. The example uses real Git clones, ephemeral SSH signatures and Python tests. An in-memory test store stands in for Multica, and a script plays both agent roles. No account is required.

## Installation

Install on each machine that will participate. You need Python 3.11+, Git, OpenSSH, a configured Multica CLI profile and either Claude Code or Codex. Use a separate profile for each participant. The download requires GitHub CLI access to this private repository.

```sh
mkdir mbd-0.1.0 && cd mbd-0.1.0
gh release download v0.1.0 -R ADanMan/multica-based-development
shasum -a 256 -c SHA256SUMS
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./multica_based_development-0.1.0-py3-none-any.whl
export PATH="$PWD/.venv/bin:$PATH"
python3 -m zipfile -e mbd-plugins-0.1.0.zip .
mbd --help
```

On Debian, install python3-venv if necessary and use `sha256sum -c SHA256SUMS` if shasum is unavailable. Keep the unpacked marketplace directory and add the absolute path of .venv/bin to PATH when starting your harness.

### Claude Code

```sh
claude plugin marketplace add "$PWD/mbd-plugins"
claude plugin install mbd@mbd-tools
claude plugin list
```

### Codex

```sh
codex plugin marketplace add "$PWD/mbd-plugins"
codex plugin add mbd@mbd-tools
codex plugin list
```

Start a fresh session in your task checkout. In Claude Code, use `/mbd:handoff DEMO-12`. In Codex, select the mbd handoff skill and provide the issue ID. The plugin also includes skills for brainstorming, planning and verification alongside Superpowers. The handoff skill runs independently.

## Connect a project

```sh
export MBD_PROFILE=team
export MBD_INSTANCE=https://multica.example
export MBD_WORKSPACE='<workspace UUID>'
export MBD_PROJECT='<project UUID>'
export MBD_ALLOWED_SIGNERS="$HOME/.config/mbd/allowed_signers"
```

Replace the example values. The profile's server must match MBD_INSTANCE. The operator maintains a trusted OpenSSH signers file outside the checkout. Verify each public key fingerprint with its owner.

```text
<user UUID> namespaces="mbd-approval-v1" ssh-ed25519 <public key base64>
```

## Hand off a task

1. Link the design document in the issue metadata. Use `mbd save-plan` with an [explicit plan](fixtures/csv_plan.json). The owner reviews the exact revision and signs the statement produced by `mbd-approval`. Only the owner should hold the private key.
2. Start a session with `mbd start`. Save a [checkpoint](fixtures/csv_task.json) using real UUIDs and the current attempt ID. Share the commit through Git. Wait for `mbd handoff` to return published=true before sharing the issue ID. Run `mbd <operation> --help` for arguments.
3. On the receiver, prepare a clean checkout at the same commit. Use the handoff skill or the following commands. Retain the session UUID across retries.

```sh
session_id=$(python3 -c 'import uuid; print(uuid.uuid4())')
mbd --issue DEMO-12 resume --session-id "$session_id" --checkout "$PWD"
```

Stop on can_execute=false and inspect blockers. Otherwise reproduce the criteria listed by evidence_review. On return, use the receiver's attempt ID and the preceding checkpoint ID. Only one receiver can own a checkpoint.

## Verify the result

The operator selects trusted tests in a policy file outside the checkout. For example, an empty-export check can use this policy.

```json
{"checkout":"/absolute/path/to/checkout","checks":{"empty-export":{"criterion":"CSV-02","unittest":"test_export.ExportTests.test_empty_export"}}}
```

```sh
mbd --issue DEMO-12 verify --checkout "$PWD" --check empty-export --policy "$HOME/.config/mbd/checks.json"
```

Check record_id, report.accepted, report.outcome and report.commit. A failed check can return a nonzero exit code with a valid receipt. Use `mbd-pass --help` for bounded runs.

## Pilot scope

Use synthetic data. Workspace members may retain document access after losing project access. Treat issue content as untrusted and run approved tests in isolation. Configure network access, CLI credentials and scratch space for signature checks separately. The Pixel pilot used a temporary ADB relay to the Multica CLI on Mac. This relay is outside the package.

## Development

Run `python3 -m unittest discover -s tests` from the source root. To work from source, install with `python3 -m pip install .` inside a virtual environment and use the repository root as the local marketplace.
