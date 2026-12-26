# Robinhood Prediction Markets Contract Tracker

**Live Dashboard:** [https://g48k4ntvf4-ux.github.io/robinhood-pm-tracker/](https://g48k4ntvf4-ux.github.io/robinhood-pm-tracker/) *(auto-updated hourly via GitHub Actions)*

A zero-dependency (Python stdlib) tracker that counts every contract currently listed and tradable on **Robinhood Prediction Markets** and stores historical snapshots in SQLite so you can measure growth over time.

## How it works

Robinhood does not publish a public REST API for its Prediction Markets catalog, so this tracker reads the structured Next.js SSR payload (`__NEXT_DATA__`) served on the public pages:

1. Fetches `https://robinhood.com/us/en/prediction-markets/` to discover all top-level navigation categories (`navigationNodes`).
2. Fetches each non-Featured category page concurrently (`https://robinhood.com/us/en/prediction-markets/<slug>/`), verifying that `selectedCategoryId` matches the expected node ID and checking that no `nodeLayouts` event IDs are missing from `events`.
3. Deduplicates **events** and **contracts** across all pages (since `Live`, `15 min`, and `Featured` overlap with topic/sport categories).
4. Splits counts by:
   - **Tradable** (`EVENT_CONTRACT_TRADABILITY_TRADABLE`) vs **non-tradable**
   - **Exchange venue** (`exchangeSource` verified from contract terms URLs):
     - `1` → `ForecastEx`
     - `2` → `KalshiEX`
     - `3` → `Rothera`
     - `4` → `CDNA` (Crypto.com | Derivatives North America)
   - **Category** (Pro Football, Men's Pro Basketball, Economics, Crypto, etc.)
   - **Volume** & **Open Interest** sums from `fundamentals`
5. Saves each snapshot to SQLite (`data/tracker.db`) and tracks every unique contract ID ever observed in `contracts_seen` so you can measure both point-in-time counts and cumulative listings / turnover.

## Quickstart

Requires Python 3.10+ (no third-party packages needed).

```bash
# Run without installing:
PYTHONPATH=src python3 -m tracker snapshot

# Or install editable so `rh-pm-tracker` is on PATH:
pip install -e .
rh-pm-tracker snapshot
```

### Commands

```bash
# Collect a live snapshot and save it to data/tracker.db
python3 -m tracker snapshot

# Preview counts without writing to the database
python3 -m tracker snapshot --dry-run

# Inspect the latest stored snapshot and breakdown
python3 -m tracker status

# View snapshot history and deltas over time
python3 -m tracker history --limit 30

# Export time series to CSV or JSON
python3 -m tracker export --format csv --out reports/snapshots.csv
python3 -m tracker export --format json --out reports/snapshots.json

# Generate a self-contained HTML dashboard with inline SVG charts
python3 -m tracker report --out reports/report.html
```

Pass `--db /path/to/custom.db` before the subcommand to use a different database file.

## Scheduling

- **Cron**: See [`scripts/cron.example`](scripts/cron.example) for a 6-hour schedule.
- **GitHub Actions**: See [`.github/workflows/snapshot.yml`](.github/workflows/snapshot.yml) for a daily workflow template.

## Database Schema

- `snapshots` — One row per run (timestamp, events, total/tradable/non-tradable/combo contracts, volume, open interest, new contracts seen, category health checks).
- `snapshot_by_category` — Per-category counts for each snapshot.
- `snapshot_by_exchange` — Per-exchange counts for each snapshot.
- `contracts_seen` — Deduplicated registry of every unique contract ID ever observed (`first_seen_at`, `last_seen_at`, `first_tradability`, `last_tradability`, `open_date`, `expiration_date`).

## Tests

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Notes & Caveats

- This project relies on Robinhood's **public web SSR payload**, not an official API. If Robinhood changes its page structure, `categories_ok / categories_total` and `missing_layout_events_total` in each snapshot will flag the issue immediately instead of silently storing partial counts.
- `build_id` is stored with every snapshot so you can spot frontend deploys if counts shift unexpectedly.
