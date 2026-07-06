"""Fetch recent job history from BigQuery's INFORMATION_SCHEMA. The only
module here that touches the network — analyzer.py is fully unit-testable
without it."""
from __future__ import annotations

import os
from datetime import datetime, timezone

from google.cloud import bigquery

from .analyzer import JobRecord

PROJECT = os.environ.get("GCP_PROJECT", "")
LOCATION = os.environ.get("BQ_LOCATION", "US")

_JOBS_SQL = """
SELECT
  query,
  total_bytes_billed,
  creation_time,
  user_email,
  cache_hit
FROM `region-{location}`.INFORMATION_SCHEMA.JOBS_BY_PROJECT
WHERE
  creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @days DAY)
  AND job_type = 'QUERY'
  AND state = 'DONE'
  AND error_result IS NULL
  AND statement_type NOT IN ('CREATE_TABLE', 'DROP_TABLE')
ORDER BY creation_time DESC
LIMIT 5000
"""


def fetch_jobs(window_days: int = 7, project: str | None = None, location: str | None = None) -> list[JobRecord]:
    project = project or PROJECT
    location = location or LOCATION
    if not project:
        raise RuntimeError("GCP_PROJECT is not set (env var or --project flag).")

    client = bigquery.Client(project=project)
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("days", "INT64", window_days)]
    )
    sql = _JOBS_SQL.format(location=location.lower())
    rows = client.query(sql, job_config=job_config, project=project).result()

    return [
        JobRecord(
            query=row["query"] or "",
            bytes_billed=row["total_bytes_billed"] or 0,
            creation_time=row["creation_time"] or datetime.now(timezone.utc),
            user_email=row["user_email"] or "",
            cache_hit=bool(row["cache_hit"]),
        )
        for row in rows
    ]
