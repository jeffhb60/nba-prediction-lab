import { useState } from "react";
import type { Snapshot } from "./contracts";
import type { HistoryReport } from "./analyticsContracts";
import { useReport } from "./useReport";
import { predictionDay, predictionMetrics } from "./predictionSummary";
import { dateLabel } from "./logic";
const evidenceLabel: Record<string,string> = {
  actual_verified:"Actual tipoff verified",
  schedule_only:"Scheduled tipoff only"
};

export function PredictionDaySummary({snapshot,day,openDay,onAuthLost}:{
  snapshot:Snapshot; day:string; openDay:(d:string)=>void; onAuthLost:()=>void;
}) {
  const {data,error}=useReport<HistoryReport>("/history?days=366",snapshot,onAuthLost);
  const [chosen,setChosen]=useState("");
  const selection=predictionDay(data?.available?data.entries:[],day,snapshot.data_date);
  const model=selection.models.includes(chosen)?chosen:selection.defaultModel;
  const metrics=predictionMetrics(selection.records,model);
  const ready=data?.available===true;
  const summaryDate=dateLabel(selection.date);
  return <section className="day-summary" aria-label="Daily prediction results">
    <div className="day-summary-header">
      <div>
        <h2>{selection.range?"Latest recorded results":"Daily results"} <span>{summaryDate}</span></h2>
        <p>{snapshot.source==="synthetic"?"Simulated results":"Recorded forecasts"} · Whole slate · Last published results</p>
      </div>
      <div className="day-summary-controls">
        {selection.models.length>1&&<label><span>Model</span><select aria-label="Daily results model" value={model} onChange={e=>setChosen(e.target.value)}>{selection.models.map(m=><option key={m} value={m}>{m.endsWith(" / champion")?"Champion · "+m.split(" / ")[0]:m.endsWith(" / challenger")?"Challenger · "+m.split(" / ")[0]:m}</option>)}</select></label>}
        {selection.range&&ready&&selection.records.length>0&&<button className="secondary" onClick={()=>openDay(selection.date)}>View this day</button>}
      </div>
    </div>
    {!data?<p className="day-summary-empty" role="status">{error||"Loading recorded results…"}</p>:!ready?<p className="day-summary-empty">Recorded results unavailable.</p>:<>
      {!metrics.rows.length?<p className="day-summary-empty">No scored forecasts for this date yet.{metrics.recorded>0&&" "+metrics.unscored+" recorded, unscored."}</p>:
      metrics.rows.map(r=><div className="day-summary-cohort" key={r.group}>
        <div className="day-summary-evidence">{evidenceLabel[r.group]??r.group} · {r.classified} scored{r.margins!==r.classified&&" · "+r.margins+" margin pairs"}</div>
        <div className="day-summary-metrics">
          <div><small>Accuracy</small><strong>{r.accuracy===null?"—":(100*r.accuracy).toFixed(1)+"%"}</strong>{r.accuracy!==null&&<span className="day-summary-bar" aria-hidden="true"><i style={{width:(100*r.accuracy)+"%"}}/></span>}</div>
          <div><small>Correct</small><strong className="result-good">{r.correct}</strong></div>
          <div><small>Incorrect</small><strong className="result-bad">{r.incorrect}</strong></div>
          <div><small>Avg. absolute MOV error</small><strong>{r.mae===null?"—":r.mae.toFixed(1)}{r.mae!==null&&<em> pts</em>}</strong></div>
        </div>
      </div>)}
      {!!metrics.rows.length&&metrics.unscored>0&&<p className="day-summary-footnote">{metrics.unscored} additional recorded forecasts not scored.</p>}
    </>}
  </section>;
}
