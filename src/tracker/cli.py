"""Command-line interface for the Robinhood Prediction Markets contract tracker."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .collector import collect_snapshot
from .db import (
    DEFAULT_DB_PATH,
    connect,
    export_snapshots,
    get_cumulative_unique_contracts,
    get_cumulative_volume,
    get_cumulative_volume_by_exchange,
    get_history,
    get_latest_breakdowns,
    prune_old_contracts,
    save_snapshot,
)
from .models import SnapshotResult
from .report import generate_html_report


def _print_snapshot_summary(
    snapshot: SnapshotResult,
    *,
    snapshot_id: int | None = None,
    new_contracts: int | None = None,
    prev_tradable: int | None = None,
    cumulative_volume: float | None = None,
    volume_delta: float | None = None,
) -> None:
    header = f"Snapshot #{snapshot_id}" if snapshot_id is not None else "Live Snapshot"
    print(f"\n{header} — {snapshot.taken_at_utc}")
    print("=" * 64)
    delta = ""
    if prev_tradable is not None:
        d = snapshot.tradable_contracts - prev_tradable
        delta = f" ({'+' if d >= 0 else ''}{d:,} vs prev)"
    if cumulative_volume is not None:
        vd = f" (+{volume_delta:,.0f} vs prev)" if volume_delta is not None else ""
        print(f"  Cumulative volume  : {cumulative_volume:,.0f}{vd}")
    print(f"  Open volume (sum)  : {snapshot.total_volume:,.0f}")
    print(f"  Open interest (sum): {snapshot.total_open_interest:,.0f}")
    print(f"  Tradable contracts : {snapshot.tradable_contracts:,}{delta}")
    print(f"  Total listed       : {snapshot.total_contracts:,}")
    print(f"  Non-tradable       : {snapshot.non_tradable_contracts:,}")
    print(f"  Combo contracts    : {snapshot.combo_contracts:,}")
    print(f"  Events (active/all): {snapshot.active_events:,} / {snapshot.total_events:,}")
    if new_contracts is not None:
        print(f"  New contracts seen : {new_contracts:,}")
    print(f"  Categories OK      : {snapshot.categories_ok}/{snapshot.categories_total}")
    if snapshot.missing_layout_events_total:
        print(f"  WARNING: {snapshot.missing_layout_events_total} layout event(s) missing from payload!")
    if snapshot.notes:
        print(f"  Notes              : {snapshot.notes}")

    print("\nBy Exchange (open snapshot):")
    print(f"  {'Exchange':<14} {'Events':>8} {'Tradable':>10} {'Volume':>15} {'Open Int':>13}")
    print("  " + "-" * 64)
    for row in snapshot.by_exchange:
        print(
            f"  {row.key:<14} {row.events_count:>8,} {row.tradable_contracts:>10,} "
            f"{row.volume:>15,.0f} {row.open_interest:>13,.0f}"
        )

    print("\nTop 12 Categories:")
    print(f"  {'Category':<28} {'Events':>7} {'Tradable':>9} {'Volume':>14}")
    print("  " + "-" * 62)
    for row in snapshot.by_category[:12]:
        print(
            f"  {row.key:<28} {row.events_count:>7,} {row.tradable_contracts:>9,} "
            f"{row.volume:>14,.0f}"
        )


def cmd_snapshot(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    history = get_history(conn, limit=1)
    prev_tradable = history[-1]["tradable_contracts"] if history else None

    print("Collecting live data from Robinhood Prediction Markets...")
    snap = collect_snapshot(max_workers=args.workers, timeout=args.timeout)

    if args.dry_run:
        _print_snapshot_summary(snap, prev_tradable=prev_tradable)
        print("\n(Dry run — not saved to database.)")
        return 0

    snapshot_id, new_contracts = save_snapshot(
        conn, snap, track_contracts=not args.no_contract_tracking
    )
    row = conn.execute(
        "SELECT cumulative_volume, volume_delta FROM snapshots WHERE id = ?",
        (snapshot_id,),
    ).fetchone()
    _print_snapshot_summary(
        snap,
        snapshot_id=snapshot_id,
        new_contracts=new_contracts,
        prev_tradable=prev_tradable,
        cumulative_volume=float(row["cumulative_volume"]) if row else None,
        volume_delta=float(row["volume_delta"]) if row else None,
    )
    print(f"\nSaved to {args.db}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    history = get_history(conn, limit=2)
    if not history:
        print(f"No snapshots found in {args.db}. Run `snapshot` first.")
        return 1
    latest = history[-1]
    prev = history[-2] if len(history) >= 2 else None
    cats, exs = get_latest_breakdowns(conn, latest["id"])
    cumulative = get_cumulative_unique_contracts(conn)
    cum_vol = get_cumulative_volume(conn)
    cum_ex = get_cumulative_volume_by_exchange(conn)

    print(f"\nLatest Snapshot (#{latest['id']}) — {latest['taken_at_utc']}")
    print("=" * 64)
    print(f"  Cumulative volume  : {cum_vol:,.0f} (+{latest.get('volume_delta', 0):,.0f} Δ)")
    print(f"  Open volume (sum)  : {latest['total_volume']:,.0f}")
    print(f"  Open interest (sum): {latest['total_open_interest']:,.0f}")
    delta = ""
    if prev:
        d = latest["tradable_contracts"] - prev["tradable_contracts"]
        delta = f" ({'+' if d >= 0 else ''}{d:,} vs #{prev['id']})"
    print(f"  Tradable contracts : {latest['tradable_contracts']:,}{delta}")
    print(f"  Total listed       : {latest['total_contracts']:,}")
    print(f"  Events (active/all): {latest['active_events']:,} / {latest['total_events']:,}")
    print(f"  Unique seen        : {cumulative:,} (since tracking started)")
    print(f"  Categories OK      : {latest['categories_ok']}/{latest['categories_total']}")
    if latest["notes"]:
        print(f"  Notes              : {latest['notes']}")

    print("\nCumulative Volume by Exchange (all contracts seen):")
    for r in cum_ex:
        print(
            f"  {r['exchange_name']:<14} unique={r['unique_contracts']:>7,} "
            f"cum_vol={r['cumulative_volume']:>15,.0f} max_oi={r['max_open_interest_sum']:>13,.0f}"
        )

    print("\nTop 10 Categories (latest open snapshot):")
    for r in cats[:10]:
        print(
            f"  {r['category']:<28} tradable={r['tradable_contracts']:>7,} "
            f"vol={r['volume']:>14,.0f}"
        )
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    rows = get_history(conn, limit=args.limit)
    if not rows:
        print(f"No snapshots found in {args.db}.")
        return 1

    print(
        f"\n{'ID':>4}  {'Taken At (UTC)':<20} {'Cumul. Volume':>15} {'Vol Delta':>12} "
        f"{'Open Vol':>14} {'Tradable':>9} {'Cats':>6}"
    )
    print("-" * 88)
    for r in rows:
        ts = r["taken_at_utc"][:19].replace("T", " ")
        cats = f"{r['categories_ok']}/{r['categories_total']}"
        print(
            f"{r['id']:>4}  {ts:<20} {r.get('cumulative_volume', r['total_volume']):>15,.0f} "
            f"{r.get('volume_delta', 0):>+12,.0f} {r['total_volume']:>14,.0f} "
            f"{r['tradable_contracts']:>9,} {cats:>6}"
        )
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    out = Path(args.out)
    export_snapshots(conn, fmt=args.format, out_path=out)
    print(f"Exported {args.format.upper()} to {out}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    out = Path(args.out)
    generate_html_report(conn, out)
    print(f"Generated HTML report at {out}")
    return 0


def cmd_prune(args: argparse.Namespace) -> int:
    conn = connect(args.db)
    pruned, archived_vol = prune_old_contracts(
        conn, keep_days=args.days, keep_top=args.keep_top, vacuum=not args.no_vacuum
    )
    print(
        f"Archived {pruned:,} expired contract(s) ({archived_vol:,.0f} volume) "
        f"older than {args.days} day(s) (kept top {args.keep_top})."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rh-pm-tracker",
        description="Track contract counts and growth on Robinhood Prediction Markets.",
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help=f"Path to SQLite database (default: {DEFAULT_DB_PATH})",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_snap = sub.add_parser("snapshot", help="Fetch a live snapshot and save to SQLite.")
    p_snap.add_argument("--workers", type=int, default=6, help="Concurrent category fetches (default: 6)")
    p_snap.add_argument("--timeout", type=int, default=20, help="HTTP timeout per request in seconds")
    p_snap.add_argument("--dry-run", action="store_true", help="Print results without saving to SQLite")
    p_snap.add_argument(
        "--no-contract-tracking",
        action="store_true",
        help="Skip upserting individual contract IDs into contracts_seen",
    )
    p_snap.set_defaults(func=cmd_snapshot)

    p_status = sub.add_parser("status", help="Show the latest stored snapshot.")
    p_status.set_defaults(func=cmd_status)

    p_hist = sub.add_parser("history", help="Show snapshot history table.")
    p_hist.add_argument("--limit", type=int, default=30, help="Max rows to show (default: 30)")
    p_hist.set_defaults(func=cmd_history)

    p_exp = sub.add_parser("export", help="Export time series to CSV or JSON.")
    p_exp.add_argument("--format", choices=["csv", "json"], default="csv")
    p_exp.add_argument("--out", default="reports/snapshots.csv", help="Output file path")
    p_exp.set_defaults(func=cmd_export)

    p_rep = sub.add_parser("report", help="Generate a self-contained HTML growth report.")
    p_rep.add_argument("--out", default="reports/report.html", help="Output HTML path")
    p_rep.set_defaults(func=cmd_report)

    p_prune = sub.add_parser(
        "prune",
        help="Archive expired contracts into summary totals to keep SQLite small.",
    )
    p_prune.add_argument("--days", type=float, default=1.0, help="Keep contracts seen in last N days (default: 1.0)")
    p_prune.add_argument("--keep-top", type=int, default=50, help="Always retain top N contracts by volume (default: 50)")
    p_prune.add_argument("--no-vacuum", action="store_true", help="Skip VACUUM after pruning")
    p_prune.set_defaults(func=cmd_prune)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
