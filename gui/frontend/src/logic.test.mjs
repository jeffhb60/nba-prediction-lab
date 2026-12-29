import { test } from "node:test";
import assert from "node:assert/strict";
import { selectGames, slateSummary, percent, signed } from "./logic.ts";
const home = { city: "Boston", name: "Celtics", abbreviation: "BOS" };
const away = { city: "New York", name: "Knicks", abbreviation: "NYK" };
const games = [
  { date: "2026-12-29", status: "scheduled", home, away, forecast: {} },
  { date: "2026-12-29", status: "postponed", home, away, forecast: null },
  { date: "2026-12-28", status: "final", home, away, forecast: {} },
];
test("filters by date, team and status", () => {
  assert.equal(
    selectGames({ games }, "2026-12-29", "nyk", "scheduled").length,
    1,
  );
  assert.equal(selectGames({ games }, "all", "Boston", "all").length, 3);
  assert.equal(selectGames({ games }, "all", "Denver", "all").length, 0);
});
test("slate readiness excludes postponed and final", () =>
  assert.deepEqual(slateSummary(games), { games: 3, ready: 1, postponed: 1 }));
test("formatting", () => {
  assert.equal(percent(0.612), "61%");
  assert.equal(signed(2), "+2.0");
  assert.equal(signed(-1), "-1.0");
});
