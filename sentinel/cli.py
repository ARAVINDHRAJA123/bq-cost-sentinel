"""CLI entry point: `bq-sentinel --days 7 [--project X] [--out report.md]`"""
from __future__ import annotations

import argparse
import sys

from .analyzer import analyze, render_markdown
from .fetch import fetch_jobs


def main() -> None:
    p = argparse.ArgumentParser(description="Find wasteful/costly BigQuery queries from job history.")
    p.add_argument("--days", type=int, default=7, help="Look-back window in days (default 7)")
    p.add_argument("--project", default=None, help="GCP project (defaults to $GCP_PROJECT)")
    p.add_argument("--location", default=None, help="BQ region for INFORMATION_SCHEMA (default $BQ_LOCATION or US)")
    p.add_argument("--out", default=None, help="Write the Markdown report to this file instead of stdout")
    args = p.parse_args()

    try:
        jobs = fetch_jobs(window_days=args.days, project=args.project, location=args.location)
    except Exception as e:
        print(f"Error fetching job history: {e}", file=sys.stderr)
        sys.exit(1)

    report = analyze(jobs, window_days=args.days)
    md = render_markdown(report)

    if args.out:
        with open(args.out, "w") as f:
            f.write(md)
        print(f"Report written to {args.out}")
    else:
        print(md)


if __name__ == "__main__":
    main()
