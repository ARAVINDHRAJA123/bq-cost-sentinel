# AGENTS.md — bq-cost-sentinel

Read-only BigQuery FinOps CLI auditing `INFORMATION_SCHEMA.JOBS_BY_PROJECT` for repeated queries, `SELECT *`, and unfiltered scans ranked by dollar impact.

## Non-Negotiable Rules
1. **Strictly read-only.** Queries only `INFORMATION_SCHEMA.JOBS_BY_PROJECT`; never executes DML/DDL or modifies tables.
2. **Zero credential leakage.** Never print or commit GCP service account JSON files or keys.

## Entry Points
- **CLI (Markdown or JSON):** `bq-sentinel --days 7 --format markdown` or `--format json`.
- **CI Budget Gate:** `bq-sentinel --days 7 --fail-over-usd 50.0` (exits `1` when total cost exceeds threshold, `2` if job history could not be fetched). JSON omits `user_email` unless `--include-user-email` is passed.
- **Skill Playbook:** `.github/skills/bq-cost-sentinel/SKILL.md`, mirrored to `.claude/skills/` (Claude Code) and `.agents/skills/` (Codex). Keep the three copies identical.

## Verification
```bash
pytest -q
```
