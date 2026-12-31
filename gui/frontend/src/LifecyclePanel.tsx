import { useState } from "react";
import { useData } from "./ResearchPage";
import { Empty, Tag } from "./components";
import "./lifecycle.css";

type Role = "champion" | "challenger";
type Target = "home_win" | "margin" | "total";
type Metrics = Record<Role, Record<Target, Record<string, number | null>>>;
type Cohort = { games: number; parent: Metrics; candidate: Metrics };
type Policy = { min_retrospective:number; min_actual_verified:number;
  max_log_loss_increase:number; max_brier_increase:number; max_mae_increase:number };
type Comparison = { eligible:boolean; blockers:string[]; policy:Policy;
  retrospective:Cohort; prospective_actual_verified:Cohort; prospective_schedule_only:Cohort };
type Candidate = {version:string; integrity:string; train_through:string; validation_first:string;
  validation_last:string; validation_games:number; review_status:"not_selected"|"blocked"|"compared";
  comparison:Comparison|null};
type Event = {sequence:number;action:"promote"|"rollback";from:string;to:string;created_at_utc:string};
type Review = {available:boolean;stale:boolean;captured_at_utc:string;original:string;active:string;
  candidates:Candidate[];event_count:number;events:Event[]};
const short = (v:string) => v.startsWith("retrain-") ? "Retrained · "+v.slice(8,20) : v;
const date = (v:string) => new Date(v).toLocaleString();
const fields: {target:Target;key:string;label:string;unit?:"percent"|"points";better?:"up"|"down"}[] = [
  {target:"home_win",key:"accuracy",label:"Winner accuracy",unit:"percent",better:"up"},
  {target:"home_win",key:"log_loss",label:"Log loss",better:"down"},
  {target:"home_win",key:"brier",label:"Brier score",better:"down"},
  {target:"home_win",key:"roc_auc",label:"ROC AUC",better:"up"},
  {target:"home_win",key:"ece",label:"Calibration error",better:"down"},
  ...(["margin","total"] as const).flatMap(target=>[
    {target,key:"mae",label:"Mean absolute error",unit:"points",better:"down"} as const,
    {target,key:"rmse",label:"RMSE",unit:"points",better:"down"} as const,
    {target,key:"bias",label:"Bias",unit:"points"} as const,
    ...([80,95]).flatMap(level=>[
      {target,key:"coverage"+level,label:level+"% interval coverage",unit:"percent"} as const,
      {target,key:"width"+level,label:level+"% interval width",unit:"points"} as const,
    ])
  ])
];
function metric(n:number|null|undefined,unit?:string,delta=false){
  if(n==null||!Number.isFinite(n)) return "—";
  const digits=unit==="percent"?1:unit==="points"?2:3;
  const val=(unit==="percent"?100*n:n).toFixed(digits);
  return (delta&&n>0?"+":"")+val+(unit==="percent"?(delta?" pp":"%"):unit==="points"?" pts":"");
}
function ComparisonTable({value,role}:{value:Cohort;role:Role}){
  if(!value.games)return <Empty message="No paired scored games in this evidence cohort." />;
  return <div className="table-scroll"><table className="data-table lifecycle-table">
    <thead><tr><th>Metric</th><th>Original</th><th>Candidate</th><th>Difference</th></tr></thead>
    <tbody>{(["home_win","margin","total"] as const).map(t=><MetricGroup key={t} target={t} value={value} role={role}/>)}</tbody>
  </table></div>;
}
function MetricGroup({target,value,role}:{target:Target;value:Cohort;role:Role}){
  return <><tr className="metric-group"><th colSpan={4}>{target==="home_win"?"Winner classification":target==="margin"?"Home margin of victory":"Total points"}</th></tr>
    {fields.filter(f=>f.target===target).map(f=>{
      const a=value.parent[role]?.[target]?.[f.key], b=value.candidate[role]?.[target]?.[f.key];
      const d=a==null||b==null?null:b-a;
      const tone=d==null||d===0||!f.better?"":(f.better==="up"?d>0:d<0)?"lifecycle-better":"lifecycle-worse";
      return <tr key={f.key}><th>{f.label}{f.better==="up"?" ↑":f.better==="down"?" ↓":""}</th>
        <td>{metric(a,f.unit)}</td><td>{metric(b,f.unit)}</td><td className={tone}>{metric(d,f.unit,true)}</td></tr>;
    })}</>;
}
const cohorts = [
  ["retrospective","Retrospective validation","Chronological validation; not prospective."],
  ["prospective_actual_verified","Actual-time verified","Paired forecasts with verified pregame timing."],
  ["prospective_schedule_only","Schedule-only","Descriptive only; never counts toward promotion."],
] as const;
function CandidateReview({comparison,stale}:{comparison:Comparison;stale:boolean}){
  const [cohort,setCohort]=useState<(typeof cohorts)[number][0]>("retrospective");
  const [role,setRole]=useState<Role>("champion");
  const p=comparison.policy;
  return <>
    <div className="lifecycle-gates">
      <div><small>Retrospective sample</small><strong>{comparison.retrospective.games} / {p.min_retrospective}</strong></div>
      <div><small>Actual-time sample</small><strong>{comparison.prospective_actual_verified.games} / {p.min_actual_verified}</strong></div>
      <div><small>Schedule-only pairs</small><strong>{comparison.prospective_schedule_only.games}</strong></div>
    </div>
    <div className="lifecycle-decision">
      <strong>{stale?"Review expired":comparison.eligible?"Eligible at time of review":"Promotion blocked"}</strong>
      {comparison.blockers.length>0&&<ul>{comparison.blockers.map(b=><li key={b}>{b}</li>)}</ul>}
      <p className="muted">Max increases: log loss {p.max_log_loss_increase}, Brier {p.max_brier_increase}, margin and total MAE {p.max_mae_increase} pt. Actual-time evidence must improve at least one gated metric.</p>
    </div>
    <div className="filter-bar">
      <label>Evidence cohort<select value={cohort} onChange={e=>setCohort(e.target.value as typeof cohort)}>{cohorts.map(([key,title])=><option key={key} value={key}>{title}</option>)}</select></label>
      <label>Model role<select value={role} onChange={e=>setRole(e.target.value as Role)}><option value="champion">Champion</option><option value="challenger">Challenger</option></select></label>
    </div>
    <p className="muted">{cohorts.find(([key])=>key===cohort)?.[2]} {comparison[cohort].games} games.</p>
    <ComparisonTable value={comparison[cohort]} role={role}/>
  </>;
}
export function LifecyclePanel({onAuthLost,diagnostics=false}:{onAuthLost:()=>void;diagnostics?:boolean}){
  const [revision,setRevision]=useState(0),[selection,setSelection]=useState("");
  const {data,error}=useData<Review>("/admin/lifecycle",onAuthLost,revision);
  const selected=data?.available ? data.candidates.find(c=>c.version===selection)??data.candidates[0] : undefined;
  const stale=!!data?.stale || !!data?.available && Date.now()-Date.parse(data.captured_at_utc)>86400000;
  return <section className="panel analytics-panel lifecycle">
    <div className="lifecycle-heading"><div><h2>{diagnostics?"Paired candidate comparison":"Model lifecycle"}</h2><p className="muted">Administrator review · local forecasts only</p></div>
      <button className="secondary" onClick={()=>setRevision(r=>r+1)}>Reload review</button></div>
    {!data?.available?<><Empty message={error||(data?"No verified lifecycle review has been published.":"Loading lifecycle review…")}/>
      <p className="muted">Export and import a review on the research host. No model files are exposed to the GUI.</p></>:
      <>
        <div className="lifecycle-heading"><p className="muted">Recorded {date(data.captured_at_utc)}</p><Tag tone={stale?"amber":"neutral"}>{stale?"Older than 24 hours":"Published review"}</Tag></div>
        <p className="muted">Saved evidence, not live authorization. Even a recent review may be superseded by a host operation.</p>
        {!diagnostics&&<div className="lifecycle-gates">
          <div><small>Recorded active model</small><strong title={data.active}>{short(data.active)}</strong></div>
          <div><small>Staged candidates</small><strong>{data.candidates.length}</strong></div>
          <div><small>Activation events</small><strong>{data.event_count}</strong></div>
        </div>}
        {!selected?<Empty message="No staged retraining candidates. The original model remains the reference."/>:
          <>
            <div className="filter-bar"><label>Candidate<select value={selected.version} onChange={e=>setSelection(e.target.value)}>{data.candidates.map(c=><option key={c.version} value={c.version}>{short(c.version)} · {c.train_through}</option>)}</select></label>
            <Tag tone="neutral">{selected.version===data.active?"Recorded active":"Staged"}</Tag></div>
            <dl className="lifecycle-meta"><dt>Training through</dt><dd>{selected.train_through}</dd><dt>Validation</dt><dd>{selected.validation_first} – {selected.validation_last} · {selected.validation_games} games</dd><dt>Version</dt><dd>{selected.version}</dd></dl>
            {selected.comparison?<CandidateReview key={selected.version} comparison={selected.comparison} stale={stale}/>:
              <Empty message={selected.review_status==="blocked"?"Comparison could not be verified. Review the candidate on the host.":"Not evaluated in this export. Select this candidate when exporting a new review."}/>}
          </>}
        {!diagnostics&&<>
          <details className="lifecycle-host"><summary>Host review commands</summary>
            <p className="muted">Run in PowerShell on the research host. These examples only preview or export. Training, shadow issuance, promotion and rollback execution are never available through the browser.</p>
            <pre>{".\\.venv\\Scripts\\python.exe lifecycle.py train --plan"}</pre>
            {selected&&<><pre>{".\\.venv\\Scripts\\python.exe lifecycle.py compare "+selected.version}</pre>
              <pre>{".\\.venv\\Scripts\\python.exe gui\\export_lifecycle.py --candidate "+selected.version}</pre>
              {!stale&&selected.comparison?.eligible&&data.active===data.original&&<pre>{".\\.venv\\Scripts\\python.exe lifecycle.py promote "+selected.version+" --plan"}</pre>}</>}
            {data.active!==data.original&&<pre>{".\\.venv\\Scripts\\python.exe lifecycle.py rollback --plan"}</pre>}
          </details>
          <h3>Activation history</h3>
          {!data.events.length?<p className="muted">No promotion or rollback recorded.</p>:<>
            <p className="muted">Showing {data.events.length} most recent of {data.event_count} events.</p>
            <div className="table-scroll"><table className="data-table"><thead><tr><th>Event</th><th>Previous model</th><th>Selected model</th><th>Recorded</th></tr></thead>
              <tbody>{data.events.map(e=><tr key={e.sequence}><td>#{e.sequence} {e.action}</td><td title={e.from}>{short(e.from)}</td><td title={e.to}>{short(e.to)}</td><td>{date(e.created_at_utc)}</td></tr>)}</tbody></table></div></>}
        </>}
      </>}
  </section>;
}
