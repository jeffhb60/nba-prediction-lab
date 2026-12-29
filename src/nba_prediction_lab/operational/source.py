"""Authenticated read-only Hub access and content-addressed private exports."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
import os

import pandas as pd

from nba_prediction_lab.data.research_data import Hub
from nba_prediction_lab.monitoring.current_season import TABLES
from . import contract as c


def digest(body):
    return sha256(body).hexdigest()


def archive(folder, body):
    """Retain exact source bytes; never overwrite a differing object."""
    folder.mkdir(parents=True, exist_ok=True)
    key = digest(body)
    path = folder / (key + ".parquet")
    if not path.exists():
        with NamedTemporaryFile(dir=folder, delete=False) as f:
            temp = Path(f.name)
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
        try:
            # Atomic no-replace (also supported on NTFS).
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
        finally:
            temp.unlink(missing_ok=True)
    if digest(path.read_bytes()) != key:
        raise c.Blocked("Archived source bytes changed")
    return key


class Source:
    def __init__(self, folder, hub=None):
        self.folder = folder
        self.hub = Hub() if hub is None else hub

    def check(self):
        c.registry_check(self.hub)
        missing = set(TABLES) - set(self.hub.schemas)
        if missing:
            raise c.Blocked("Missing operational history datasets: " + ", ".join(sorted(missing)))

    def get(self, table):
        if table == c.DATASET:
            self.check()
            body = self.hub.refresh_export(table, c.LIVE)
        elif table in TABLES:
            body = self.hub.live_replay_export(table, c.LIVE)
        else:
            raise c.Blocked("Unsupported operational dataset")
        frame = pd.read_parquet(BytesIO(body))
        if list(frame) != [f[0] for f in self.hub.schemas[table]]:
            raise c.Blocked("Hub export schema changed: " + table)
        return frame, archive(self.folder, body)

    def history(self):
        frames, hashes = {}, {}
        for table in TABLES:
            frames[table], hashes[table] = self.get(table)
        return frames, hashes

    def schedule(self, clock=c.now):
        frame, key = self.get(c.DATASET)
        return c.schedule(frame, clock()), key
