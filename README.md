# Approval-Gated Agent Harness

[![checks](https://github.com/mharisjaved/approval-gated-agent-harness/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/mharisjaved/approval-gated-agent-harness/actions/workflows/checks.yml)

A sequence of Python projects that test one idea:

> The model proposes. The harness decides.

A language model may suggest an action, such as posting a comment on GitHub. Whether
it happens is decided outside the model, by deterministic code: who is asking, what
policy allows, whether a person approved this exact action, whether it already ran,
and what is written to the audit record.

Each project starts from the one before it and adds one layer of control. Each
folder is a self-contained snapshot with its own `pyproject.toml`, tests and
documents.

## The projects

| # | Project | What it adds | State |
| ---: | --- | --- | --- |
| 0 | [Identity-aware agent harness](projects/00-identity-aware-agent-harness) | Server-derived identity, role and scope policy, task lifecycle, approval gate, audit trail, checkpoint and resume (LangGraph) | Complete |
| 1 | [LLM-proposed skill runner](projects/01-llm-proposed-skill-runner) | Model-shaped skill proposals, validation of arguments, safe rejection of unsafe ones | Complete |
| 2 | [Approval-gated GitHub tool](projects/02-approval-gated-github-tool-harness) | One GitHub comment action behind repository policy, explicit approval and an idempotency ledger; fake client | Complete, local demo |
| 3 | [Durable side-effect ledger](projects/03-durable-side-effect-ledger) | SQLite ledger and approval bound to the exact action and its arguments, so a restart cannot repeat or re-authorise it | Complete, local demo |
| 4 | [Real GitHub comment adapter](projects/04-approval-gated-real-github-comment-adapter) | An opt-in real mode for one allow-listed repository, with remote duplicate checks; the fake client stays the default | Complete, local demo |
| 5 | [Release gate with evidence](projects/05-real-mode-smoke-evidence-release-gate) | A manual gate and redacted evidence for one real comment | Complete |
| 6 | [Operator approval workbench](projects/06-operator-approval-workbench) | A review screen and API where an operator approves or rejects pending actions | Local demo |
| 7 | [Repository steward prototype](projects/07-github-repo-steward) | First prototype of a pull-request steward, local and fake-first | Closed; continued as [GitHub Steward](https://github.com/mharisjaved/github-steward) |

Projects 0 to 5 are kept as snapshots of each step. Faults found later are repaired only
in project 6, so start from that one.

## Run one

Each project uses [uv](https://docs.astral.sh/uv/):

```bash
cd projects/03-durable-side-effect-ledger
uv sync
uv run pytest
```

The tests of every project also run on GitHub for each pull request and each push to
`main`.

## Limits

These are portfolio prototypes, not a product. They run locally; only project 4 can
write to GitHub, and only when real mode is set up on purpose. None has run in
production.

The code was written mostly by AI coding agents under my direction, against written
specifications, tests and review gates I set. Earlier tutorial folders were removed
from this repository on 2026-12-26 and remain in its history.
