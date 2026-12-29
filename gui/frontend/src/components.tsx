import { ArrowRight, CircleAlert, Clock3 } from "lucide-react";
import type { Game, Team } from "./contracts";
import { gameTime, percent, signed } from "./logic";
function TeamMark({ team }: { team: Team }) {
  return (
    <span
      className="team-mark"
      style={{
        borderColor: team.color + "99",
        background: team.color + "22",
        color: "#e7edf5",
      }}
    >
      {team.abbreviation}
    </span>
  );
}
export function TeamLine({ team }: { team: Team }) {
  return (
    <div className="team-line">
      <TeamMark team={team} />
      <div>
        <span className="team-city">{team.city}</span>
        <strong>{team.name}</strong>
      </div>
    </div>
  );
}
export function Tag({
  children,
  tone = "neutral",
}: {
  children: React.ReactNode;
  tone?: string;
}) {
  return <span className={"tag " + tone}>{children}</span>;
}
export function Empty({ message }: { message: string }) {
  return (
    <div className="empty">
      <CircleAlert size={25} />
      <strong>{message}</strong>
    </div>
  );
}
export function Probability({ game: g }: { game: Game }) {
  const f = g.forecast;
  return f ? (
    <div className="prob">
      <div className="prob-label">
        <span>{percent(1 - f.home_win_probability)}</span>
        <span>{percent(f.home_win_probability)}</span>
      </div>
      <div className="prob-bar">
        <span style={{ width: percent(1 - f.home_win_probability) }} />
        <span style={{ width: percent(f.home_win_probability) }} />
      </div>
      <div className="prob-caption">
        <span>{g.away.abbreviation} win</span>
        <span>{g.home.abbreviation} win</span>
      </div>
    </div>
  ) : (
    <div className="unforecast">No forecast available</div>
  );
}
export function GameCard({
  game: g,
  open,
}: {
  game: Game;
  open: (id: string) => void;
}) {
  return (
    <article className="game-card">
      <div className="game-top">
        <span>
          <Clock3 size={13} />
          {gameTime(g)}
        </span>
        <Tag
          tone={
            g.status === "postponed"
              ? "amber"
              : g.status === "final"
                ? "neutral"
                : "green"
          }
        >
          {g.status.replace("_", " ")}
        </Tag>
      </div>
      <div className="teams">
        <TeamLine team={g.away} />
        <span className="at">@</span>
        <TeamLine team={g.home} />
      </div>
      {g.status === "final" && (
        <div className="final-score">
          Final score{" "}
          <strong>
            {g.away_score} – {g.home_score}
          </strong>
        </div>
      )}
      <Probability game={g} />
      <div className="game-metrics">
        <div>
          <small>Home margin</small>
          <b>{g.forecast ? signed(g.forecast.home_margin) : "—"}</b>
        </div>
        <div>
          <small>Total points</small>
          <b>{g.forecast ? g.forecast.total.toFixed(1) : "—"}</b>
        </div>
      </div>
      <button className="card-link" onClick={() => open(g.id)}>
        Matchup analysis <ArrowRight size={15} />
      </button>
    </article>
  );
}
