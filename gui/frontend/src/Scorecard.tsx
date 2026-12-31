import {useState} from "react";
import {DailyResults} from "./DailyResults";
import {accuracyTrend,dailyRows,type DailyRecord} from "./daily";
import {predictionMetrics} from "./predictionSummary";
import {useReport} from "./useReport";
import type {HistoryReport} from "./analyticsContracts";
import type {Snapshot} from "./contracts";
import {useData} from "./ResearchPage";

export type ReplayArchive = {available:boolean;records:DailyRecord[];replay_version?:string;
  replay_through?:string;replay_protocol?:string;replay_cutoff?:string;
  replay_coverage?:{eligible:number;replayed:number;same_or_later_date_finals:number}};

export function Dates({start,end,change}:{start:string;end:string;change:(a:string,b:string)=>void}){
  return <><label>Date<input type="date" value={start} onChange={e=>change(e.target.value,end<e.target.value?"":end)}/></label>
    <label>Through (optional)<input type="date" min={start} disabled={!start} value={end} onChange={e=>change(start,e.target.value)}/></label></>
}

const pct=(n:number|null)=>n===null?"—":(100*n).toFixed(1)+"%";
const pts=(n:number|null)=>n===null?"—":n.toFixed(1)+" pts";
const lines=[{key:"cumulative",label:"Cumulative",color:"var(--accent)",dash:"none"},
  {key:"rolling7",label:"7-day rolling",color:"#159477",dash:"6 3"},
  {key:"rolling28",label:"28-day rolling",color:"#a56b24",dash:"2 3"}] as const;

function Trend({records}:{records:DailyRecord[]}){
  const points=accuracyTrend(records);
  const total=dailyRows(records.map(r=>({...r,date:"all"})))[0];
  if(!total?.classified && !total?.margins)return <p className="empty">No scored forecasts for these dates.</p>;
  const first=Date.parse(points[0]?.date??""),last=Date.parse(points.at(-1)?.date??"");
  const x=(d:string)=>45+(Date.parse(d)-first)*630/Math.max(86400000,last-first);
  const y=(v:number)=>165-1.45*v;
  const end=points.at(-1);
  return <>
    <div className="daily-kpis" aria-label="Overall results">
      <div><small>Winner accuracy</small><strong>{pct(total.accuracy)}</strong><span>{total.classified} of {records.length} games graded</span></div>
      <div><small>Right / wrong</small><strong><span className="result-good">{total.correct}</span> / <span className="result-bad">{total.incorrect}</span></strong><span>{pct(total.wrong)} incorrect</span></div>
      <div><small>Average margin error</small><strong>{pts(total.mae)}</strong><span>{total.margins} games · bias {pts(total.bias)}</span></div>
      <div><small>Average total points error</small><strong>{pts(total.totalMAE)}</strong><span>{total.totals} games</span></div>
    </div>
    {!!end&&<section className="panel trend"><h2>Winner accuracy over time</h2>
      <p>Game-weighted accuracy. Rolling windows use the preceding 7 or 28 calendar days within the selected dates.</p>
      <div className="trend-legend">{lines.map(l=><div key={l.key}><span style={{color:l.color}}>━</span> {l.label} <strong>{l.key==="cumulative"?pct(end.cumulative/100):pct(end[l.key].value===null?null:end[l.key].value!/100)}</strong><small>{l.key==="cumulative"?end.n:end[l.key].n} games</small></div>)}</div>
      <svg viewBox="0 0 700 202" role="img" aria-label={'Cumulative, 7-day and 28-day accuracy across '+points.length+' game days'}>
        {[0,25,50,75,100].map(v=><g key={v}><text x="38" textAnchor="end" y={y(v)+4}>{v}%</text><path d={'M45 '+y(v)+'h630'} stroke="var(--line)"/></g>)}
        {lines.map(line=>{
          const vals=points.map(p=>({date:p.date,value:line.key==="cumulative"?p.cumulative:p[line.key].value})).filter(p=>p.value!==null);
          return <g key={line.key}><polyline points={vals.map(p=>x(p.date)+','+y(p.value!)).join(" ")} stroke={line.color} strokeDasharray={line.dash} fill="none" strokeWidth="2.5" strokeLinejoin="round"/>
            {vals.map(p=><circle key={p.date} cx={x(p.date)} cy={y(p.value!)} r={points.length>40?1.8:3} fill={line.color}><title>{p.date} · {line.label}: {p.value!.toFixed(1)}%</title></circle>)}</g>;
        })}
        <text x="45" y="190">{points[0].date}</text>{points.length>1&&<text x="675" y="190" textAnchor="end">{end.date}</text>}
      </svg>
    </section>}
    <details><summary>Day by day and individual games</summary><DailyResults showSummary={false} records={records}/></details>
  </>;
}

