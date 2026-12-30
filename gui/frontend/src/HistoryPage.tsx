import { useState } from "react";
import type { Snapshot } from "./contracts";
import type { HistoryReport } from "./analyticsContracts";
import { useReport } from "./useReport";
import { Empty, Tag } from "./components";
import { gameTime } from "./logic";
import { ArchivedDaily, DailyResults } from "./DailyResults";

const PAGE_SIZE = 20;
const timingLabels: Record<string, string> = {
  actual_verified: "Actual-time verified",
  schedule_only: "Schedule only",
  excluded: "Excluded",
  pending: "Pending",
};
export function HistoryPage({
  snapshot,
  onAuthLost,
}: {
  snapshot: Snapshot;
  onAuthLost: () => void;
}) {
  const [scope,setScope] = useState("recorded");
  const [days, setDays] = useState(28),
    [model, setModel] = useState("all"),
    [query, setQuery] = useState(""),
    [evidence, setEvidence] = useState("all"),
    [page, setPage] = useState(0);
  const { data, error } = useReport<HistoryReport>(
    "/history?days=" + days,
    snapshot,
    onAuthLost,
  );
  const all = data?.entries ?? [];
  const models = [...new Set(all.map((e) => e.record.model_version))].sort();
  const filtered = all.filter(
    ({ record: r, timing }) =>
      (model === "all" || r.model_version === model) &&
      (evidence === "all" || timing === evidence) &&
      (!query.trim() ||
        [
          r.home.abbreviation,
          r.away.abbreviation,
          r.home.city + " " + r.home.name,
          r.away.city + " " + r.away.name,
        ].some((x) => x.toLowerCase().includes(query.trim().toLowerCase()))),
  );
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const current = Math.min(page, pages - 1);
  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Prediction history</h1>
          <p>Daily winner accuracy and home margin error.</p>
        </div>
      </div>
      {snapshot.source==="live"&&<div className="history-tabs" role="group" aria-label="Prediction evidence"><button aria-pressed={scope==="recorded"} onClick={()=>setScope("recorded")}>Recorded forecasts</button><button aria-pressed={scope==="archived"} onClick={()=>setScope("archived")}>Historical evaluation</button></div>}
      {scope==="archived"&&snapshot.source==="live"? <ArchivedDaily snapshot={snapshot} onAuthLost={onAuthLost}/> : <>
      <div className="filter-bar analytics-filters">
        <label>
          History window
          <select
            value={days}
            onChange={(e) => {
              setDays(Number(e.target.value));
              setPage(0);
            }}
          >
            {[7, 28, 56, 366].map((d) => (
              <option key={d} value={d}>
                {d === 366 ? "Full year" : d + " days"}
              </option>
            ))}
          </select>
        </label>
        <label>
          Model
          <select
            value={model}
            onChange={(e) => {
              setModel(e.target.value);
              setPage(0);
            }}
          >
            <option value="all">All models</option>
            {models.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
        <label>
          Timing evidence
          <select
            value={evidence}
            onChange={(e) => {
              setEvidence(e.target.value);
              setPage(0);
            }}
          >
            <option value="all">All evidence</option>
            {Object.entries(timingLabels).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <label className="search-label">
          Team search
          <input
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setPage(0);
            }}
            placeholder="Team or abbreviation"
          />
        </label>
      </div>
      {!data ? (
        <Empty message={error || "Loading history…"} />
      ) : !data.available ? (
        <Empty message={data.message} />
      ) : (
        <>
          <p className="quiet-note">{snapshot.source==="live"?"Recorded local forecasts only. Actual-time and schedule-only results remain separate.":"Simulated evidence, not model validation."}</p>
          <DailyResults key={JSON.stringify([days,model,evidence,query])} records={filtered.map(({record:r,timing,result})=>({
            id:r.game_id,date:r.date,group:r.model_version+" · "+timingLabels[timing],
            home:r.home.abbreviation,away:r.away.abbreviation,home_score:r.home_score,away_score:r.away_score,
            probability:result!==null ? r.forecast?.home_win_probability??null:null,
            margin:result!==null ? r.forecast?.home_margin??null:null
          }))}/>
          <div className="history-summary">
            <span>
              <b>{filtered.length}</b> game-model records
            </span>
            <span>
              <b>
                {filtered.filter((e) => e.timing === "actual_verified").length}
              </b>{" "}
              actual-time verified
            </span>
            <span>
              <b>
                {filtered.filter((e) => e.timing === "schedule_only").length}
              </b>{" "}
              schedule only
            </span>
            <span>
              <b>{filtered.filter((e) => e.timing === "pending").length}</b>{" "}
              pending
            </span>
          </div>
          {filtered.length === 0 ? (
            <Empty message="No records match your filters." />
          ) : (
            <section className="panel analytics-panel">
              <h2>Forecast records</h2>
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Game / scheduled time</th>
                      <th>Model / created UTC</th>
                      <th>Home win</th>
                      <th>Margin / total</th>
                      <th>Final (away–home)</th>
                      <th>Timing / result</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filtered
                      .slice(current * PAGE_SIZE, (current + 1) * PAGE_SIZE)
                      .map(({ record: r, timing, result }) => (
                        <tr key={r.game_id + "_" + r.model_version}>
                          <td>
                            <strong>
                              {r.away.abbreviation} @ {r.home.abbreviation}
                            </strong>
                            <small>
                              {r.date} · {gameTime(r)}
                            </small>
                          </td>
                          <td>
                            <span>{r.model_version}</span>
                            <small>
                              {r.forecast
                                ? new Date(r.forecast.created_at_utc)
                                    .toISOString()
                                    .slice(0, 16)
                                    .replace("T", " ")
                                : "No forecast"}
                            </small>
                          </td>
                          <td>
                            {r.forecast
                              ? (100 * r.forecast.home_win_probability).toFixed(
                                  1,
                                ) + "%"
                              : "—"}
                          </td>
                          <td>
                            {r.forecast
                              ? (r.forecast.home_margin > 0 ? "+" : "") +
                                r.forecast.home_margin.toFixed(1) +
                                " / " +
                                r.forecast.total.toFixed(1)
                              : "—"}
                          </td>
                          <td>
                            {r.home_score !== null && r.away_score !== null
                              ? r.away_score + "–" + r.home_score
                              : r.status.replace("_", " ")}
                          </td>
                          <td>
                            <Tag
                              tone={
                                timing === "actual_verified"
                                  ? "green"
                                  : timing === "schedule_only"
                                    ? "amber"
                                    : "neutral"
                              }
                            >
                              {timingLabels[timing]}
                            </Tag>
                            <small>
                              {result === null
                                ? "Not scored"
                                : result === "correct"
                                  ? "Winner correct"
                                  : "Winner incorrect"}
                            </small>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
              <div className="pager">
                <span>
                  Page {current + 1} of {pages}
                </span>
                <button
                  className="secondary"
                  disabled={current === 0}
                  onClick={() => setPage(current - 1)}
                >
                  Previous
                </button>
                <button
                  className="secondary"
                  disabled={current + 1 === pages}
                  onClick={() => setPage(current + 1)}
                >
                  Next
                </button>
              </div>
            </section>
          )}
        </>
      )}
      </>}
    </>
  );
}
