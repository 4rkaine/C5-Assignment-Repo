# Radiology workflow scaffold

**README:** how to install, run and test the server locally.
**[Architecture.md](Architecture.md):** how the system is built: tech stack, actors, roles, order lifecycle, data model, API endpoints and search notes.

## Install and run the server

Requires Python 3, Docker (for Redis) and a PostgreSQL instance.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && set -a && . ./.env && set +a    # Postgres creds go here
docker compose up -d                                    # Redis
.venv/bin/python manage.py migrate
.venv/bin/python manage.py seed_demo                    # demo users: desk@, staff@, rad1@, rad2@, admin@example.test
.venv/bin/python manage.py seed_procedures              # 22 procedures + report templates (re-runnable)
.venv/bin/python manage.py runserver
```

Run the background workers in separate terminals:

```bash
.venv/bin/celery -A config worker -l info
.venv/bin/celery -A config beat -l info                 # archive sweep
```

- Staff UI: `http://localhost:8000/`
- API docs: `http://localhost:8000/api/docs/`

**Dev login:** sign in with an email and the one-time code `9999`. While `OTP_FIXED_CODE` is set (the default), every code is `9999` and nothing is emailed. Do not run with `DEBUG` off and this setting on.

For production-style serving with gunicorn, run `python manage.py collectstatic` first.

## Run the tests

No Postgres or Redis is needed for the test suite:

```bash
DB_ENGINE=django.db.backends.sqlite3 DB_NAME=:memory: CELERY_TASK_ALWAYS_EAGER=1 python manage.py test
```

## Load testing (k6)

Install k6 once: `brew install k6`.

**1. Seed** (against the database your server uses; ~2-5 min on Postgres for 1M orders):
```bash
python manage.py seed_loadtest                    # 1,000,000 orders, 300,000 patients, 100 users
python manage.py seed_loadtest --reset            # wipe load-test rows first (only LT-/LTP-/@loadtest.test)
```
Users: `lt-rad-01..50`, `lt-desk-01..25`, `lt-staff-01..20`, `lt-admin-01..05` `@loadtest.test`, code `9999`.
Orders are 87% signed, 4% ordered, 3% assigned, 3% reporting, 2% cancelled, 1% amended, spread over 3 years, assigned across the 50 radiologists.

**2. Serve publicly over https** (a plain-http public URL will not work with DEBUG off, because session cookies are `Secure`):
```bash
DJANGO_DEBUG=0 DJANGO_ALLOWED_HOSTS=your.host DJANGO_CSRF_TRUSTED_ORIGINS=https://your.host \
  gunicorn config.wsgi -w 4 --threads 4 -b 0.0.0.0:8000
```

**3. Run** (from any machine; for honest latency run k6 from somewhere other than the server):
```bash
BASE_URL=https://your.host ./loadtest/run.sh search     # worklist + search p95 against 1M orders (20 VUs, ~4 min)
BASE_URL=https://your.host ./loadtest/run.sh mixed      # 100 VUs, 4 roles, logins/GETs/POSTs/PUTs/PATCHes (~6.5 min)
```
Each run prints a per-endpoint table (p50/p90/p95/p99, error %, PASS/FAIL against its p95 limit), saves everything to
`loadtest/results/logs/<run_id>/` (`k6.log` full output, `summary.json`, `summary.txt`, `meta.txt`) and appends one row per endpoint plus an
`overall` row to `loadtest/results/results.csv`. Exit code 99 means a threshold failed.

Knobs (env): `VUS RAMP DURATION THINK` (0 = no pauses), `SEARCH_ROLES=all`, `P95_READ_MS` (800) `P95_SEARCH_MS` (1000) `P95_WRITE_MS` (1500),
`SEEDED_ORDERS`/`SEEDED_PATIENTS` if you seeded different sizes, `K6_RAW=1` to keep every raw data point.
Extra k6 flags can follow `--` (for example `-- --http-debug`).

## Performance summary
Local runs (k6 and gunicorn on one laptop; 4 workers x 4 threads; Postgres, 1M orders / 300k patients). p95 in ms, from `loadtest/results/results.csv`.

| Metric | Baseline | After search rewrite | Latest (with multi-tenancy) |
|---|---|---|---|
| Search test (20 users), overall | 5,899 | 29 | 58 |
| Accession search | 7,201 | 18 | 19 |
| MRN search | 7,332 | 18 | 17 |
| Name search | 3,400 | 33 | 83 |
| Default worklist | 2,879 | 20 | 23 |
| Mixed test (100 users), overall | 70 | 13 | 15 |
| Mixed test, slowest single request | ~2,500 | 57 | not recorded |
| Search test: endpoints failing limits | 11 of 15 | 0 | 0 |
| Mixed test: endpoints failing limits | 1 (accession search, 3,986) | 0 | 0 |
| Error rate | 0.00% / 0.05% | 0.00% / 0.01% | 0.00% / 0.01% |

**What made it faster**
- Search resolves by term shape (accession/MRN exact; name prefix) instead of one OR across orders and patients, which had scanned the whole table.
- Active-first scope: lists and search cover only active orders unless `scope=all` or `status=` is given, with a small partial index over them.
- MRN and names stored uppercase, email lowercase, so lookups use plain btree indexes.
- Orders indexes cut from 10 (265 MB) to 6 (120 MB); API paging orders by `id`.
- Sessions moved to Redis; patient portal email lookup made exact and indexed.

Name search is the one metric that rose (33 to 83 ms) after the multi-tenancy change; every limit still passes. The baseline search run was the first valid one (an earlier run was discarded because cookies were being reset).
