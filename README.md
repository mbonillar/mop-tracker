# MOP Tracker

Flask + HTMX web app for tracking MOP tech review outcomes (Submitted / Passed / Failed), with a SQLite database and matplotlib charts. Replaces the Excel-based tracker: paste the raw daily note block and the app parses it into per-CHG records, or enter records manually. Metrics can be grouped by week, month, or year.

## Documentation

Design reference with logic diagrams: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Maintenance and troubleshooting runbook: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Features

The dashboard shows headline totals (submitted, passed, failed, pass rate, corrections) and four charts rendered server-side with matplotlib: pass rate trend, passed vs failed bars, first pass yield, and corrections by category. A dropdown regroups everything by week, month, or year via HTMX without a page reload. The Reviews page accepts a pasted daily note (same parsing logic as the spreadsheet's `Lines_Auto` sheet) or single manual entries, and the Corrections page tracks correction records with categories (Technical, Cosmetic, MMOP/Process, Other) matching the `Detail` sheet.

## Setup (local)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Run (local)

```bash
export PYTHONPATH=src
flask --app mop_tracker run --debug
# open http://127.0.0.1:5000
```

## Run (Docker)

```bash
docker compose up --build
# open http://localhost:8000
```

The SQLite files live in `./data/` (`mop_tracker.db` for tracker data, `users.db` for accounts), mounted into the container so data survives rebuilds.

## Authentication

All pages require login. Two roles exist and are deliberately separate: **admin** accounts can only manage users (the `/admin` page), and **user** accounts can only read/write tracker data. On first start the app creates a bootstrap admin (`MOP_ADMIN_USERNAME`/`MOP_ADMIN_PASSWORD`); if no password is configured, a random one is generated and printed once in the startup log (`docker compose logs mop-tracker`). Sign in as the admin, create your own data user, then sign in as that user to work with the tracker. The admin page also lets the admin rotate their own password (current password required). Passwords are stored as salted PBKDF2 hashes, never in plain text.

## Import existing Excel data

```bash
PYTHONPATH=src python3 scripts/import_excel.py path/to/MOPTracker.xlsx --db data/mop_tracker.db
```

The repo ships with `data/mop_tracker.db` already seeded from `MOPTracker051526.xlsx` (317 events, 95 corrections). Delete the file and re-run the importer to rebuild it.

## Environment variables

| Variable                  | Default                | Purpose                                   |
|---------------------------|------------------------|-------------------------------------------|
| `MOP_DATABASE_PATH`       | `data/mop_tracker.db`  | SQLite file for tracker data              |
| `MOP_USERS_DATABASE_PATH` | `data/users.db`        | Separate SQLite file for user accounts    |
| `MOP_SECRET_KEY`          | `dev-only-change-me`   | Flask session signing key — change it     |
| `MOP_LOG_LEVEL`           | `INFO`                 | Logging level                             |
| `MOP_ADMIN_USERNAME`      | `admin`                | Bootstrap admin account name              |
| `MOP_ADMIN_PASSWORD`      | *(unset)*              | Bootstrap admin password; if unset, a random one is generated and printed once in the startup log |

Copy `.env.example` to `.env` and adjust as needed.

## Tests

```bash
PYTHONPATH=src python3 -m pytest tests/ -q
```

## Project layout

```
src/mop_tracker/
├── __init__.py        # create_app() factory
├── config.py          # pydantic-settings config (MOP_* env vars)
├── db.py              # sqlite3 connection + schema
├── models.py          # dataclasses (ParsedEvent, PeriodMetrics, ...)
├── services/          # parser, review/correction CRUD, metrics, charts
├── blueprints/        # dashboard, reviews, corrections, charts (PNG)
├── templates/         # Jinja pages + HTMX partials
└── static/style.css
scripts/import_excel.py  # one-time Excel seed importer
tests/                   # pytest unit + HTTP smoke tests
```
