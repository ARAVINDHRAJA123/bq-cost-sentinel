"""
BigQuery Cost Sentinel — core analysis logic.

Reads recent job history from INFORMATION_SCHEMA.JOBS_BY_PROJECT and flags
wasteful patterns: full-scan queries with no date filter, SELECT *, and
identical queries repeated many times (duplicate cost). Pure functions here
are unit-testable without a live BigQuery connection — only fetch_jobs()
touches the network.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

PRICE_PER_TB = 6.25  # BigQuery on-demand pricing, USD

_SELECT_STAR = re.compile(r"select\s+\*", re.IGNORECASE)
_DATE_FILTER = re.compile(
    r"where.*(_partitiondate|_partitiontime|date\s*\(|>\s*current_date|"
    r"between|date_sub|date_trunc)",
    re.IGNORECASE | re.DOTALL,
)


@dataclass
class JobRecord:
    query: str
    bytes_billed: int
    creation_time: datetime
    user_email: str = ""
    cache_hit: bool = False

    @property
    def cost_usd(self) -> float:
        return round((self.bytes_billed / (1024 ** 4)) * PRICE_PER_TB, 6)

    @property
    def fingerprint(self) -> str:
        """Normalize whitespace/literals so re-run queries with different
        parameter values still collapse to the same fingerprint."""
        normalized = re.sub(r"\s+", " ", self.query.strip().lower())
        normalized = re.sub(r"'[^']*'", "?", normalized)
        normalized = re.sub(r"\b\d+\b", "?", normalized)
        return hashlib.sha256(normalized.encode()).hexdigest()[:16]


@dataclass
class Finding:
    severity: str  # high | medium | low
    title: str
    detail: str
    cost_usd: float = 0.0


@dataclass
class Report:
    window_days: int
    total_jobs: int
    total_cost_usd: float
    total_bytes_billed: int
    findings: list[Finding] = field(default_factory=list)
    top_costly: list[JobRecord] = field(default_factory=list)

    @property
    def potential_savings_usd(self) -> float:
        return round(sum(f.cost_usd for f in self.findings), 2)


def _looks_unfiltered(sql: str) -> bool:
    """Heuristic: a query with no WHERE-side date/partition condition at all
    is a likely full-table scan. Not a guarantee (some tables aren't
    partitioned), but a strong smell worth flagging."""
    if "where" not in sql.lower():
        return True
    return _DATE_FILTER.search(sql) is None


def analyze(jobs: list[JobRecord], window_days: int) -> Report:
    total_cost = sum(j.cost_usd for j in jobs)
    total_bytes = sum(j.bytes_billed for j in jobs)
    findings: list[Finding] = []

    # 1. Duplicate queries — same fingerprint run N times = (N-1)x wasted cost
    groups: dict[str, list[JobRecord]] = defaultdict(list)
    for j in jobs:
        if not j.cache_hit:
            groups[j.fingerprint].append(j)
    for fp, group in groups.items():
        if len(group) >= 3:
            wasted = sum(g.cost_usd for g in group[1:])  # all-but-one is "extra"
            if wasted > 0.01:
                findings.append(Finding(
                    "high", "Repeated identical query",
                    f"The same query ran {len(group)} times in {window_days} days "
                    f"(no caching) — enabling query cache or a materialized view "
                    f"could save ~${wasted:.2f}.",
                    cost_usd=wasted,
                ))

    # 2. SELECT * — flag once per unique fingerprint, not per run
    seen_star: set[str] = set()
    for j in jobs:
        if _SELECT_STAR.search(j.query) and j.fingerprint not in seen_star:
            seen_star.add(j.fingerprint)
            cost = sum(g.cost_usd for g in groups.get(j.fingerprint, [j]))
            findings.append(Finding(
                "medium", "SELECT * in a recurring query",
                f"Pulls every column even if only a few are used. "
                f"Total cost across its runs: ${cost:.2f}.",
                cost_usd=cost * 0.3,  # rough: assume ~30% of columns are unused
            ))

    # 3. Likely full-scan (no date/partition filter) on costly queries
    seen_scan: set[str] = set()
    for j in sorted(jobs, key=lambda x: -x.cost_usd):
        if j.cost_usd < 0.05 or j.fingerprint in seen_scan:
            continue
        if _looks_unfiltered(j.query):
            seen_scan.add(j.fingerprint)
            findings.append(Finding(
                "high", "Possible full-table scan",
                f"No date/partition filter detected — this query alone cost "
                f"${j.cost_usd:.2f}. If the source table is partitioned, "
                f"adding a WHERE on the partition column could cut this sharply.",
                cost_usd=j.cost_usd * 0.7,  # rough: assume most of the scan is avoidable
            ))

    findings.sort(key=lambda f: -f.cost_usd)
    top_costly = sorted(jobs, key=lambda j: -j.cost_usd)[:10]

    return Report(
        window_days=window_days,
        total_jobs=len(jobs),
        total_cost_usd=round(total_cost, 2),
        total_bytes_billed=total_bytes,
        findings=findings,
        top_costly=top_costly,
    )


def render_markdown(report: Report) -> str:
    lines = [
        f"# BigQuery Cost Sentinel — last {report.window_days} days",
        "",
        f"- **Jobs analyzed:** {report.total_jobs}",
        f"- **Total cost:** ${report.total_cost_usd:.2f}",
        f"- **Potential savings found:** ${report.potential_savings_usd:.2f}",
        "",
        "## Findings",
    ]
    if not report.findings:
        lines.append("No issues found — nice and clean. ✅")
    for f in report.findings:
        lines.append(f"- **[{f.severity.upper()}]** {f.title} — {f.detail}")

    lines += ["", "## Top 10 costliest queries"]
    for j in report.top_costly:
        snippet = " ".join(j.query.split())[:100]
        lines.append(f"- ${j.cost_usd:.4f} · {j.creation_time:%Y-%m-%d %H:%M} · `{snippet}...`")

    return "\n".join(lines) + "\n"


def render_json(report: Report, *, include_user_email: bool = False) -> str:
    def _job(j: JobRecord) -> dict:
        row = {
            "cost_usd": j.cost_usd,
            "bytes_billed": j.bytes_billed,
            "creation_time": j.creation_time.isoformat(),
            "query_preview": " ".join(j.query.split())[:120],
        }
        if include_user_email:
            row["user_email"] = j.user_email
        return row

    payload = {
        "window_days": report.window_days,
        "total_jobs": report.total_jobs,
        "total_cost_usd": report.total_cost_usd,
        "total_bytes_billed": report.total_bytes_billed,
        "potential_savings_usd": report.potential_savings_usd,
        "findings": [
            {
                "severity": f.severity,
                "title": f.title,
                "detail": f.detail,
                "cost_usd": round(f.cost_usd, 4),
            }
            for f in report.findings
        ],
        "top_costly": [_job(j) for j in report.top_costly],
    }
    return json.dumps(payload, indent=2)
