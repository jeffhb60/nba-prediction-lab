import { useEffect, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { api, ApiError } from "./api";
import type { Snapshot } from "./contracts";
import { dailyRows, actualMargin, winnerResult, marginError, type DailyRecord } from "./daily";
import { Empty } from "./components";

const pct = (v: number | null) => v===null?"—":(v*100).toFixed(1)+"%";
const num = (v: number | null, signed=false) => v===null?"—":(signed && v>0?"+":"")+v.toFixed(1);
const scopeLabel: Record<string,string> = {backtest:"Chronological backtest",holdout:"Independent holdout",replay:"Retrospective replay"};

export function DailyResults({records,showSummary=true}:{records: DailyRecord[];showSummary?:boolean}) {
  const rows = dailyRows(records);
  const summary = new Set(records.map(r=>r.group)).size===1
    ? dailyRows(records.map(r=>({...r,date:"all"})))[0] : undefined;
  const [selected,setSelected] = useState("");
  const [page,setPage] = useState(0);
  const pages = Math.max(1,Math.ceil(rows.length/20)), current=Math.min(page,pages-1);
  const key = (r:{date:string;group:string}) => JSON.stringify([r.date,r.group]);
  if(!rows.length) return <Empty message="No game days in this selection." />;
  return <section className="daily-section">
    <div className="section-heading"><h2>Daily performance</h2><span className="muted">Select a date to review individual games</span></div>
    <p className="quiet-note">Home MOV = home score − away score. MAE is average absolute prediction error; bias is predicted minus actual. Missing forecasts are excluded, not counted as losses.</p>
    {showSummary&&summary&&<div className="daily-kpis" aria-label="Selected period results">
      <div><small>Winner accuracy</small><strong>{pct(summary.accuracy)}</strong><span>{summary.correct} correct · {summary.incorrect} incorrect</span></div>
      <div><small>Avg. predicted home MOV</small><strong>{num(summary.predicted,true)}</strong><span>{summary.margins} paired estimates</span></div>
      <div><small>Avg. actual home MOV</small><strong>{num(summary.actual,true)}</strong><span>Same paired games</span></div>
      <div><small>Mean absolute error</small><strong>{num(summary.mae)}</strong><span>Points · bias {num(summary.bias,true)}</span></div>
    </div>}
    <div className="table-scroll daily-scroll"><table className="daily-table">
      <thead><tr><th>Date / model evidence</th><th>Scored / games</th><th>Correct</th><th>Incorrect</th><th>Avg. predicted MOV</th><th>Avg. actual MOV</th><th>MOV MAE</th><th>MOV bias</th><th>Total MAE</th></tr></thead>
      <tbody>{rows.slice(current*20,(current+1)*20).map(r=><DailyGroup key={key(r)} row={r} expanded={selected===key(r)} toggle={()=>setSelected(selected===key(r)?"":key(r))}/>)}</tbody>
    </table></div>
    <div className="pager daily-pager"><span>Daily page {current+1} of {pages}</span><button className="secondary" disabled={!current} onClick={()=>{setPage(current-1);setSelected("")}}>Previous days page</button><button className="secondary" disabled={current+1===pages} onClick={()=>{setPage(current+1);setSelected("")}}>Next days page</button></div>
  </section>;
}
function DailyGroup({row:r,expanded,toggle}:{row:ReturnType<typeof dailyRows>[number];expanded:boolean;toggle:()=>void}) {
  return <><tr>
    <th scope="row"><button className="date-open" aria-expanded={expanded} onClick={toggle}>{expanded?<ChevronDown size={15}/>:<ChevronRight size={15}/>} {r.date}</button><small className="daily-group-name" title={r.group}>{r.group}</small></th>
    <td>{r.classified} / {r.games.length}<small>{r.margins} MOV pairs</small></td>
    <td><strong className="result-good">{pct(r.accuracy)}</strong><small>{r.correct} correct</small>{r.accuracy!==null&&<div className="accuracy-track" aria-hidden="true"><span style={{width:pct(r.accuracy)}}/></div>}</td>
    <td><strong className="result-bad">{pct(r.wrong)}</strong><small>{r.incorrect} incorrect</small></td>
    <td>{num(r.predicted,true)}</td><td>{num(r.actual,true)}</td><td>{num(r.mae)}</td><td>{num(r.bias,true)}</td><td>{num(r.totalMAE)}<small>{r.totals} pairs</small></td>
  </tr>{expanded&&<tr className="daily-expanded"><td colSpan={9}><table className="daily-detail"><thead><tr><th>Game</th><th>Final (away–home)</th><th>Predicted winner</th><th>Result</th><th>Predicted MOV</th><th>Actual MOV</th><th>Absolute error</th></tr></thead><tbody>{r.games.map(g=>{
    const result=winnerResult(g), error=marginError(g);
    return <tr key={g.id}><th>{g.away} @ {g.home}</th><td>{g.away_score===null||g.home_score===null?"—":g.away_score+"–"+g.home_score}</td><td>{result===null?"—":g.probability!>=.5?g.home:g.away}</td><td className={result===null?"muted":result?"result-good":"result-bad"}>{result===null?"Not scored":result?"Correct":"Incorrect"}</td><td>{num(g.margin,true)}</td><td>{num(actualMargin(g),true)}</td><td>{num(error===null?null:Math.abs(error))}</td></tr>
  })}</tbody></table></td></tr>}</>;
}

type ArchiveRecord = Omit<DailyRecord,"group">;
type ArchiveReport = {available:boolean;seasons:string[];season?:string;scope?:string;records:ArchiveRecord[];replay_through?:string|null};
export function ArchivedDaily({snapshot,onAuthLost}:{snapshot:Snapshot;onAuthLost:()=>void}) {
  const [season,setSeason]=useState(""),[role,setRole]=useState("champion"),[team,setTeam]=useState("");
  const [state,setState]=useState<{path:string; data:ArchiveReport|null; error:string}|null>(null);
  const path="/historical/daily?season="+season+"&role="+role+"&team="+encodeURIComponent(team);
  useEffect(()=>{let active=true;api<ArchiveReport>(path).then(data=>{if(active)setState({path,data,error:""})}).catch(e=>{
    if(!active)return;if(e instanceof ApiError && e.status===401)onAuthLost();else setState({path,data:null,error:"Unable to load archived results."});
  });return()=>{active=false}},[path,snapshot,onAuthLost]);
  const data=state?.path===path?state.data:null;
  const seasons=state?.data?.seasons??[];
  const scope=scopeLabel[data?.scope??""]??"Archived evaluation";
  const records=(data?.records??[]).map(r=>({...r,group:scope+" · "+role}));
  return <>
    <div className="filter-bar analytics-filters">
      <label>Evaluation season<select value={season||data?.season||""} onChange={e=>setSeason(e.target.value)}>{!seasons.length&&<option value={season}>{season||"Latest available"}</option>}{seasons.map(s=><option key={s}>{s}</option>)}</select></label>
      <label>Model role<select value={role} onChange={e=>setRole(e.target.value)}><option value="champion">Champion</option><option value="challenger">Challenger</option></select></label>
      <label>Team abbreviation<input value={team} maxLength={3} placeholder="All teams" onChange={e=>setTeam(e.target.value.toUpperCase())}/></label>
    </div>
    {!data?.available?<Empty message={state?.path===path?(state.error||"No archived evaluation available."):"Loading archived results…"}/>:<>
      <p className="quiet-note">{scope}. Not a timestamped prospective forecast.{data.replay_through&&" Replay through "+data.replay_through+"."}</p>
      {!records.some(r=>winnerResult(r)!==null||marginError(r)!==null)&&<p className="quiet-note">No scored model estimates in this selection. Earlier training-only seasons have no archived out-of-sample predictions.</p>}
      <DailyResults key={path} records={records}/>
    </>}
  </>;
}
