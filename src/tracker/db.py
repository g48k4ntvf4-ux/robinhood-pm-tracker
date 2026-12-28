"""SQLite persistence and growth analytics for contract snapshots."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any

from .models import SnapshotResult

DEFAULT_DB_PATH = Path("data/tracker.db")

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    taken_at_utc TEXT NOT NULL,
    build_id TEXT,
    total_events INTEGER NOT NULL,
    active_events INTEGER NOT NULL,
    total_contracts INTEGER NOT NULL,
    tradable_contracts INTEGER NOT NULL,
    non_tradable_contracts INTEGER NOT NULL,
    combo_contracts INTEGER NOT NULL,
    total_volume REAL NOT NULL,
    total_open_interest REAL NOT NULL,
    categories_ok INTEGER NOT NULL,
    categories_total INTEGER NOT NULL,
    missing_layout_events_total INTEGER NOT NULL DEFAULT 0,
    new_contracts_seen INTEGER NOT NULL DEFAULT 0,
    volume_delta REAL NOT NULL DEFAULT 0,
    cumulative_volume REAL NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS snapshot_by_category (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    events_count INTEGER NOT NULL,
    active_events_count INTEGER NOT NULL,
    contracts_count INTEGER NOT NULL,
    tradable_contracts INTEGER NOT NULL,
    combo_contracts INTEGER NOT NULL,
    volume REAL NOT NULL,
    open_interest REAL NOT NULL,
    PRIMARY KEY (snapshot_id, category)
);

CREATE TABLE IF NOT EXISTS snapshot_by_exchange (
    snapshot_id INTEGER NOT NULL REFERENCES snapshots(id) ON DELETE CASCADE,
    exchange_name TEXT NOT NULL,
    exchange_source_id INTEGER,
    events_count INTEGER NOT NULL,
    contracts_count INTEGER NOT NULL,
    tradable_contracts INTEGER NOT NULL,
    combo_contracts INTEGER NOT NULL,
    volume REAL NOT NULL,
    open_interest REAL NOT NULL,
    PRIMARY KEY (snapshot_id, exchange_name)
);

CREATE TABLE IF NOT EXISTS contracts_seen (
    contract_id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    exchange_name TEXT NOT NULL,
    exchange_source_id INTEGER,
    is_combo INTEGER NOT NULL DEFAULT 0,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    first_tradability TEXT NOT NULL,
    last_tradability TEXT NOT NULL,
    open_date TEXT,
    expiration_date TEXT,
    prev_volume REAL NOT NULL DEFAULT 0,
    last_volume REAL NOT NULL DEFAULT 0,
    max_volume REAL NOT NULL DEFAULT 0,
    last_open_interest REAL NOT NULL DEFAULT 0,
    max_open_interest REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS archived_exchange_totals (
    exchange_name TEXT PRIMARY KEY,
    archived_contracts INTEGER NOT NULL DEFAULT 0,
    archived_volume REAL NOT NULL DEFAULT 0,
    archived_open_interest REAL NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_snapshots_taken_at ON snapshots(taken_at_utc);
CREATE INDEX IF NOT EXISTS idx_contracts_seen_exchange ON contracts_seen(exchange_name);
CREATE INDEX IF NOT EXISTS idx_contracts_seen_category ON contracts_seen(category);
CREATE INDEX IF NOT EXISTS idx_contracts_seen_first_seen ON contracts_seen(first_seen_at);
CREATE INDEX IF NOT EXISTS idx_contracts_seen_last_seen ON contracts_seen(last_seen_at);
"""


def _ensure_migrations(conn: sqlite3.Connection) -> None:
    """Apply additive column migrations for databases created with earlier versions."""
    snap_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(snapshots)").fetchall()
    }
    if "volume_delta" not in snap_cols:
        conn.execute(
            "ALTER TABLE snapshots ADD COLUMN volume_delta REAL NOT NULL DEFAULT 0"
        )
    if "cumulative_volume" not in snap_cols:
        conn.execute(
            "ALTER TABLE snapshots ADD COLUMN cumulative_volume REAL NOT NULL DEFAULT 0"
        )
        # Backfill cumulative_volume from total_volume for existing snapshots
        conn.execute(
            "UPDATE snapshots SET cumulative_volume = total_volume WHERE cumulative_volume = 0"
        )

    cs_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(contracts_seen)").fetchall()
    }
    for col in ("prev_volume", "last_volume", "max_volume", "last_open_interest", "max_open_interest"):
        if col not in cs_cols:
            conn.execute(
                f"ALTER TABLE contracts_seen ADD COLUMN {col} REAL NOT NULL DEFAULT 0"
            )
    conn.commit()