export function Scorecard({snapshot,onAuthLost}:{snapshot:Snapshot;onAuthLost:()=>void}){
  const [source,setSource]=useState(snapshot.source==="live"?"2026-27":"recorded"),[start,setStart]=useState(""),[end,setEnd]=useState(""),[team,setTeam]=useState("");
  const {data,error}=useReport<HistoryReport>("/history?days=366",snapshot,onAuthLost);
  const archive=useData<ReplayArchive>(source==="recorded"?"":"/historical/daily?role=champion&season="+source,onAuthLost,snapshot);
  const entries=data?.available?data.entries:[];
  const models=[...new Set(entries.map(e=>e.record.model_version))];
  const primary=models.filter(m=>m.endsWith(" / champion"));
  const groups=source==="recorded"?(primary.length?primary:snapshot.source==="synthetic"?models.slice(0,1):[]).flatMap(model=>{
    const rows=predictionMetrics(entries,model).rows;
    return [...new Set(rows.map(r=>r.group))].map(group=>({
      name:(primary.length>1?model+" · ":"")+(group==="schedule_only"?"Scheduled tipoff only":"Verified tipoff"),
      games:rows.filter(r=>r.group===group).flatMap(r=>r.games)
    }));
  }):archive.data?.available?[{name:source==="2025-26"?"Independent 2025–26 test season":"2026–27 retrospective replay",games:archive.data.records.map(r=>({...r,group:source}))}]:[];
  const teams=[...new Set(groups.flatMap(g=>g.games.flatMap(r=>[r.home,r.away])))].sort();
  const scope=archive.data;
  return <><div className="page-heading"><h1>Model performance</h1></div>
    <div className="filter-bar analytics-filters">
      <label>Primary model<select value={source} onChange={e=>{setSource(e.target.value);setStart("");setEnd("");setTeam("")}}>
        <option value="recorded">{snapshot.source==="live"?"Recorded picks · last 366 days":"Simulated picks"}</option>
        {snapshot.source==="live"&&<><option value="2026-27">2026–27 season replay</option><option value="2025-26">2025–26 backtest</option></>}
      </select></label>
      <label>Team<select aria-label="Team" value={team} onChange={e=>setTeam(e.target.value)}><option value="">All teams</option>{teams.map(t=><option key={t}>{t}</option>)}</select></label>
      <Dates start={start} end={end} change={(a,b)=>{setStart(a);setEnd(b)}}/>
      <button className="secondary" onClick={()=>{setStart("");setEnd("");setTeam("")}}>Clear filters</button>
    </div>
    {source==="2026-27"&&scope?.available&&<div className="panel replay-meta">
      <strong>{scope.replay_coverage?scope.replay_coverage.replayed+" / "+scope.replay_coverage.eligible+" eligible games replayed":"Earlier replay · coverage not independently certified"}</strong>
      <span>Through {scope.replay_through??"unknown"}{scope.replay_cutoff&&" · Prior dates only (cutoff "+scope.replay_cutoff+")"}</span>
      <small>{scope.replay_version??"Model version unavailable"}</small>
    </div>}
    <p className="quiet-note">{source==="recorded"?"Only completed, graded picks count. Timing groups are shown separately.":"Retrospective estimates, not forecasts recorded before tipoff. Never pooled with recorded picks."} Margin error is the absolute difference between predicted and actual home margin.</p>
    {!groups.length&&<p className="empty">{source==="recorded"?error||(!data?"Loading…":"No graded primary picks available."):archive.error||(!archive.data?"Loading…":"Season archive unavailable. Run the season replay and publish its GUI projection.")}</p>}
    {groups.map(g=><section key={g.name}><h2>{g.name}</h2><Trend key={start+end+team} records={g.games.filter(r=>(!start||r.date>=start&&r.date<=(end||start))&&(!team||r.home===team||r.away===team))}/></section>)}
  </>;
}
