export type Team = {
  id: string;
  city: string;
  name: string;
  abbreviation: string;
  color: string;
};
export type Forecast = {
  home_win_probability: number;
  home_margin: number;
  total: number;
  margin_interval_80: [number, number];
  total_interval_80: [number, number];
  model_version: string;
  created_at_utc: string;
};
export type Game = {
  id: string;
  date: string;
  scheduled_start_utc: string | null;
  actual_start_utc: string | null;
  status: "scheduled" | "final" | "postponed" | "in_progress" | "cancelled";
  home: Team;
  away: Team;
  home_score: number | null;
  away_score: number | null;
  forecast: Forecast | null;
  advance_preview?: Forecast | null;
};
export type Snapshot = {
  contract_version: "gui-v1";
  source: "synthetic" | "live";
  scenario: string;
  status: "ready" | "stale" | "unavailable";
  snapshot_at_utc: string | null;
  data_date: string;
  message: string;
  games: Game[];
  teams: Team[];
};
export type Form = {
  wins: number;
  losses: number;
  offensive_rating: number;
  defensive_rating: number;
  net_rating: number;
  pace: number;
  last5: ("W" | "L")[];
};
export type PlayerForm = {
  id: string;
  name: string;
  minutes: number;
  points: number;
  rebounds: number;
  assists: number;
};
export type Matchup = {
  source: "synthetic" | "live";
  game: Game;
  home_form: Form | null;
  away_form: Form | null;
  home_players: PlayerForm[];
  away_players: PlayerForm[];
};
export type Session = {
  username: string;
  role: "admin" | "viewer";
  account_storage: "sqlite" | "in-memory";
  session_storage: "in-memory";
  secure_transport: boolean;
};
