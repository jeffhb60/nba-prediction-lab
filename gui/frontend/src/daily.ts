export type DailyRecord = {
  id: string; date: string; group: string; home: string; away: string;
  home_score: number | null; away_score: number | null;
  probability: number | null; margin: number | null;
};
export type DailyRow = {
  date: string; group: string; games: DailyRecord[];
  classified: number; correct: number; incorrect: number;
  accuracy: number | null; wrong: number | null;
  margins: number; predicted: number | null; actual: number | null;
  mae: number | null; bias: number | null;
};
export const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
export function actualMargin(r: DailyRecord): number | null {
  return finite(r.home_score) && finite(r.away_score) && r.home_score >= 0 && r.away_score >= 0 && r.home_score !== r.away_score
    ? r.home_score - r.away_score : null;
}
export function winnerResult(r: DailyRecord): boolean | null {
  const actual = actualMargin(r);
  return actual !== null && finite(r.probability) && r.probability >= 0 && r.probability <= 1
    ? (r.probability >= .5) === (actual > 0) : null;
}
export function marginError(r: DailyRecord): number | null {
  const actual = actualMargin(r);
  return actual !== null && finite(r.margin) ? r.margin - actual : null;
}
export function dailyRows(records: DailyRecord[]): DailyRow[] {
  const groups = new Map<string, DailyRecord[]>();
  for (const r of records) {
    const key = JSON.stringify([r.date, r.group]);
    const bucket = groups.get(key) ?? [];
    bucket.push(r);
    groups.set(key, bucket);
  }
  return [...groups.values()].map(games => {
    const wins = games.map(winnerResult).filter((v): v is boolean => v !== null);
    const correct = wins.filter(Boolean).length;
    const paired = games.filter(r => marginError(r) !== null);
    const errors = paired.map(r => marginError(r)!);
    const avg = (values: number[]) => values.length ? values.reduce((a,b) => a+b, 0) / values.length : null;
    return {date: games[0].date, group: games[0].group, games,
      classified: wins.length, correct, incorrect: wins.length-correct,
      accuracy: wins.length ? correct/wins.length : null,
      wrong: wins.length ? (wins.length-correct)/wins.length : null,
      margins: paired.length, predicted: avg(paired.map(r => r.margin!)),
      actual: avg(paired.map(r => actualMargin(r)!)), mae: avg(errors.map(Math.abs)), bias: avg(errors)};
  }).sort((a,b) => b.date.localeCompare(a.date) || a.group.localeCompare(b.group));
}
