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
type Side = {team:{abbreviation:string;name:string}; wins:number|null;losses:number|null;form:Record<string,number|null>;players?:Player[]};
type Game = {id:string;date:string;home:Side;away:Side;home_score:number;away_score:number;holdout?:Record<string,number|null>;backtest?:Record<string,number|null>;replay?:Record<string,number|null>;predictors?:Record<string,number|null>};
type Archive = {available:boolean;seasons:string[];season?:string;total:number;games:Game[];coverage?:Record<string,{missing:number;total:number}>;backtest_models?:Record<string,{name:string;run_id:string}>;replay_version?:string;replay_through?:string};
export function useData<T>(path:string,onAuthLost:()=>void,revision?:unknown){
  const [state,setState]=useState<{path:string;revision:unknown;data:T|null;error:string}|null>(null);
  useEffect(()=>{let active=true;if(!path)return;api<T>(path).then(data=>{if(active)setState({path,revision,data,error:""})}).catch(e=>{
    if(active){if(e instanceof ApiError && e.status===401)onAuthLost();else setState({path,revision,data:null,error:"Unable to load published evidence."});}
  });return()=>{active=false}},[path,revision,onAuthLost]);
  const current=path&&state?.path===path&&state.revision===revision?state:null;
  return {data:current?.data??null,error:current?.error??""};
}
const label=(s:string)=>s.replaceAll("_"," ");
const number=(n:number|null|undefined)=>n==null?"—":Number(n).toFixed(3);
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
      {!rows.length?<Empty message="No matching published evidence."/>:
      <div className="diagnostic-runs">{rows.map(r=><details className="evidence-row diagnostic-run" key={r.id}>
        <summary>
          <div className="diagnostic-run-name"><strong>{r.name}</strong><small>{label(r.stage)} · {r.n||"—"} evaluations</small></div>
          <div className="diagnostic-run-metrics">{Object.entries(r.metrics).map(([k,v])=><div key={k}><small>{label(k)}</small><b>{k==="accuracy"&&v!=null?(100*v).toFixed(1)+"%":number(v)}</b></div>)}</div>
        </summary>
        <div className="diagnostic-run-details">
          <p className="muted">Run: {r.id}{r.parent&&" · Parent: "+r.parent}{r.created&&" · Created: "+r.created}</p>
          {Object.keys(r.folds).length>0&&<div className="table-scroll"><table className="data-table"><thead><tr><th>Validation season</th><th>Games</th>{[...new Set(Object.values(r.folds).flatMap(v=>Object.keys(v.metrics)))].map(k=><th key={k}>{label(k)}</th>)}</tr></thead>
            <tbody>{Object.entries(r.folds).sort(([a],[b])=>b.localeCompare(a)).map(([season,v])=><tr key={season}><td>{season}</td><td>{v.n}</td>{[...new Set(Object.values(r.folds).flatMap(v=>Object.keys(v.metrics)))].map(k=><td key={k}>{number(v.metrics[k])}</td>)}</tr>)}</tbody></table></div>}
          {r.training_seasons.length>0&&<p>Refit seasons: {r.training_seasons.join(", ")}</p>}
          {r.features.length>0&&<details><summary>{r.features.length} registered predictors</summary><p style={{overflowWrap:"anywhere"}}>{r.features.join(", ")}</p></details>}
          {registry&&r.estimator&&<pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{r.estimator}</pre>}
          {registry&&r.model_sha256&&<p style={{overflowWrap:"anywhere"}}>Verified artifact SHA-256: {r.model_sha256}</p>}
        </div>
      </details>)}</div>}
    </section>
  </>;
}
function HistoricalEstimates({g,models}:{g:Game;models?:Archive["backtest_models"]}){
  const values=g.holdout??g.backtest??g.replay;
  if(!values)return <p className="muted">No archived out-of-sample prediction for this game.</p>;
  const margin=g.home_score-g.away_score,total=g.home_score+g.away_score;
  const winner=margin>0?g.home.team.abbreviation:g.away.team.abbreviation;
  const format=(key:string,v:number|null|undefined)=>v==null?"—":key==="home_win"?((v>=.5?g.home.team.abbreviation:g.away.team.abbreviation)+" ("+(100*Math.max(v,1-v)).toFixed(1)+"%)"):v.toFixed(1);
  const error=(key:string,v:number|null|undefined)=>v==null?"—":key==="home_win"?((v>=.5)===(margin>0)?"Correct":"Incorrect"):Math.abs(v-(key==="margin"?margin:total)).toFixed(1)+" pts";
  return <section><h3>{g.holdout?"Independent holdout":g.backtest?"Chronological validation backtest":"Current-season retrospective replay"}</h3>
    <p className="muted">Retrospective evidence, not a timestamped pregame forecast. Home margin is home minus away.</p>
    <div className="table-scroll"><table className="data-table"><thead><tr><th>Target</th><th>Actual</th><th>Champion</th><th>Result / error</th><th>Challenger</th><th>Result / error</th></tr></thead>
    <tbody>{["home_win","margin","total"].map(k=><tr key={k}><th>{label(k)}</th><td>{k==="home_win"?winner:k==="margin"?margin:total}</td>
      {["champion","challenger"].map(role=><ForecastCells key={role} value={format(k,values[role+"_"+k])} error={error(k,values[role+"_"+k])} model={models?.[role+"_"+k]?.name}/>)}</tr>)}</tbody></table></div></section>;
}
function ForecastCells({value,error,model}:{value:string;error:string;model?:string}){
  return <><td>{value}{model&&<small>{model}</small>}</td><td>{error}</td></>;
}
function nullReason(key:string, values:Record<string,number|null>){
  if(values[key]!=null)return "";
  if(key==="neutral_site")return "Venue unknown";
  const window=key.match(/(?:last|cross)(5|10|20)/);
  if(window){
    const w=Number(window[1]),home=values.home_history_games,away=values.away_history_games;
    if((!key.startsWith("away_")&&home!=null&&home<w)||(!key.startsWith("home_")&&away!=null&&away<w))return "Rolling window not full";
    if(key.includes("adjusted_margin"))return "Requires opponent history too";
  }
  return "Unavailable in source or prior history";
}
function PredictorDetails({values,coverage}:{values:Record<string,number|null>;coverage?:Archive["coverage"]}){
  const [query,setQuery]=useState("");
  const [missing,setMissing]=useState(false);
  const keys=Object.keys(values).filter(k=>k.toLowerCase().includes(query.toLowerCase())&&(!missing||values[k]==null));
  const count=Object.values(values).filter(v=>v==null).length;
  return <details><summary>Full archived predictor matrix · {Object.keys(values).length} columns · {count} missing for this game</summary>
    <p className="muted">Original base predictor inputs before model-specific selection or imputation; neutral_site is contextual and excluded from base training. A blank is not a zero.</p>
    <div className="filter-bar"><label>Search predictors<input value={query} onChange={e=>setQuery(e.target.value)}/></label><label><input type="checkbox" checked={missing} onChange={e=>setMissing(e.target.checked)}/> Missing only</label></div>
    <div className="table-scroll"><table className="data-table"><thead><tr><th>Predictor</th><th>Pregame value</th><th>Missing in season</th><th>Availability</th></tr></thead>
      <tbody>{keys.map(k=><tr key={k}><th>{label(k)}</th><td>{number(values[k])}</td><td>{coverage?.[k] ? (100*coverage[k].missing/coverage[k].total).toFixed(1)+"%" : "—"}</td><td>{nullReason(k,values)||"Available"}</td></tr>)}</tbody></table></div>
  </details>;
}
export function HistoricalPage({onAuthLost,initial=""}:{onAuthLost:()=>void;initial?:string}){
  const [season,setSeason]=useState(initial),[team,setTeam]=useState(""),[offset,setOffset]=useState(0);
  const [start,setStart]=useState(""),[end,setEnd]=useState(""),[minimum,setMinimum]=useState(""),[total,setTotal]=useState("");
  const params=new URLSearchParams({season,q:team,start,end:end||start,minimum:minimum||"0",total:total||"0",offset:String(offset)});
  const {data,error}=useData<Archive>("/historical?"+params,onAuthLost);
  const [choices,setChoices]=useState<string[]>([]);
  useEffect(()=>{if(data)setChoices(data.seasons)},[data]);
  return <>{!initial&&<div className="page-heading"><h1>Historical games</h1></div>}
    <div className="filter-bar analytics-filters" onChange={()=>setOffset(0)}>
      <label>Season<select value={season||data?.season||choices[0]||""} onChange={e=>{setSeason(e.target.value);setStart("");setEnd("")}}>{choices.map(s=><option key={s}>{s}</option>)}</select></label>
      <label>Search games<input maxLength={80} value={team} onChange={e=>setTeam(e.target.value)} placeholder="Team, opponent or game ID"/></label>
      <label>Date<input type="date" value={start} onChange={e=>{setStart(e.target.value);if(!e.target.value||end<e.target.value)setEnd("")}}/></label>
      <label>Through (optional)<input type="date" min={start} disabled={!start} value={end} onChange={e=>setEnd(e.target.value)}/></label>
      <label>Either team scored at least<input type="number" min="0" max="500" value={minimum} onChange={e=>setMinimum(e.target.value)}/></label>
      <label>Combined points at least<input type="number" min="0" max="1000" value={total} onChange={e=>setTotal(e.target.value)}/></label>
      <button className="secondary" onClick={()=>{setOffset(0);setTeam("");setStart("");setEnd("");setMinimum("");setTotal("")}}>Clear filters</button>
    </div>
    {!data?.available?<Empty message={error||(data?"No historical season projection available.":"Loading historical games…")}/>:<>
      <p className="muted">{data.total} games · Actual scores are results, not forecasts.</p>
      {data.replay_through&&<p className="muted">Replay through {data.replay_through} · {data.replay_version}</p>}
      <p className="muted">Rolling windows require sufficient prior games. Blank values remain missing, not zero.</p>
      {data.games.map(g=><details className="panel evidence-row" key={g.id}><summary>{g.date} · {g.away.team.name} {g.away_score} @ {g.home.team.name} {g.home_score} <Grade game={g}/></summary>
        <div className="table-scroll"><table className="data-table"><thead><tr><th>{g.away.team.abbreviation}</th><th>Pregame metric</th><th>{g.home.team.abbreviation}</th></tr></thead>
          <tbody><tr><td>{g.away.wins==null?"—":g.away.wins+"–"+g.away.losses}</td><th>Season record entering game</th><td>{g.home.wins==null?"—":g.home.wins+"–"+g.home.losses}</td></tr>
          {Object.keys({...g.home.form,...g.away.form}).map(k=><tr key={k}><td>{number(g.away.form[k])}</td><th>{label(k)}</th><td>{number(g.home.form[k])}</td></tr>)}</tbody></table></div>
        <HistoricalEstimates g={g} models={data.backtest_models}/>
        {g.predictors&&<PredictorDetails values={g.predictors} coverage={data.coverage}/>}
        <div className="analytics-models">{[g.away,g.home].map(s=><section key={s.team.abbreviation}><h3>{s.team.abbreviation} · Prior player form</h3>
          {s.players?.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Player</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th></tr></thead><tbody>
          {s.players.map(p=><tr key={p.id}><td>{p.name}</td><td>{p.minutes.toFixed(1)}</td><td>{p.points.toFixed(1)}</td><td>{p.rebounds.toFixed(1)}</td><td>{p.assists.toFixed(1)}</td></tr>)}</tbody></table></div>:<p className="muted">No prior player appearances published.</p>}</section>)}</div>
        <p className="muted">Historical features are retrospectively materialized. No unrecorded forecast or player lineup is invented.</p></details>)}
      <div className="registry-actions"><button className="secondary" disabled={!offset} onClick={()=>setOffset(Math.max(0,offset-25))}>Previous</button><button className="secondary" disabled={offset+25>=data.total} onClick={()=>setOffset(offset+25)}>Next</button></div>
    </>}
  </>;
}

function Grade({game:g}:{game:Game}){
  const v=g.holdout??g.backtest??g.replay;
  const p=v?.champion_home_win,m=v?.champion_margin;
  const actual=g.home_score-g.away_score;
  if(p==null||!actual)return <small>Unscored</small>;
  const right=(p>=.5)===(actual>0);
  return <span className={right?"result-good":"result-bad"}> · {right?"Correct":"Incorrect"} · Pick {p>=.5?g.home.team.abbreviation:g.away.team.abbreviation}{m!=null&&" · Margin error "+Math.abs(m-actual).toFixed(1)+" pts"}</span>
}
