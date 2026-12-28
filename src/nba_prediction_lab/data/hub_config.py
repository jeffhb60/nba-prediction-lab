"""Local Hub settings. Values are literal, including Windows backslashes."""

from dataclasses import dataclass, field
import os
from pathlib import Path

from nba_prediction_lab.shared.paths import ROOT
URL = "https://localhost:8443"
NAMES = {"NBA_HUB_API_KEY", "NBA_HUB_CA_FILE", "NBA_HUB_URL"}


class CheckError(Exception):
    pass


@dataclass(frozen=True)
class HubSettings:
    ca: str | None
    key: str = field(repr=False)


def load_settings(ca=None, *, root=ROOT):
    values = {}
    try:
        lines = (root / ".secrets").read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    except UnicodeError:
        raise CheckError("Save .secrets as UTF-8") from None

    for number, line in enumerate(lines, 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, sep, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not sep or not name or name in values:
            raise CheckError(f"Invalid or duplicate setting on line {number}")
        if name not in NAMES:
            continue
        if value.startswith(('"', "'")):
            if len(value) < 2 or value[-1] != value[0]:
                raise CheckError(f"Unclosed quote on line {number}")
            value = value[1:-1]
        values[name] = value

    for name in NAMES:
        if name in os.environ:
            values[name] = os.environ[name].strip()
    if (values.get("NBA_HUB_URL") or URL) not in (URL, URL + "/"):
        raise CheckError("NBA_HUB_URL must be https://localhost:8443")
    path = ca or values.get("NBA_HUB_CA_FILE")
    if path:
        path = Path(path).expanduser()
        if not path.is_absolute():
            path = root / path
        if not path.is_file():
            raise CheckError("CA file missing. Check --ca or NBA_HUB_CA_FILE")
    return HubSettings(str(path) if path else None, values.get("NBA_HUB_API_KEY", ""))
