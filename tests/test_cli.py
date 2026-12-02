"""Tests for bq-cost-sentinel CLI JSON output and CI budget gate."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from sentinel import cli
from sentinel.analyzer import JobRecord


def _sample_jobs() -> list[JobRecord]:
    now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    # ~1 TB = $6.25
    one_tb = 1024 ** 4
    return [
        JobRecord(query="SELECT * FROM proj.ds.orders", bytes_billed=one_tb, creation_time=now),
    ]


def test_cli_json_output_and_budget_gate(capsys) -> None:
    with patch("sentinel.cli.fetch_jobs", return_value=_sample_jobs()):
        cli.main(["--days", "7", "--format", "json", "--fail-over-usd", "10.0"])
        data = json.loads(capsys.readouterr().out)
        assert data["window_days"] == 7
        assert data["total_jobs"] == 1
        assert data["total_cost_usd"] == 6.25
        assert len(data["findings"]) >= 1

    with patch("sentinel.cli.fetch_jobs", return_value=_sample_jobs()):
        with pytest.raises(SystemExit) as exc:
            cli.main(["--days", "7", "--format", "json", "--fail-over-usd", "5.0"])
        assert exc.value.code == 1


def test_cli_json_omits_user_email_unless_requested(capsys) -> None:
    jobs = _sample_jobs()
    jobs[0].user_email = "someone@example.com"
    with patch("sentinel.cli.fetch_jobs", return_value=jobs):
        cli.main(["--format", "json"])
        top = json.loads(capsys.readouterr().out)["top_costly"]
        assert top and all("user_email" not in row for row in top)

    with patch("sentinel.cli.fetch_jobs", return_value=jobs):
        cli.main(["--format", "json", "--include-user-email"])
        top = json.loads(capsys.readouterr().out)["top_costly"]
        assert top[0]["user_email"] == "someone@example.com"


def test_cli_fetch_error_exits_2_not_budget_code(capsys) -> None:
    with patch("sentinel.cli.fetch_jobs", side_effect=RuntimeError("no credentials")):
        with pytest.raises(SystemExit) as exc:
            cli.main(["--fail-over-usd", "1.0"])
    assert exc.value.code == cli.EXIT_ERROR == 2
    assert "no credentials" in capsys.readouterr().err

    with patch("sentinel.cli.fetch_jobs", return_value=[]):
        cli.main(["--fail-over-usd", "1.0"])  # under budget: no exit
