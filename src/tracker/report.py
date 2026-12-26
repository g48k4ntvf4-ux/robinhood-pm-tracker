"""Self-contained HTML report generator for cumulative volume & contract growth."""

from __future__ import annotations

import html
import json
import sqlite3
from pathlib import Path

from .db import (
    get_cumulative_unique_contracts,
    get_cumulative_volume,
    get_cumulative_volume_by_exchange,
    get_exchange_series,
    get_history,
    get_latest_breakdowns,
)


def _fmt_int(value: float | int) -> str:
    return f"{int(round(value)):,}"


def _build_line_svg(
    snapshots: list[dict],
    key: str,
    color: str,
    width: int = 760,
    height: int = 220,
) -> str:
    if not snapshots:
        return "<p class='muted'>No snapshots yet.</p>"
    pad_l, pad_r, pad_t, pad_b = 86, 20, 18, 30
    values = [float(s.get(key) or 0) for s in snapshots]
    lo = min(values)
    hi = max(values)
    if lo == hi:
        pad = max(10.0, abs(lo) * 0.01)
        lo = max(0.0, lo - pad)
        hi = hi + pad
    span = hi - lo

    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    n = len(values)

    pts = []
    for i, v in enumerate(values):
        x = pad_l + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)
        y = pad_t + plot_h * (1 - (v - lo) / span)
        pts.append((x, y, v, snapshots[i]["taken_at_utc"]))

    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in pts)
    circles = "\n".join(
        f"<circle cx='{x:.1f}' cy='{y:.1f}' r='4.5' fill='{color}'>"
        f"<title>{html.escape(ts)}: {_fmt_int(v)}</title></circle>"
        for x, y, v, ts in pts
    )
    area_pts = (
        f"{pts[0][0]:.1f},{pad_t + plot_h:.1f} {polyline} "
        f"{pts[-1][0]:.1f},{pad_t + plot_h:.1f}"
    )

    y_ticks = []
    for step in range(4):
        frac = step / 3
        val = lo + span * frac
        yy = pad_t + plot_h * (1 - frac)
        y_ticks.append(
            f"<line x1='{pad_l}' y1='{yy:.1f}' x2='{width - pad_r}' y2='{yy:.1f}' "
            f"stroke='#e5e7eb' stroke-width='1' />"
            f"<text x='{pad_l - 8}' y='{yy + 4:.1f}' text-anchor='end' "
            f"font-size='11' fill='#6b7280'>{_fmt_int(val)}</text>"
        )

    first_lbl = html.escape(snapshots[0]["taken_at_utc"][:16].replace("T", " "))
    last_lbl = html.escape(snapshots[-1]["taken_at_utc"][:16].replace("T", " "))

    return f"""
    <svg viewBox="0 0 {width} {height}" class="chart" role="img" aria-label="{html.escape(key)} over time">
      {''.join(y_ticks)}
      <polygon points="{area_pts}" fill="{color}" fill-opacity="0.10" />
      <polyline points="{polyline}" fill="none" stroke="{color}" stroke-width="2.5" stroke-linejoin="round" />
      {circles}
      <text x="{pad_l}" y="{height - 8}" font-size="11" fill="#6b7280">{first_lbl} UTC</text>
      <text x="{width - pad_r}" y="{height - 8}" text-anchor="end" font-size="11" fill="#6b7280">{last_lbl} UTC</text>
    </svg>
    """


