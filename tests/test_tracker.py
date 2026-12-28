"""Unit tests for Robinhood Prediction Markets contract tracker."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracker.collector import (
    aggregate_pages,
    count_missing_layout_events,
    discover_categories,
    extract_next_data,
    slugify_tab,
)
from tracker.db import (
    connect,
    export_snapshots,
    get_category_changes,
    get_cumulative_unique_contracts,
    get_cumulative_volume,
    get_exchange_changes,
    get_history,
    get_latest_breakdowns,
    get_top_contracts_all_time,
    get_top_volume_movers,
    prune_old_contracts,
    save_snapshot,
)
from tracker.models import CategoryFetchStatus, exchange_name
from tracker.report import generate_html_report


class TestCollectorParsing(unittest.TestCase):
    def test_slugify_tab(self) -> None:
        self.assertEqual(slugify_tab("College basketball (M)"), "college-basketball-m")
        self.assertEqual(slugify_tab("15 min"), "15-min")
        self.assertEqual(slugify_tab("Men's Pro Basketball"), "mens-pro-basketball")
        self.assertEqual(slugify_tab("NFL"), "nfl")

    def test_exchange_name_mapping(self) -> None:
        self.assertEqual(exchange_name(1), "ForecastEx")
        self.assertEqual(exchange_name(2), "KalshiEX")
        self.assertEqual(exchange_name(3), "Rothera")
        self.assertEqual(exchange_name(4), "CDNA")
        self.assertEqual(exchange_name(None), "Unknown")
        self.assertEqual(exchange_name(99), "Unknown(99)")

    def test_extract_next_data(self) -> None:
        payload = {"buildId": "abc123", "props": {"pageProps": {"events": []}}}
        html = f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></html>'
        parsed = extract_next_data(html)
        self.assertEqual(parsed["buildId"], "abc123")

    def test_discover_categories_skips_featured(self) -> None:
        pp = {
            "navigationNodes": [
                {"id": "1", "displayTabText": "Featured", "category": "Featured"},
                {"id": "2", "displayTabText": "NFL", "category": "Pro Football"},
                {"id": "3", "displayTabText": "College basketball (M)", "category": "College Basketball"},
            ]
        }
        cats = discover_categories(pp)
        self.assertEqual([c.slug for c in cats], ["nfl", "college-basketball-m"])
        self.assertEqual(cats[0].node_id, "2")

    def test_count_missing_layout_events(self) -> None:
        pp = {
            "events": [{"id": "e1"}],
            "nodeLayouts": {
                "n1": {
                    "results": {
                        "components": [
                            {"eventComponent": {"eventId": "e1"}},
                            {"eventComponent": {"eventId": "e2"}},
                            {"sectionComponent": {"previewEvents": [{"eventId": "e3"}]}},
                        ]
                    }
                }
            },
        }
        self.assertEqual(count_missing_layout_events(pp), 2)

    def test_aggregate_deduplicates_events_and_contracts(self) -> None:
        ev = {
            "id": "e1",
            "category": "Pro Football",
            "state": "ARSENAL_EVENT_STATE_ACTIVE",
            "eventContracts": {
                "c1": {
                    "id": "c1",
                    "symbol": "NFL-1",
                    "name": "Team A wins",
                    "exchangeSource": 3,
                    "tradability": "EVENT_CONTRACT_TRADABILITY_TRADABLE",
                    "isCombo": False,
                },
                "c2": {
                    "id": "c2",
                    "symbol": "NFL-2",
                    "name": "Team B wins",
                    "exchangeSource": 2,
                    "tradability": "EVENT_CONTRACT_TRADABILITY_UNTRADABLE",
                    "isCombo": True,
                },
            },
        }
        page1 = {"events": [ev], "fundamentals": {"c1": {"volume": "100", "open_interest": 40}}}
        page2 = {"events": [ev], "fundamentals": {"c2": {"volume": "25", "open_interest": 10}}}
        statuses = [
            CategoryFetchStatus("nfl", "NFL", "n1", True, True, 1, 2, 0),
        ]
        snap = aggregate_pages(
            [page1, page2],
            taken_at_utc="2026-12-25T20:00:00+00:00",
            build_id="build-1",
            category_statuses=statuses,
        )
        self.assertEqual(snap.total_events, 1)
        self.assertEqual(snap.active_events, 1)
        self.assertEqual(snap.total_contracts, 2)
        self.assertEqual(snap.tradable_contracts, 1)
        self.assertEqual(snap.non_tradable_contracts, 1)
        self.assertEqual(snap.combo_contracts, 1)
        self.assertAlmostEqual(snap.total_volume, 125.0)
        self.assertAlmostEqual(snap.total_open_interest, 50.0)


class TestDatabaseAndReport(unittest.TestCase):
    def test_save_history_export_and_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            conn = connect(db_path)

            def make_snap(ts: str, contract_vols: dict[str, float]) -> object:
                ev = {
                    "id": "ev-1",
                    "category": "Economics",
                    "state": "ARSENAL_EVENT_STATE_ACTIVE",
                    "eventContracts": {
                        cid: {
                            "id": cid,
                            "symbol": f"SYM-{cid}",
                            "name": f"Contract {cid}",
                            "exchangeSource": 2,
                            "tradability": "EVENT_CONTRACT_TRADABILITY_TRADABLE",
                            "isCombo": False,
                        }
                        for cid in contract_vols
                    },
                }
                funds = {
                    cid: {"volume": str(vol), "open_interest": int(vol / 2)}
                    for cid, vol in contract_vols.items()
                }
                return aggregate_pages(
                    [{"events": [ev], "fundamentals": funds}],
                    taken_at_utc=ts,
                    build_id="b1",
                    category_statuses=[
                        CategoryFetchStatus("economics", "Economics", "n1", True, True, 1, len(contract_vols), 0)
                    ],
                )

            id1, new1 = save_snapshot(
                conn,
                make_snap("2026-12-25T18:00:00+00:00", {"c1": 1000.0, "c2": 500.0}),
            )
            # c1 expires/drops off; c2 grows by +200; c3 is newly listed with 300
            id2, new2 = save_snapshot(
                conn,
                make_snap("2026-12-25T19:00:00+00:00", {"c2": 700.0, "c3": 300.0}),
            )

            self.assertEqual((id1, new1), (1, 2))
            self.assertEqual((id2, new2), (2, 1))
            self.assertEqual(get_cumulative_unique_contracts(conn), 3)

            hist = get_history(conn, limit=10)
            self.assertEqual(len(hist), 2)
            # Snap 1: baseline open=1500, cumulative=1500, delta=0
            self.assertAlmostEqual(hist[0]["total_volume"], 1500.0)
            self.assertAlmostEqual(hist[0]["cumulative_volume"], 1500.0)
            self.assertAlmostEqual(hist[0]["volume_delta"], 0.0)
            # Snap 2: open=1000 (dropped!), cumulative=2000 (non-decreasing!), delta=+500
            self.assertAlmostEqual(hist[1]["total_volume"], 1000.0)
            self.assertAlmostEqual(hist[1]["cumulative_volume"], 2000.0)
            self.assertAlmostEqual(hist[1]["volume_delta"], 500.0)

            cats, exs = get_latest_breakdowns(conn, id2)
            self.assertEqual(cats[0]["category"], "Economics")
            self.assertEqual(exs[0]["exchange_name"], "KalshiEX")

            movers = get_top_volume_movers(conn, "2026-12-25T19:00:00+00:00", limit=5)
            self.assertEqual(movers[0]["contract_id"], "c3")
            self.assertAlmostEqual(movers[0]["volume_delta"], 300.0)
            self.assertEqual(movers[1]["contract_id"], "c2")
            self.assertAlmostEqual(movers[1]["volume_delta"], 200.0)

            top_all = get_top_contracts_all_time(conn, "2026-12-25T19:00:00+00:00", limit=5)
            self.assertEqual(top_all[0]["contract_id"], "c1")
            self.assertFalse(top_all[0]["is_active"])
            self.assertTrue(top_all[1]["is_active"])

            cat_chg = get_category_changes(conn, id2, id1)
            self.assertAlmostEqual(cat_chg[0]["volume_delta"], -500.0)
            ex_chg = get_exchange_changes(conn, id2, id1)
            self.assertAlmostEqual(ex_chg[0]["open_volume_delta"], -500.0)
            self.assertAlmostEqual(ex_chg[0]["cumulative_volume"], 2000.0)

            csv_path = export_snapshots(conn, fmt="csv", out_path=Path(tmp) / "out.csv")
            json_path = export_snapshots(conn, fmt="json", out_path=Path(tmp) / "out.json")
            html_path = generate_html_report(conn, Path(tmp) / "report.html")

            self.assertTrue(csv_path.exists())
            self.assertIn("cumulative_volume", csv_path.read_text())
            exported = json.loads(json_path.read_text())
            self.assertEqual(exported["cumulative_unique_contracts"], 3)
            self.assertAlmostEqual(exported["cumulative_volume"], 2000.0)
            self.assertIn("Robinhood Prediction Markets", html_path.read_text())
            self.assertIn("Top Volume Movers", html_path.read_text())

            # Pruning expired contracts with keep_days=0.01 keeps active ones and top-1,
            # while preserving exact cumulative_volume and unique count via archive.
            pruned, archived_vol = prune_old_contracts(
                conn, keep_days=0.01, keep_top=1, vacuum=False
            )
            self.assertEqual(pruned, 0)  # c1 is top-1 by volume (1000) so retained!
            self.assertAlmostEqual(archived_vol, 0.0)
            pruned2, archived_vol2 = prune_old_contracts(
                conn, keep_days=0.01, keep_top=0, vacuum=True
            )
            self.assertEqual(pruned2, 1)
            self.assertAlmostEqual(archived_vol2, 1000.0)
            self.assertEqual(get_cumulative_unique_contracts(conn), 3)
            self.assertAlmostEqual(get_cumulative_volume(conn), 2000.0)


if __name__ == "__main__":
    unittest.main()
