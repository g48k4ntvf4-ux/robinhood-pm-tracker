"""Live collector for Robinhood Prediction Markets SSR payloads (__NEXT_DATA__)."""

from __future__ import annotations

import concurrent.futures
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .models import (
    ACTIVE_EVENT_STATE,
    TRADABLE_VALUE,
    BreakdownRow,
    CategoryFetchStatus,
    CategoryMeta,
    ContractRecord,
    SnapshotResult,
    exchange_name,
)

BASE_URL = "https://robinhood.com/us/en/prediction-markets/"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
    re.DOTALL,
)


def slugify_tab(text: str) -> str:
    """Convert a Robinhood navigation displayTabText into its URL path slug."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("'", "")).strip("-")


def extract_next_data(html: str) -> dict[str, Any]:
    """Extract and parse the Next.js __NEXT_DATA__ JSON blob from HTML."""
    match = NEXT_DATA_RE.search(html)
    if not match:
        raise ValueError("Could not locate __NEXT_DATA__ script tag in HTML.")
    return json.loads(match.group(1))


def discover_categories(page_props: dict[str, Any]) -> list[CategoryMeta]:
    """Discover all non-Featured top-level category tabs from homepage pageProps."""
    categories: list[CategoryMeta] = []
    seen_slugs: set[str] = set()
    for node in page_props.get("navigationNodes", []):
        tab_text = (node.get("displayTabText") or "").strip()
        if not tab_text or tab_text.lower() == "featured":
            continue
        node_id = node.get("id") or ""
        category = (node.get("category") or tab_text).strip()
        slug = slugify_tab(tab_text)
        if not slug or slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        categories.append(
            CategoryMeta(
                node_id=node_id,
                tab_text=tab_text,
                category=category,
                slug=slug,
            )
        )
    return categories


def count_missing_layout_events(page_props: dict[str, Any]) -> int:
    """Count event IDs referenced in nodeLayouts that are absent from pageProps.events."""
    present = {ev.get("id") for ev in page_props.get("events", []) if ev.get("id")}
    referenced: set[str] = set()
    for layout in (page_props.get("nodeLayouts") or {}).values():
        results = layout.get("results") or {}
        for comp in results.get("components", []):
            ev_comp = comp.get("eventComponent")
            if ev_comp and ev_comp.get("eventId"):
                referenced.add(ev_comp["eventId"])
            sec_comp = comp.get("sectionComponent")
            if sec_comp:
                for preview in sec_comp.get("previewEvents", []):
                    if preview.get("eventId"):
                        referenced.add(preview["eventId"])
    return len(referenced - present)


def _to_float(val: Any) -> float:
    if val is None or val == "":
        return 0.0
    try:
        return float(val)
    except (TypeError, ValueError):
        return 0.0


def fetch_html(url: str, timeout: int = 20, retries: int = 2) -> str:
    """Fetch HTML with a browser-like User-Agent and simple retry backoff."""
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1))
    assert last_err is not None
    raise last_err


def _fetch_category(
    meta: CategoryMeta, timeout: int, retries: int
) -> tuple[CategoryFetchStatus, dict[str, Any] | None]:
    """Fetch a single category page and return its status plus pageProps if valid."""
    url = f"{BASE_URL}{meta.slug}/"
    try:
        html = fetch_html(url, timeout=timeout, retries=retries)
        data = extract_next_data(html)
        page_props = data.get("props", {}).get("pageProps", {})
        selected_id = page_props.get("selectedCategoryId")
        matched = selected_id == meta.node_id

        # If displayTabText slug didn't resolve to this node, try category slug once.
        if not matched:
            alt_slug = slugify_tab(meta.category)
            if alt_slug and alt_slug != meta.slug:
                alt_html = fetch_html(
                    f"{BASE_URL}{alt_slug}/", timeout=timeout, retries=retries
                )
                alt_data = extract_next_data(alt_html)
                alt_props = alt_data.get("props", {}).get("pageProps", {})
                if alt_props.get("selectedCategoryId") == meta.node_id:
                    page_props = alt_props
                    matched = True

        events = page_props.get("events", [])
        contracts_count = sum(len(ev.get("eventContracts") or {}) for ev in events)
        missing_layout = count_missing_layout_events(page_props)
        status = CategoryFetchStatus(
            slug=meta.slug,
            tab_text=meta.tab_text,
            node_id=meta.node_id,
            ok=matched,
            matched_node=matched,
            events_returned=len(events),
            contracts_returned=contracts_count,
            missing_layout_events=missing_layout,
            error=None if matched else f"selectedCategoryId={selected_id!r}",
        )
        return status, page_props if matched else None
    except Exception as exc:  # noqa: BLE001
        status = CategoryFetchStatus(
            slug=meta.slug,
            tab_text=meta.tab_text,
            node_id=meta.node_id,
            ok=False,
            matched_node=False,
            events_returned=0,
            contracts_returned=0,
            missing_layout_events=0,
            error=str(exc),
        )
        return status, None


def aggregate_pages(
    pages: list[dict[str, Any]],
    *,
    taken_at_utc: str,
    build_id: str | None,
    category_statuses: list[CategoryFetchStatus],
) -> SnapshotResult:
    """Deduplicate events and contracts across pages and build a SnapshotResult."""
    seen_events: dict[str, dict[str, Any]] = {}
    fundamentals: dict[str, dict[str, Any]] = {}

    for pp in pages:
        for ev in pp.get("events", []):
            ev_id = ev.get("id")
            if ev_id and ev_id not in seen_events:
                seen_events[ev_id] = ev
        for cid, fund in (pp.get("fundamentals") or {}).items():
            if cid not in fundamentals:
                fundamentals[cid] = fund

    contracts: dict[str, ContractRecord] = {}
    cat_rows: dict[str, BreakdownRow] = {}
    ex_rows: dict[str, BreakdownRow] = {}

    active_events = 0
    for ev_id, ev in seen_events.items():
        ev_cat = (ev.get("category") or "Uncategorized").strip()
        is_active = ev.get("state") == ACTIVE_EVENT_STATE
        if is_active:
            active_events += 1

        c_row = cat_rows.setdefault(ev_cat, BreakdownRow(key=ev_cat))
        c_row.events_count += 1
        if is_active:
            c_row.active_events_count += 1

        ev_contracts = ev.get("eventContracts") or {}
        for cid, c in ev_contracts.items():
            if not isinstance(c, dict):
                continue
            contract_id = c.get("id") or cid
            if not contract_id or contract_id in contracts:
                continue

            src_id = c.get("exchangeSource")
            if isinstance(src_id, bool) or not isinstance(src_id, int):
                src_id = None
            ex_label = exchange_name(src_id)
            tradability = c.get("tradability") or "UNKNOWN"
            is_tradable = tradability == TRADABLE_VALUE
            is_combo = bool(c.get("isCombo"))

            fund = fundamentals.get(contract_id) or {}
            volume = _to_float(fund.get("volume"))
            open_interest = _to_float(fund.get("open_interest"))

            rec = ContractRecord(
                contract_id=contract_id,
                event_id=ev_id,
                symbol=c.get("symbol") or "",
                name=c.get("name") or c.get("displayLongName") or "",
                category=ev_cat,
                exchange_source_id=src_id,
                exchange_name=ex_label,
                tradability=tradability,
                is_tradable=is_tradable,
                is_combo=is_combo,
                open_date=c.get("openDate"),
                expiration_date=c.get("expirationDate"),
                volume=volume,
                open_interest=open_interest,
            )
            contracts[contract_id] = rec

            c_row.contracts_count += 1
            if is_tradable:
                c_row.tradable_contracts += 1
            if is_combo:
                c_row.combo_contracts += 1
            c_row.volume += volume
            c_row.open_interest += open_interest

            e_row = ex_rows.setdefault(
                ex_label, BreakdownRow(key=ex_label, source_id=src_id)
            )
            e_row.contracts_count += 1
            if is_tradable:
                e_row.tradable_contracts += 1
            if is_combo:
                e_row.combo_contracts += 1
            e_row.volume += volume
            e_row.open_interest += open_interest

    # Count unique events per exchange
    ev_exchanges: dict[str, set[str]] = {}
    for rec in contracts.values():
        ev_exchanges.setdefault(rec.exchange_name, set()).add(rec.event_id)
    for ex_label, ev_ids in ev_exchanges.items():
        if ex_label in ex_rows:
            ex_rows[ex_label].events_count = len(ev_ids)

    all_contracts = list(contracts.values())
    total_contracts = len(all_contracts)
    tradable_contracts = sum(1 for r in all_contracts if r.is_tradable)
    combo_contracts = sum(1 for r in all_contracts if r.is_combo)
    total_volume = sum(r.volume for r in all_contracts)
    total_open_interest = sum(r.open_interest for r in all_contracts)

    categories_ok = sum(1 for s in category_statuses if s.ok)
    categories_total = len(category_statuses)
    missing_total = sum(s.missing_layout_events for s in category_statuses)

    failed_notes = [
        f"{s.slug}({s.error})" for s in category_statuses if not s.ok
    ]
    notes = ""
    if failed_notes:
        notes = "Failed/unmatched categories: " + ", ".join(failed_notes)
    if missing_total > 0:
        extra = f"Missing layout events: {missing_total}"
        notes = f"{notes}; {extra}" if notes else extra

    by_category = sorted(
        cat_rows.values(), key=lambda r: r.contracts_count, reverse=True
    )
    by_exchange = sorted(
        ex_rows.values(), key=lambda r: r.contracts_count, reverse=True
    )

    return SnapshotResult(
        taken_at_utc=taken_at_utc,
        build_id=build_id,
        total_events=len(seen_events),
        active_events=active_events,
        total_contracts=total_contracts,
        tradable_contracts=tradable_contracts,
        non_tradable_contracts=total_contracts - tradable_contracts,
        combo_contracts=combo_contracts,
        total_volume=total_volume,
        total_open_interest=total_open_interest,
        categories_ok=categories_ok,
        categories_total=categories_total,
        missing_layout_events_total=missing_total,
        by_category=by_category,
        by_exchange=by_exchange,
        contracts=all_contracts,
        category_statuses=category_statuses,
        notes=notes,
    )


def collect_snapshot(
    *,
    max_workers: int = 6,
    timeout: int = 20,
    retries: int = 2,
) -> SnapshotResult:
    """Fetch the homepage and every discovered category page, returning a full snapshot."""
    taken_at_utc = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    home_html = fetch_html(BASE_URL, timeout=timeout, retries=retries)
    home_data = extract_next_data(home_html)
    build_id = home_data.get("buildId")
    home_props = home_data.get("props", {}).get("pageProps", {})

    categories = discover_categories(home_props)
    if not categories:
        raise RuntimeError("No prediction market categories discovered on homepage.")

    statuses: list[CategoryFetchStatus] = []
    pages: list[dict[str, Any]] = [home_props]

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {
            pool.submit(_fetch_category, meta, timeout, retries): meta
            for meta in categories
        }
        for future in concurrent.futures.as_completed(futures):
            status, page_props = future.result()
            statuses.append(status)
            if page_props is not None:
                pages.append(page_props)

    statuses.sort(key=lambda s: s.tab_text.lower())
    return aggregate_pages(
        pages,
        taken_at_utc=taken_at_utc,
        build_id=build_id,
        category_statuses=statuses,
    )
