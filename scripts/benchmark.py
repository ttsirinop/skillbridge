"""Measure SkillBridge's performance and reliability through its public API.

    python -m scripts.benchmark --yes                # default sizes 50, 500, 2000
    python -m scripts.benchmark --yes --sizes 50 --requests 20 --output docs/benchmarks-local.md

For each dataset size it resets the tables, imports that many synthetic profiles through
POST /profiles/import, creates three roles, then times repeated GET /roles/{id}/matches calls.
It reports import throughput, match latency (p50, p95, max), and the error rate.

Requests go through FastAPI's in-process test client, so the numbers cover the application, the
model, and the database, but not network time. Results depend on the backend in EMBEDDING_BACKEND:
"sbert" measures the real model, "hashing" measures the pipeline with the model cost removed.
CI runs this with the real model and posts the table to the job summary.

WARNING: this deletes all profiles, roles, and match results in the configured database, so it
refuses to run unless you pass --yes. Point DATABASE_URL at a scratch database first.
"""

import argparse
import csv
import io
import os
import platform
import statistics
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import get_settings
from app.db.connection import get_connection, init_schema
from app.main import app
from app.matching.encoder import get_encoder

SAMPLE_CSV = Path(__file__).resolve().parents[1] / "data" / "sample_profiles.csv"
BATCH_ROWS = 1000  # stay inside the default MAX_IMPORT_ROWS

ROLES = [
    {"title": "Backend Developer", "required_skills": ["Python", "FastAPI", "PostgreSQL", "Docker"]},
    {"title": "Security Analyst", "required_skills": ["Incident Response", "SIEM", "Splunk"]},
    {"title": "Data Scientist", "required_skills": ["Python", "scikit-learn", "Machine Learning"]},
]


def synthetic_rows(count: int) -> list[dict]:
    """Repeat the 50 sample profiles with unique names and emails until `count` rows exist."""
    with SAMPLE_CSV.open(encoding="utf-8") as fh:
        base = list(csv.DictReader(fh))
    rows = []
    for i in range(count):
        row = dict(base[i % len(base)])
        local, domain = row["email"].split("@")
        row["email"] = f"{local}.{i}@{domain}"
        row["full_name"] = f"{row['full_name']} {i}"
        rows.append(row)
    return rows


def to_csv(rows: list[dict]) -> bytes:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=["full_name", "email", "department", "skills", "summary"])
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * len(ordered)) - 1))
    return ordered[index]


def reset_tables() -> None:
    with get_connection() as conn:
        conn.execute(
            "TRUNCATE match_results, skill_profiles, role_profiles, employees RESTART IDENTITY CASCADE"
        )


def run_size(client: TestClient, size: int, requests: int) -> dict:
    reset_tables()
    rows = synthetic_rows(size)
    errors = 0
    calls = 0

    start = time.perf_counter()
    for begin in range(0, size, BATCH_ROWS):
        body = to_csv(rows[begin : begin + BATCH_ROWS])
        resp = client.post("/profiles/import", files={"file": ("bench.csv", body, "text/csv")})
        calls += 1
        if resp.status_code != 200 or resp.json()["errors"]:
            errors += 1
    import_seconds = time.perf_counter() - start

    role_ids = []
    for role in ROLES:
        resp = client.post("/roles", json=role)
        calls += 1
        if resp.status_code != 201:
            errors += 1
            continue
        role_ids.append(resp.json()["id"])

    for role_id in role_ids:  # warm-up: first call per role can embed the role
        client.get(f"/roles/{role_id}/matches?limit=10")

    latencies = []
    for i in range(requests):
        role_id = role_ids[i % len(role_ids)]
        start = time.perf_counter()
        resp = client.get(f"/roles/{role_id}/matches?limit=10")
        latencies.append((time.perf_counter() - start) * 1000)
        calls += 1
        if resp.status_code != 200 or len(resp.json()["matches"]) != min(10, size):
            errors += 1

    return {
        "size": size,
        "import_seconds": import_seconds,
        "rows_per_second": size / import_seconds,
        "p50": statistics.median(latencies),
        "p95": percentile(latencies, 95),
        "max": max(latencies),
        "calls": calls,
        "errors": errors,
    }


def render(results: list[dict], requests: int, model_load_seconds: float, model_version: str) -> str:
    lines = [
        "### SkillBridge benchmark",
        "",
        f"- Model: `{model_version}` (first load {model_load_seconds:.2f} s)",
        f"- Python {platform.python_version()} on {platform.system()} {platform.machine()}, "
        f"{os.cpu_count()} CPUs",
        f"- {requests} match requests per size, `limit=10`, in-process client (no network time)",
        "",
        "| Profiles | Import time | Import rate | Match p50 | Match p95 | Match max | Error rate |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        lines.append(
            f"| {r['size']:,} | {r['import_seconds']:.2f} s | {r['rows_per_second']:,.0f} rows/s "
            f"| {r['p50']:.1f} ms | {r['p95']:.1f} ms | {r['max']:.1f} ms "
            f"| {r['errors']}/{r['calls']} ({100 * r['errors'] / r['calls']:.1f}%) |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> str:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sizes", default="50,500,2000", help="comma-separated profile counts")
    parser.add_argument("--requests", type=int, default=50, help="match requests per size")
    parser.add_argument("--output", type=Path, help="also write the markdown table to this file")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="confirm that every profile, role, and match result in DATABASE_URL may be deleted",
    )
    args = parser.parse_args(argv)

    if not args.yes:
        target = get_settings().database_url.rsplit("@", 1)[-1]
        sys.exit(
            f"Refusing to run: the benchmark deletes all SkillBridge data in {target}.\n"
            "Point DATABASE_URL at a scratch database, then rerun with --yes."
        )

    init_schema()
    get_encoder.cache_clear()
    start = time.perf_counter()
    encoder = get_encoder()
    encoder.encode(["warm up"])
    model_load_seconds = time.perf_counter() - start

    client = TestClient(app)
    sizes = [int(s) for s in args.sizes.split(",") if s.strip()]
    results = [run_size(client, size, args.requests) for size in sizes]
    report = render(results, args.requests, model_load_seconds, encoder.model_version)

    print(report)
    if args.output:
        args.output.write_text(report, encoding="utf-8")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write(report)
    reset_tables()
    print(f"(database: {get_settings().database_url.rsplit('@', 1)[-1]})")
    return report


if __name__ == "__main__":
    main()