def generate_html_report(conn: sqlite3.Connection, out_path: Path) -> Path:
    """Write a self-contained HTML dashboard for the tracked SQLite database."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    snapshots = get_history(conn, limit=500)
    cumulative_unique = get_cumulative_unique_contracts(conn)
    cumulative_vol = get_cumulative_volume(conn)
    cum_ex = get_cumulative_volume_by_exchange(conn)
    latest = snapshots[-1] if snapshots else None
    prev = snapshots[-2] if len(snapshots) >= 2 else None
    cats, _exs = get_latest_breakdowns(conn, latest["id"]) if latest else ([], [])
    ex_series = get_exchange_series(conn)

    ex_colors = {
        "KalshiEX": "#0f766e",
        "Rothera": "#2563eb",
        "ForecastEx": "#d97706",
        "CDNA": "#7c3aed",
    }

    total_cum_vol = max(1.0, sum(r["cumulative_volume"] for r in cum_ex))
    ex_rows_html = ""
    for ex in cum_ex:
        pct = 100.0 * ex["cumulative_volume"] / total_cum_vol
        color = ex_colors.get(ex["exchange_name"], "#4b5563")
        note = " <span class='muted' title='Robinhood SSR reports volume=0 for ForecastEx; open interest is reported'>*</span>" if ex["exchange_name"] == "ForecastEx" and ex["cumulative_volume"] == 0 else ""
        ex_rows_html += (
            f"<tr>"
            f"<td><span class='dot' style='background:{color}'></span>{html.escape(ex['exchange_name'])}{note}</td>"
            f"<td class='num'>{ex['unique_contracts']:,}</td>"
            f"<td class='num'>{_fmt_int(ex['cumulative_volume'])}</td>"
            f"<td class='num'>{pct:.1f}%</td>"
            f"<td class='num'>{_fmt_int(ex['max_open_interest_sum'])}</td>"
            f"</tr>"
        )

    cat_rows_html = ""
    cats_by_vol = sorted(cats, key=lambda c: c["volume"], reverse=True)
    max_cat_vol = max((c["volume"] for c in cats_by_vol), default=1) or 1
    for c in cats_by_vol:
        bar_w = max(0.8, 100.0 * c["volume"] / max_cat_vol) if c["volume"] > 0 else 0.0
        cat_rows_html += (
            f"<tr>"
            f"<td>{html.escape(c['category'])}</td>"
            f"<td class='num'>{c['events_count']:,}</td>"
            f"<td class='num'>{c['tradable_contracts']:,}</td>"
            f"<td class='num'>{_fmt_int(c['volume'])}</td>"
            f"<td class='bar-cell'><div class='bar' style='width:{bar_w:.1f}%'></div></td>"
            f"<td class='num'>{_fmt_int(c['open_interest'])}</td>"
            f"</tr>"
        )

    embedded_json = json.dumps(
        {
            "snapshots": snapshots,
            "cumulative_volume": cumulative_vol,
            "cumulative_by_exchange": cum_ex,
            "exchange_series": ex_series,
            "latest_by_category": cats_by_vol,
        }
    ).replace("</", "<\\/")

    latest_ts = html.escape(latest["taken_at_utc"]) if latest else "No snapshots yet"
    vol_delta_val = f"+{_fmt_int(latest.get('volume_delta', 0))}" if latest else "—"
    open_vol_val = _fmt_int(latest["total_volume"]) if latest else "0"
    oi_val = _fmt_int(latest["total_open_interest"]) if latest else "0"
    tradable_val = f"{latest['tradable_contracts']:,}" if latest else "0"
    if latest and prev:
        d = latest["tradable_contracts"] - prev["tradable_contracts"]
        tradable_sub = f"Δ prev: {'+' if d >= 0 else ''}{d:,}"
    else:
        tradable_sub = "Baseline snapshot"

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Robinhood Prediction Markets — Cumulative Volume Tracker</title>
  <style>
    :root {{
      --bg: #f8fafc;
      --card: #ffffff;
      --text: #0f172a;
      --muted: #64748b;
      --border: #e2e8f0;
      --accent: #00a82d;
      --accent-2: #0f766e;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    .wrap {{ max-width: 1080px; margin: 0 auto; padding: 28px 20px 60px; }}
    header {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 12px; margin-bottom: 24px; }}
    h1 {{ font-size: 1.5rem; margin: 0; letter-spacing: -0.02em; }}
    .muted {{ color: var(--muted); font-size: 0.9rem; }}
    .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 22px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; }}
    .kpi-label {{ font-size: 0.78rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
    .kpi-val {{ font-size: 1.65rem; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
    .kpi-sub {{ font-size: 0.82rem; color: var(--muted); margin-top: 2px; }}
    .grid-2 {{ display: grid; grid-template-columns: 1fr; gap: 18px; margin-bottom: 22px; }}
    h2 {{ font-size: 1.05rem; margin: 0 0 12px; }}
    .chart {{ width: 100%; height: auto; display: block; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; }}
    th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
    th {{ font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.03em; color: var(--muted); font-weight: 600; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .dot {{ display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 7px; }}
    .bar-cell {{ width: 160px; }}
    .bar {{ height: 8px; border-radius: 4px; background: var(--accent); opacity: 0.85; }}
    footer {{ margin-top: 28px; font-size: 0.82rem; color: var(--muted); }}
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <h1>Robinhood Prediction Markets — Volume Tracker</h1>
      <div class="muted">Latest snapshot: <strong>{latest_ts}</strong> &middot; {len(snapshots)} snapshot(s)</div>
    </header>

    <section class="kpis">
      <div class="card">
        <div class="kpi-label">Cumulative Volume Tracked</div>
        <div class="kpi-val">{_fmt_int(cumulative_vol)}</div>
        <div class="kpi-sub">Δ latest run: {vol_delta_val} contracts</div>
      </div>
      <div class="card">
        <div class="kpi-label">Active Open Volume</div>
        <div class="kpi-val">{open_vol_val}</div>
        <div class="kpi-sub">Sum on currently listed contracts</div>
      </div>
      <div class="card">
        <div class="kpi-label">Open Interest</div>
        <div class="kpi-val">{oi_val}</div>
        <div class="kpi-sub">All active contracts combined</div>
      </div>
      <div class="card">
        <div class="kpi-label">Tradable Contracts</div>
        <div class="kpi-val">{tradable_val}</div>
        <div class="kpi-sub">{tradable_sub} &middot; {cumulative_unique:,} unique seen</div>
      </div>
    </section>

    <section class="grid-2">
      <div class="card">
        <h2>Cumulative Volume Traded (Non-Decreasing Since Start)</h2>
        {_build_line_svg(snapshots, "cumulative_volume", "#00a82d")}
      </div>
      <div class="card">
        <h2>Active Open Volume vs Time</h2>
        {_build_line_svg(snapshots, "total_volume", "#0f766e")}
      </div>
    </section>

    <section class="card" style="margin-bottom: 18px;">
      <h2>Cumulative Volume by Exchange (All Contracts Seen)</h2>
      <table>
        <thead>
          <tr>
            <th>Exchange</th>
            <th class="num">Unique Contracts</th>
            <th class="num">Cumulative Volume</th>
            <th class="num">Share</th>
            <th class="num">Max Open Int (sum)</th>
          </tr>
        </thead>
        <tbody>{ex_rows_html}</tbody>
      </table>
      <p class="muted" style="margin: 10px 0 0; font-size: 0.8rem;">
        * Robinhood's public SSR payload currently reports <code>volume: 0</code> for ForecastEx contracts while still reporting open interest.
      </p>
    </section>

    <section class="card">
      <h2>Latest Open Volume by Category</h2>
      <table>
        <thead>
          <tr>
            <th>Category</th>
            <th class="num">Events</th>
            <th class="num">Tradable</th>
            <th class="num">Open Volume</th>
            <th>Distribution</th>
            <th class="num">Open Interest</th>
          </tr>
        </thead>
        <tbody>{cat_rows_html}</tbody>
      </table>
    </section>

    <footer>
      Cumulative volume uses a per-contract high-water mark (<code>max_volume</code> in <code>contracts_seen</code>) so expired/settled markets never subtract from total volume traded since tracking started.
    </footer>
  </div>
  <script id="tracker-data" type="application/json">{embedded_json}</script>
</body>
</html>
"""
    out_path.write_text(page, encoding="utf-8")
    return out_path
