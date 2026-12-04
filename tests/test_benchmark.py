import pytest

from scripts import benchmark

pytestmark = pytest.mark.db


def test_benchmark_runs_and_reports_no_errors(clean_db, tmp_path, monkeypatch):
    # Keep this small test run out of the CI job summary, which is for the real benchmark.
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    out = tmp_path / "bench.md"
    report = benchmark.main(["--yes", "--sizes", "20", "--requests", "5", "--output", str(out)])
    assert out.read_text(encoding="utf-8") == report
    row = next(line for line in report.splitlines() if line.startswith("| 20 "))
    assert row.endswith("| 0/9 (0.0%) |")  # 1 import + 3 roles + 5 matches, all succeeded


def test_percentile_and_synthetic_rows():
    assert benchmark.percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    assert benchmark.percentile([5.0], 50) == 5.0
    rows = benchmark.synthetic_rows(120)
    assert len({r["email"] for r in rows}) == 120


def test_benchmark_refuses_without_yes(clean_db, client):
    """Without --yes, nothing is deleted."""
    created = client.post(
        "/profiles", json={"full_name": "Keep Me", "email": "keep@example.com", "skills": ["SQL"]}
    )
    assert created.status_code == 201

    with pytest.raises(SystemExit) as exc:
        benchmark.main(["--sizes", "20", "--requests", "5"])
    assert "Refusing to run" in str(exc.value)
    assert client.get(f"/profiles/{created.json()['id']}").status_code == 200
