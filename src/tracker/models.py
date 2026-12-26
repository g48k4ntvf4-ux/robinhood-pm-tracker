"""Data models for Robinhood Prediction Markets snapshots."""

from __future__ import annotations

from dataclasses import dataclass, field


EXCHANGE_NAMES: dict[int | None, str] = {
    1: "ForecastEx",
    2: "KalshiEX",
    3: "Rothera",
    4: "CDNA",
    None: "Unknown",
}

TRADABLE_VALUE = "EVENT_CONTRACT_TRADABILITY_TRADABLE"
ACTIVE_EVENT_STATE = "ARSENAL_EVENT_STATE_ACTIVE"


def exchange_name(source_id: int | None) -> str:
    """Return a human-readable exchange name for Robinhood's exchangeSource ID."""
    if source_id in EXCHANGE_NAMES:
        return EXCHANGE_NAMES[source_id]
    return f"Unknown({source_id})"


@dataclass(frozen=True)
class CategoryMeta:
    node_id: str
    tab_text: str
    category: str
    slug: str


@dataclass(frozen=True)
class CategoryFetchStatus:
    slug: str
    tab_text: str
    node_id: str
    ok: bool
    matched_node: bool
    events_returned: int
    contracts_returned: int
    missing_layout_events: int
    error: str | None = None


@dataclass
class ContractRecord:
    contract_id: str
    event_id: str
    symbol: str
    name: str
    category: str
    exchange_source_id: int | None
    exchange_name: str
    tradability: str
    is_tradable: bool
    is_combo: bool
    open_date: str | None
    expiration_date: str | None
    volume: float
    open_interest: float


@dataclass
class BreakdownRow:
    key: str
    events_count: int = 0
    active_events_count: int = 0
    contracts_count: int = 0
    tradable_contracts: int = 0
    combo_contracts: int = 0
    volume: float = 0.0
    open_interest: float = 0.0
    source_id: int | None = None


@dataclass
class SnapshotResult:
    taken_at_utc: str
    build_id: str | None
    total_events: int
    active_events: int
    total_contracts: int
    tradable_contracts: int
    non_tradable_contracts: int
    combo_contracts: int
    total_volume: float
    total_open_interest: float
    categories_ok: int
    categories_total: int
    missing_layout_events_total: int
    by_category: list[BreakdownRow] = field(default_factory=list)
    by_exchange: list[BreakdownRow] = field(default_factory=list)
    contracts: list[ContractRecord] = field(default_factory=list)
    category_statuses: list[CategoryFetchStatus] = field(default_factory=list)
    notes: str = ""
