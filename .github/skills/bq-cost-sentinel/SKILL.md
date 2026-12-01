---
name: bq-cost-sentinel
description: Audit BigQuery INFORMATION_SCHEMA.JOBS_BY_PROJECT for wasteful queries, repeated scans, and SELECT * ranked by USD cost impact.
---
# BigQuery Cost Sentinel Skill

Use this playbook when reviewing BigQuery spend or running scheduled FinOps checks.

## Workflow
1. **Run the audit:** Execute `bq-sentinel --days 7 --format markdown` (or `--format json` for structured output).
2. **Prioritize by dollar impact:** Address repeated identical queries (caching/materialized views) and unfiltered full-table scans first.
3. **CI budget gate:** Run `bq-sentinel --days 7 --fail-over-usd <cap>` in scheduled GitHub Actions to alert when spend crosses your threshold.
