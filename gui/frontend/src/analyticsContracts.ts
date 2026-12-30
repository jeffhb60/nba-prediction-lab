import type { Forecast, Team } from "./contracts";
export type Timing = "actual_verified" | "schedule_only";
export type HistoryRecord = {
  game_id: string;
  date: string;
  home: Team;
  away: Team;
  scheduled_start_utc: string | null;
  actual_start_utc: string | null;
  status: string;
  home_score: number | null;
  away_score: number | null;
  model_version: string;
  forecast: Forecast | null;
};
export type HistoryEntry = {
  record: HistoryRecord;
  timing: Timing | "excluded" | "pending";
  result: "correct" | "incorrect" | null;
};
export type Report = {
  contract_version: "analytics-v1";
  source: "synthetic" | "live";
  available: boolean;
  message: string;
};
export type HistoryReport = Report & { entries: HistoryEntry[] };
export type ModelInfo = {
  version: string;
  family: string;
  description: string;
};
export type Metrics = {
  n: number;
  accuracy: number | null;
  brier: number | null;
  log_loss: number | null;
  roc_auc: number | null;
  ece: number | null;
  margin_mae: number | null;
  margin_rmse: number | null;
  margin_bias: number | null;
  total_mae: number | null;
  total_rmse: number | null;
  total_bias: number | null;
  margin_coverage_80: number | null;
  total_coverage_80: number | null;
  mean_probability: number | null;
};
export type ModelPerformance = {
  model: ModelInfo;
  metrics: Metrics;
  calibration: {
    lower: number;
    upper: number;
    n: number;
    mean_probability: number | null;
    observed_rate: number | null;
  }[];
  rolling: { date: string; metrics: Metrics }[];
  drift: {
    recent: Metrics;
    baseline: Metrics;
    brier_delta: number | null;
    margin_mae_delta: number | null;
    mean_probability_delta: number | null;
  };
};
export type PerformanceReport = Report & {
  data_date: string;
  days: number;
  timing: Timing;
  models: ModelPerformance[];
};
export type RegistryAction = "promote" | "rollback" | "retrain_plan";
export type RegistryReport = Report & {
  models: ModelInfo[];
  preview_champion: string | null;
  rollback_target: string | null;
  revision: number;
  events: {
    sequence: number;
    action: RegistryAction;
    actor: string;
    target: string;
    previous: string;
    current: string;
    recorded_at_utc: string;
  }[];
};
