import type { Game, Snapshot } from "./contracts";
export const fullName = (t: Game["home"]) => t.city + " " + t.name;
export const percent = (p: number) => Math.round(p * 100) + "%";
export const signed = (n: number) => (n > 0 ? "+" : "") + n.toFixed(1);
export const gameTime = (g: Pick<Game, "scheduled_start_utc">) =>
  g.scheduled_start_utc === null ? "TBD" : new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(g.scheduled_start_utc)) + " ET";
export const dateLabel = (d: string) =>
  new Intl.DateTimeFormat("en-US", {
    timeZone: "UTC",
    weekday: "long",
    month: "long",
    day: "numeric",
  }).format(new Date(d + "T12:00:00Z"));
export function datePlus(d: string, days: number) {
  const date = new Date(d + "T12:00:00Z");
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0,10);
}
export function selectGames(
  s: Snapshot,
  date: string,
  query: string,
  status: string,
) {
  const q = query.trim().toLowerCase();
  return s.games.filter(
    (g) =>
      (date === "all" || (date === "next14" ? g.date >= s.data_date && g.date <= datePlus(s.data_date,14) : g.date === date)) &&
      (status === "all" || g.status === status) &&
      (!q ||
        [
          fullName(g.away),
          fullName(g.home),
          g.away.abbreviation,
          g.home.abbreviation,
        ].some((n) => n.toLowerCase().includes(q))),
  );
}
export function slateSummary(games: Game[]) {
  return {
    games: games.length,
    ready: games.filter((g) => g.status === "scheduled" && g.forecast !== null)
      .length,
    postponed: games.filter((g) => g.status === "postponed").length,
  };
}

export type GameSort = "time" | "probability" | "margin" | "total";
export function sortGames(
  games: readonly Game[],
  key: GameSort,
  descending: boolean,
) {
  const value = (g: Game) =>
    key === "time"
      ? (g.scheduled_start_utc ? Date.parse(g.scheduled_start_utc) : undefined)
      : key === "probability"
        ? (g.forecast ?? g.advance_preview)?.home_win_probability
        : key === "margin"
          ? (g.forecast ?? g.advance_preview)?.home_margin
          : (g.forecast ?? g.advance_preview)?.total;
  return [...games].sort((a, b) => {
    const av = value(a),
      bv = value(b);
    // Missing estimates always follow available estimates, regardless of sort direction.
    if (av == null && bv != null) return 1;
    if (bv == null && av != null) return -1;
    const delta =
      av == null || bv == null ? 0 : (av - bv) * (descending ? -1 : 1);
    return (
      delta ||
      (a.scheduled_start_utc ?? "").localeCompare(b.scheduled_start_utc ?? "") ||
      a.id.localeCompare(b.id)
    );
  });
}
