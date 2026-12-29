---
name: database
description: Implement SQLite schema, transactions, migrations and audit history.
---
# database

Read DATABASE and METRICS. Use bound SQL, foreign_keys per connection, short UoW, immutable numbered migrations and checksum. Enforce constraints, scope and indexes. Keep virtual date separate from UTC. Commit changes and journal together. Test clean/upgrade/rollback/restart and backup restore. No destructive changes without approval.
