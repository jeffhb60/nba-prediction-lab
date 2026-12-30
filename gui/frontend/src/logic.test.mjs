import { test } from "node:test";
import assert from "node:assert/strict";
import {
  selectGames,
  slateSummary,
  percent,
  signed,
  sortGames,
} from "./logic.ts";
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

test("forecast sorting preserves input and leaves missing values last", () => {
  const slate = [
    {
      id: "a",
      scheduled_start_utc: "2026-12-29T23:00:00Z",
      forecast: { home_win_probability: 0.4, home_margin: -2, total: 225 },
    },
    { id: "b", scheduled_start_utc: "2026-12-30T01:00:00Z", forecast: null },
    {
      id: "c",
      scheduled_start_utc: "2026-12-29T22:00:00Z",
      forecast: { home_win_probability: 0.7, home_margin: 5, total: 215 },
    },
  ];
  assert.deepEqual(
    sortGames(slate, "probability", true).map((g) => g.id),
    ["c", "a", "b"],
  );
  assert.deepEqual(
    sortGames(slate, "probability", false).map((g) => g.id),
    ["a", "c", "b"],
  );
  assert.deepEqual(
    sortGames(slate, "margin", false).map((g) => g.id),
    ["a", "c", "b"],
  );
  assert.deepEqual(
    sortGames(slate, "total", true).map((g) => g.id),
    ["a", "c", "b"],
  );
  assert.deepEqual(
    sortGames(slate, "time", false).map((g) => g.id),
    ["c", "a", "b"],
  );
  assert.deepEqual(
    slate.map((g) => g.id),
    ["a", "b", "c"],
  );
});

test("next14 covers today through day fourteen across year boundary", () => {
  const slate=["2026-12-28","2026-12-29","2027-01-12","2027-01-13"].map(date=>({...games[0],date}));
  assert.deepEqual(selectGames({games:slate,data_date:"2026-12-29"},"next14","","all").map(g=>g.date),
    ["2026-12-29","2027-01-12"]);
});
