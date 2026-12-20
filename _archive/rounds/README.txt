Archived 20 Dec 2026 (RA89): the apply_* patchers of every round before
the RA81 way of working, the suites that load them or their .bak backups,
and the old full gate (alv_run.py, Push-PendingChanges.ps1).
They are kept for reference and no longer run from here: each suite
expects to sit in the repo root beside its patcher and backups.
Push-Quick.ps1 does not use any of them.
