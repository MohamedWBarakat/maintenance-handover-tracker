# Explain the handover

## The story

A work record can have a status and still leave the next person without a usable next step. This project asks for ownership, a due time and an evidence reference, then records how the information changed.

## Read the code in this order

1. `rules.validate`: distinguish input validation from judgement about whether maintenance was actually completed.
2. `rules.flags`: explain each rule and its dependence on the analysis clock.
3. `Store.update`: find the transaction, expected-version check and closing/reopening rules.
4. `Store._event` and `verify_audit`: follow the before/after record and the previous hash.
5. `preview_import` and `commit_import`: explain why preview does not change the database and why an existing ID is not overwritten.

## Questions to practise

- What happens when two browser views save the same version?
- Why should rejecting a closure leave both the record and audit count unchanged?
- What can a hash chain detect? What does it fail to protect against?
- What is the difference between an evidence reference and verified evidence?
- Why are effective time and actual recorded time separate?
- Which parts would change for a real multi-user deployment?
- How would you evaluate whether the desk actually improves a handover?

## Next experiment

Compare a plain CSV with this desk using the same small set of planted record problems. Measure how many problems a reviewer finds, how many incorrect closures they attempt, and how long the review takes. Obtain real observations before claiming a time saving or better accuracy. Add evidence-file upload and content hashes as a separate extension, with access controls appropriate to the data.

## What transfers to employers

OPG: reliable maintenance/stores records, SQL, traceability and clear handover reporting. Durham Region: facilities and service-record workflows. BMO and federal student roles: reconciliation, import validation, controlled corrections and records management. AI Hub: human review design and a measurable evaluation plan.
