import type { Game, Snapshot } from "./contracts";
export const fullName = (t: Game["home"]) => t.city + " " + t.name;
export const percent = (p: number) => Math.round(p * 100) + "%";
export const signed = (n: number) => (n > 0 ? "+" : "") + n.toFixed(1);
export const gameTime = (g: Pick<Game, "scheduled_start_utc">) =>
  new Intl.DateTimeFormat("en-US", {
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
export function selectGames(
  s: Snapshot,
  date: string,
  query: string,
  status: string,
) {
  const q = query.trim().toLowerCase();
  return s.games.filter(
    (g) =>
      (date === "all" || g.date === date) &&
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
