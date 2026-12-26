"""Self-contained interactive HTML dashboard for cumulative volume & contract growth."""

from __future__ import annotations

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


def generate_html_report(conn: sqlite3.Connection, out_path: Path) -> Path:
    """Write a self-contained, interactive HTML dashboard for the tracked SQLite database."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    snapshots = get_history(conn, limit=2000)
    cumulative_unique = get_cumulative_unique_contracts(conn)
    cumulative_vol = get_cumulative_volume(conn)
    cum_ex = get_cumulative_volume_by_exchange(conn)
    latest = snapshots[-1] if snapshots else None
    cats, _exs = get_latest_breakdowns(conn, latest["id"]) if latest else ([], [])
    ex_series = get_exchange_series(conn)

    cats_by_vol = sorted(cats, key=lambda c: c["volume"], reverse=True)

    payload = {
        "snapshots": snapshots,
        "cumulative_unique_contracts": cumulative_unique,
        "cumulative_volume": cumulative_vol,
        "cumulative_by_exchange": cum_ex,
        "exchange_series": ex_series,
        "latest_by_category": cats_by_vol,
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
    .wrap {{ max-width: 1180px; margin: 0 auto; padding: 32px 20px 64px; }}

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
      grid-template-columns: repeat(auto-fit, minmax(182px, 1fr));
      gap: 14px;
      margin-bottom: 22px;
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
      font-size: 1.75rem; font-weight: 800; letter-spacing: -0.025em;
      font-variant-numeric: tabular-nums;
      line-height: 1.15;
    }}
    .kpi-exact {{ font-size: 0.78rem; color: var(--muted); font-variant-numeric: tabular-nums; }}
    .kpi-badge {{
      display: inline-flex; align-items: center; gap: 4px;
      margin-top: 6px; padding: 2px 8px; border-radius: 6px;
      font-size: 0.76rem; font-weight: 600; width: fit-content;
      font-variant-numeric: tabular-nums;
    }}
    .badge-up {{ background: var(--accent-soft); color: var(--accent); }}
    .badge-flat {{ background: var(--surface-subtle); color: var(--muted); }}
    .badge-down {{ background: rgba(220, 38, 38, 0.10); color: var(--red); }}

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
    @media (max-width: 860px) {{
      .grid-2 {{ grid-template-columns: 1fr; }}
    }}
    .chart-card {{ margin-bottom: 20px; }}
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
    table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--border); text-align: left; white-space: nowrap; }}
    th {{
      font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.045em;
      color: var(--muted); font-weight: 600; background: var(--surface-subtle);
    }}
    th.sortable {{ cursor: pointer; user-select: none; }}
    th.sortable:hover {{ color: var(--text); }}
    tbody tr:hover {{ background: var(--surface-subtle); }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; }}
    .bar-cell {{ width: 150px; min-width: 100px; }}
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

    /* Explainer */
    .explainer {{
      display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px; margin-top: 20px;
    }}
    .explainer-item h3 {{ font-size: 0.86rem; margin: 0 0 4px; color: var(--text); }}
    .explainer-item p {{ font-size: 0.8rem; margin: 0; color: var(--muted); line-height: 1.5; }}

    footer {{
      margin-top: 26px; padding-top: 16px;
      border-top: 1px solid var(--border);
      font-size: 0.8rem; color: var(--muted);
      display: flex; justify-content: space-between; flex-wrap: wrap; gap: 10px;
    }}
    .empty-msg {{ color: var(--muted); font-size: 0.88rem; padding: 28px 0; text-align: center; }}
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
        <div class="subtitle">Cumulative volume, trading activity &amp; contract growth across KalshiEX, Rothera, CDNA, and ForecastEx</div>
      </div>
      <div class="status-group" id="status-pills"></div>
    </header>

    <section class="kpis" id="kpi-grid"></section>

    <section class="card chart-card">
      <div class="section-head">
        <div>
          <h2>Cumulative Volume Over Time</h2>
          <div class="desc">Strictly non-decreasing total contracts bought &amp; sold across every market seen since tracking started.</div>
        </div>
        <div class="seg" id="range-buttons">
          <button data-range="24" type="button">24H</button>
          <button data-range="168" type="button">7D</button>
          <button data-range="720" type="button">30D</button>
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
            <div class="desc">New contracts traded between each hourly snapshot.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-vol-delta"></div>
      </section>

      <section class="card">
        <div class="section-head">
          <div>
            <h2>Open Volume by Exchange</h2>
            <div class="desc">How active open volume splits across exchanges over time.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-exchanges"></div>
        <div class="legend" id="exchange-legend"></div>
      </section>
    </div>

    <div class="grid-2">
      <section class="card">
        <div class="section-head">
          <div>
            <h2>Active Open Volume vs Open Interest</h2>
            <div class="desc">Fluctuates as games finish and new markets open.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-open-oi"></div>
        <div class="legend">
          <span class="legend-item"><span class="swatch" style="background:var(--teal)"></span>Open Volume</span>
          <span class="legend-item"><span class="swatch" style="background:var(--blue)"></span>Open Interest</span>
        </div>
      </section>

      <section class="card">
        <div class="section-head">
          <div>
            <h2>Tradable Contracts Over Time</h2>
            <div class="desc">Number of contracts currently open for trading.</div>
          </div>
        </div>
        <div class="chart-box" id="chart-contracts"></div>
      </section>
    </div>

    <section class="card" style="margin-bottom: 20px;">
      <div class="section-head">
        <div>
          <h2>Cumulative Volume by Exchange</h2>
          <div class="desc">High-water-mark volume across all unique contracts seen per exchange.</div>
        </div>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Exchange</th>
              <th class="num">Unique Contracts</th>
              <th class="num">Cumulative Volume</th>
              <th class="num">Share</th>
              <th class="bar-cell">Weight</th>
              <th class="num">Max Open Interest</th>
            </tr>
          </thead>
          <tbody id="exchange-tbody"></tbody>
        </table>
      </div>
      <div class="desc" style="margin-top:10px;">
        * Robinhood's public web data currently reports <code>volume: 0</code> for ForecastEx contracts while still reporting open interest.
      </div>
    </section>

    <section class="card" style="margin-bottom: 20px;">
      <div class="section-head">
        <div>
          <h2>Latest Breakdown by Category</h2>
          <div class="desc">Click any column header to sort, or filter by name.</div>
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
              <th class="num sortable" data-sort="volume">Open Volume ▼</th>
              <th class="bar-cell">Distribution</th>
              <th class="num sortable" data-sort="open_interest">Open Interest</th>
            </tr>
          </thead>
          <tbody id="cat-tbody"></tbody>
        </table>
      </div>
    </section>

    <section class="card" style="margin-bottom: 20px;">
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
        <h3>Cumulative Volume</h3>
        <p>Tracks each contract's peak traded volume (<code>max_volume</code>). When a game ends and disappears from Robinhood, its traded volume stays in your total forever.</p>
      </div>
      <div class="card explainer-item">
        <h3>Active Open Volume</h3>
        <p>Sum of traded volume on markets that are currently listed. Useful for seeing how big today's active slate is, though it dips whenever major events settle.</p>
      </div>
      <div class="card explainer-item">
        <h3>Open Interest</h3>
        <p>Number of unsettled contracts currently held by traders across open markets — a snapshot of active capital sitting in open positions.</p>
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
    const CUM_EX = DATA.cumulative_by_exchange || [];
    const CATS = DATA.latest_by_category || [];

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

    function fmtInt(n) {{
      return Math.round(Number(n || 0)).toLocaleString();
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

    function showTip(evt, html) {{
      tooltip.innerHTML = html;
      tooltip.style.left = evt.clientX + "px";
      tooltip.style.top = evt.clientY + "px";
      tooltip.style.opacity = "1";
    }}

    function hideTip() {{
      tooltip.style.opacity = "0";
    }}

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

    // Generic SVG Line Chart Renderer (supports 1 or more series + hover tooltip)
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

      // Invisible hover bands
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

    // Bar chart for volume_delta per snapshot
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

    function filterByRange(snaps, hours) {{
      if (!hours || !snaps.length) return snaps;
      const cutoff = Date.parse(snaps[snaps.length - 1].taken_at_utc) - hours * 3600 * 1000;
      const out = snaps.filter((s) => Date.parse(s.taken_at_utc) >= cutoff);
      return out.length ? out : snaps;
    }}

    function renderAllCharts(hours) {{
      const s = filterByRange(SNAPSHOTS, hours);
      const labels = s.map((x) => x.taken_at_utc);
      const ids = new Set(s.map((x) => x.id));

      renderLineChart("chart-cum-vol", labels, [
        {{ name: "Cumulative Volume", color: "#00a82d", values: s.map((x) => x.cumulative_volume), fill: true }}
      ], {{ width: 1080, height: 265 }});

      renderBarChart("chart-vol-delta", labels, s.map((x) => x.volume_delta || 0), "#00a82d");

      // Exchange series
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
      document.getElementById("exchange-legend").innerHTML = exSeriesObjs.map((es) =>
        `<span class="legend-item"><span class="swatch" style="background:${{es.color}}"></span>${{es.name}}</span>`
      ).join("");

      renderLineChart("chart-open-oi", labels, [
        {{ name: "Open Volume", color: "#0f766e", values: s.map((x) => x.total_volume) }},
        {{ name: "Open Interest", color: "#2563eb", values: s.map((x) => x.total_open_interest) }}
      ], {{ zeroBase: true }});

      renderLineChart("chart-contracts", labels, [
        {{ name: "Tradable Contracts", color: "#7c3aed", values: s.map((x) => x.tradable_contracts), fill: true }}
      ]);
    }}

    // Time range pills
    document.querySelectorAll("#range-buttons button").forEach((btn) => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll("#range-buttons button").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        renderAllCharts(Number(btn.getAttribute("data-range")));
      }});
    }});

    renderAllCharts(0);

    // Exchange table
    const totalCumEx = Math.max(1, CUM_EX.reduce((acc, r) => acc + (r.cumulative_volume || 0), 0));
    document.getElementById("exchange-tbody").innerHTML = CUM_EX.map((ex) => {{
      const pct = 100 * (ex.cumulative_volume || 0) / totalCumEx;
      const color = EX_COLORS[ex.exchange_name] || "#64748b";
      const star = ex.exchange_name === "ForecastEx" && !ex.cumulative_volume ? " *" : "";
      return `<tr>
        <td><span class="swatch" style="background:${{color}};border-radius:50%;margin-right:8px"></span><strong>${{escapeHtml(ex.exchange_name)}}${{star}}</strong></td>
        <td class="num">${{fmtInt(ex.unique_contracts)}}</td>
        <td class="num" title="${{fmtInt(ex.cumulative_volume)}}"><strong>${{fmtCompact(ex.cumulative_volume)}}</strong></td>
        <td class="num">${{pct.toFixed(1)}}%</td>
        <td class="bar-cell"><div class="bar-track"><div class="bar-fill" style="width:${{Math.max(0.5, pct).toFixed(1)}}%;background:${{color}}"></div></div></td>
        <td class="num" title="${{fmtInt(ex.max_open_interest_sum)}}">${{fmtCompact(ex.max_open_interest_sum)}}</td>
      </tr>`;
    }}).join("");

    // Sortable & filterable category table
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
          <td class="num" title="${{fmtInt(c.volume)}}">${{fmtCompact(c.volume)}}</td>
          <td class="bar-cell"><div class="bar-track"><div class="bar-fill" style="width:${{w.toFixed(1)}}%"></div></div></td>
          <td class="num" title="${{fmtInt(c.open_interest)}}">${{fmtCompact(c.open_interest)}}</td>
        </tr>`;
      }}).join("") || `<tr><td colspan="6" class="empty-msg">No matching categories.</td></tr>`;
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

    // Recent Snapshot History (newest first, up to 48 rows)
    const recent = SNAPSHOTS.slice(-48).reverse();
    document.getElementById("history-tbody").innerHTML = recent.map((s, idx) => {{
      const isBaseline = s.id === 1;
      const ok = s.categories_ok === s.categories_total;
      const deltaTxt = isBaseline ? "Baseline" : "+" + fmtCompact(s.volume_delta);
      return `<tr>
        <td>${{s.id}}</td>
        <td>${{escapeHtml(fmtLocal(s.taken_at_utc, true))}}</td>
        <td class="num" title="${{fmtInt(s.cumulative_volume)}}"><strong>${{fmtCompact(s.cumulative_volume)}}</strong></td>
        <td class="num" title="${{fmtInt(s.volume_delta)}}" style="color:${{!isBaseline && s.volume_delta > 0 ? "var(--accent)" : "var(--muted)"}}">${{deltaTxt}}</td>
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
