import { useState } from "react";
import type { Session, Snapshot } from "./contracts";
import type { RegistryAction, RegistryReport } from "./analyticsContracts";
import { api, ApiError } from "./api";
import { useReport } from "./useReport";
import { Empty, Tag } from "./components";

const labels: Record<RegistryAction, string> = {
  promote: "Simulate promotion",
  rollback: "Simulate rollback",
  retrain_plan: "Record retraining plan",
};
type Action = {
  action: RegistryAction;
  target: string;
  expected_revision: number;
};
export function RegistryPage({
  snapshot,
  session,
  onAuthLost,
}: {
  snapshot: Snapshot;
  session: Session;
  onAuthLost: () => void;
}) {
  const { data, error, setData } = useReport<RegistryReport>(
    "/registry",
    snapshot,
    onAuthLost,
  );
  const [pending, setPending] = useState<Action | null>(null),
    [actionError, setActionError] = useState(""),
    [busy, setBusy] = useState(false);
  function plan(action: RegistryAction, target: string) {
    if (data) {
      setActionError("");
      setPending({ action, target, expected_revision: data.revision });
    }
  }
  async function execute() {
    if (!pending || busy) return;
    setBusy(true);
    setActionError("");
    try {
      const report = await api<RegistryReport>("/registry/actions", pending);
      if (
        report.contract_version !== "analytics-v1" ||
        report.source !== snapshot.source
      )
        throw Error("Unsupported registry contract");
      setData(report);
      setPending(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onAuthLost();
      else
        setActionError(
          e instanceof Error ? e.message : "Rehearsal action failed",
        );
    } finally {
      setBusy(false);
    }
  }
  if (snapshot.source === "live") return (
    <>
      <div className="page-heading"><div><h1>Model registry</h1><p>Read-only local candidate inventory</p></div><Tag tone="neutral">Not deployed</Tag></div>
      {!data?.available ? <Empty message={error || data?.message || "Loading model inventory…"} /> :
        <div className="analytics-models">{data.models.map(m =>
          <section className="panel model-tile" key={m.version}><h2>{m.version}</h2><p className="muted">{m.family}</p><p>{m.description}</p></section>
        )}</div>}
    </>
  );
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Model registry</h1>
          <p>
            Inspect version metadata and rehearse manual lifecycle decisions.
          </p>
        </div>
        <Tag tone="amber">Simulation only</Tag>
      </div>
      {!data ? (
        <Empty message={error || "Loading model registry…"} />
      ) : !data.available ? (
        <Empty message={data.message} />
      ) : (
        <>
          <div className="notice warning">
            <span>
              {data.message} Phase 5A forecast versions and historical records
              remain unchanged.
            </span>
          </div>
          {session.role !== "admin" && (
            <p className="muted analytics-caption">
              Viewer access is read-only. An administrator can rehearse
              lifecycle actions.
            </p>
          )}
          <div className="analytics-models">
            {data.models.map((m) => (
              <section className="panel model-tile" key={m.version}>
                <div className="registry-title">
                  <h2>{m.version}</h2>
                  <Tag
                    tone={
                      m.version === data.preview_champion ? "green" : "neutral"
                    }
                  >
                    {m.version === data.preview_champion
                      ? "Preview champion"
                      : "Preview challenger"}
                  </Tag>
                </div>
                <p className="muted">{m.family}</p>
                <p>{m.description}</p>
                {session.role === "admin" && (
                  <div className="registry-actions">
                    <button
                      className="secondary"
                      disabled={busy || m.version === data.preview_champion}
                      onClick={() => plan("promote", m.version)}
                    >
                      Simulate promotion
                    </button>
                    <button
                      className="secondary"
                      disabled={busy}
                      onClick={() => plan("retrain_plan", m.version)}
                    >
                      Review retraining plan
                    </button>
                  </div>
                )}
              </section>
            ))}
          </div>
          {session.role === "admin" && (
            <section className="panel analytics-panel">
              <h2>Rollback rehearsal</h2>
              <p className="muted">
                {data.rollback_target
                  ? "Previous preview champion: " + data.rollback_target
                  : "No previous promotion to reverse."}
              </p>
              <button
                className="secondary"
                disabled={!data.rollback_target || busy}
                onClick={() =>
                  data.rollback_target && plan("rollback", data.rollback_target)
                }
              >
                Simulate rollback
              </button>
            </section>
          )}
          {pending && session.role === "admin" && (
            <section
              className="panel confirmation"
              aria-label="Review registry action"
            >
              <h2>Review: {labels[pending.action]}</h2>
              <p>
                Target: <strong>{pending.target}</strong> · registry revision{" "}
                {pending.expected_revision}
              </p>
              {pending.action === "retrain_plan" ? (
                <p className="muted">
                  A future real retraining job must verify data, use development
                  folds only, validate artifacts, and require human review. This
                  action records rehearsal intent only; no job starts.
                </p>
              ) : (
                <p className="muted">
                  This changes only the temporary preview role. It cannot change
                  model artifacts, real registry state, or forecast history.
                </p>
              )}
              {actionError && (
                <p role="alert" className="error">
                  {actionError}
                </p>
              )}
              <div className="registry-actions">
                <button className="primary" disabled={busy} onClick={execute}>
                  {busy ? "Recording…" : "Confirm simulation"}
                </button>
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => {
                    setPending(null);
                    setActionError("");
                  }}
                >
                  Cancel
                </button>
              </div>
            </section>
          )}
          <section className="panel analytics-panel">
            <h2>Rehearsal history</h2>
            <p className="muted">
              Temporary server-side event log · revision {data.revision}
            </p>
            {data.events.length === 0 ? (
              <p className="muted analytics-caption">No actions recorded.</p>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Action</th>
                      <th>Target</th>
                      <th>Preview champion</th>
                      <th>Actor</th>
                      <th>Recorded UTC</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.events.map((e) => (
                      <tr key={e.sequence}>
                        <td>{labels[e.action]}</td>
                        <td>{e.target}</td>
                        <td>
                          {e.previous} → {e.current}
                        </td>
                        <td>{e.actor}</td>
                        <td>
                          {new Date(e.recorded_at_utc)
                            .toISOString()
                            .slice(0, 19)
                            .replace("T", " ")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
