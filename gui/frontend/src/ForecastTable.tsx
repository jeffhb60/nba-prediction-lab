import { useState } from "react";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronRight } from "lucide-react";
import type { Game } from "./contracts";
import { gameTime, percent, signed, sortGames, type GameSort } from "./logic";

export function ForecastTable({
  games,
  open,
  showDate = false,
}: {
  games: Game[];
  open: (id: string) => void;
  showDate?: boolean;
}) {
  const [sort, setSort] = useState<GameSort>("time");
  const [descending, setDescending] = useState(false);
  function header(key: GameSort, label: string) {
    const Icon =
      key === sort ? (descending ? ArrowDown : ArrowUp) : ArrowUpDown;
    return (
      <th
        scope="col"
        aria-sort={
          key === sort ? (descending ? "descending" : "ascending") : "none"
        }
      >
        <button
          className="sort-control"
          onClick={() => {
            if (sort === key) setDescending((d) => !d);
            else {
              setSort(key);
              setDescending(key !== "time");
            }
          }}
        >
          {label}
          <Icon size={13} aria-hidden="true" />
        </button>
      </th>
    );
  }
  return (
    <div
      className="forecast-scroll"
      tabIndex={0}
      role="region"
      aria-label="Forecast table, scroll horizontally if needed"
    >
      <table className="forecast-table">
        <thead>
          <tr>
            <th scope="col">Matchup (away @ home)</th>
            {header("time", "Tipoff (ET)")}
            <th scope="col">Status</th>
            {header("probability", "Home win")}
            {header("margin", "Home margin")}
            {header("total", "Total points")}
            <th scope="col">Final score</th>
            <th scope="col">
              <span className="sr-only">Details</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {sortGames(games, sort, descending).map((g) => (
            <tr className="forecast-row" key={g.id}>
              <th scope="row">
                <div className="fixture-name">
                  <span title={g.away.city + " " + g.away.name}>
                    {g.away.abbreviation}
                  </span>
                  <span className="muted">@</span>
                  <span title={g.home.city + " " + g.home.name}>
                    {g.home.abbreviation}
                  </span>
                </div>
                <div className="fixture-full muted">
                  {g.away.name} at {g.home.name}
                </div>
              </th>
              <td>
                {showDate && <small className="fixture-date">{g.date}</small>}
                {gameTime(g).replace(" ET", "")}
              </td>
              <td>
                <span className={"fixture-status status-" + g.status}>
                  {g.status.replace("_", " ")}
                  {!g.forecast && g.advance_preview && <small className="fixture-date">Advance · {g.advance_preview.created_at_utc.slice(0,10)} UTC</small>}
                </span>
              </td>
              {(g.forecast ?? g.advance_preview) ? (
                <>
                  <td>
                    <div className="table-prob">
                      <span className="table-prob-track" aria-hidden="true">
                        <span
                          style={{
                            width: percent((g.forecast ?? g.advance_preview)!.home_win_probability),
                          }}
                        />
                      </span>
                      <span>{percent((g.forecast ?? g.advance_preview)!.home_win_probability)}</span>
                    </div>
                  </td>
                  <td className="number">{signed((g.forecast ?? g.advance_preview)!.home_margin)}</td>
                  <td className="number">{(g.forecast ?? g.advance_preview)!.total.toFixed(1)}</td>
                </>
              ) : (
                <td colSpan={3} className="muted">
                  No forecast available
                </td>
              )}
              <td className="number">
                {g.status === "final"
                  ? g.away_score + " – " + g.home_score
                  : "—"}
              </td>
              <td>
                <button
                  className="row-open"
                  aria-label="Matchup analysis"
                  title={g.away.abbreviation + " @ " + g.home.abbreviation}
                  onClick={() => open(g.id)}
                >
                  Details <ChevronRight size={14} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
