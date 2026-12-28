"""Self-contained interactive HTML dashboard for cumulative volume & contract growth."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .db import (
    get_category_changes,
    get_cumulative_unique_contracts,
    get_cumulative_volume,
    get_exchange_changes,
    get_exchange_series,
    get_history,
    get_top_contracts_all_time,
    get_top_volume_movers,
)


def generate_html_report(conn: sqlite3.Connection, out_path: Path) -> Path:
    """Write a self-contained, interactive HTML dashboard for the tracked SQLite database."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    snapshots = get_history(conn, limit=20000)
    cumulative_unique = get_cumulative_unique_contracts(conn)
    cumulative_vol = get_cumulative_volume(conn)
    latest = snapshots[-1] if snapshots else None
    prev = snapshots[-2] if len(snapshots) >= 2 else None
    latest_id = latest["id"] if latest else None
    prev_id = prev["id"] if prev else None
    latest_ts = latest["taken_at_utc"] if latest else None

    ex_changes = get_exchange_changes(conn, latest_id, prev_id) if latest_id is not None else []
    cat_changes = get_category_changes(conn, latest_id, prev_id) if latest_id is not None else []
    cats_by_vol = sorted(cat_changes, key=lambda c: c["volume"], reverse=True)
    ex_series = get_exchange_series(conn)
    top_movers = get_top_volume_movers(conn, latest_ts, limit=20) if latest_ts else []
    top_all_time = get_top_contracts_all_time(conn, latest_ts, limit=20)

    payload = {
        "snapshots": snapshots,
        "cumulative_unique_contracts": cumulative_unique,
        "cumulative_volume": cumulative_vol,
        "exchange_changes": ex_changes,
        "exchange_series": ex_series,
        "latest_by_category": cats_by_vol,
        "top_movers": top_movers,
        "top_all_time": top_all_time,
    }
    embedded_json = json.dumps(payload).replace("</", "<\\/")

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Robinhood Prediction Markets — Live Volume Dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --bg: #f4f6f9;
      --surface: #ffffff;
      --surface-subtle: #f8fafc;
      --text: #0f172a;
      --text-secondary: #475569;
      --muted: #64748b;
      --border: #e2e8f0;
      --border-strong: #cbd5e1;
      --accent: #00a82d;
      --accent-soft: rgba(0, 168, 45, 0.12);
      --teal: #0f766e;
      --blue: #2563eb;
      --purple: #7c3aed;
      --amber: #d97706;
      --red: #dc2626;
      --red-soft: rgba(220, 38, 38, 0.10);
      --shadow: 0 1px 3px rgba(15, 23, 42, 0.05), 0 1px 2px rgba(15, 23, 42, 0.03);
      --radius: 14px;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #0b1120;
        --surface: #111827;
        --surface-subtle: #1e293b;
        --text: #f1f5f9;
        --text-secondary: #cbd5e1;
        --muted: #94a3b8;
        --border: #1f2937;
        --border-strong: #334155;
        --accent: #22c55e;
        --accent-soft: rgba(34, 197, 94, 0.14);
        --red: #f87171;
        --red-soft: rgba(248, 113, 113, 0.14);
        --shadow: 0 2px 6px rgba(0, 0, 0, 0.35);
      }}
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      font-family: "Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
      -webkit-font-smoothing: antialiased;
    }}
    .wrap {{ max-width: 1220px; margin: 0 auto; padding: 32px 20px 64px; }}

    /* Header */
    .topbar {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      flex-wrap: wrap;
      gap: 16px;
      margin-bottom: 24px;
    }}
    .brand {{ display: flex; align-items: center; gap: 12px; }}
    .brand-dot {{
      width: 12px; height: 12px; border-radius: 50%;
      background: var(--accent);
      box-shadow: 0 0 0 5px var(--accent-soft);
      flex-shrink: 0;
    }}
    h1 {{ font-size: 1.55rem; font-weight: 800; letter-spacing: -0.025em; margin: 0; }}
    .subtitle {{ color: var(--muted); font-size: 0.9rem; margin-top: 2px; }}
    .status-group {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .pill {{
      display: inline-flex; align-items: center; gap: 6px;
      padding: 6px 12px; border-radius: 999px;
      font-size: 0.8rem; font-weight: 500;
      background: var(--surface); border: 1px solid var(--border);
      color: var(--text-secondary);
      box-shadow: var(--shadow);
    }}
    .pill.ok {{ border-color: rgba(0, 168, 45, 0.35); color: var(--accent); font-weight: 600; }}
    .pill.warn {{ border-color: rgba(217, 119, 6, 0.45); color: var(--amber); font-weight: 600; }}

    /* KPI Grid */
    .kpis {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(185px, 1fr));
      gap: 14px;
      margin-bottom: 20px;
    }}
    .card {{
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 18px 20px;
      box-shadow: var(--shadow);
    }}
    .kpi {{ padding: 18px 20px 16px; display: flex; flex-direction: column; gap: 4px; }}
    .kpi-label {{
      font-size: 0.74rem; font-weight: 600;
      text-transform: uppercase; letter-spacing: 0.055em;
      color: var(--muted);
    }}
    .kpi-val {{
      font-size: 1.72rem; font-weight: 800; letter-spacing: -0.025em;
      font-variant-numeric: tabular-nums;
      line-height: 1.15;
    }}
    .kpi-exact {{ font-size: 0.78rem; color: var(--muted); font-variant-numeric: tabular-nums; }}
    .kpi-badge, .delta-pill {{
      display: inline-flex; align-items: center; gap: 4px;
      padding: 2px 8px; border-radius: 6px;
      font-size: 0.75rem; font-weight: 600; width: fit-content;
      font-variant-numeric: tabular-nums;
    }}
    .kpi-badge {{ margin-top: 6px; }}
    .badge-up {{ background: var(--accent-soft); color: var(--accent); }}
    .badge-flat {{ background: var(--surface-subtle); color: var(--muted); }}
    .badge-down {{ background: var(--red-soft); color: var(--red); }}

    .pos {{ color: var(--accent); font-weight: 600; }}
    .neg {{ color: var(--red); font-weight: 600; }}
    .flat {{ color: var(--muted); }}

    /* Toolbar */
    .section-head {{
      display: flex; justify-content: space-between; align-items: center;
      flex-wrap: wrap; gap: 10px; margin-bottom: 14px;
    }}
    h2 {{ font-size: 1.05rem; font-weight: 700; letter-spacing: -0.015em; margin: 0; }}
    .desc {{ font-size: 0.82rem; color: var(--muted); margin-top: 2px; }}
    .seg {{
      display: inline-flex; background: var(--surface-subtle);
      border: 1px solid var(--border); border-radius: 9px; padding: 3px; gap: 2px;
    }}
    .seg button {{
      border: 0; background: transparent; color: var(--muted);
      font: inherit; font-size: 0.78rem; font-weight: 600;
      padding: 5px 11px; border-radius: 6px; cursor: pointer;
      transition: all 0.15s ease;
    }}
    .seg button:hover {{ color: var(--text); }}
    .seg button.active {{
      background: var(--surface); color: var(--text);
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.10);
    }}

    /* Chart Layout */
    .grid-2 {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
      margin-bottom: 20px;
    }}
    @media (max-width: 900px) {{
      .grid-2 {{ grid-template-columns: 1fr; }}
    }}
    .mb-20 {{ margin-bottom: 20px; }}
    .chart-box {{ position: relative; width: 100%; }}
    svg.chart {{ width: 100%; height: auto; display: block; overflow: visible; }}
    .legend {{
      display: flex; flex-wrap: wrap; gap: 14px;
      margin-top: 10px; font-size: 0.8rem; color: var(--text-secondary);
    }}
    .legend-item {{ display: inline-flex; align-items: center; gap: 6px; }}
    .swatch {{ width: 10px; height: 10px; border-radius: 3px; display: inline-block; }}

    /* Tooltip */
    .tooltip {{
      position: fixed; pointer-events: none; z-index: 50;
      background: #0f172a; color: #f8fafc;
      padding: 9px 12px; border-radius: 9px;
      font-size: 0.78rem; line-height: 1.45;
      box-shadow: 0 10px 25px rgba(0, 0, 0, 0.25);
      opacity: 0; transform: translate(-50%, -115%);
      transition: opacity 0.1s ease;
      white-space: nowrap;
      font-variant-numeric: tabular-nums;
    }}
    .tooltip strong {{ display: block; font-size: 0.84rem; margin-bottom: 2px; color: #ffffff; }}
    .tooltip .tt-row {{ display: flex; justify-content: space-between; gap: 14px; }}
    .tooltip .tt-dot {{ display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 5px; }}

    /* Tables */
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.86rem; }}
    th, td {{ padding: 10px 11px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }}
    th {{
      font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.045em;
      color: var(--muted); font-weight: 600; background: var(--surface-subtle);
    }}
    th.sortable {{ cursor: pointer; user-select: none; }}
    th.sortable:hover {{ color: var(--text); }}
    tbody tr:hover {{ background: var(--surface-subtle); }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .bar-cell {{ width: 130px; min-width: 90px; }}
    .bar-track {{ height: 8px; border-radius: 999px; background: var(--surface-subtle); overflow: hidden; }}
    .bar-fill {{ height: 100%; border-radius: 999px; background: var(--accent); }}
    .search-input {{
      font: inherit; font-size: 0.84rem;
      padding: 7px 12px; border-radius: 8px;
      border: 1px solid var(--border-strong);
      background: var(--surface); color: var(--text);
      width: 220px; outline: none;
    }}
    .search-input:focus {{ border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }}
    .tag {{
      display: inline-block; padding: 2px 7px; border-radius: 5px;
      font-size: 0.72rem; font-weight: 600;
      background: var(--surface-subtle); color: var(--text-secondary);
    }}
    .tag-active {{ background: var(--accent-soft); color: var(--accent); }}
    .tag-expired {{ background: var(--surface-subtle); color: var(--muted); }}
    .contract-name {{ max-width: 260px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    .sym {{ font-size: 0.72rem; color: var(--muted); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}

    /* Explainer */
    .explainer {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px; margin-top: 20px;
    }}
    .explainer-item h3 {{ font-size: 0.86rem; margin: 0 0 4px; color: var(--text); }}
    .explainer-item p {{ font-size: 0.8rem; margin: 0; color: var(--muted); line-height: 1.5; }}

    /* Fee estimator */
    .fee-kpis {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
      gap: 12px; margin-bottom: 16px;
    }}
    .fee-box {{
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 13px 15px;
    }}
    .fee-box .kpi-val {{ font-size: 1.4rem; margin-top: 2px; }}
    .fee-controls {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 14px; padding: 14px 16px;
      background: var(--surface-subtle);
      border: 1px solid var(--border);
      border-radius: 10px;
    }}
    .slider-row {{ display: flex; flex-direction: column; gap: 6px; }}
    .slider-head {{ display: flex; justify-content: space-between; font-size: 0.8rem; font-weight: 600; color: var(--text-secondary); }}
    .slider-head span:last-child {{ color: var(--accent); font-variant-numeric: tabular-nums; }}
    input[type="range"] {{ width: 100%; accent-color: var(--accent); cursor: pointer; }}

    footer {{
      margin-top: 26px; padding-top: 16px;
      border-top: 1px solid var(--border);
      font-size: 0.8rem; color: var(--muted);
      display: flex; justify-content: space-between; flex-wrap: wrap; gap: 10px;
    }}
    .empty-msg {{ color: var(--muted); font-size: 0.86rem; padding: 24px 0; text-align: center; }}
  </style>
</head>
<body>
  <div class="wrap">
    <header class="topbar">
      <div>
        <div class="brand">
          <span class="brand-dot"></span>
          <h1>Robinhood Prediction Markets</h1>
        </div>
        <div class="subtitle">Detailed volume movement, period deltas &amp; contract growth across KalshiEX, Rothera, CDNA, and ForecastEx</div>
      </div>
      <div class="status-group" id="status-pills"></div>
    </header>

    <section class="kpis" id="kpi-grid"></section>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Volume &amp; Contract Changes by Period (1H / 6H / 1D / 1W / 1M / All)</h2>
          <div class="desc">Compares the latest snapshot against the closest prior snapshot for each window. Shows actual span while history builds.</div>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Window</th>
              <th>Actual Span</th>
              <th class="num">Cumul. Vol Added</th>
              <th class="num">Avg Vol / Hour</th>
              <th class="num">Open Vol Δ</th>
              <th class="num">Open Int Δ</th>
              <th class="num">Tradable Δ</th>
              <th class="num">Events Δ</th>
            </tr>
          </thead>
          <tbody id="period-tbody"></tbody>
        </table>
      </div>
    </section>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Estimated Robinhood Commission Fees</h2>
          <div class="desc">Uses Robinhood's published formula: <code>10% &times; P &times; (1&minus;P)</code> Standard, <code>5% &times; P &times; (1&minus;P)</code> Gold per contract (excludes the <code>$0.01</code> exchange fee).</div>
        </div>
        <span class="pill" id="fee-per-contract-pill">1.88&cent; / contract</span>
      </div>
      <div class="fee-kpis" id="fee-kpis"></div>
      <div class="fee-controls">
        <div class="slider-row">
          <div class="slider-head"><span>Avg. Contract Price (P)</span><span id="lbl-price">50&cent;</span></div>
          <input id="sl-price" type="range" min="5" max="95" step="1" value="50" />
        </div>
        <div class="slider-row">
          <div class="slider-head"><span>Gold Subscriber Mix</span><span id="lbl-gold">50%</span></div>
          <input id="sl-gold" type="range" min="0" max="100" step="5" value="50" />
        </div>
        <div class="slider-row">
          <div class="slider-head"><span>Est. Robinhood Share of Volume</span><span id="lbl-share">25%</span></div>
          <input id="sl-share" type="range" min="5" max="100" step="5" value="25" />
        </div>
      </div>
      <div class="desc" style="margin-top: 10px;">
        <strong>Why sliders?</strong> Tracked volume is <em>total exchange-level volume</em> on contracts listed on Robinhood — Robinhood does not publish its exact share per contract or exact trade prices. Adjust these assumptions to model Robinhood's commission revenue.
      </div>
    </section>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Cumulative Volume Over Time</h2>
          <div class="desc">Strictly non-decreasing total contracts bought &amp; sold across every market seen since tracking started.</div>
        </div>
        <div class="seg" id="range-buttons">
          <button data-range="24" type="button">24H</button>
          <button data-range="168" type="button">7D</button>
          <button data-range="720" type="button">30D</button>
          <button data-range="2160" type="button">90D</button>
          <button data-range="8760" type="button">1Y</button>
          <button data-range="0" type="button" class="active">All</button>
        </div>
      </div>
      <div class="chart-box" id="chart-cum-vol"></div>
    </section>

    <div class="grid-2">
      <section class="card">
        <div class="section-head">
          <div>
            <h2>Volume Added Per Snapshot</h2>
            <div class="desc">New contracts traded between each hourly run.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-vol-delta"></div>
      </section>

      <section class="card">
        <div class="section-head">
          <div>
            <h2>Open Volume by Exchange</h2>
            <div class="desc">Active open volume split across venues over time.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-exchanges"></div>
        <div class="legend" id="exchange-legend"></div>
      </section>
    </div>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Total Open Volume at Snapshot Time</h2>
          <div class="desc">Point-in-time total volume of all currently open contracts (auto-scaled so ups and downs are easy to see as games open and settle).</div>
        </div>
      </div>
      <div class="chart-box" id="chart-open-vol"></div>
    </section>

    <div class="grid-2">
      <section class="card">
        <div class="section-head">
          <div>
            <h2>Open Interest Over Time</h2>
            <div class="desc">Unsettled contracts currently held across open markets (auto-scaled).</div>
          </div>
        </div>
        <div class="chart-box" id="chart-oi"></div>
      </section>

      <section class="card">
        <div class="section-head">
          <div>
            <h2>Tradable Contracts Over Time</h2>
            <div class="desc">Open tradable contract count across all 29 categories.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-contracts"></div>
      </section>
    </div>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Exchange Volume Share Over Time (%)</h2>
          <div class="desc">Where open volume comes from at each snapshot (100% stacked). Hover to inspect exact % share and shift vs baseline.</div>
        </div>
      </div>
      <div class="chart-box" id="chart-exchange-share"></div>
      <div class="legend" id="exchange-share-legend"></div>
      <div class="table-wrap" style="margin-top: 16px;">
        <table>
          <thead>
            <tr>
              <th>Exchange</th>
              <th class="num">Current Share</th>
              <th class="num">Share Δ Prev</th>
              <th class="num">Share Δ 1D</th>
              <th class="num">Share Δ 1W</th>
              <th class="num">Share Δ All</th>
              <th class="num">Vol % Δ (All)</th>
            </tr>
          </thead>
          <tbody id="exchange-shift-tbody"></tbody>
        </table>
      </div>
      <div class="desc" style="margin-top: 8px;">
        <code>pp</code> = percentage-point shift in share of total open volume (e.g. moving from 18.8% to 19.1% is <strong>+0.30 pp</strong>). Negative values mean that exchange lost share; positive means it gained share.
      </div>
    </section>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Exchange Volume &amp; Movement</h2>
          <div class="desc">Cumulative high-water mark plus latest run changes for each venue.</div>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Exchange</th>
              <th class="num">Unique</th>
              <th class="num">Cumul. Vol</th>
              <th class="num">Share</th>
              <th class="bar-cell">Weight</th>
              <th class="num">Open Vol</th>
              <th class="num">Open Vol Δ</th>
              <th class="num">Open Int</th>
              <th class="num">OI Δ</th>
              <th class="num">Tradable Δ</th>
            </tr>
          </thead>
          <tbody id="exchange-tbody"></tbody>
        </table>
      </div>
      <div class="desc" style="margin-top:10px;">
        * Robinhood's public web data currently reports <code>volume: 0</code> for ForecastEx contracts while still reporting open interest.
      </div>
    </section>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Category Volume &amp; Movement</h2>
          <div class="desc">Click any column header to sort by volume, open interest, or latest run change (Δ).</div>
        </div>
        <input class="search-input" id="cat-search" type="search" placeholder="Filter categories..." aria-label="Filter categories" />
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th class="sortable" data-sort="category">Category</th>
              <th class="num sortable" data-sort="events_count">Events</th>
              <th class="num sortable" data-sort="tradable_contracts">Tradable</th>
              <th class="num sortable" data-sort="tradable_delta">Trad. Δ</th>
              <th class="num sortable" data-sort="volume">Open Vol</th>
              <th class="num sortable" data-sort="volume_delta">Vol Δ</th>
              <th class="bar-cell">Distribution</th>
              <th class="num sortable" data-sort="open_interest">Open Int</th>
              <th class="num sortable" data-sort="oi_delta">OI Δ</th>
            </tr>
          </thead>
          <tbody id="cat-tbody"></tbody>
        </table>
      </div>
    </section>

    <div class="grid-2">
      <section class="card">
        <div class="section-head">
          <div>
            <h2>Top Volume Movers (Latest Run)</h2>
            <div class="desc">Contracts with the biggest jump in volume since the previous snapshot.</div>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Contract</th>
                <th>Exchange</th>
                <th class="num">Vol Δ</th>
                <th class="num">Total Vol</th>
                <th class="num">Open Int</th>
              </tr>
            </thead>
            <tbody id="movers-tbody"></tbody>
          </table>
        </div>
      </section>

      <section class="card">
        <div class="section-head">
          <div>
            <h2>Top Contracts Overall (All-Time Seen)</h2>
            <div class="desc">Largest markets tracked so far, including expired ones.</div>
          </div>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Contract</th>
                <th>Status</th>
                <th>Exchange</th>
                <th class="num">Peak Vol</th>
                <th class="num">Peak OI</th>
              </tr>
            </thead>
            <tbody id="top-all-tbody"></tbody>
          </table>
        </div>
      </section>
    </div>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Daily Rollup</h2>
          <div class="desc">Aggregated daily volume added, average pace, and ending totals (grouped by local date).</div>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th class="num">Snapshots</th>
              <th class="num">Vol Added</th>
              <th class="num">Avg Vol / Hr</th>
              <th class="num">End Cumul. Vol</th>
              <th class="num">OI Range</th>
              <th class="num">Tradable Range</th>
            </tr>
          </thead>
          <tbody id="daily-tbody"></tbody>
        </table>
      </div>
    </section>

    <section class="card mb-20">
      <div class="section-head">
        <div>
          <h2>Snapshot History</h2>
          <div class="desc">Most recent automated runs (times shown in your local timezone).</div>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>#</th>
              <th>Captured (Local Time)</th>
              <th class="num">Cumulative Vol</th>
              <th class="num">Vol Δ</th>
              <th class="num">Open Vol</th>
              <th class="num">Open Interest</th>
              <th class="num">Tradable</th>
              <th class="num">Status</th>
            </tr>
          </thead>
          <tbody id="history-tbody"></tbody>
        </table>
      </div>
    </section>

    <section class="explainer">
      <div class="card explainer-item">
        <h3>Cumulative Volume vs Open Volume</h3>
        <p><strong>Cumulative Volume</strong> keeps every contract's peak volume (<code>max_volume</code>) so expired games never subtract from your total. <strong>Open Volume</strong> only sums markets trading right now.</p>
      </div>
      <div class="card explainer-item">
        <h3>1H / 1D / 1W Period Changes</h3>
        <p><strong>Cumul. Vol Added</strong> is always positive or zero (total traded in that window). <strong>Open Vol Δ</strong>, <strong>OI Δ</strong>, and <strong>Tradable Δ</strong> can go negative when major events settle.</p>
      </div>
      <div class="card explainer-item">
        <h3>Top Volume Movers</h3>
        <p>Populates automatically starting with the next scheduled run after <code>prev_volume</code> tracking is recorded, showing the exact individual contracts driving each hour's volume jump.</p>
      </div>
    </section>

    <footer>
      <span>Source: Robinhood public prediction markets catalog (KalshiEX, Rothera, CDNA, ForecastEx). Numbers reflect exchange-level volume on contracts listed on Robinhood.</span>
      <span>Auto-updated hourly via GitHub Actions</span>
    </footer>
  </div>

  <div class="tooltip" id="tooltip"></div>
  <script id="tracker-data" type="application/json">{embedded_json}</script>
  <script>
  (function () {{
    const DATA = JSON.parse(document.getElementById("tracker-data").textContent);
    const SNAPSHOTS = DATA.snapshots || [];
    const EX_SERIES = DATA.exchange_series || [];
    const EX_CHANGES = DATA.exchange_changes || [];
    const CATS = DATA.latest_by_category || [];
    const MOVERS = DATA.top_movers || [];
    const TOP_ALL = DATA.top_all_time || [];

    const EX_COLORS = {{
      "KalshiEX": "#0f766e",
      "Rothera": "#2563eb",
      "CDNA": "#7c3aed",
      "ForecastEx": "#d97706"
    }};

    const tooltip = document.getElementById("tooltip");

    function fmtCompact(n) {{
      const v = Number(n || 0);
      const abs = Math.abs(v);
      if (abs >= 1e9) return (v / 1e9).toFixed(2) + "B";
      if (abs >= 1e6) return (v / 1e6).toFixed(2) + "M";
      if (abs >= 1e3) return (v / 1e3).toFixed(1) + "K";
      return Math.round(v).toLocaleString();
    }}

    function fmtSigned(n) {{
      const v = Number(n || 0);
      if (v > 0) return "+" + fmtCompact(v);
      if (v < 0) return fmtCompact(v);
      return "0";
    }}

    function signedCls(n) {{
      const v = Number(n || 0);
      if (v > 0) return "pos";
      if (v < 0) return "neg";
      return "flat";
    }}

    function fmtInt(n) {{
      return Math.round(Number(n || 0)).toLocaleString();
    }}

    function fmtSpan(ms) {{
      const mins = Math.max(0, Math.round(ms / 60000));
      if (mins < 60) return mins + "m";
      const hrs = mins / 60;
      if (hrs < 48) return hrs.toFixed(1).replace(/\\.0$/, "") + "h";
      return (hrs / 24).toFixed(1).replace(/\\.0$/, "") + "d";
    }}

    function fmtLocal(iso, withYear) {{
      const d = new Date(iso);
      if (isNaN(d)) return iso;
      return d.toLocaleString(undefined, {{
        month: "short",
        day: "numeric",
        ...(withYear ? {{ year: "numeric" }} : {{}}),
        hour: "numeric",
        minute: "2-digit"
      }});
    }}

    function localDayKey(iso) {{
      const d = new Date(iso);
      if (isNaN(d)) return iso.slice(0, 10);
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      return `${{y}}-${{m}}-${{day}}`;
    }}

    function showTip(evt, html) {{
      tooltip.innerHTML = html;
      tooltip.style.left = evt.clientX + "px";
      tooltip.style.top = evt.clientY + "px";
      tooltip.style.opacity = "1";
    }}

    function hideTip() {{ tooltip.style.opacity = "0"; }}

    function escapeHtml(s) {{
      return String(s).replace(/[&<>"']/g, (c) => ({{
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }}[c]));
    }}

    // Status Pills
    const latest = SNAPSHOTS[SNAPSHOTS.length - 1];
    const prev = SNAPSHOTS.length >= 2 ? SNAPSHOTS[SNAPSHOTS.length - 2] : null;
    const pillsEl = document.getElementById("status-pills");
    if (latest) {{
      const ok = latest.categories_ok === latest.categories_total;
      pillsEl.innerHTML = `
        <span class="pill ${{ok ? "ok" : "warn"}}">${{ok ? "●" : "▲"}} ${{latest.categories_ok}}/${{latest.categories_total}} categories OK</span>
        <span class="pill">${{SNAPSHOTS.length}} snapshot${{SNAPSHOTS.length === 1 ? "" : "s"}}</span>
        <span class="pill">Updated ${{escapeHtml(fmtLocal(latest.taken_at_utc, false))}}</span>
      `;
    }} else {{
      pillsEl.innerHTML = `<span class="pill warn">No snapshots recorded yet</span>`;
    }}

    // KPI Cards
    function badge(diff, suffix) {{
      if (diff === null || diff === undefined) return `<span class="kpi-badge badge-flat">Baseline</span>`;
      if (diff > 0) return `<span class="kpi-badge badge-up">▲ +${{fmtCompact(diff)}}${{suffix || ""}}</span>`;
      if (diff < 0) return `<span class="kpi-badge badge-down">▼ ${{fmtCompact(diff)}}${{suffix || ""}}</span>`;
      return `<span class="kpi-badge badge-flat">— No change</span>`;
    }}

    if (latest) {{
      const pctDelta = prev && prev.cumulative_volume > 0
        ? ` (${{(100 * latest.volume_delta / prev.cumulative_volume).toFixed(2)}}%)`
        : "";
      const kpis = [
        {{
          label: "Cumulative Volume",
          val: fmtCompact(DATA.cumulative_volume),
          exact: fmtInt(DATA.cumulative_volume) + " contracts",
          b: prev ? badge(latest.volume_delta, pctDelta) : badge(null)
        }},
        {{
          label: "Latest Vol Added",
          val: prev ? "+" + fmtCompact(latest.volume_delta) : "—",
          exact: prev ? fmtInt(latest.volume_delta) + " since prev run" : "Waiting for 2nd run",
          b: `<span class="kpi-badge badge-flat">Per-snapshot activity</span>`
        }},
        {{
          label: "Active Open Volume",
          val: fmtCompact(latest.total_volume),
          exact: fmtInt(latest.total_volume) + " open now",
          b: badge(prev ? latest.total_volume - prev.total_volume : null)
        }},
        {{
          label: "Open Interest",
          val: fmtCompact(latest.total_open_interest),
          exact: fmtInt(latest.total_open_interest) + " unsettled",
          b: badge(prev ? latest.total_open_interest - prev.total_open_interest : null)
        }},
        {{
          label: "Tradable Contracts",
          val: fmtInt(latest.tradable_contracts),
          exact: `of ${{fmtInt(latest.total_contracts)}} listed`,
          b: badge(prev ? latest.tradable_contracts - prev.tradable_contracts : null)
        }},
        {{
          label: "Unique Contracts Seen",
          val: fmtInt(DATA.cumulative_unique_contracts),
          exact: `${{fmtInt(latest.new_contracts_seen)}} new in latest run`,
          b: `<span class="kpi-badge badge-flat">${{fmtInt(latest.total_events)}} active events</span>`
        }}
      ];
      document.getElementById("kpi-grid").innerHTML = kpis.map((k) => `
        <div class="card kpi">
          <div class="kpi-label">${{k.label}}</div>
          <div class="kpi-val">${{k.val}}</div>
          <div class="kpi-exact">${{k.exact}}</div>
          ${{k.b}}
        </div>
      `).join("");
    }}

    // Period Changes Table (1H, 6H, 24H/1D, 7D/1W, 30D/1M, All)
    const periodEl = document.getElementById("period-tbody");
    if (latest) {{
      const latestMs = Date.parse(latest.taken_at_utc);
      const first = SNAPSHOTS[0];
      const windows = [
        {{ label: "1 Hour (1H)", hours: 1 }},
        {{ label: "6 Hours (6H)", hours: 6 }},
        {{ label: "1 Day (24H)", hours: 24 }},
        {{ label: "1 Week (7D)", hours: 168 }},
        {{ label: "30 Days (1M)", hours: 720 }},
        {{ label: "All Time", hours: 0 }}
      ];
      periodEl.innerHTML = windows.map((w) => {{
        let ref = first;
        if (w.hours > 0) {{
          const targetMs = latestMs - w.hours * 3600 * 1000;
          // pick snapshot closest to targetMs (preferring at-or-before when available)
          const before = SNAPSHOTS.filter((s) => Date.parse(s.taken_at_utc) <= targetMs);
          if (before.length) {{
            ref = before[before.length - 1];
          }} else {{
            ref = first;
          }}
        }}
        const spanMs = Math.max(0, latestMs - Date.parse(ref.taken_at_utc));
        const spanHrs = spanMs / 3600000;
        const partial = w.hours > 0 && spanHrs < w.hours * 0.8;
        const cumAdded = latest.cumulative_volume - ref.cumulative_volume;
        const openVolD = latest.total_volume - ref.total_volume;
        const oiD = latest.total_open_interest - ref.total_open_interest;
        const tradD = latest.tradable_contracts - ref.tradable_contracts;
        const evD = latest.total_events - ref.total_events;
        const rateHr = spanHrs >= 0.05 ? cumAdded / spanHrs : 0;
        const spanLabel = spanMs === 0
          ? "Baseline"
          : `${{fmtSpan(spanMs)}}${{partial ? ' <span class="tag">partial</span>' : ''}}`;
        return `<tr>
          <td><strong>${{w.label}}</strong></td>
          <td>${{spanLabel}}</td>
          <td class="num ${{signedCls(cumAdded)}}" title="${{fmtInt(cumAdded)}}">${{fmtSigned(cumAdded)}}</td>
          <td class="num" title="${{fmtInt(rateHr)}}/hr">${{spanHrs >= 0.05 ? fmtCompact(rateHr) + "/hr" : "—"}}</td>
          <td class="num ${{signedCls(openVolD)}}" title="${{fmtInt(openVolD)}}">${{fmtSigned(openVolD)}}</td>
          <td class="num ${{signedCls(oiD)}}" title="${{fmtInt(oiD)}}">${{fmtSigned(oiD)}}</td>
          <td class="num ${{signedCls(tradD)}}">${{tradD > 0 ? "+" + fmtInt(tradD) : fmtInt(tradD)}}</td>
          <td class="num ${{signedCls(evD)}}">${{evD > 0 ? "+" + fmtInt(evD) : fmtInt(evD)}}</td>
        </tr>`;
      }}).join("");
    }}

    // Interactive Robinhood Commission Fee Estimator
    function fmtUsd(n) {{
      const v = Number(n || 0);
      const abs = Math.abs(v);
      if (abs >= 1e6) return "$" + (v / 1e6).toFixed(2) + "M";
      if (abs >= 1e3) return "$" + (v / 1e3).toFixed(1) + "K";
      return "$" + Math.round(v).toLocaleString();
    }}

    function renderFeeEstimator() {{
      const slPrice = document.getElementById("sl-price");
      const slGold = document.getElementById("sl-gold");
      const slShare = document.getElementById("sl-share");
      if (!slPrice || !latest) return;

      const pCents = Number(slPrice.value);
      const p = pCents / 100;
      const goldPct = Number(slGold.value) / 100;
      const rhShare = Number(slShare.value) / 100;

      document.getElementById("lbl-price").textContent = pCents + "¢";
      document.getElementById("lbl-gold").textContent = Math.round(goldPct * 100) + "%";
      document.getElementById("lbl-share").textContent = Math.round(rhShare * 100) + "%";

      // Blended commission rate: 5% Gold, 10% Standard
      const blendedRate = 0.05 * goldPct + 0.10 * (1 - goldPct);
      const feePerContract = blendedRate * p * (1 - p);
      document.getElementById("fee-per-contract-pill").textContent = (feePerContract * 100).toFixed(2) + "¢ / contract";

      const cumVol = Number(DATA.cumulative_volume || 0);
      const latestDelta = Number(latest.volume_delta || 0);

      const firstMs = Date.parse(SNAPSHOTS[0].taken_at_utc);
      const latestMs = Date.parse(latest.taken_at_utc);
      const totalHrs = Math.max(0, (latestMs - firstMs) / 3600000);
      const addedSinceStart = cumVol - Number(SNAPSHOTS[0].cumulative_volume || 0);
      const volPerDay = totalHrs >= 0.1 ? (addedSinceStart / totalHrs) * 24 : latestDelta * 24;

      const cumFees = cumVol * rhShare * feePerContract;
      const latestFees = latestDelta * rhShare * feePerContract;
      const dailyFees = volPerDay * rhShare * feePerContract;
      const annualFees = dailyFees * 365;

      const boxes = [
        {{
          label: "Est. Fees (All Cumul. Vol)",
          val: fmtUsd(cumFees),
          sub: fmtInt(cumVol * rhShare) + " est. RH contracts"
        }},
        {{
          label: "Latest Run Est. Fees",
          val: prev ? fmtUsd(latestFees) : "—",
          sub: prev ? fmtInt(latestDelta * rhShare) + " est. RH contracts Δ" : "Baseline snapshot"
        }},
        {{
          label: "Est. Daily Run-Rate",
          val: totalHrs >= 0.1 ? fmtUsd(dailyFees) : "—",
          sub: totalHrs >= 0.1 ? "Based on " + fmtSpan(latestMs - firstMs) + " pace" : "Collecting pace…"
        }},
        {{
          label: "Annualized Run-Rate",
          val: totalHrs >= 0.1 ? fmtUsd(annualFees) : "—",
          sub: "Daily pace × 365 days"
        }}
      ];
      document.getElementById("fee-kpis").innerHTML = boxes.map((b) => `
        <div class="fee-box">
          <div class="kpi-label">${{b.label}}</div>
          <div class="kpi-val">${{b.val}}</div>
          <div class="kpi-exact">${{b.sub}}</div>
        </div>
      `).join("");
    }}

    ["sl-price", "sl-gold", "sl-share"].forEach((id) => {{
      const el = document.getElementById(id);
      if (el) el.addEventListener("input", renderFeeEstimator);
    }});
    renderFeeEstimator();

    // Generic SVG Line Chart Renderer
    function renderLineChart(containerId, labels, series, opts) {{
      const el = document.getElementById(containerId);
      if (!labels.length) {{
        el.innerHTML = `<div class="empty-msg">No data in this time window yet.</div>`;
        return;
      }}
      const W = (opts && opts.width) || 680;
      const H = (opts && opts.height) || 235;
      const padL = 64, padR = 18, padT = 16, padB = 30;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;

      let allVals = [];
      series.forEach((s) => s.values.forEach((v) => {{ if (v !== null && !isNaN(v)) allVals.push(v); }}));
      let lo = Math.min(...allVals);
      let hi = Math.max(...allVals);
      if (lo === hi) {{
        const pad = Math.max(10, Math.abs(lo) * 0.02);
        lo = Math.max(0, lo - pad);
        hi = hi + pad;
      }} else {{
        const pad = (hi - lo) * 0.12;
        lo = opts && opts.zeroBase ? 0 : Math.max(0, lo - pad);
        hi = hi + pad * 0.6;
      }}
      const span = hi - lo || 1;
      const n = labels.length;
      const xOf = (i) => padL + (n > 1 ? (plotW * i / (n - 1)) : plotW / 2);
      const yOf = (v) => padT + plotH * (1 - (v - lo) / span);

      const gridLines = [];
      for (let i = 0; i <= 4; i++) {{
        const frac = i / 4;
        const val = lo + span * frac;
        const y = padT + plotH * (1 - frac);
        gridLines.push(
          `<line x1="${{padL}}" y1="${{y.toFixed(1)}}" x2="${{W - padR}}" y2="${{y.toFixed(1)}}" stroke="var(--border)" stroke-width="1" />` +
          `<text x="${{padL - 9}}" y="${{(y + 4).toFixed(1)}}" text-anchor="end" font-size="11" fill="var(--muted)">${{fmtCompact(val)}}</text>`
        );
      }}

      const gradId = "grad-" + containerId;
      let defs = "";
      const paths = series.map((s, si) => {{
        const pts = s.values.map((v, i) => [xOf(i), yOf(v)]);
        const lineD = pts.map((p, i) => (i === 0 ? "M" : "L") + p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
        let area = "";
        if (s.fill && pts.length >= 2) {{
          defs += `<linearGradient id="${{gradId}}-${{si}}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="${{s.color}}" stop-opacity="0.22" />
            <stop offset="100%" stop-color="${{s.color}}" stop-opacity="0.01" />
          </linearGradient>`;
          const areaD = `${{lineD}} L${{pts[pts.length - 1][0].toFixed(1)}},${{(padT + plotH).toFixed(1)}} L${{pts[0][0].toFixed(1)}},${{(padT + plotH).toFixed(1)}} Z`;
          area = `<path d="${{areaD}}" fill="url(#${{gradId}}-${{si}})" />`;
        }}
        const dots = pts.length <= 45
          ? pts.map((p) => `<circle cx="${{p[0].toFixed(1)}}" cy="${{p[1].toFixed(1)}}" r="3.4" fill="${{s.color}}" stroke="var(--surface)" stroke-width="1.5" />`).join("")
          : "";
        return `${{area}}<path d="${{lineD}}" fill="none" stroke="${{s.color}}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" />${{dots}}`;
      }}).join("");

      const xLabels = n === 1
        ? `<text x="${{(padL + plotW / 2).toFixed(1)}}" y="${{H - 8}}" text-anchor="middle" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[0], false))}}</text>`
        : `<text x="${{padL}}" y="${{H - 8}}" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[0], false))}}</text>` +
          `<text x="${{W - padR}}" y="${{H - 8}}" text-anchor="end" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[n - 1], false))}}</text>`;

      const bandW = n > 1 ? plotW / (n - 1) : plotW;
      const hoverRects = labels.map((_, i) => {{
        const rx = Math.max(padL, xOf(i) - bandW / 2);
        const rw = Math.min(W - padR - rx, bandW);
        return `<rect data-idx="${{i}}" x="${{rx.toFixed(1)}}" y="${{padT}}" width="${{Math.max(4, rw).toFixed(1)}}" height="${{plotH}}" fill="transparent" style="cursor:crosshair" />`;
      }}).join("");

      el.innerHTML = `<svg viewBox="0 0 ${{W}} ${{H}}" class="chart"><defs>${{defs}}</defs>${{gridLines.join("")}}${{paths}}${{xLabels}}<line class="crosshair" x1="0" y1="${{padT}}" x2="0" y2="${{padT + plotH}}" stroke="var(--border-strong)" stroke-width="1" stroke-dasharray="3,3" visibility="hidden" />${{hoverRects}}</svg>`;

      const svg = el.querySelector("svg");
      const cross = svg.querySelector(".crosshair");
      svg.querySelectorAll("rect[data-idx]").forEach((r) => {{
        r.addEventListener("mousemove", (evt) => {{
          const i = Number(r.getAttribute("data-idx"));
          const cx = xOf(i);
          cross.setAttribute("x1", cx);
          cross.setAttribute("x2", cx);
          cross.setAttribute("visibility", "visible");
          const rows = series.map((s) =>
            `<div class="tt-row"><span><span class="tt-dot" style="background:${{s.color}}"></span>${{escapeHtml(s.name)}}</span><strong>${{fmtInt(s.values[i])}}</strong></div>`
          ).join("");
          showTip(evt, `<strong>${{escapeHtml(fmtLocal(labels[i], true))}}</strong>${{rows}}`);
        }});
        r.addEventListener("mouseleave", () => {{
          cross.setAttribute("visibility", "hidden");
          hideTip();
        }});
      }});
    }}

    function renderBarChart(containerId, labels, values, color) {{
      const el = document.getElementById(containerId);
      if (!labels.length) {{
        el.innerHTML = `<div class="empty-msg">No data yet.</div>`;
        return;
      }}
      const W = 680, H = 235;
      const padL = 64, padR = 18, padT = 16, padB = 30;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;
      const hi = Math.max(10, ...values) * 1.15;
      const n = values.length;
      const slot = plotW / Math.max(1, n);
      const barW = Math.min(44, Math.max(4, slot * 0.62));

      const gridLines = [];
      for (let i = 0; i <= 4; i++) {{
        const frac = i / 4;
        const val = hi * frac;
        const y = padT + plotH * (1 - frac);
        gridLines.push(
          `<line x1="${{padL}}" y1="${{y.toFixed(1)}}" x2="${{W - padR}}" y2="${{y.toFixed(1)}}" stroke="var(--border)" stroke-width="1" />` +
          `<text x="${{padL - 9}}" y="${{(y + 4).toFixed(1)}}" text-anchor="end" font-size="11" fill="var(--muted)">${{fmtCompact(val)}}</text>`
        );
      }}

      const bars = values.map((v, i) => {{
        const cx = padL + slot * i + slot / 2;
        const bh = Math.max(v > 0 ? 3 : 0, plotH * (v / hi));
        const y = padT + plotH - bh;
        return `<rect data-idx="${{i}}" x="${{(cx - barW / 2).toFixed(1)}}" y="${{y.toFixed(1)}}" width="${{barW.toFixed(1)}}" height="${{bh.toFixed(1)}}" rx="4" fill="${{color}}" fill-opacity="0.88" style="cursor:pointer" />`;
      }}).join("");

      const xLabels = n === 1
        ? `<text x="${{(padL + plotW / 2).toFixed(1)}}" y="${{H - 8}}" text-anchor="middle" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[0], false))}}</text>`
        : `<text x="${{padL}}" y="${{H - 8}}" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[0], false))}}</text>` +
          `<text x="${{W - padR}}" y="${{H - 8}}" text-anchor="end" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[n - 1], false))}}</text>`;

      el.innerHTML = `<svg viewBox="0 0 ${{W}} ${{H}}" class="chart">${{gridLines.join("")}}${{bars}}${{xLabels}}</svg>`;
      el.querySelectorAll("rect[data-idx]").forEach((r) => {{
        r.addEventListener("mousemove", (evt) => {{
          const i = Number(r.getAttribute("data-idx"));
          showTip(evt, `<strong>${{escapeHtml(fmtLocal(labels[i], true))}}</strong><div class="tt-row"><span>Volume Added</span><strong>+${{fmtInt(values[i])}}</strong></div>`);
        }});
        r.addEventListener("mouseleave", hideTip);
      }});
    }}

    function renderStackedPercentChart(containerId, labels, series) {{
      const el = document.getElementById(containerId);
      if (!labels.length || !series.length) {{
        el.innerHTML = `<div class="empty-msg">No exchange share data yet.</div>`;
        return;
      }}
      const W = 1080, H = 250;
      const padL = 56, padR = 18, padT = 16, padB = 30;
      const plotW = W - padL - padR;
      const plotH = H - padT - padB;
      const n = labels.length;
      const totals = labels.map((_, i) => series.reduce((acc, s) => acc + Math.max(0, s.values[i] || 0), 0) || 1);
      const pctSeries = series.map((s) => ({{
        ...s,
        pcts: s.values.map((v, i) => (100 * Math.max(0, v || 0)) / totals[i])
      }}));

      const xOf = (i) => padL + (n > 1 ? (plotW * i / (n - 1)) : plotW / 2);
      const yOf = (p) => padT + plotH * (1 - p / 100);

      const gridLines = [];
      for (let i = 0; i <= 4; i++) {{
        const p = i * 25;
        const y = yOf(p);
        gridLines.push(
          `<line x1="${{padL}}" y1="${{y.toFixed(1)}}" x2="${{W - padR}}" y2="${{y.toFixed(1)}}" stroke="var(--border)" stroke-width="1" />` +
          `<text x="${{padL - 8}}" y="${{(y + 4).toFixed(1)}}" text-anchor="end" font-size="11" fill="var(--muted)">${{p}}%</text>`
        );
      }}

      const cum = new Array(n).fill(0);
      const areas = pctSeries.map((s) => {{
        const lower = cum.slice();
        const upper = cum.map((c, i) => c + s.pcts[i]);
        for (let i = 0; i < n; i++) cum[i] = upper[i];
        if (n === 1) {{
          const yTop = yOf(upper[0]);
          const yBot = yOf(lower[0]);
          return `<rect x="${{padL}}" y="${{yTop.toFixed(1)}}" width="${{plotW}}" height="${{Math.max(0, yBot - yTop).toFixed(1)}}" fill="${{s.color}}" fill-opacity="0.82" />`;
        }}
        const topPts = upper.map((p, i) => `${{xOf(i).toFixed(1)}},${{yOf(p).toFixed(1)}}`);
        const botPts = lower.map((p, i) => `${{xOf(i).toFixed(1)}},${{yOf(p).toFixed(1)}}`).reverse();
        const d = `M${{topPts.join(" L")}} L${{botPts.join(" L")}} Z`;
        return `<path d="${{d}}" fill="${{s.color}}" fill-opacity="0.82" stroke="var(--surface)" stroke-width="0.6" />`;
      }}).join("");

      const xLabels = n === 1
        ? `<text x="${{(padL + plotW / 2).toFixed(1)}}" y="${{H - 8}}" text-anchor="middle" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[0], false))}}</text>`
        : `<text x="${{padL}}" y="${{H - 8}}" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[0], false))}}</text>` +
          `<text x="${{W - padR}}" y="${{H - 8}}" text-anchor="end" font-size="11" fill="var(--muted)">${{escapeHtml(fmtLocal(labels[n - 1], false))}}</text>`;

      const bandW = n > 1 ? plotW / (n - 1) : plotW;
      const hoverRects = labels.map((_, i) => {{
        const rx = Math.max(padL, xOf(i) - bandW / 2);
        const rw = Math.min(W - padR - rx, bandW);
        return `<rect data-idx="${{i}}" x="${{rx.toFixed(1)}}" y="${{padT}}" width="${{Math.max(4, rw).toFixed(1)}}" height="${{plotH}}" fill="transparent" style="cursor:crosshair" />`;
      }}).join("");

      el.innerHTML = `<svg viewBox="0 0 ${{W}} ${{H}}" class="chart">${{areas}}${{gridLines.join("")}}${{xLabels}}<line class="crosshair" x1="0" y1="${{padT}}" x2="0" y2="${{padT + plotH}}" stroke="#ffffff" stroke-width="1.5" stroke-dasharray="3,3" visibility="hidden" />${{hoverRects}}</svg>`;

      const svg = el.querySelector("svg");
      const cross = svg.querySelector(".crosshair");
      svg.querySelectorAll("rect[data-idx]").forEach((r) => {{
        r.addEventListener("mousemove", (evt) => {{
          const i = Number(r.getAttribute("data-idx"));
          const cx = xOf(i);
          cross.setAttribute("x1", cx);
          cross.setAttribute("x2", cx);
          cross.setAttribute("visibility", "visible");
          const rows = pctSeries.map((s) => {{
            const diffPp = s.pcts[i] - s.pcts[0];
            const ppTxt = i > 0 ? ` (${{diffPp >= 0 ? "+" : ""}}${{diffPp.toFixed(2)}} pp)` : "";
            return `<div class="tt-row"><span><span class="tt-dot" style="background:${{s.color}}"></span>${{escapeHtml(s.name)}}</span><strong>${{s.pcts[i].toFixed(2)}}%${{ppTxt}}</strong></div>`;
          }}).join("");
          showTip(evt, `<strong>${{escapeHtml(fmtLocal(labels[i], true))}}</strong>${{rows}}`);
        }});
        r.addEventListener("mouseleave", () => {{
          cross.setAttribute("visibility", "hidden");
          hideTip();
        }});
      }});
    }}

    function filterByRange(snaps, hours) {{
      if (!hours || !snaps.length) return snaps;
      const cutoff = Date.parse(snaps[snaps.length - 1].taken_at_utc) - hours * 3600 * 1000;
      const out = snaps.filter((s) => Date.parse(s.taken_at_utc) >= cutoff);
      return out.length ? out : snaps;
    }}

    function fmtPp(v) {{
      if (v === null || v === undefined || isNaN(v)) return "—";
      const s = v > 0 ? "+" : "";
      return `${{s}}${{v.toFixed(2)}} pp`;
    }}

    function ppCls(v) {{
      if (v === null || v === undefined || isNaN(v)) return "flat";
      if (Math.abs(v) < 0.005) return "flat";
      return v > 0 ? "pos" : "neg";
    }}

    function renderExchangeShiftTable() {{
      const tb = document.getElementById("exchange-shift-tbody");
      if (!SNAPSHOTS.length) {{
        tb.innerHTML = `<tr><td colspan="7" class="empty-msg">No snapshots yet.</td></tr>`;
        return;
      }}
      const exNames = ["KalshiEX", "Rothera", "CDNA", "ForecastEx"];
      const bySnap = {{}};
      EX_SERIES.forEach((r) => {{
        bySnap[r.snapshot_id] = bySnap[r.snapshot_id] || {{}};
        bySnap[r.snapshot_id][r.exchange_name] = Number(r.volume || 0);
      }});
      const snapTotal = (id) => Object.values(bySnap[id] || {{}}).reduce((a, b) => a + b, 0) || 1;
      const shareOf = (id, nm) => (100 * ((bySnap[id] && bySnap[id][nm]) || 0)) / snapTotal(id);
      const volOf = (id, nm) => (bySnap[id] && bySnap[id][nm]) || 0;

      const curSnap = SNAPSHOTS[SNAPSHOTS.length - 1];
      const curMs = Date.parse(curSnap.taken_at_utc);
      const prevSnap = SNAPSHOTS.length >= 2 ? SNAPSHOTS[SNAPSHOTS.length - 2] : null;
      const firstSnap = SNAPSHOTS[0];

      function refForHours(hours) {{
        const targetMs = curMs - hours * 3600 * 1000;
        const before = SNAPSHOTS.filter((s) => Date.parse(s.taken_at_utc) <= targetMs);
        return before.length ? before[before.length - 1] : firstSnap;
      }}
      const snap1d = refForHours(24);
      const snap1w = refForHours(168);

      tb.innerHTML = exNames
        .filter((nm) => (bySnap[curSnap.id] && bySnap[curSnap.id][nm] !== undefined) || (bySnap[firstSnap.id] && bySnap[firstSnap.id][nm] !== undefined))
        .map((nm) => {{
          const color = EX_COLORS[nm] || "#64748b";
          const curPct = shareOf(curSnap.id, nm);
          const dPrev = prevSnap ? curPct - shareOf(prevSnap.id, nm) : null;
          const d1d = prevSnap ? curPct - shareOf(snap1d.id, nm) : null;
          const d1w = prevSnap ? curPct - shareOf(snap1w.id, nm) : null;
          const dAll = prevSnap ? curPct - shareOf(firstSnap.id, nm) : null;
          const v0 = volOf(firstSnap.id, nm);
          const v1 = volOf(curSnap.id, nm);
          const rawPct = v0 > 0 ? (100 * (v1 - v0) / v0) : null;
          const rawTxt = rawPct === null ? "—" : `${{rawPct > 0 ? "+" : ""}}${{rawPct.toFixed(2)}}%`;
          const star = nm === "ForecastEx" && v1 === 0 ? " *" : "";
          return `<tr>
            <td><span class="swatch" style="background:${{color}};border-radius:50%;margin-right:8px"></span><strong>${{escapeHtml(nm)}}${{star}}</strong></td>
            <td class="num"><strong>${{curPct.toFixed(2)}}%</strong></td>
            <td class="num ${{ppCls(dPrev)}}">${{fmtPp(dPrev)}}</td>
            <td class="num ${{ppCls(d1d)}}">${{fmtPp(d1d)}}</td>
            <td class="num ${{ppCls(d1w)}}">${{fmtPp(d1w)}}</td>
            <td class="num ${{ppCls(dAll)}}">${{fmtPp(dAll)}}</td>
            <td class="num ${{rawPct === null ? "flat" : (rawPct > 0 ? "pos" : rawPct < 0 ? "neg" : "flat")}}">${{rawTxt}}</td>
          </tr>`;
        }}).join("");
    }}

    function renderAllCharts(hours) {{
      const s = filterByRange(SNAPSHOTS, hours);
      const labels = s.map((x) => x.taken_at_utc);
      const ids = new Set(s.map((x) => x.id));

      renderLineChart("chart-cum-vol", labels, [
        {{ name: "Cumulative Volume", color: "#00a82d", values: s.map((x) => x.cumulative_volume), fill: true }}
      ], {{ width: 1080, height: 265 }});

      renderBarChart("chart-vol-delta", labels, s.map((x) => x.volume_delta || 0), "#00a82d");

      const exNames = ["KalshiEX", "Rothera", "CDNA", "ForecastEx"];
      const bySnapEx = {{}};
      EX_SERIES.forEach((r) => {{
        if (!ids.has(r.snapshot_id)) return;
        bySnapEx[r.exchange_name] = bySnapEx[r.exchange_name] || {{}};
        bySnapEx[r.exchange_name][r.snapshot_id] = r.volume;
      }});
      const exSeriesObjs = exNames
        .filter((nm) => bySnapEx[nm])
        .map((nm) => ({{
          name: nm,
          color: EX_COLORS[nm] || "#64748b",
          values: s.map((x) => (bySnapEx[nm][x.id] !== undefined ? bySnapEx[nm][x.id] : 0))
        }}));
      renderLineChart("chart-exchanges", labels, exSeriesObjs, {{ zeroBase: true }});
      const legendHtml = exSeriesObjs.map((es) =>
        `<span class="legend-item"><span class="swatch" style="background:${{es.color}}"></span>${{es.name}}</span>`
      ).join("");
      document.getElementById("exchange-legend").innerHTML = legendHtml;

      renderStackedPercentChart("chart-exchange-share", labels, exSeriesObjs);
      document.getElementById("exchange-share-legend").innerHTML = legendHtml;

      renderLineChart("chart-open-vol", labels, [
        {{ name: "Open Volume", color: "#0f766e", values: s.map((x) => x.total_volume), fill: true }}
      ], {{ width: 1080, height: 250 }});

      renderLineChart("chart-oi", labels, [
        {{ name: "Open Interest", color: "#2563eb", values: s.map((x) => x.total_open_interest), fill: true }}
      ]);

      renderLineChart("chart-contracts", labels, [
        {{ name: "Tradable Contracts", color: "#7c3aed", values: s.map((x) => x.tradable_contracts), fill: true }}
      ]);
    }}

    document.querySelectorAll("#range-buttons button").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#range-buttons button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        renderAllCharts(Number(btn.getAttribute("data-range")));
      }});
    }});
    renderAllCharts(0);
    renderExchangeShiftTable();

    // Exchange movement table
    const totalCumEx = Math.max(1, EX_CHANGES.reduce((acc, r) => acc + (r.cumulative_volume || 0), 0));
    document.getElementById("exchange-tbody").innerHTML = EX_CHANGES.map((ex) => {{
      const pct = 100 * (ex.cumulative_volume || 0) / totalCumEx;
      const color = EX_COLORS[ex.exchange_name] || "#64748b";
      const star = ex.exchange_name === "ForecastEx" && !ex.cumulative_volume ? " *" : "";
      return `<tr>
        <td><span class="swatch" style="background:${{color}};border-radius:50%;margin-right:8px"></span><strong>${{escapeHtml(ex.exchange_name)}}${{star}}</strong></td>
        <td class="num">${{fmtInt(ex.unique_contracts)}}</td>
        <td class="num" title="${{fmtInt(ex.cumulative_volume)}}"><strong>${{fmtCompact(ex.cumulative_volume)}}</strong></td>
        <td class="num">${{pct.toFixed(1)}}%</td>
        <td class="bar-cell"><div class="bar-track"><div class="bar-fill" style="width:${{Math.max(0.5, pct).toFixed(1)}}%;background:${{color}}"></div></div></td>
        <td class="num" title="${{fmtInt(ex.open_volume)}}">${{fmtCompact(ex.open_volume)}}</td>
        <td class="num ${{signedCls(ex.open_volume_delta)}}" title="${{fmtInt(ex.open_volume_delta)}}">${{prev ? fmtSigned(ex.open_volume_delta) : "—"}}</td>
        <td class="num" title="${{fmtInt(ex.open_interest)}}">${{fmtCompact(ex.open_interest)}}</td>
        <td class="num ${{signedCls(ex.oi_delta)}}" title="${{fmtInt(ex.oi_delta)}}">${{prev ? fmtSigned(ex.oi_delta) : "—"}}</td>
        <td class="num ${{signedCls(ex.tradable_delta)}}">${{prev ? fmtSigned(ex.tradable_delta) : "—"}}</td>
      </tr>`;
    }}).join("");

    // Category table (sortable + searchable + deltas)
    let sortKey = "volume";
    let sortAsc = false;
    let searchQuery = "";

    function renderCats() {{
      const q = searchQuery.trim().toLowerCase();
      const filtered = CATS
        .filter((c) => !q || String(c.category).toLowerCase().includes(q))
        .slice()
        .sort((a, b) => {{
          const av = a[sortKey], bv = b[sortKey];
          if (typeof av === "string") return sortAsc ? av.localeCompare(bv) : bv.localeCompare(av);
          return sortAsc ? av - bv : bv - av;
        }});
      const maxVal = Math.max(1, ...CATS.map((c) => c.volume || 0));
      document.getElementById("cat-tbody").innerHTML = filtered.map((c) => {{
        const w = c.volume > 0 ? Math.max(1, 100 * c.volume / maxVal) : 0;
        return `<tr>
          <td><strong>${{escapeHtml(c.category)}}</strong></td>
          <td class="num">${{fmtInt(c.events_count)}}</td>
          <td class="num">${{fmtInt(c.tradable_contracts)}}</td>
          <td class="num ${{signedCls(c.tradable_delta)}}">${{prev ? fmtSigned(c.tradable_delta) : "—"}}</td>
          <td class="num" title="${{fmtInt(c.volume)}}">${{fmtCompact(c.volume)}}</td>
          <td class="num ${{signedCls(c.volume_delta)}}" title="${{fmtInt(c.volume_delta)}}">${{prev ? fmtSigned(c.volume_delta) : "—"}}</td>
          <td class="bar-cell"><div class="bar-track"><div class="bar-fill" style="width:${{w.toFixed(1)}}%"></div></div></td>
          <td class="num" title="${{fmtInt(c.open_interest)}}">${{fmtCompact(c.open_interest)}}</td>
          <td class="num ${{signedCls(c.oi_delta)}}" title="${{fmtInt(c.oi_delta)}}">${{prev ? fmtSigned(c.oi_delta) : "—"}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="9" class="empty-msg">No matching categories.</td></tr>`;
    }}

    document.querySelectorAll("th.sortable").forEach((th) => {{
      th.addEventListener("click", () => {{
        const key = th.getAttribute("data-sort");
        if (sortKey === key) sortAsc = !sortAsc;
        else {{ sortKey = key; sortAsc = key === "category"; }}
        renderCats();
      }});
    }});
    document.getElementById("cat-search").addEventListener("input", (e) => {{
      searchQuery = e.target.value;
      renderCats();
    }});
    renderCats();

    // Top Volume Movers (Latest Run)
    const moversBody = document.getElementById("movers-tbody");
    if (MOVERS.length) {{
      moversBody.innerHTML = MOVERS.map((m) => `<tr>
        <td>
          <div class="contract-name" title="${{escapeHtml(m.name)}}"><strong>${{escapeHtml(m.name || m.symbol)}}</strong></div>
          <div class="sym">${{escapeHtml(m.category)}} &middot; ${{escapeHtml(m.symbol)}}</div>
        </td>
        <td><span class="tag">${{escapeHtml(m.exchange_name)}}</span></td>
        <td class="num pos" title="${{fmtInt(m.volume_delta)}}">+${{fmtCompact(m.volume_delta)}}</td>
        <td class="num" title="${{fmtInt(m.last_volume)}}">${{fmtCompact(m.last_volume)}}</td>
        <td class="num" title="${{fmtInt(m.last_open_interest)}}">${{fmtCompact(m.last_open_interest)}}</td>
      </tr>`).join("");
    }} else {{
      moversBody.innerHTML = `<tr><td colspan="5" class="empty-msg">Per-contract deltas populate starting on the next scheduled hourly snapshot.</td></tr>`;
    }}

    // Top Contracts Overall (All-Time Seen)
    document.getElementById("top-all-tbody").innerHTML = TOP_ALL.map((m) => `<tr>
      <td>
        <div class="contract-name" title="${{escapeHtml(m.name)}}"><strong>${{escapeHtml(m.name || m.symbol)}}</strong></div>
        <div class="sym">${{escapeHtml(m.category)}} &middot; ${{escapeHtml(m.symbol)}}</div>
      </td>
      <td><span class="tag ${{m.is_active ? "tag-active" : "tag-expired"}}">${{m.is_active ? "Active" : "Expired"}}</span></td>
      <td><span class="tag">${{escapeHtml(m.exchange_name)}}</span></td>
      <td class="num" title="${{fmtInt(m.max_volume)}}"><strong>${{fmtCompact(m.max_volume)}}</strong></td>
      <td class="num" title="${{fmtInt(m.max_open_interest)}}">${{fmtCompact(m.max_open_interest)}}</td>
    </tr>`).join("");

    // Daily Rollup
    const byDay = {{}};
    SNAPSHOTS.forEach((s) => {{
      const dk = localDayKey(s.taken_at_utc);
      if (!byDay[dk]) {{
        byDay[dk] = {{
          day: dk,
          count: 0,
          volAdded: 0,
          firstMs: Date.parse(s.taken_at_utc),
          lastMs: Date.parse(s.taken_at_utc),
          endCum: s.cumulative_volume,
          oiMin: s.total_open_interest,
          oiMax: s.total_open_interest,
          tradMin: s.tradable_contracts,
          tradMax: s.tradable_contracts
        }};
      }}
      const g = byDay[dk];
      g.count += 1;
      g.volAdded += Number(s.volume_delta || 0);
      const ms = Date.parse(s.taken_at_utc);
      if (ms < g.firstMs) g.firstMs = ms;
      if (ms >= g.lastMs) {{ g.lastMs = ms; g.endCum = s.cumulative_volume; }}
      g.oiMin = Math.min(g.oiMin, s.total_open_interest);
      g.oiMax = Math.max(g.oiMax, s.total_open_interest);
      g.tradMin = Math.min(g.tradMin, s.tradable_contracts);
      g.tradMax = Math.max(g.tradMax, s.tradable_contracts);
    }});
    const days = Object.values(byDay).sort((a, b) => b.day.localeCompare(a.day));
    document.getElementById("daily-tbody").innerHTML = days.map((g) => {{
      const hrs = Math.max(0, (g.lastMs - g.firstMs) / 3600000);
      const avgHr = hrs >= 0.05 ? fmtCompact(g.volAdded / hrs) + "/hr" : "—";
      return `<tr>
        <td><strong>${{g.day}}</strong></td>
        <td class="num">${{g.count}}</td>
        <td class="num ${{signedCls(g.volAdded)}}" title="${{fmtInt(g.volAdded)}}">${{fmtSigned(g.volAdded)}}</td>
        <td class="num">${{avgHr}}</td>
        <td class="num" title="${{fmtInt(g.endCum)}}">${{fmtCompact(g.endCum)}}</td>
        <td class="num">${{fmtCompact(g.oiMin)}} – ${{fmtCompact(g.oiMax)}}</td>
        <td class="num">${{fmtInt(g.tradMin)}} – ${{fmtInt(g.tradMax)}}</td>
      </tr>`;
    }}).join("");

    // Recent Snapshot History
    const recent = SNAPSHOTS.slice(-48).reverse();
    document.getElementById("history-tbody").innerHTML = recent.map((s) => {{
      const isBaseline = s.id === 1;
      const ok = s.categories_ok === s.categories_total;
      const deltaTxt = isBaseline ? "Baseline" : "+" + fmtCompact(s.volume_delta);
      return `<tr>
        <td>${{s.id}}</td>
        <td>${{escapeHtml(fmtLocal(s.taken_at_utc, true))}}</td>
        <td class="num" title="${{fmtInt(s.cumulative_volume)}}"><strong>${{fmtCompact(s.cumulative_volume)}}</strong></td>
        <td class="num ${{!isBaseline && s.volume_delta > 0 ? "pos" : "flat"}}" title="${{fmtInt(s.volume_delta)}}">${{deltaTxt}}</td>
        <td class="num" title="${{fmtInt(s.total_volume)}}">${{fmtCompact(s.total_volume)}}</td>
        <td class="num" title="${{fmtInt(s.total_open_interest)}}">${{fmtCompact(s.total_open_interest)}}</td>
        <td class="num">${{fmtInt(s.tradable_contracts)}}</td>
        <td class="num"><span style="color:${{ok ? "var(--accent)" : "var(--amber)"}};font-weight:600">${{s.categories_ok}}/${{s.categories_total}}</span></td>
      </tr>`;
    }}).join("");
  }})();
  </script>
</body>
</html>
"""
    out_path.write_text(page, encoding="utf-8")
    return out_path
