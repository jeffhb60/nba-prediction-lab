"""Local scrypt accounts and process-only sessions; optional private state store."""
import hashlib
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Literal

Role = Literal["admin", "viewer"]


@dataclass(frozen=True)
class Account:
    username: str
    role: Role
    salt: bytes
    digest: bytes
    revision: int = 0

    @classmethod
    def create(cls, username: str, role: Role, password: str):
        if not username or len(username) > 64 or not 12 <= len(password) <= 256:
            raise ValueError("Use a username and a password of 12–256 characters.")
        salt = secrets.token_bytes(16)
        return cls(username, role, salt, cls.derive(password, salt))

    @staticmethod
    def derive(password: str, salt: bytes) -> bytes:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)

    def matches(self, password: str) -> bool:
        return secrets.compare_digest(self.digest, self.derive(password, self.salt))


class Sessions:
    def __init__(self, accounts: list[Account], ttl: int = 3600, *, store=None):
        if store is None and (not accounts or len({a.username for a in accounts}) != len(accounts)):
            raise ValueError("At least one unique account is required.")
        if store is not None and (accounts or not store.has_admin()):
            raise ValueError("Persistent mode requires an enabled administrator and no temporary accounts.")
        self.accounts = {a.username:a for a in accounts}
        self.store = store
        self.dummy = Account.create("unused", "viewer", secrets.token_hex(24))
        self.ttl = ttl
        self.tokens: dict[str, tuple[Account, float]] = {}
        self.failures: list[float] = []
        self.lock = threading.Lock()

    def login(self, username: str, password: str):
        with self.lock:
            now = time.monotonic()
            self.failures = [t for t in self.failures if now-t < 60]
            if len(self.failures) >= 5:
                return None, 429
            account = self.store.get(username) if self.store else self.accounts.get(username)
            if not (account or self.dummy).matches(password) or account is None:
                self.failures.append(now)
                return None, 401
            self.tokens = {k:v for k,v in self.tokens.items() if v[1]>now}
            if len(self.tokens) >= 128:
                return None, 429
            token = secrets.token_urlsafe(32)
            self.tokens[token] = (account, now+self.ttl)
            return token, 200

    def get(self, token: str | None) -> Account | None:
        with self.lock:
            item = self.tokens.get(token or "")
            if item and item[1] > time.monotonic():
                if not self.store or self.store.get(item[0].username) == item[0]:
                    return item[0]
            self.tokens.pop(token or "", None)
            return None

    def logout(self, token: str | None):
        with self.lock:
            self.tokens.pop(token or "", None)
