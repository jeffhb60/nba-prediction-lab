import { useState } from "react";
import type { Snapshot } from "./contracts";
import type { Metrics, PerformanceReport, Timing } from "./analyticsContracts";
import { useReport } from "./useReport";
import { LifecyclePanel } from "./LifecyclePanel";
import { ResearchEvidence } from "./ResearchPage";
import { Empty } from "./components";
import { AnalyticsChart } from "./AnalyticsChart";

type MetricKey = keyof Metrics;
const fields: {
  label: string;
  key: MetricKey;
  format: "count" | "percent" | "decimal" | "points";
}[] = [
  { label: "Scored records", key: "n", format: "count" },
  { label: "Winner accuracy ↑", key: "accuracy", format: "percent" },
  { label: "Brier score ↓", key: "brier", format: "decimal" },
  { label: "Log loss ↓", key: "log_loss", format: "decimal" },
  { label: "ROC-AUC ↑", key: "roc_auc", format: "decimal" },
  { label: "Expected calibration error ↓", key: "ece", format: "decimal" },
  { label: "Margin MAE ↓", key: "margin_mae", format: "points" },
  { label: "Margin RMSE ↓", key: "margin_rmse", format: "points" },
  { label: "Margin bias", key: "margin_bias", format: "points" },
  { label: "Total MAE ↓", key: "total_mae", format: "points" },
  { label: "Total RMSE ↓", key: "total_rmse", format: "points" },
  { label: "Total bias", key: "total_bias", format: "points" },
  {
    label: "Margin interval coverage (80%)",
    key: "margin_coverage_80",
    format: "percent",
  },
  {
    label: "Total interval coverage (80%)",
    key: "total_coverage_80",
    format: "percent",
  },
  {
    label: "Mean home-win probability",
    key: "mean_probability",
    format: "percent",
  },
];
function value(n: number | null, format: string) {
  return n === null
    ? "—"
    : format === "count"
      ? n.toString()
      : format === "percent"
        ? (100 * n).toFixed(1) + "%"
        : n.toFixed(format === "decimal" ? 3 : 2);
}
function delta(n: number | null, format: string) {
  return n === null ? "—" : (n > 0 ? "+" : "") + value(n, format);
}
function MetricSection({name,models,keys}:{name:string;models:PerformanceReport["models"];keys:string[]}){
  return <><tr className="metric-group"><th colSpan={models.length+1}>{name}</th></tr>
    {keys.map(key=>{const f=fields.find(v=>v.key===key)!;return <tr key={key}><th>{f.label}</th>
      {models.map(m=><td key={m.model.version}>{value(m.metrics[f.key],f.format)}</td>)}</tr>;})}</>;
}
function ProspectivePage({
  snapshot,
  onAuthLost,
}: {
  snapshot: Snapshot;
  onAuthLost: () => void;
}) {
  const [days, setDays] = useState(28),
    [timing, setTiming] = useState<Timing>("actual_verified");
  const { data, error } = useReport<PerformanceReport>(
    `/performance?days=${days}&timing=${timing}`,
    snapshot,
    onAuthLost,
  );
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Model diagnostics</h1>
          <p>{snapshot.source === "live" ? "Compare prospective candidate forecasts on the same timing cohort." : "Compare paired synthetic forecasts on the same timing cohort."}</p>
        </div>
      </div>
      <div className="filter-bar analytics-filters">
        <label>
          Evaluation window
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            {[7, 28, 56].map((d) => (
              <option value={d} key={d}>
                {d} completed days
              </option>
            ))}
          </select>
        </label>
        <label>
          Timing evidence
          <select
            value={timing}
            onChange={(e) => setTiming(e.target.value as Timing)}
          >
            <option value="actual_verified">Actual-time verified</option>
            <option value="schedule_only">Schedule only</option>
          </select>
        </label>
      </div>
      {!data ? (
        <Empty message={error || "Calculating metrics…"} />
      ) : !data.available ? (
        <Empty message={data.message} />
      ) : (
        <>
          <p className="muted analytics-caption">
            {data.message} Actual-time and schedule-only samples are never
            pooled.
          </p>
          {data.models.every((m) => m.metrics.n === 0) ? (
            <Empty message="No eligible scored records for this window." />
          ) : (
            <>
              <div className="analytics-models">
                {data.models.map((m) => (
                  <div className="panel model-tile" key={m.model.version}>
                    <h2>{m.model.version}</h2>
                    <p className="muted">
                      {m.model.family} · {m.metrics.n} scored records
                    </p>
                    <div className="mini-stats diagnostic-kpis">
                      <div>
                        <small>Accuracy</small>
                        <b>{value(m.metrics.accuracy, "percent")}</b>
                      </div>
                      <div>
                        <small>Brier score</small>
                        <b>{value(m.metrics.brier, "decimal")}</b>
                      </div>
                      <div>
                        <small>Margin MAE</small>
                        <b>{value(m.metrics.margin_mae, "points")}</b>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
              <section className="panel analytics-panel">
                <h2>Head-to-head metrics</h2>
                <div className="table-scroll">
                  <table className="data-table metric-table">
                    <thead>
                      <tr>
                        <th>Metric</th>
                        {data.models.map((m) => (
                          <th key={m.model.version}>{m.model.version}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        {name:"Winner classification", keys:["n","accuracy","brier","log_loss","roc_auc","ece","mean_probability"]},
                        {name:"Home margin", keys:["margin_mae","margin_rmse","margin_bias","margin_coverage_80"]},
                        {name:"Total points", keys:["total_mae","total_rmse","total_bias","total_coverage_80"]},
                      ].map(group=><MetricSection key={group.name} name={group.name} models={data.models} keys={group.keys}/>)}
                    </tbody>
                  </table>
                </div>
                <p className="muted analytics-caption">
                  Bias = prediction minus result. Interval coverage is
                  descriptive, not a coverage guarantee.
                </p>
              </section>
              <div className="analytics-models">
                <section className="panel analytics-panel">
                  <h2>Probability calibration</h2>
                  <p className="muted">
                    10 equal-width bins; empty bins omitted.
                  </p>
                  <AnalyticsChart models={data.models} kind="calibration" />
                  <details>
                    <summary>Calibration bin counts</summary>
                    <div className="table-scroll">
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Probability bin</th>
                            {data.models.map((m) => (
                              <th key={m.model.version}>{m.model.version}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {Array.from({ length: 10 }, (_, i) => (
                            <tr key={i}>
                              <td>
                                {i * 10}–{(i + 1) * 10}%
                              </td>
                              {data.models.map((m) => (
                                <td key={m.model.version}>
                                  {m.calibration[i]?.n ?? 0}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </details>
                </section>
                <section className="panel analytics-panel">
                  <h2>Rolling performance</h2>
                  <p className="muted">
                    Trailing seven calendar days · lower Brier is better.
                  </p>
                  <AnalyticsChart models={data.models} kind="rolling" />
                  <div className="table-scroll">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Last rolling period</th>
                          {data.models.map((m) => (
                            <th key={m.model.version}>{m.model.version}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td>Scored records</td>
                          {data.models.map((m) => (
                            <td key={m.model.version}>
                              {m.rolling.at(-1)?.metrics.n ?? 0}
                            </td>
                          ))}
                        </tr>
                        <tr>
                          <td>Brier score</td>
                          {data.models.map((m) => (
                            <td key={m.model.version}>
                              {value(
                                m.rolling.at(-1)?.metrics.brier ?? null,
                                "decimal",
                              )}
                            </td>
                          ))}
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </section>
              </div>
              <section className="panel analytics-panel">
                <h2>Drift monitoring</h2>
                <p className="muted">
                  Recent 7 completed days versus preceding 21. Descriptive
                  changes only; no automatic threshold or promotion.
                </p>
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Model</th>
                        <th>Recent / baseline N</th>
                        <th>Brier Δ</th>
                        <th>Margin MAE Δ</th>
                        <th>Mean probability Δ (pp)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.models.map((m) => (
                        <tr key={m.model.version}>
                          <th>{m.model.version}</th>
                          <td>
                            {m.drift.recent.n} / {m.drift.baseline.n}
                          </td>
                          <td>{delta(m.drift.brier_delta, "decimal")}</td>
                          <td>{delta(m.drift.margin_mae_delta, "points")}</td>
                          <td>
                            {m.drift.mean_probability_delta === null
                              ? "—"
                              : delta(
                                  m.drift.mean_probability_delta * 100,
                                  "points",
                                )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}
        </>
      )}
    </>
  );
}

export function PerformancePage(props:{snapshot:Snapshot;onAuthLost:()=>void;admin?:boolean}){
  const [mode,setMode]=useState("research");
  if(props.snapshot.source!=="live")return <ProspectivePage {...props}/>;
  return <><div className="filter-bar"><button className={mode==="research"?"primary":"secondary"} onClick={()=>setMode("research")}>Historical and research</button>
  <button className={mode==="live"?"primary":"secondary"} onClick={()=>setMode("live")}>Prospective performance</button>
  {props.admin&&<button className={mode==="paired"?"primary":"secondary"} onClick={()=>setMode("paired")}>Candidate comparison</button>}</div>
  {mode==="research"?<><div className="page-heading"><h1>Model diagnostics</h1></div><ResearchEvidence onAuthLost={props.onAuthLost}/></>:mode==="paired"&&props.admin?<><div className="page-heading"><h1>Model diagnostics</h1></div><LifecyclePanel onAuthLost={props.onAuthLost} diagnostics/></>:<ProspectivePage {...props}/>}</>;
}
