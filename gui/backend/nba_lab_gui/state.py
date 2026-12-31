"""Private GUI-only SQLite state. No NBA data or research artifacts are stored."""
from contextlib import contextmanager
from datetime import date as CalendarDate, datetime, timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal

from .auth import Account, Role

SCHEMA = 1
AUDIT_LIMIT = 2000


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    provider: Literal["synthetic", "live"] = "synthetic"
    scenario: Literal["normal", "stale", "unavailable", "missing-model", "empty"] = "normal"
    seed: int = 42
    date: CalendarDate | None = None
    port: int = Field(default=8502, ge=1024, le=65535)
    ttl: int = Field(default=3600, ge=300, le=86400)


def default_state_dir():
    return Path(os.environ.get("NBA_LAB_STATE_DIR", str(Path.home()/".nba-prediction-lab"/"gui")))


def _private_directory(path: Path):
    path.mkdir(mode=0o700,parents=True,exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError("State directory must be a real private directory.")
    if os.name != "nt" and stat.S_IMODE(path.stat().st_mode)&0o077:
        raise ValueError("State directory must not grant group/other access (chmod 700).")


def _private_file(path: Path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("State file must be a regular private file.")
    if os.name != "nt" and stat.S_IMODE(path.stat().st_mode)&0o077:
        raise ValueError("State file must not grant group/other access (chmod 600).")


def _audit(conn, action, actor, detail):
    conn.execute("INSERT INTO audit(at_utc,action,actor,detail) VALUES(?,?,?,?)",
                 (datetime.now(timezone.utc).isoformat(),action,actor,detail))
    conn.execute("DELETE FROM audit WHERE id <= (SELECT max(id)-? FROM audit)",(AUDIT_LIMIT,))


class StateStore:
    def __init__(self, directory: Path, *, create: bool = False):
        self.directory = directory.expanduser().absolute()
        self.path = self.directory/"state.sqlite3"
        if create:
            _private_directory(self.directory)
            try:
                fd = os.open(self.path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
                with self._connect() as conn:
                    conn.executescript("""
                    BEGIN IMMEDIATE;
                    CREATE TABLE accounts (
                        username TEXT PRIMARY KEY, role TEXT NOT NULL CHECK(role IN ('admin','viewer')),
                        salt BLOB NOT NULL, digest BLOB NOT NULL, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
                        revision INTEGER NOT NULL CHECK(revision>=0));
                    CREATE TABLE config (id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL);
                    CREATE TABLE audit (id INTEGER PRIMARY KEY, at_utc TEXT NOT NULL, action TEXT NOT NULL,
                        actor TEXT NOT NULL, detail TEXT NOT NULL);
                    PRAGMA user_version=1;
                    INSERT INTO config VALUES(1,'{}');
                    COMMIT;
                    """)
        else:
            if not self.directory.is_dir():
                raise ValueError("GUI state is not initialized.")
            _private_directory(self.directory)
        _private_file(self.path)
        with self._connect() as conn:
            if conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA:
                raise ValueError("Unsupported or incomplete GUI state schema.")

    @contextmanager
    def _connect(self):
        # mode=rw: never recreate a missing database accidentally.
        conn = sqlite3.connect(self.path.as_uri()+"?mode=rw",uri=True,timeout=5)
        conn.row_factory=sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def get(self, username):
        with self._connect() as conn:
            row=conn.execute("SELECT * FROM accounts WHERE username=? AND enabled=1",(username,)).fetchone()
        return Account(row["username"],row["role"],row["salt"],row["digest"],row["revision"]) if row else None

    def accounts(self):
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT username,role,enabled FROM accounts ORDER BY username")]

    def has_admin(self):
        return any(r["role"]=="admin" and r["enabled"] for r in self.accounts())

    def add(self, username: str, role: Role, password: str):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",username) or role not in ("admin","viewer"):
            raise ValueError("Invalid account name or role.")
        account=Account.create(username,role,password)
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM accounts WHERE role='admin' AND enabled=1").fetchone() and role!="admin":
                raise ValueError("Create an administrator first.")
            try:
                conn.execute("INSERT INTO accounts VALUES(?,?,?,?,1,0)",(username,role,account.salt,account.digest))
            except sqlite3.IntegrityError:
                raise ValueError("Account already exists.") from None
            _audit(conn,"account.add","local-console",username)

    def change(self, username, *, role=None, enabled=None, password=None):
        if role is not None and role not in ("admin","viewer"):
            raise ValueError("Invalid role.")
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row=conn.execute("SELECT * FROM accounts WHERE username=?",(username,)).fetchone()
            if not row:
                raise ValueError("Unknown account.")
            next_role=role if role is not None else row["role"]
            next_enabled=int(enabled) if enabled is not None else row["enabled"]
            if row["role"]=="admin" and row["enabled"] and (next_role!="admin" or not next_enabled):
                if conn.execute("SELECT count(*) FROM accounts WHERE role='admin' AND enabled=1").fetchone()[0]==1:
                    raise ValueError("Cannot remove the last enabled administrator.")
            updated=Account.create(username,next_role,password) if password is not None else None
            conn.execute("UPDATE accounts SET role=?,enabled=?,salt=?,digest=?,revision=revision+1 WHERE username=?",
                (next_role,next_enabled,updated.salt if updated else row["salt"],updated.digest if updated else row["digest"],username))
            _audit(conn,"account.change","local-console",username)

    def settings(self):
        with self._connect() as conn:
            row=conn.execute("SELECT value FROM config WHERE id=1").fetchone()
            if not row:
                raise ValueError("Missing GUI configuration.")
            return Settings.model_validate_json(row[0])

    def configure(self, settings: Settings):
        with self._connect() as conn:
            conn.execute("UPDATE config SET value=? WHERE id=1",(settings.model_dump_json(),))
            _audit(conn,"settings.update","local-console","GUI preferences updated")

    def audit(self, action, actor, detail=""):
        with self._connect() as conn:
            _audit(conn,action,actor,detail)

    def events(self, limit=50):
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT id,at_utc,action,actor,detail FROM audit ORDER BY id DESC LIMIT ?",(limit,))]

    def backup(self, destination: Path):
        destination=destination.expanduser().absolute()
        _private_directory(destination.parent)
        if destination == self.path:
            raise ValueError("Backup destination must differ from state.")
        fd=os.open(destination,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        os.close(fd)
        try:
            with self._connect() as source:
                target=sqlite3.connect(destination)
                try:
                    source.backup(target)
                    if target.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                        raise ValueError("Backup verification failed.")
                finally:
                    target.close()
        except Exception:
            destination.unlink(missing_ok=True)
            raise
        return destination
