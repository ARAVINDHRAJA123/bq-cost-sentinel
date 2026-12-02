"""CLI entry point: `bq-sentinel --days 7 [--project X] [--format markdown|json] [--fail-over-usd N] [--out report.md]`

Exit codes: 0 = OK, 1 = budget exceeded (--fail-over-usd), 2 = could not fetch job history.
"""
from __future__ import annotations

import argparse
import sys

from .analyzer import analyze, render_json, render_markdown
from .fetch import fetch_jobs

EXIT_BUDGET_EXCEEDED = 1
EXIT_ERROR = 2


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Find wasteful/costly BigQuery queries from job history.")
    p.add_argument("--days", type=int, default=7, help="Look-back window in days (default 7)")
    p.add_argument("--project", default=None, help="GCP project (defaults to $GCP_PROJECT)")
    p.add_argument("--location", default=None, help="BQ region for INFORMATION_SCHEMA (default $BQ_LOCATION or US)")
    p.add_argument("--format", choices=("markdown", "json"), default="markdown", help="Output format (default markdown)")
    p.add_argument("--fail-over-usd", type=float, default=None, help="Exit 1 if total cost exceeds this USD amount")
    p.add_argument(
        "--include-user-email",
        action="store_true",
        help="Include each job's user_email in JSON output (omitted by default; it is personal data)",
    )
    p.add_argument("--out", default=None, help="Write the report to this file instead of stdout")
    args = p.parse_args(argv)

    try:
        jobs = fetch_jobs(window_days=args.days, project=args.project, location=args.location)
    except Exception as e:
        print(f"Error fetching job history: {e}", file=sys.stderr)
        sys.exit(EXIT_ERROR)

    report = analyze(jobs, window_days=args.days)
    output = render_json(report, include_user_email=args.include_user_email) if args.format == "json" else render_markdown(report)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(output)
        print(f"Report written to {args.out}")
    else:
        print(output)

    if args.fail_over_usd is not None and report.total_cost_usd > args.fail_over_usd:
        sys.exit(EXIT_BUDGET_EXCEEDED)


if __name__ == "__main__":
    main()
