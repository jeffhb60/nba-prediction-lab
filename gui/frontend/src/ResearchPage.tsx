import { useEffect, useState } from "react";
import { api, ApiError } from "./api";
import { Empty } from "./components";
type Run = {id:string; name:string; scope:string; target:string; stage:string; n:number;
  parent:string|null; created:string|null; features:string[]; training_seasons:string[];
  metrics:Record<string,number|null>; folds:Record<string,{n:number;metrics:Record<string,number|null>}>;
  versions:Record<string,string>; model_sha256:string|null; estimator:string};
type Candidate = {version:string;status:string;created:string;cutoff:string;features:number;decision:string;
  model_sha256:string;recipes:{role:string;model:string;target:string;run_id:string}[]};
type Research = {available:boolean;rows:Run[];candidates:Candidate[]};
type Player = {id:string;name:string;minutes:number;points:number;rebounds:number;assists:number};
type Side = {team:{abbreviation:string;name:string}; wins:number;losses:number;form:Record<string,number|null>;players?:Player[]};
type Game = {id:string;date:string;home:Side;away:Side;home_score:number;away_score:number;holdout?:Record<string,number|null>};
type Archive = {available:boolean;seasons:string[];season?:string;total:number;games:Game[]};
function useData<T>(path:string,onAuthLost:()=>void){
  const [data,setData]=useState<T|null>(null),[error,setError]=useState("");
  useEffect(()=>{let active=true;setData(null);setError("");api<T>(path).then(d=>{if(active)setData(d)}).catch(e=>{
    if(active){if(e instanceof ApiError && e.status===401)onAuthLost();else setError("Unable to load published evidence.");}
  });return()=>{active=false}},[path,onAuthLost]);
  return {data,error};
}
const label=(s:string)=>s.replaceAll("_"," ");
const number=(n:number|null|undefined)=>n==null?"—":Number(n).toFixed(3);
function Metrics({metrics}:{metrics:Record<string,number|null>}){
  return <>{Object.entries(metrics).map(([k,v])=><span key={k} className="evidence-metric">{label(k)} <b>{number(v)}</b></span>)}</>;
}
export function ResearchEvidence({onAuthLost,registry=false}:{onAuthLost:()=>void;registry?:boolean}){
  const {data,error}=useData<Research>("/research",onAuthLost);
  const [scope,setScope]=useState("development"),[target,setTarget]=useState("home_win"),[query,setQuery]=useState("");
  const rows=data?.rows.filter(r=>r.scope===scope&&r.target===target&&r.name.toLowerCase().includes(query.toLowerCase()))??[];
  if(!data?.available)return <Empty message={error || (data?"No research projection. Run the offline research export.":"Loading research evidence…")}/>;
  return <>
    {registry&&<section className="panel analytics-panel"><h2>Verified local candidate bundles</h2>
      {!data.candidates.length&&<p className="muted">No published candidate metadata.</p>}
      {data.candidates.map(c=><details key={c.version} open><summary>Training through {c.cutoff} · {c.status} · {c.decision}</summary>
        <p>{c.features} input features · Created {c.created} · Not deployment approved</p>
        <table className="data-table"><thead><tr><th>Role / target</th><th>Model recipe</th><th>Source run</th></tr></thead>
        <tbody>{c.recipes.map(r=><tr key={r.role}><td>{label(r.role)}</td><td>{r.model}</td><td>{r.run_id}</td></tr>)}</tbody></table>
        <p className="muted" style={{overflowWrap:"anywhere"}}>Artifact: {c.version}<br/>SHA-256: {c.model_sha256}</p>
      </details>)}
    </section>}
    <section className="panel analytics-panel">
      <h2>{registry?"Research inventory":"Historical and holdout evaluation"}</h2>
      <p className="muted">Original published evidence; development, advanced studies and independent holdout are never pooled.</p>
      <div className="filter-bar"><label>Evidence<select value={scope} onChange={e=>setScope(e.target.value)}>
        <option value="development">Development backtests</option><option value="advanced_development">Phase 4A studies</option><option value="holdout">Independent holdout</option>
      </select></label><label>Target<select value={target} onChange={e=>setTarget(e.target.value)}>
        <option value="home_win">Home win</option><option value="margin">Margin</option><option value="total">Total points</option>
      </select></label><label>Model search<input value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
      <p className="muted">{rows.length} matching records · Metrics belong to the selected evidence scope.</p>
      {!rows.length?<Empty message="No matching published evidence."/>:rows.map(r=><details className="evidence-row" key={r.id}>
        <summary><strong>{r.name}</strong> · {label(r.stage)} · {r.n||"—"} evaluations <Metrics metrics={r.metrics}/></summary>
        <p className="muted">Run: {r.id}{r.parent&&" · Parent: "+r.parent}{r.created&&" · Created: "+r.created}</p>
        {Object.keys(r.folds).length>0&&<div className="table-scroll"><table className="data-table"><thead><tr><th>Validation season</th><th>Games</th><th>Metrics</th></tr></thead>
          <tbody>{Object.entries(r.folds).map(([s,v])=><tr key={s}><td>{s}</td><td>{v.n}</td><td><Metrics metrics={v.metrics}/></td></tr>)}</tbody></table></div>}
        {r.training_seasons.length>0&&<p>Refit seasons: {r.training_seasons.join(", ")}</p>}
        {r.features.length>0&&<details><summary>{r.features.length} registered predictors</summary><p style={{overflowWrap:"anywhere"}}>{r.features.join(", ")}</p></details>}
        {registry&&r.estimator&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{r.estimator}</pre>}
        {registry&&r.model_sha256&&<p style={{overflowWrap:"anywhere"}}>Verified artifact SHA-256: {r.model_sha256}</p>}
      </details>)}
    </section>
  </>;
}
export function HistoricalPage({onAuthLost}:{onAuthLost:()=>void}){
  const [season,setSeason]=useState(""),[team,setTeam]=useState(""),[offset,setOffset]=useState(0);
  const {data,error}=useData<Archive>("/historical?season="+season+"&team="+encodeURIComponent(team)+"&offset="+offset,onAuthLost);
  return <><div className="page-heading"><div><h1>Historical games</h1><p>Completed games and strictly prior-date team features.</p></div></div>
    <div className="filter-bar"><label>Season<select value={season||data?.season||""} onChange={e=>{setSeason(e.target.value);setOffset(0)}}>{!data?.seasons.length&&<option value={season}>{season||"Latest available"}</option>}{data?.seasons.map(s=><option key={s}>{s}</option>)}</select></label>
      <label>Team abbreviation<input maxLength={3} value={team} onChange={e=>{setTeam(e.target.value);setOffset(0)}}/></label></div>
    {!data?.available?<Empty message={error||(data?"No historical season projection available.":"Loading historical games…")}/>:<>
      <p className="muted">{data.total} games · Actual scores are results, not forecasts.</p>
      {data.games.map(g=><details className="panel evidence-row" key={g.id}><summary>{g.date} · {g.away.team.name} {g.away_score} @ {g.home.team.name} {g.home_score}</summary>
        <div className="table-scroll"><table className="data-table"><thead><tr><th>{g.away.team.abbreviation}</th><th>Pregame metric</th><th>{g.home.team.abbreviation}</th></tr></thead>
          <tbody><tr><td>{g.away.wins}–{g.away.losses}</td><th>Season record entering game</th><td>{g.home.wins}–{g.home.losses}</td></tr>
          {Object.keys({...g.home.form,...g.away.form}).map(k=><tr key={k}><td>{number(g.away.form[k])}</td><th>{label(k)}</th><td>{number(g.home.form[k])}</td></tr>)}</tbody></table></div>
        {g.holdout&&<section><h3>Independent holdout estimates (selected predecessors)</h3><Metrics metrics={g.holdout}/></section>}
        <div className="analytics-models">{[g.away,g.home].map(s=><section key={s.team.abbreviation}><h3>{s.team.abbreviation} · Prior player form</h3>
          {s.players?.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Player</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th></tr></thead><tbody>
          {s.players.map(p=><tr key={p.id}><td>{p.name}</td><td>{p.minutes.toFixed(1)}</td><td>{p.points.toFixed(1)}</td><td>{p.rebounds.toFixed(1)}</td><td>{p.assists.toFixed(1)}</td></tr>)}</tbody></table></div>:<p className="muted">No prior player appearances published.</p>}</section>)}</div>
        <p className="muted">Historical features are retrospectively materialized. No unrecorded forecast or player lineup is invented.</p></details>)}
      <div className="registry-actions"><button className="secondary" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-25))}>Previous</button><button className="secondary" disabled={offset+25>=data.total} onClick={()=>setOffset(offset+25)}>Next</button></div>
    </>}
  </>;
}
