import { CircleAlert } from "lucide-react";
import type { Game, Team } from "./contracts";
import { percent } from "./logic";
function TeamMark({ team }: { team: Team }) {
  return (
    <span
      className="team-mark"
      style={{
        borderColor: team.color + "99",
        background: team.color + "22",
        color: "var(--text)",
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
