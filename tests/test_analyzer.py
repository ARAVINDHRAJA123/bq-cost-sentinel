import sys, os
from datetime import datetime, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sentinel.analyzer import JobRecord, analyze, render_markdown

NOW = datetime(2026, 7, 6, 12, 0, 0)


def job(query, gb_billed, cache_hit=False, days_ago=0):
    return JobRecord(
        query=query,
        bytes_billed=int(gb_billed * 1024 ** 3),
        creation_time=NOW - timedelta(days=days_ago),
        cache_hit=cache_hit,
    )


def test_cost_calculation():
    j = job("SELECT a FROM t", gb_billed=1024)  # 1 TB
    assert abs(j.cost_usd - 6.25) < 0.001


def test_fingerprint_ignores_literals():
    a = job("SELECT * FROM t WHERE id = 5", 1)
    b = job("SELECT * FROM t WHERE id = 999", 1)
    assert a.fingerprint == b.fingerprint


def test_fingerprint_ignores_whitespace():
    a = job("SELECT a FROM t", 1)
    b = job("SELECT   a FROM   t", 1)
    assert a.fingerprint == b.fingerprint


def test_flags_repeated_query():
    jobs = [job("SELECT a FROM t WHERE x = 1", 10) for _ in range(5)]
    report = analyze(jobs, window_days=7)
    titles = {f.title for f in report.findings}
    assert "Repeated identical query" in titles


def test_does_not_flag_cached_repeats():
    jobs = [job("SELECT a FROM t", 10, cache_hit=True) for _ in range(5)]
    report = analyze(jobs, window_days=7)
    assert all(f.title != "Repeated identical query" for f in report.findings)


def test_flags_select_star():
    jobs = [job("SELECT * FROM big_table WHERE date_col > '2026-01-01'", 5)]
    report = analyze(jobs, window_days=7)
    assert any(f.title == "SELECT * in a recurring query" for f in report.findings)


def test_flags_full_scan_no_filter():
    jobs = [job("SELECT a, b FROM huge_table", 500)]  # no WHERE at all
    report = analyze(jobs, window_days=7)
    assert any(f.title == "Possible full-table scan" for f in report.findings)


def test_does_not_flag_partitioned_query():
    jobs = [job("SELECT a FROM t WHERE DATE(ts) = CURRENT_DATE()", 500)]
    report = analyze(jobs, window_days=7)
    assert all(f.title != "Possible full-table scan" for f in report.findings)


def test_small_query_not_flagged_as_scan():
    jobs = [job("SELECT a FROM t", 0.001)]  # tiny, below threshold
    report = analyze(jobs, window_days=7)
    assert all(f.title != "Possible full-table scan" for f in report.findings)


def test_empty_job_list():
    report = analyze([], window_days=7)
    assert report.total_jobs == 0 and report.total_cost_usd == 0 and report.findings == []


def test_report_totals():
    jobs = [job("SELECT a FROM t WHERE x=1", 100), job("SELECT b FROM u WHERE y=2", 200)]
    report = analyze(jobs, window_days=7)
    assert report.total_jobs == 2
    assert report.total_bytes_billed == int(300 * 1024 ** 3)


def test_top_costly_sorted_and_capped():
    jobs = [job(f"SELECT {i} FROM t WHERE x={i}", i * 10) for i in range(15)]
    report = analyze(jobs, window_days=7)
    assert len(report.top_costly) == 10
    assert report.top_costly[0].cost_usd >= report.top_costly[-1].cost_usd


def test_render_markdown_no_findings():
    report = analyze([job("SELECT a FROM t WHERE x=1", 0.01)], window_days=7)
    md = render_markdown(report)
    assert "No issues found" in md


def test_render_markdown_includes_findings_and_queries():
    jobs = [job("SELECT * FROM huge", 500) for _ in range(1)]
    report = analyze(jobs, window_days=30)
    md = render_markdown(report)
    assert "BigQuery Cost Sentinel — last 30 days" in md
    assert "Top 10 costliest queries" in md
