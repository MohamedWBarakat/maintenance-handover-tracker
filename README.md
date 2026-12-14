# Handover: Every Unclear Record Leaves a Trace

Student learning project developed with help from AI coding agents. I’m involved in developing the project and am continuing to review the implementation while learning and applying SQL, record validation and application workflows.

[![Project checks](https://github.com/dw733/maintenance-handover-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/dw733/maintenance-handover-tracker/actions/workflows/tests.yml)

**The next shift inherits every unclear work record.**

This desk helps a reviewer find missing owners, overdue records, unexplained blockers and closures without evidence. Every correction keeps its before-and-after state. A generated handover brief tells the next reviewer exactly which records still need attention.

The project grows from a practical record-keeping problem relevant to maintenance, stores and facilities work. It uses 15 purpose-built demonstration records, not OPG or other employer data.

## Run locally

Use Python 3.11 or 3.12. There are **no external Python dependencies**, API keys or cloud accounts.

```bash
python app.py
```

Open **http://127.0.0.1:8766**. The app creates its SQLite database in `instance/` on first run and preserves changes across restarts.

For an isolated demonstration database:

```bash
python app.py --db my-demo.sqlite3 --port 8766
```

Start with a new database path to create a fresh copy of the demonstration records. The app never resets an existing database at startup.

## A 90-second demonstration

1. Select **WO-1042**. Its owner is missing and its due time has passed.
2. Try closing it without an owner or evidence reference. The change is rejected, with no partial update.
3. Add an owner and a supporting reference, then save. Open the record history to inspect the previous and new states.
4. Reopen a closed record. A change reason is required.
5. Download the example CSV from Import records. Its two valid rows can be saved; its two invalid rows are quarantined with explanations.
6. Export a handover brief or a complete records CSV. The brief is generated from stored fields and rules, not an LLM summary.

## Design decisions

| Problem | Implemented response |
|---|---|
| A closed label has no evidence | Require an owner and an evidence reference for new closures. Flag legacy fixture records that do not meet this rule. |
| A second reviewer overwrites a newer change | Require the expected record version; return a conflict and provide Refresh records. |
| The next shift cannot reconstruct a decision | Preserve before/after values, reviewer label, change reason, effective time and recorded time. |
| Imports create duplicate work | Preview first, quarantine invalid/repeated IDs, and never overwrite existing records. Replaying the same import creates no duplicates. |
| The audit log is casually edited | Application audit rows have SQLite update/delete protection and a hash-linked consistency check. |
| Dates make a demonstration inconsistent | Use an explicit UTC analysis clock. Effective times follow this clock; actual recording timestamps are separate. |
| Spreadsheet exports execute a text field as a formula | Prefix formula-like text so it remains text in common spreadsheet viewers. |

## Source and scope

The bundled records are intentionally varied: missing owners, legacy closures without references, a future-dated update, a stale record and a blocker without a reason. Their sites and assets are demonstration labels. References beginning `DEMO-` are sample reference strings, not verified attachments.

The app checks **documentation completeness and consistency**. It does not diagnose equipment, certify inspections, verify an external document's contents or prioritize nuclear safety decisions. Reviewer names are self-entered labels, not authenticated signatures. The SQLite triggers and hash chain support local traceability; someone with full database-file control could rebuild the log. A multi-user system would need authentication, authorization, durable external evidence storage, backups and independently protected audit retention.

## Test it

```bash
python -m unittest discover -s tests -v
```

The suite exercises rejected closures and atomicity, saved before/after evidence, stale-edit conflicts, reason-required reopening, immutable application events, hash-chain change detection, preview quarantine, replay-safe imports and formula-safe CSV exports.

## Project map

- `handover/rules.py`: record validation and explainable flags.
- `handover/store.py`: SQLite transactions, record versions, audit events and handover generation.
- `app.py`: JSON and export routes.
- `web/`: responsive review desk, record history, import preview and audit view.
- `data/`: documented demonstration fixtures and a mixed-quality import example.
- [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md): explanation prompts and suggested next experiments.

## Why this belongs in the portfolio

It demonstrates work that student data/IT roles often involve: organizing records, preparing reports, checking incomplete information, handling corrections and maintaining a clear history. This is an independent student project with no employer affiliation or endorsement.

Implementation, documentation and tests used AI assistance.

[Verification record](docs/VERIFICATION.md)
