"""In-memory registry rehearsal, never an adapter to the actual model registry."""
from datetime import datetime, timezone
from threading import Lock
from typing import Literal

from pydantic import Field

from .analytics import available
from .contracts import Contract, DataProvider, RegistryEvent, RegistryReport


class RegistryAction(Contract):
    action: Literal["promote", "rollback", "retrain_plan"]
    target: str = Field(min_length=1,max_length=80)
    expected_revision: int = Field(ge=0)


class RegistryConflict(ValueError):
    pass


class RegistryPreview:
    def __init__(self, provider: DataProvider):
        self.provider = provider
        models = provider.analytics_models()
        self._champion = models[0].version if models else None
        self._rollback = None
        self._events = []
        self._revision = 0
        self._lock = Lock()

    def _report(self):
        snap = self.provider.snapshot()
        ready = available(self.provider)
        if snap.source=="live":
            return RegistryReport(source="live",available=ready,message="Read-only local candidate inventory. No deployments, promotion or retraining.",models=self.provider.analytics_models() if ready else (),preview_champion=None,rollback_target=None,revision=0,events=())
        return RegistryReport(source=snap.source,available=ready,
            message="Rehearsal only: no actual model or forecast changes. State resets on restart." if ready else snap.message,
            models=self.provider.analytics_models() if ready else (),
            preview_champion=self._champion if ready else None,
            rollback_target=self._rollback if ready else None,
            revision=self._revision,events=tuple(reversed(self._events)) if ready else ())

    def report(self):
        with self._lock:
            return self._report()

    def act(self, action: RegistryAction, actor: str):
        with self._lock:
            if not available(self.provider) or self.provider.snapshot().source != "synthetic":
                raise RegistryConflict("Registry rehearsal is unavailable.")
            if action.expected_revision != self._revision:
                raise RegistryConflict("Registry changed. Refresh and review again.")
            if len(self._events) >= 100:
                raise RegistryConflict("Rehearsal event limit reached. Restart the demo to reset.")
            previous = self._champion
            models = {m.version for m in self.provider.analytics_models()}
            if action.target not in models:
                raise RegistryConflict("Unknown demo model version.")
            if action.action == "promote":
                if action.target == previous:
                    raise RegistryConflict("Model already selected in rehearsal.")
                self._champion, self._rollback = action.target, previous
            elif action.action == "rollback":
                if self._rollback is None or action.target != self._rollback:
                    raise RegistryConflict("No matching rollback target.")
                self._champion, self._rollback = self._rollback, None
            # retrain_plan records a preview request only; intentionally no job.
            self._revision += 1
            self._events.append(RegistryEvent(sequence=self._revision,action=action.action,actor=actor,
                target=action.target,previous=previous,current=self._champion,
                recorded_at_utc=datetime.now(timezone.utc)))
            return self._report()
