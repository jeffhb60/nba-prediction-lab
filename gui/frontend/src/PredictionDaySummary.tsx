import { useState } from "react";
import type { Snapshot } from "./contracts";
import type { HistoryReport } from "./analyticsContracts";
import { useReport } from "./useReport";
import { predictionSelection, predictionMetrics } from "./predictionSummary";
import { dailyRows, type DailyRow } from "./daily";
import { useData } from "./ResearchPage";
import type { ReplayArchive } from "./Scorecard";

const evidenceLabel: Record<string,string> = {
  actual_verified:"Actual tipoff verified", schedule_only:"Scheduled tipoff only"
};

function Cohort({label,r}:{label:string;r:DailyRow}){
  return <div className="day-summary-cohort">
    <div className="day-summary-evidence">{label} · {r.classified} scored{r.margins!==r.classified&&" · "+r.margins+" margin pairs"}</div>
    <div className="day-summary-metrics">
      <div><small>Accuracy</small><strong>{r.accuracy===null?"—":(100*r.accuracy).toFixed(1)+"%"}</strong>{r.accuracy!==null&&<span className="day-summary-bar" aria-hidden="true"><i style={{width:(100*r.accuracy)+"%"}}/></span>}</div>
      <div><small>Correct</small><strong className="result-good">{r.correct}</strong></div>
      <div><small>Incorrect</small><strong className="result-bad">{r.incorrect}</strong></div>
      <div><small>Avg. absolute MOV error</small><strong>{r.mae===null?"—":r.mae.toFixed(1)}{r.mae!==null&&<em> pts</em>}</strong></div>
    </div>
  </div>;
}

export function PredictionDaySummary({snapshot,ids,rangeLabel,onAuthLost}:{
  snapshot:Snapshot; ids:string[]; rangeLabel:string; onAuthLost:()=>void;
}) {
  const {data,error}=useReport<HistoryReport>("/history?days=366",snapshot,onAuthLost);
  const archive=useData<ReplayArchive>(snapshot.source==="live"?"/historical/daily?season=2026-27&role=champion":"",onAuthLost,snapshot);
  const [chosen,setChosen]=useState("");
  const selection=predictionSelection(data?.available?data.entries:[],ids);
  const model=selection.models.includes(chosen)?chosen:selection.defaultModel;
  const metrics=predictionMetrics(selection.records,model);
  const rows=dailyRows(metrics.rows.flatMap(r=>r.games).map(r=>({...r,date:"range"})));
  const keys=new Set(ids);
  const replay=dailyRows((archive.data?.available?archive.data.records:[]).filter(r=>keys.has(r.id))
    .map(r=>({...r,date:"range",group:"retrospective"})))[0];
  return <section className="day-summary" aria-label="Selected range performance">
    <div className="day-summary-header">
      <div><h2>Selected range performance <span>{rangeLabel}</span></h2>
        <p>{ids.length} matching fixtures · {snapshot.source==="synthetic"?"Simulated results":"Recorded forecasts and separate historical replay"}</p></div>
      {selection.models.length>1&&<label><span>Recorded model</span><select aria-label="Recorded results model" value={model} onChange={e=>setChosen(e.target.value)}>{selection.models.map(m=><option key={m}>{m}</option>)}</select></label>}
    </div>
    {!data?<p className="day-summary-empty" role="status">{error||"Loading recorded results…"}</p>:!data.available?<p className="day-summary-empty">Recorded results unavailable.</p>:<>
      {!rows.length?<p className="day-summary-empty">No scored recorded forecasts in this selection.{metrics.unscored>0&&" "+metrics.unscored+" recorded, unscored."}</p>:
        rows.map(r=><Cohort key={r.group} label={"Recorded · "+(evidenceLabel[r.group]??r.group)} r={r}/>)}
      {!!rows.length&&metrics.unscored>0&&<p className="day-summary-footnote">{metrics.unscored} additional recorded forecasts not scored.</p>}
    </>}
    {replay&&(replay.classified>0||replay.margins>0)&&<Cohort label={"Retrospective replay · Primary model (not recorded picks)"} r={replay}/>}
    {snapshot.source==="live"&&(archive.error||archive.data?.available===false)&&<p className="quiet-note">{archive.error||"Current-season replay has not been published."}</p>}
  </section>;
}
