---
name: code-review
description: Review NIRA diffs for correctness, architecture, PM domain invariants, security and regression before accepting a task.
---
# code-review

Review actual diff against task acceptance, CONTRACTS, domain docs and prior ADRs. Check layer dependencies, transactions/audit atomicity, SQL binding/FKs/migration safety, workspace scope, idempotency, history/metrics correctness, LLM trust boundary and no secrets. Check user-visible errors, accessibility, offline operation, tests and docs. Prioritize blocking correctness/data/security issues, then maintainability; cite file/line and remediation. Don't claim tests executed from code inspection. Run available checks; record exit codes. Reject premature DONE or unrelated scope. Review does not authorize merge/deletion; note remaining risks and status.
