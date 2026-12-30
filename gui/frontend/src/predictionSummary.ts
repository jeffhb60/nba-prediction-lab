import type { HistoryEntry } from "./analyticsContracts";
import { dailyRows, type DailyRecord } from "./daily.ts";

function eligible(e: HistoryEntry) {
  return (e.timing==="actual_verified" || e.timing==="schedule_only") &&
    (e.result==="correct" || e.result==="incorrect") && e.record.forecast!==null;
}

// Aggregate only ledger-scored records. Snapshot/advance estimates and research replays are not input.
export function predictionDay(entries: HistoryEntry[], selected: string, dataDate: string) {
  const range = selected==="all" || selected==="next14" || !selected;
  const dates = entries.filter(e=>e.record.date<=dataDate);
  const latest = (records:HistoryEntry[]) => records.map(e=>e.record.date).sort().at(-1);
  const date = range ? latest(dates.filter(eligible)) ?? latest(dates) ?? dataDate : selected;
  const records=dates.filter(e=>e.record.date===date);
  const models=[...new Set(records.map(e=>e.record.model_version))].sort();
  return {date,range,records,models,defaultModel:models.find(m=>m.endsWith(" / champion"))??models[0]??""};
}

export function predictionMetrics(entries: HistoryEntry[], model: string) {
  const records=entries.filter(e=>e.record.model_version===model);
  const scored: DailyRecord[] = records.filter(eligible).map(({record:r,timing})=>({
    id:r.game_id,date:r.date,group:timing,
    home:r.home.abbreviation,away:r.away.abbreviation,home_score:r.home_score,away_score:r.away_score,
    probability:r.forecast!.home_win_probability,margin:r.forecast!.home_margin
  }));
  return {
    rows:dailyRows(scored),
    recorded:records.length,
    unscored:records.filter(e=>!eligible(e)).length
  };
}
