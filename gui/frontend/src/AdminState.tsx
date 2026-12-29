import { useEffect, useState } from "react";
import { api, ApiError } from "./api";

type AccountStatus = { username: string; role: string; enabled: number };
type AuditEvent = {
  id: number;
  at_utc: string;
  action: string;
  actor: string;
  detail: string;
};

export function AdminState({ onAuthLost }: { onAuthLost: () => void }) {
  const [result, setResult] = useState<{
    accounts: AccountStatus[];
    events: AuditEvent[];
  } | null>(null);
  const [error, setError] = useState("");
  const [revision, refresh] = useState(0);
  useEffect(() => {
    let active = true;
    Promise.all([
      api<AccountStatus[]>("/admin/accounts"),
      api<AuditEvent[]>("/admin/audit"),
    ])
      .then(([accounts, events]) => {
        if (active) {
          setResult({ accounts, events });
          setError("");
        }
      })
      .catch((e) => {
        if (!active) return;
        if (e instanceof ApiError && e.status === 401) onAuthLost();
        else setError("Unable to read administrator state");
      });
    return () => {
      active = false;
    };
  }, [onAuthLost, revision]);
  return (
    <section className="panel">
      <h2>Local administration</h2>
      <p className="muted">
        Manage accounts through the local CLI. This view is read-only.
      </p>
      <button className="secondary" onClick={() => refresh((n) => n + 1)}>
        Refresh administration
      </button>
      {error ? (
        <p role="alert">{error}</p>
      ) : result ? (
        <>
          <h3>Accounts</h3>
          <dl className="details">
            {result.accounts.map((a) => (
              <div key={a.username}>
                <dt>{a.username}</dt>
                <dd>
                  {a.role} · {a.enabled ? "Enabled" : "Disabled"}
                </dd>
              </div>
            ))}
          </dl>
          <h3>Recent audit events</h3>
          {result.events.length ? (
            <ul>
              {result.events.map((event) => (
                <li key={event.id}>
                  {new Date(event.at_utc).toLocaleString()} · {event.action} ·{" "}
                  {event.actor} {event.detail}
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No persistent audit events.</p>
          )}
        </>
      ) : (
        <p>Loading local administration…</p>
      )}
    </section>
  );
}
