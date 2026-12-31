import type { HistoryEntry } from "./analyticsContracts";
import { dailyRows, type DailyRecord } from "./daily.ts";

function eligible(e: HistoryEntry) {
  return (e.timing==="actual_verified" || e.timing==="schedule_only") &&
    (e.result==="correct" || e.result==="incorrect") && e.record.forecast!==null;
}

// Use the exact filtered fixture inventory shown in the Predictions table.
export function predictionSelection(entries: HistoryEntry[], ids: readonly string[]) {
  const keys=new Set(ids);
  const records=entries.filter(e=>keys.has(e.record.game_id));
  const models=[...new Set(records.map(e=>e.record.model_version))].sort();
  return {records,models,defaultModel:models.find(m=>m.endsWith(" / champion"))??models[0]??""};
}

export function predictionMetrics(entries: HistoryEntry[], model: string) {
  const records=entries.filter(e=>e.record.model_version===model);
  const scored: DailyRecord[] = records.filter(eligible).map(({record:r,timing})=>({
    id:r.game_id,date:r.date,group:timing,
    home:r.home.abbreviation,away:r.away.abbreviation,home_score:r.home_score,away_score:r.away_score,
    probability:r.forecast!.home_win_probability,margin:r.forecast!.home_margin,predicted_total:r.forecast!.total
  }));
  return {
    rows:dailyRows(scored),
    recorded:records.length,
    unscored:records.filter(e=>!eligible(e)).length
  };
}
