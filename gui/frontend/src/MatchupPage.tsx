import { useEffect, useState } from "react";
import { ArrowLeft } from "lucide-react";
import { api, ApiError } from "./api";
import type { Matchup, Snapshot, Team, PlayerForm } from "./contracts";
import { dateLabel, gameTime, signed } from "./logic";
import { Empty, Probability, TeamLine } from "./components";
import { HistoricalPage } from "./ResearchPage";
import { Dates } from "./Scorecard";
import { datePlus, selectGames } from "./logic";
import { EfficiencyChart } from "./Chart";
function PlayerTable({ players, team, live }: { players: PlayerForm[]; team: Team; live: boolean }) {
  return (
    <section className="panel">
      <h2>{team.abbreviation} · {live ? "Recent player form" : "Simulated player form"}</h2>
      <p className="muted text-xs">
        {live ? "Last five appearances for this team · not a confirmed lineup" : "Fictional players · illustrative per-game averages"}
      </p>
      {!players.length ? <Empty message="Player form unavailable." /> : <table className="comparison">
        <thead>
          <tr>
            <th>Player</th>
            <th>MIN</th>
            <th>PTS</th>
            <th>REB</th>
            <th>AST</th>
          </tr>
        </thead>
        <tbody>
          {players.map((p) => (
            <tr key={p.id}>
              <th>{p.name}</th>
              <td>{p.minutes.toFixed(1)}</td>
              <td>{p.points.toFixed(1)}</td>
              <td>{p.rebounds.toFixed(1)}</td>
              <td>{p.assists.toFixed(1)}</td>
            </tr>
          ))}
        </tbody>
      </table>}
    </section>
  );
}
export function MatchupPage({
  id,
  snapshot,
  open,
  onAuthLost,
}: {
  id: string;
  snapshot: Snapshot;
  open: (id: string) => void;
  onAuthLost: () => void;
}) {
  const [m, setM] = useState<Matchup | null>(null),
    [error, setError] = useState("");
  const [scope,setScope]=useState("season"),[query,setQuery]=useState("");
  const [start,setStart]=useState(""),[end,setEnd]=useState("");
  const available=selectGames(snapshot,"all",query,scope==="past"?"final":"all")
    .filter(g=>(!start||g.date>=start&&g.date<=(end||start))&&
      (scope!=="future"||g.status==="scheduled"&&g.date>=snapshot.data_date&&g.date<=datePlus(snapshot.data_date,98)))
    .sort((a,b)=>b.date.localeCompare(a.date)||(b.scheduled_start_utc??"").localeCompare(a.scheduled_start_utc??"")||a.id.localeCompare(b.id));
  const active=available.some(g=>g.id===id)?id:"";
  const completeScore = m?.game.status==="final" && m.game.home_score!==null && m.game.away_score!==null;
  const actualMargin = completeScore && m ? m.game.home_score!-m.game.away_score! : null;
  const estimate = m?.game.forecast ?? m?.game.advance_preview;
  useEffect(() => {
    let ok = true;
    setM(null);
    setError("");
    if (id && scope!=="archive")
      api<Matchup>("/matchups/" + encodeURIComponent(id))
        .then((v) => {
          if (ok) setM(v);
        })
        .catch((e) => {
          if (ok) {
            if (e instanceof ApiError && e.status === 401) onAuthLost();
            else setError(e.message);
          }
        });
    return () => {
      ok = false;
    };
  }, [id, snapshot, onAuthLost, scope]);
  return (
    <>
      <div className="page-heading">
        <div>
          <button
            className="back"
            onClick={() => (location.hash = "predictions")}
          >
            <ArrowLeft size={15} /> Predictions
          </button>
          <h1>Matchup analysis</h1>

        </div>
      </div>
      <div className="filter-bar analytics-filters">
        <label>Schedule<select value={scope} onChange={e=>setScope(e.target.value)}>
          <option value="season">All current season</option><option value="past">Completed</option><option value="future">Next 14 weeks</option>
          {snapshot.source==="live"&&<option value="archive">Earlier seasons</option>}
        </select></label>
        {scope!=="archive"&&<>
          <Dates start={start} end={end} change={(a,b)=>{setStart(a);setEnd(a?b:"")}}/>
          <label>Team<input type="search" placeholder="City, name or code" value={query} onChange={e=>setQuery(e.target.value)}/></label>
          <button className="secondary" onClick={()=>{setStart("");setEnd("");setQuery("");setScope("season")}}>Clear filters</button>
        </>}
      </div>
      {scope==="archive"?<HistoricalPage initial="2025-26" onAuthLost={onAuthLost}/>:<>
      <details className="game-list" open={!active}>
        <summary>{active?"Change matchup":"Choose a game"} · {available.length} games</summary>
        <div>{available.map(g=><button key={g.id} aria-pressed={id===g.id} onClick={e=>{e.currentTarget.closest("details")!.open=false;open(g.id)}}>
          <span>{g.date}</span><b>{g.away.abbreviation} @ {g.home.abbreviation}</b><span>{g.status==="final"&&g.away_score!=null&&g.home_score!=null?g.away_score+" – "+g.home_score:gameTime(g)}</span><small>{g.status}</small>
        </button>)}</div>
      </details></>}
      {scope==="archive"?null:!active ? (
        !available.length&&<Empty message="No games match these filters."/>
      ) : error ? (
        <Empty message={error} />
      ) : !m || m.game.id!==id ? (
        <Empty message="Loading matchup…" />
      ) : (
        <>
          <section className="matchup-scoreboard">
            <div className="scoreboard-meta"><span>{dateLabel(m.game.date)} · {gameTime(m.game)}</span><span className="scoreboard-status">{m.game.status.replace("_"," ")}</span></div>
            <div className="scoreboard-teams">
              <div className="scoreboard-side"><TeamLine team={m.game.away}/><span className="scoreboard-role">Away</span></div>
              <div className="scoreboard-center">
                {completeScore?<><strong>{m.game.away_score}<span>–</span>{m.game.home_score}</strong><small>Final score</small></>:<><strong className="versus">VS</strong><small>{m.game.status==="final"?"Score unavailable":"Matchup"}</small></>}
              </div>
              <div className="scoreboard-side home-side"><TeamLine team={m.game.home}/><span className="scoreboard-role">Home</span></div>
            </div>
            {estimate ? <div className="scoreboard-estimate">
              <div className="estimate-prob"><small>Win probability</small><Probability game={{...m.game,forecast:estimate}}/></div>
              <div className="estimate-stat"><small>Predicted home MOV</small><strong>{signed(estimate.home_margin)}</strong><span>{actualMargin!==null?"Actual "+signed(actualMargin):"80% model reference: "+estimate.margin_interval_80.join(" to ")}</span></div>
              <div className="estimate-stat"><small>Predicted total</small><strong>{estimate.total.toFixed(1)}</strong><span>{completeScore?"Actual "+(m.game.home_score!+m.game.away_score!):"80% model reference: "+estimate.total_interval_80.join(" to ")}</span></div>
            </div>:<p className="scoreboard-unavailable">No recorded forecast for this fixture.{completeScore?" Archived backtests are available in Historical games where evidence exists.":""}</p>}

            {!m.game.forecast && m.game.advance_preview && <p className="muted">Advance estimate · based on observed results through the previous day at generation. Rest and travel are not projected. Accuracy may decline further out; not scored as an issued pregame forecast.</p>}
            {estimate && (
              <p className="muted text-xs">
                Model: {estimate.model_version} · Created{" "}
                {new Date(estimate.created_at_utc).toISOString()} ·
                {m.source === "live" ? "Local candidate; intervals are model estimates." : "Simulated estimates, not validated intervals."}
              </p>
            )}
          </section>
          {m.home_form && m.away_form ? <div className="analysis-grid matchup-efficiency">
            <section className="panel">
              <h2>Team efficiency</h2>
              <p className="muted">Points per 100 possessions · {m.source === "live" ? "prior-date season totals; estimated possessions" : "simulated"}</p>
              <EfficiencyChart matchup={m} />
            </section>
            <section className="panel">
              <h2>Team comparison</h2>
              <table className="comparison">
                <thead>
                  <tr>
                    <th>{m.game.away.abbreviation}</th>
                    <th>Metric</th>
                    <th>{m.game.home.abbreviation}</th>
                  </tr>
                </thead>
                <tbody>
                  {(
                    [
                      ["Offensive rating", "offensive_rating"],
                      ["Defensive rating", "defensive_rating"],
                      ["Net rating", "net_rating"],
                      [m.source === "live" ? "Estimated possessions/game" : "Pace", "pace"],
                    ] as const
                  ).map(([label, k]) => (
                    <tr key={k}>
                      <td>{m.away_form![k].toFixed(1)}</td>
                      <th>{label}</th>
                      <td>{m.home_form![k].toFixed(1)}</td>
                    </tr>
                  ))}
                  <tr>
                    <td>
                      {m.away_form.wins}–{m.away_form.losses}
                    </td>
                    <th>Record</th>
                    <td>
                      {m.home_form.wins}–{m.home_form.losses}
                    </td>
                  </tr>
                  <tr>
                    <td>
                      <div className="form-dots">
                        {m.away_form.last5.map((v, i) => (
                          <span key={i} className={v}>
                            {v}
                          </span>
                        ))}
                      </div>
                    </td>
                    <th>Last five</th>
                    <td>
                      <div className="form-dots">
                        {m.home_form.last5.map((v, i) => (
                          <span key={i} className={v}>
                            {v}
                          </span>
                        ))}
                      </div>
                    </td>
                  </tr>
                </tbody>
              </table>
            </section>
          </div> : <Empty message="Prior-date team form unavailable for this fixture." />}
          <div className="analysis-grid">
            <PlayerTable players={m.away_players} team={m.game.away} live={m.source === "live"} />
            <PlayerTable players={m.home_players} team={m.game.home} live={m.source === "live"} />
          </div>
        </>
      )}
    </>
  );
}
