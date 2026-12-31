"""Single composition point for GUI providers. Never auto-select demo data."""
from datetime import date
import os
from .live import DEFAULT, LiveProvider

from .contracts import DataProvider
from .providers import SyntheticProvider
from .state import Settings


def build_provider(settings: Settings, day: date) -> DataProvider:
    if settings.provider == "synthetic":
        return SyntheticProvider(day, seed=settings.seed, scenario=settings.scenario)
    if settings.provider == "live":
        return LiveProvider(os.environ.get("NBA_LAB_LIVE_PROJECTION", str(DEFAULT)))
    raise ValueError("Unknown provider mode.")
