"""Single composition point for Phase 5E adapters. Never auto-select demo data."""
from datetime import date

from .contracts import DataProvider
from .providers import SyntheticProvider, UnavailableLiveProvider
from .state import Settings


def build_provider(settings: Settings, day: date) -> DataProvider:
    if settings.provider == "synthetic":
        return SyntheticProvider(day, seed=settings.seed, scenario=settings.scenario)
    if settings.provider == "live":
        # Real Hub exports and verified Lab ledger adapters belong to Phase 5E.
        return UnavailableLiveProvider(day)
    raise ValueError("Unknown provider mode.")