def connect(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open (and initialize if needed) the SQLite database."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_SQL)
    _ensure_migrations(conn)
    return conn


def save_snapshot(
    conn: sqlite3.Connection,
    snapshot: SnapshotResult,
    *,
    track_contracts: bool = True,
) -> tuple[int, int]:
    """Persist a SnapshotResult and return (snapshot_id, new_contracts_seen)."""
    new_contracts = 0
    volume_delta = 0.0
    cumulative_volume = snapshot.total_volume
    with conn:
        if track_contracts and snapshot.contracts:
            existing: dict[str, tuple[float, float]] = {
                row[0]: (float(row[1] or 0.0), float(row[2] or 0.0))
                for row in conn.execute(
                    "SELECT contract_id, max_volume, max_open_interest FROM contracts_seen"
                ).fetchall()
            }
            upsert_rows = []
            for c in snapshot.contracts:
                prev = existing.get(c.contract_id)
                if prev is None:
                    new_contracts += 1
                    prev_max_vol, prev_max_oi = 0.0, 0.0
                else:
                    prev_max_vol, prev_max_oi = prev
                if c.volume > prev_max_vol:
                    volume_delta += c.volume - prev_max_vol
                new_max_vol = max(prev_max_vol, c.volume)
                new_max_oi = max(prev_max_oi, c.open_interest)
                upsert_rows.append(
                    (
                        c.contract_id,
                        c.event_id,
                        c.symbol,
                        c.name,
                        c.category,
                        c.exchange_name,
                        c.exchange_source_id,
                        int(c.is_combo),
                        snapshot.taken_at_utc,
                        snapshot.taken_at_utc,
                        c.tradability,
                        c.tradability,
                        c.open_date,
                        c.expiration_date,
                        0.0,
                        c.volume,
                        new_max_vol,
                        c.open_interest,
                        new_max_oi,
                    )
                )

            conn.executemany(
                """
                INSERT INTO contracts_seen (
                    contract_id, event_id, symbol, name, category,
                    exchange_name, exchange_source_id, is_combo,
                    first_seen_at, last_seen_at,
                    first_tradability, last_tradability,
                    open_date, expiration_date,
                    prev_volume, last_volume, max_volume, last_open_interest, max_open_interest
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(contract_id) DO UPDATE SET
                    last_seen_at = excluded.last_seen_at,
                    last_tradability = excluded.last_tradability,
                    category = excluded.category,
                    exchange_name = excluded.exchange_name,
                    exchange_source_id = excluded.exchange_source_id,
                    prev_volume = contracts_seen.last_volume,
                    last_volume = excluded.last_volume,
                    max_volume = MAX(contracts_seen.max_volume, excluded.max_volume),
                    last_open_interest = excluded.last_open_interest,
                    max_open_interest = MAX(contracts_seen.max_open_interest, excluded.max_open_interest)
                """,
                upsert_rows,
            )

            # Strictly non-decreasing cumulative volume across all contracts ever seen (+ archived)
            row = conn.execute(
                """
                SELECT
                    (SELECT COALESCE(SUM(max_volume), 0) FROM contracts_seen)
                    + (SELECT COALESCE(SUM(archived_volume), 0) FROM archived_exchange_totals)
                """
            ).fetchone()
            cumulative_volume = float(row[0]) if row else snapshot.total_volume

            # If this is the very first snapshot with tracked volume, volume_delta is baseline (not growth)
            prev_snap_count = int(
                conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]
            )
            if prev_snap_count == 0:
                volume_delta = 0.0

        cur = conn.execute(
            """
            INSERT INTO snapshots (
                taken_at_utc, build_id,
                total_events, active_events,
                total_contracts, tradable_contracts, non_tradable_contracts, combo_contracts,
                total_volume, total_open_interest,
                categories_ok, categories_total, missing_layout_events_total,
                new_contracts_seen, volume_delta, cumulative_volume, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot.taken_at_utc,
                snapshot.build_id,
                snapshot.total_events,
                snapshot.active_events,
                snapshot.total_contracts,
                snapshot.tradable_contracts,
                snapshot.non_tradable_contracts,
                snapshot.combo_contracts,
                snapshot.total_volume,
                snapshot.total_open_interest,
                snapshot.categories_ok,
                snapshot.categories_total,
                snapshot.missing_layout_events_total,
                new_contracts,
                volume_delta,
                cumulative_volume,
                snapshot.notes,
            ),
        )
        snapshot_id = int(cur.lastrowid)

        conn.executemany(
            """
            INSERT INTO snapshot_by_category (
                snapshot_id, category, events_count, active_events_count,
                contracts_count, tradable_contracts, combo_contracts,
                volume, open_interest
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    snapshot_id,
                    r.key,
                    r.events_count,
                    r.active_events_count,
                    r.contracts_count,
                    r.tradable_contracts,
                    r.combo_contracts,
                    r.volume,
                    r.open_interest,
                )
                for r in snapshot.by_category
            ],
        )

        conn.executemany(
            """
            INSERT INTO snapshot_by_exchange (
                snapshot_id, exchange_name, exchange_source_id, events_count,
                contracts_count, tradable_contracts, combo_contracts,
                volume, open_interest
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    snapshot_id,
                    r.key,
                    r.source_id,
                    r.events_count,
                    r.contracts_count,
                    r.tradable_contracts,
                    r.combo_contracts,
                    r.volume,
                    r.open_interest,
                )
                for r in snapshot.by_exchange
            ],
        )

    return snapshot_id, new_contracts


def get_history(conn: sqlite3.Connection, limit: int = 30) -> list[dict[str, Any]]:
    """Return snapshots ordered chronologically (most recent `limit` rows)."""
    rows = conn.execute(
        """
        SELECT * FROM (
            SELECT * FROM snapshots ORDER BY id DESC LIMIT ?
        ) ORDER BY id ASC
        """,
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def get_latest_breakdowns(
    conn: sqlite3.Connection, snapshot_id: int
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (by_category, by_exchange) rows for a given snapshot_id."""
    cats = [
        dict(r)
        for r in conn.execute(
            """
            SELECT * FROM snapshot_by_category
            WHERE snapshot_id = ?
            ORDER BY contracts_count DESC
            """,
            (snapshot_id,),
        ).fetchall()
    ]
    exs = [
        dict(r)
        for r in conn.execute(
            """
            SELECT * FROM snapshot_by_exchange
            WHERE snapshot_id = ?
            ORDER BY contracts_count DESC
            """,
            (snapshot_id,),
        ).fetchall()
    ]
    return cats, exs


def get_exchange_series(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return exchange-level time series across all snapshots."""
    rows = conn.execute(
        """
        SELECT s.id AS snapshot_id, s.taken_at_utc,
               e.exchange_name, e.contracts_count, e.tradable_contracts,
               e.volume, e.open_interest
        FROM snapshot_by_exchange e
        JOIN snapshots s ON s.id = e.snapshot_id
        ORDER BY s.id ASC, e.exchange_name ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_cumulative_unique_contracts(conn: sqlite3.Connection) -> int:
    """Return total unique contracts ever observed (active + archived)."""
    row = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM contracts_seen)
            + (SELECT COALESCE(SUM(archived_contracts), 0) FROM archived_exchange_totals)
        """
    ).fetchone()
    return int(row[0]) if row else 0


def get_cumulative_volume(conn: sqlite3.Connection) -> float:
    """Return strictly non-decreasing cumulative volume across all contracts ever seen (+ archived)."""
    row = conn.execute(
        """
        SELECT
            (SELECT COALESCE(SUM(max_volume), 0) FROM contracts_seen)
            + (SELECT COALESCE(SUM(archived_volume), 0) FROM archived_exchange_totals)
        """
    ).fetchone()
    return float(row[0]) if row else 0.0


def get_cumulative_volume_by_exchange(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """Return cumulative volume (sum of max_volume + archived) grouped by exchange."""
    rows = conn.execute(
        """
        SELECT exchange_name,
               SUM(unique_contracts) AS unique_contracts,
               SUM(cumulative_volume) AS cumulative_volume,
               SUM(max_open_interest_sum) AS max_open_interest_sum
        FROM (
            SELECT exchange_name,
                   COUNT(*) AS unique_contracts,
                   COALESCE(SUM(max_volume), 0) AS cumulative_volume,
                   COALESCE(SUM(max_open_interest), 0) AS max_open_interest_sum
            FROM contracts_seen
            GROUP BY exchange_name
            UNION ALL
            SELECT exchange_name,
                   archived_contracts AS unique_contracts,
                   archived_volume AS cumulative_volume,
                   archived_open_interest AS max_open_interest_sum
            FROM archived_exchange_totals
        )
        GROUP BY exchange_name
        ORDER BY cumulative_volume DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def prune_old_contracts(
    conn: sqlite3.Connection,
    *,
    keep_days: float = 1.0,
    keep_top: int = 50,
    vacuum: bool = True,
) -> tuple[int, float]:
    """Archive expired contracts older than `keep_days` into archived_exchange_totals.

    Always retains the top `keep_top` highest-volume contracts in contracts_seen so
    "Top Contracts Overall" stays accurate forever. Returns (pruned_count, archived_volume).
    """
    from datetime import datetime, timedelta

    latest_row = conn.execute(
        "SELECT MAX(taken_at_utc) FROM snapshots"
    ).fetchone()
    if not latest_row or not latest_row[0]:
        return 0, 0.0

    latest_dt = datetime.fromisoformat(latest_row[0])
    cutoff_iso = (latest_dt - timedelta(days=keep_days)).isoformat()

    with conn:
        top_ids = [
            r[0]
            for r in conn.execute(
                "SELECT contract_id FROM contracts_seen ORDER BY max_volume DESC LIMIT ?",
                (keep_top,),
            ).fetchall()
        ]
        if top_ids:
            placeholders = ",".join("?" for _ in top_ids)
            where_sql = f"last_seen_at < ? AND contract_id NOT IN ({placeholders})"
            params: tuple[Any, ...] = (cutoff_iso, *top_ids)
        else:
            where_sql = "last_seen_at < ?"
            params = (cutoff_iso,)

        to_archive = conn.execute(
            f"""
            SELECT exchange_name,
                   COUNT(*) AS cnt,
                   COALESCE(SUM(max_volume), 0) AS vol,
                   COALESCE(SUM(max_open_interest), 0) AS oi
            FROM contracts_seen
            WHERE {where_sql}
            GROUP BY exchange_name
            """,
            params,
        ).fetchall()

        pruned_count = sum(int(r["cnt"]) for r in to_archive)
        archived_vol = sum(float(r["vol"]) for r in to_archive)
        if pruned_count == 0:
            return 0, 0.0

        conn.executemany(
            """
            INSERT INTO archived_exchange_totals (
                exchange_name, archived_contracts, archived_volume, archived_open_interest
            ) VALUES (?, ?, ?, ?)
            ON CONFLICT(exchange_name) DO UPDATE SET
                archived_contracts = archived_exchange_totals.archived_contracts + excluded.archived_contracts,
                archived_volume = archived_exchange_totals.archived_volume + excluded.archived_volume,
                archived_open_interest = archived_exchange_totals.archived_open_interest + excluded.archived_open_interest
            """,
            [(r["exchange_name"], r["cnt"], r["vol"], r["oi"]) for r in to_archive],
        )
        conn.execute(f"DELETE FROM contracts_seen WHERE {where_sql}", params)

    if vacuum:
        conn.execute("VACUUM")
    return pruned_count, archived_vol


def get_top_volume_movers(
    conn: sqlite3.Connection, latest_taken_at: str | None = None, limit: int = 20
) -> list[dict[str, Any]]:
    """Return contracts with the largest volume increase in the latest snapshot."""
    params: list[Any] = []
    where = "WHERE (last_volume - prev_volume) > 0"
    if latest_taken_at:
        where += " AND last_seen_at = ?"
        params.append(latest_taken_at)
    params.append(limit)
    rows = conn.execute(
        f"""
        SELECT contract_id, symbol, name, category, exchange_name,
               prev_volume, last_volume, (last_volume - prev_volume) AS volume_delta,
               max_volume, last_open_interest, last_tradability, expiration_date
        FROM contracts_seen
        {where}
        ORDER BY volume_delta DESC
        LIMIT ?
        """,
        tuple(params),
    ).fetchall()
    return [dict(r) for r in rows]


def get_top_contracts_all_time(
    conn: sqlite3.Connection, latest_taken_at: str | None = None, limit: int = 20
) -> list[dict[str, Any]]:
    """Return highest cumulative volume contracts ever seen."""
    rows = conn.execute(
        """
        SELECT contract_id, symbol, name, category, exchange_name,
               max_volume, last_volume, max_open_interest,
               last_seen_at, last_tradability, expiration_date
        FROM contracts_seen
        ORDER BY max_volume DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["is_active"] = bool(latest_taken_at and d.get("last_seen_at") == latest_taken_at)
        result.append(d)
    return result


def get_category_changes(
    conn: sqlite3.Connection, latest_id: int, prev_id: int | None
) -> list[dict[str, Any]]:
    """Return latest category breakdown enriched with deltas vs previous snapshot."""
    latest_cats, _ = get_latest_breakdowns(conn, latest_id)
    prev_map: dict[str, dict[str, Any]] = {}
    if prev_id is not None:
        prev_cats, _ = get_latest_breakdowns(conn, prev_id)
        prev_map = {r["category"]: r for r in prev_cats}

    enriched = []
    for c in latest_cats:
        p = prev_map.get(c["category"])
        enriched.append(
            {
                **c,
                "volume_delta": c["volume"] - p["volume"] if p else 0.0,
                "oi_delta": c["open_interest"] - p["open_interest"] if p else 0.0,
                "tradable_delta": c["tradable_contracts"] - p["tradable_contracts"] if p else 0,
                "events_delta": c["events_count"] - p["events_count"] if p else 0,
            }
        )
    return enriched


def get_exchange_changes(
    conn: sqlite3.Connection, latest_id: int, prev_id: int | None
) -> list[dict[str, Any]]:
    """Return cumulative + latest exchange metrics with deltas vs previous snapshot."""
    cum_rows = {r["exchange_name"]: r for r in get_cumulative_volume_by_exchange(conn)}
    _, latest_ex = get_latest_breakdowns(conn, latest_id)
    latest_map = {r["exchange_name"]: r for r in latest_ex}
    prev_map: dict[str, dict[str, Any]] = {}
    if prev_id is not None:
        _, prev_ex = get_latest_breakdowns(conn, prev_id)
        prev_map = {r["exchange_name"]: r for r in prev_ex}

    all_names = sorted(
        set(cum_rows) | set(latest_map),
        key=lambda n: cum_rows.get(n, {}).get("cumulative_volume", 0.0),
        reverse=True,
    )
    out = []
    for name in all_names:
        c = cum_rows.get(name, {})
        cur = latest_map.get(name, {})
        p = prev_map.get(name)
        cur_vol = float(cur.get("volume", 0.0))
        cur_oi = float(cur.get("open_interest", 0.0))
        cur_trad = int(cur.get("tradable_contracts", 0))
        out.append(
            {
                "exchange_name": name,
                "unique_contracts": int(c.get("unique_contracts", 0)),
                "cumulative_volume": float(c.get("cumulative_volume", 0.0)),
                "max_open_interest_sum": float(c.get("max_open_interest_sum", 0.0)),
                "open_volume": cur_vol,
                "open_interest": cur_oi,
                "tradable_contracts": cur_trad,
                "open_volume_delta": cur_vol - float(p["volume"]) if p else 0.0,
                "oi_delta": cur_oi - float(p["open_interest"]) if p else 0.0,
                "tradable_delta": cur_trad - int(p["tradable_contracts"]) if p else 0,
            }
        )
    return out


def export_snapshots(
    conn: sqlite3.Connection,
    *,
    fmt: str,
    out_path: Path,
) -> Path:
    """Export full snapshot history (plus breakdowns for JSON) to CSV or JSON."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    snapshots = [
        dict(r)
        for r in conn.execute("SELECT * FROM snapshots ORDER BY id ASC").fetchall()
    ]
    if fmt == "json":
        payload = {
            "cumulative_unique_contracts": get_cumulative_unique_contracts(conn),
            "cumulative_volume": get_cumulative_volume(conn),
            "cumulative_by_exchange": get_cumulative_volume_by_exchange(conn),
            "snapshots": snapshots,
            "exchange_series": get_exchange_series(conn),
        }
        if snapshots:
            cats, exs = get_latest_breakdowns(conn, snapshots[-1]["id"])
            payload["latest_by_category"] = cats
            payload["latest_by_exchange"] = exs
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return out_path

    if fmt == "csv":
        fieldnames = [
            "id",
            "taken_at_utc",
            "total_events",
            "active_events",
            "total_contracts",
            "tradable_contracts",
            "non_tradable_contracts",
            "combo_contracts",
            "total_volume",
            "volume_delta",
            "cumulative_volume",
            "total_open_interest",
            "new_contracts_seen",
            "categories_ok",
            "categories_total",
            "missing_layout_events_total",
            "build_id",
            "notes",
        ]
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in snapshots:
                writer.writerow({k: row.get(k) for k in fieldnames})
        return out_path

    raise ValueError(f"Unsupported export format: {fmt}")
