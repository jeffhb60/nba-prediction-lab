import {useState} from "react";
import {DailyResults} from "./DailyResults";
import {dailyRows,type DailyRecord} from "./daily";
import {predictionMetrics} from "./predictionSummary";
import {useReport} from "./useReport";
import type {HistoryReport} from "./analyticsContracts";
import type {Snapshot} from "./contracts";
import {useData} from "./ResearchPage";

export function Dates({start,end,change}:{start:string;end:string;change:(a:string,b:string)=>void}){
  return <><label>Date<input type="date" value={start} onChange={e=>change(e.target.value,end<e.target.value?"":end)}/></label>
    <label>Through (optional)<input type="date" min={start} disabled={!start} value={end} onChange={e=>change(start,e.target.value)}/></label></>
}

function Trend({records}:{records:DailyRecord[]}){
  const days=dailyRows(records).reverse();
  const total=dailyRows(records.map(r=>({...r,date:"all"})))[0];
  if(!total?.classified && !total?.margins)return <p className="empty">No scored forecasts for these dates.</p>;
  let n=0,right=0;
  const points=days.filter(d=>d.classified).map(d=>{
    n+=d.classified;right+=d.correct;
    return {date:d.date,value:100*right/n};
  });
  const x=(i:number)=>45+i*630/Math.max(1,points.length-1);
  const y=(v:number)=>165-1.45*v;
  return <>
    <div className="daily-kpis" aria-label="Overall results">
      <div><small>Winners picked correctly</small><strong>{total.accuracy===null?"—":(100*total.accuracy).toFixed(1)+"%"}</strong><span>{total.classified} of {records.length} games graded</span></div>
      <div><small>Right</small><strong className="result-good">{total.correct}</strong></div>
      <div><small>Wrong</small><strong className="result-bad">{total.incorrect}</strong></div>
      <div><small>Average margin error</small><strong>{total.mae===null?"—":total.mae.toFixed(1)+" pts"}</strong><span>{total.margins} games</span></div>
    </div>
    {!!points.length&&<section className="panel trend"><h2>Winner accuracy over time</h2>
      <p>Running percentage of correct picks since the first selected game. Each game counts once.</p>
      <svg viewBox="0 0 700 202" role="img" aria-label={'Running accuracy across '+points.length+' game days'}>
        {[0,25,50,75,100].map(v=><g key={v}><text x="38" textAnchor="end" y={y(v)+4}>{v}%</text><path d={'M45 '+y(v)+'h630'} stroke="var(--line)"/></g>)}
        <polyline points={points.map((p,i)=>x(i)+','+y(p.value)).join(" ")} stroke="var(--accent)" fill="none" strokeWidth="3" strokeLinejoin="round"/>
        {points.map((p,i)=><circle key={p.date} cx={x(i)} cy={y(p.value)} r={points.length>40?2:4} fill="var(--accent)"><title>{p.date} · {p.value.toFixed(1)}%</title></circle>)}
        <text x="45" y="190">{points[0].date}</text>{points.length>1&&<text x="675" y="190" textAnchor="end">{points.at(-1)!.date}</text>}
      </svg>
    </section>}
    <details><summary>Day by day and individual games</summary><DailyResults showSummary={false} records={records}/></details>
  </>;
}

export function Scorecard({snapshot,onAuthLost}:{snapshot:Snapshot;onAuthLost:()=>void}){
  const [source,setSource]=useState("recorded"),[start,setStart]=useState(""),[end,setEnd]=useState("");
  const {data,error}=useReport<HistoryReport>("/history?days=366",snapshot,onAuthLost);
  const archive=useData<{available:boolean;records:DailyRecord[]}>(
    source==="recorded"?"":"/historical/daily?role=champion&season="+source,onAuthLost);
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
  return <><div className="page-heading"><h1>Model performance</h1></div>
    <div className="filter-bar analytics-filters">
      <label>Primary model<select value={source} onChange={e=>{setSource(e.target.value);setStart("");setEnd("")}}>
        <option value="recorded">{snapshot.source==="live"?"Recorded picks · last 366 days":"Simulated picks"}</option>
        {snapshot.source==="live"&&<><option value="2025-26">2025–26 backtest</option><option value="2026-27">2026–27 replay</option></>}
      </select></label>
      <Dates start={start} end={end} change={(a,b)=>{setStart(a);setEnd(b)}}/>
      <button className="secondary" onClick={()=>{setStart("");setEnd("")}}>All dates</button>
    </div>
    <p className="quiet-note">{source==="recorded"?"Only completed, graded picks count. Timing groups are shown separately.":"Archived predictions use the model evaluated for that season. They are separate from live picks."} Margin error measures how far the predicted home winning margin was from the final margin, in either direction.</p>
    {!groups.length&&<p className="empty">{source==="recorded"?error||(!data?"Loading…":"No graded primary picks available."):archive.error||(!archive.data?"Loading…":"Season archive unavailable.")}</p>}
    {groups.map(g=><section key={g.name}><h2>{g.name}</h2><Trend key={start+end} records={g.games.filter(r=>!start||r.date>=start&&r.date<=(end||start))}/></section>)}
  </>;
}
