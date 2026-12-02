# 🛡️ BigQuery Cost Sentinel

**Find the queries quietly burning your BigQuery budget — before the bill does.**

[![CI](https://img.shields.io/github/actions/workflow/status/ARAVINDHRAJA123/bq-cost-sentinel/ci.yml?style=for-the-badge&logo=githubactions&logoColor=white&label=CI)](https://github.com/ARAVINDHRAJA123/bq-cost-sentinel/actions)
[![PyPI-ready](https://img.shields.io/badge/Install-pip_install_--e_.-4285F4?style=for-the-badge&logo=python&logoColor=white)](#install)
[![Read-only](https://img.shields.io/badge/Access-Read--only-10b981?style=for-the-badge&logo=googlecloud&logoColor=white)](#how-it-works)

A CLI that reads your BigQuery job history (`INFORMATION_SCHEMA.JOBS_BY_PROJECT`) and
flags exactly why you're overspending — in plain English, with a dollar amount attached.

```
$ bq-sentinel --days 7

# BigQuery Cost Sentinel — last 7 days
- Jobs analyzed: 342
- Total cost: $184.20
- Potential savings found: $71.40

## Findings
- [HIGH] Repeated identical query — ran 41 times in 7 days (no caching) —
  enabling query cache or a materialized view could save ~$52.10.
- [HIGH] Possible full-table scan — no date/partition filter detected —
  this query alone cost $14.80.
- [MEDIUM] SELECT * in a recurring query — pulls every column even if
  only a few are used. Total cost across its runs: $9.20.

## Top 10 costliest queries
- $22.4500 · 2026-07-04 09:12 · `SELECT * FROM analytics.events WHERE ...`
```

## Why this exists

Cost review is usually reactive — you notice the bill spiked, then hunt for the cause.
This inverts it: point it at your project's job history and it tells you, this week,
which specific queries are wasting money and why, ranked by dollar impact.

## What it flags

| Finding | How |
|---|---|
| **Repeated identical queries** | Fingerprints queries (ignoring literal values/whitespace) — if the same shape ran 3+ times without a cache hit, that's (N−1)× wasted cost |
| **Possible full-table scans** | No date/partition filter detected in the WHERE clause on a costly query — a strong smell for missing partition pruning |
| **`SELECT *` in recurring queries** | Pulls every column even when only a few are used — costs scale with columns read |

Each finding carries an estimated dollar amount, so the report reads like a priority list,
not a lint report.

## Install

```bash
git clone https://github.com/ARAVINDHRAJA123/bq-cost-sentinel.git
cd bq-cost-sentinel
python3 -m venv venv && ./venv/bin/pip install -e .
export GCP_PROJECT=your-gcp-project     # needs BigQuery Job User + Data Viewer
./venv/bin/bq-sentinel --days 7
```

Or write the report straight to a file: `bq-sentinel --days 30 --out report.md`

## How it works

Read-only by construction — the only query it ever runs is against
`INFORMATION_SCHEMA.JOBS_BY_PROJECT`, requesting other jobs' *metadata* (query text,
bytes billed, timestamp), never touching your actual table data. Authenticates via
Application Default Credentials — the same credentials your `gcloud` CLI already uses.

```mermaid
flowchart LR
    A["INFORMATION_SCHEMA.JOBS_BY_PROJECT<br/>(last N days)"] --> B["Fingerprint + analyze<br/>(pure Python, no network)"]
    B --> C["Markdown report<br/>ranked by $ impact"]
```

The analysis engine (`sentinel/analyzer.py`) is fully unit-tested with synthetic job
records — **14 tests, zero live BigQuery calls needed** to verify the logic.

## Stack

`Python` · `google-cloud-bigquery` · pure-Python analysis (no LLM, no server)

---

Built by [Aravindhraja R](https://github.com/ARAVINDHRAJA123) · pairs well with
[QueryDoctor](https://querydoctor-616665622891.asia-south1.run.app) (fix the query *before*
you run it) and [SQL Review Agent](https://github.com/ARAVINDHRAJA123/sql-review-agent)
(AI-assisted review while you write it).

---

## CI / JSON Mode & Agent Skill

```bash
bq-sentinel --days 7 --format json
bq-sentinel --days 7 --fail-over-usd 50.0
```

Exit codes: `0` OK, `1` budget exceeded, `2` could not fetch job history.
JSON output leaves out `user_email` unless you pass `--include-user-email`.

Includes `AGENTS.md` and `.github/skills/bq-cost-sentinel/SKILL.md` (mirrored to `.claude/skills/` and `.agents/skills/` so Claude Code and Codex load it too).

## License

[MIT](LICENSE)
