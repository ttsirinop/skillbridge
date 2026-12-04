# CI/CD Pipeline and Evidence

This page explains how SkillBridge is built, tested, and released, and shows screenshots from the
pipeline runs behind the `v1.0.0` release. The workflow itself is
[`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

All screenshots were taken on December 3, 2026, from the public repository and from the artifacts of
[CI run #15](https://github.com/ttsirinop/skillbridge/actions/runs/47255022012), the push of commit
`f952249` to `main` that became `v1.0.0`.

## How the pipeline works

```
feature/* ──PR──> develop ──PR──> main ──tag──> GitHub release
   │                 │              │
   CI on the PR      CI on push     CI on push
   + 1 approval      + PR review    (vX.Y.Z)
```

GitHub Actions runs the `CI` workflow on every push to `main` or `develop` and on every pull
request into either branch. Each run has two jobs, and both must pass before a pull request is
merged.

| Job | What it does | Typical time |
|---|---|---|
| `test` | Starts a PostgreSQL 16 + pgvector container, runs `ruff check .` (style, bugbear, and Bandit security rules), then runs the full `pytest` suite with coverage. Fails if coverage of `app/` drops below 85%. Publishes the coverage report as an artifact. | about 35 s |
| `ai-model` | Installs CPU-only PyTorch and the real Sentence-BERT model (`all-MiniLM-L6-v2`), runs the tests marked `ai`, then runs `scripts/benchmark.py` against its own pgvector database. Publishes the benchmark table as an artifact. | about 1.5 min |

The `test` job uses a deterministic hashing encoder in place of the model, so most tests run in
seconds. The `ai-model` job makes sure the real model is tested on every push as well.

**Delivery.** Code reaches `main` only through a reviewed pull request from `develop`. Each release
is a tag on `main` with a GitHub release page: `v0.1.0-alpha` (Unit 5) and `v1.0.0` (final). The
pipeline doesn't deploy to a hosted server. The system has no authentication yet (see
[Known limitations](../README.md#known-limitations-and-technical-debt)), so it isn't safe to host
publicly. The release tag is the deployable artifact, and the README's Install section brings it up
locally with Docker in a few commands.

## Evidence

### 1. Every run is green

All 15 workflow runs to date have passed, across feature branches, pull requests, `develop`, and
both releases on `main`.

![GitHub Actions run history, all green](images/ci/01-actions-runs.png)

### 2. The v1.0.0 release run

Both jobs passed on the release commit (`test` 38 s, `ai-model` 1 min 39 s). The run produced two
artifacts, `coverage-report` and `benchmark`, shown in sections 4 and 5.

![CI run #15 summary for the v1.0.0 release](images/ci/02-ci-run-v1.0.0-summary.png)

### 3. Code review before merge

PR #5 shows the review rules in practice. Jamari requested review as the code owner, both CI checks
passed, Thitti posted a formal review and approved, and only then was it merged into `develop`. The
base branch was also corrected from `main` to `develop` to follow the branch flow.

![PR #5 with code owner review, approval, and passing checks](images/ci/03-pr5-review-and-checks.png)

Other formal reviews: PR #1 (reviewed by Thitti and Camden), PR #2 (approved by Jamari as code
owner), and issue #4 (Jamari's review of the database layer and CI pipeline).

### 4. Test coverage

The coverage report from the release run shows 92% total coverage (93% of statements, 83% of
branches). The pipeline fails below 85%. The least-covered file is `app/matching/encoder.py` (76%),
because the real-model code paths are exercised in the `ai-model` job, which runs the `ai` tests
without measuring coverage.

![Coverage report, 92% total](images/ci/05-coverage-report.png)

### 5. Performance benchmark with the real model

This is the benchmark table from the same release run. Every request succeeded (163 of 163). The
median match time grew from 14.6 ms to 19.8 ms while the data grew 40 times. Import runs at about
180 profiles per second, because each profile is embedded as it's saved.

![Benchmark table from the v1.0.0 CI run](images/ci/06-benchmark-real-model.png)

Numbers vary a little from run to run on shared GitHub runners. The README's
[Performance benchmark](../README.md#performance-benchmark) section records an earlier run
(p50 13.9 ms → 18.9 ms). Tail latency (p95 and max) varies the most, which is why we report the
median as the headline number.

### 6. The release

![v1.0.0 release page](images/ci/04-release-v1.0.0.png)

## Reproducing these results

- **CI runs:** <https://github.com/ttsirinop/skillbridge/actions>. Coverage and benchmark tables
  also appear in each run's job summary (visible when signed in to GitHub).
- **Coverage locally:** `pytest --cov` (needs the database from the Install section).
- **Benchmark locally:** `python -m scripts.benchmark --yes`. **It deletes all data in the configured
  database**, so run it against a scratch database, never the demo one.
