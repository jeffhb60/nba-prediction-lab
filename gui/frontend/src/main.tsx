import { StrictMode, useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRight,
  CalendarDays,
  ChartNoAxesCombined,
  ChevronRight,
  CircleAlert,
  LayoutDashboard,
  History,
  ChartLine,
  Layers,
  LogOut,
  Menu,
  RefreshCw,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { api, ApiError } from "./api";
import type { Session, Snapshot } from "./contracts";
import { dateLabel, selectGames, slateSummary } from "./logic";
import { Empty, Tag } from "./components";
import { Login } from "./Login";
import { MatchupPage } from "./MatchupPage";
import { HistoricalPage } from "./ResearchPage";
import { HistoryPage } from "./HistoryPage";
import { PerformancePage } from "./PerformancePage";
import { RegistryPage } from "./RegistryPage";
import { AdminState } from "./AdminState";
import { ForecastTable } from "./ForecastTable";
import { PredictionDaySummary } from "./PredictionDaySummary";
import { ThemeProvider, ThemeToggle } from "./theme";
import "./style.css";
import "./analytics.css";
import "./refinement.css";
const nav = [
  { key: "dashboard", label: "Overview", icon: LayoutDashboard },
  { key: "predictions", label: "Predictions", icon: CalendarDays },
  { key: "matchup", label: "Matchup analysis", icon: ChartNoAxesCombined },
  { key: "history", label: "Prediction history", icon: History },
  { key: "historical", label: "Historical games", icon: CalendarDays },
  { key: "performance", label: "Model performance", icon: ChartLine },
  { key: "registry", label: "Model registry", icon: Layers },
  { key: "health", label: "System status", icon: Activity },
];
function App() {
  const [session, setSession] = useState<Session | null>(null),
    [checking, setChecking] = useState(true),
    [snapshot, setSnapshot] = useState<Snapshot | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [menu, setMenu] = useState(false),
    [hash, setHash] = useState(location.hash.slice(1) || "dashboard"),
    [day, setDay] = useState(""),
    [query, setQuery] = useState(""),
    [status, setStatus] = useState("all");
  const forget = useCallback(() => {
    setSession(null);
    setSnapshot(null);
  }, []);
  const login = useCallback((s: Session) => {
    setSession(s);
    setSnapshot(null);
    setDay("");
    setError("");
  }, []);
  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const v = await api<Snapshot>("/snapshot");
      if (v.contract_version !== "gui-v1")
        throw Error("Unsupported data contract");
      setSnapshot(v);
      setDay((d) => d || (v.source === "live" ? "next14" : v.data_date));
    } catch (e) {
      setSnapshot(null);
      if (e instanceof ApiError && e.status === 401) forget();
      else setError(e instanceof Error ? e.message : "Unable to load data");
    } finally {
      setBusy(false);
    }
  }, [forget]);
  useEffect(() => {
    api<Session>("/auth/session")
      .then(login)
      .catch((e) => {
        if (!(e instanceof ApiError && e.status === 401))
          setError("Unable to reach local service");
      })
      .finally(() => setChecking(false));
  }, [login]);
  useEffect(() => {
    if (session) void refresh();
  }, [session, refresh]);
  useEffect(() => {
    if (!session || snapshot?.source !== "live") return;
    const timer = window.setInterval(() => void refresh(), 30_000);
    return () => window.clearInterval(timer);
  }, [session, snapshot?.source, refresh]);
  useEffect(() => {
    const f = () => {
      setHash(location.hash.slice(1) || "dashboard");
      setMenu(false);
    };
    window.addEventListener("hashchange", f);
    return () => window.removeEventListener("hashchange", f);
  }, []);
  if (checking)
    return <div className="loading">Connecting to local application…</div>;
  if (!session) return <Login onLogin={login} />;
  const page = hash.startsWith("matchup")
    ? "matchup"
    : nav.some((n) => n.key === hash)
      ? hash
      : "dashboard";
  let id = "";
  if (hash.startsWith("matchup/")) {
    try {
      id = decodeURIComponent(hash.slice(8));
    } catch {
      id = "";
    }
  }
  const open = (value: string) => {
    location.hash = value ? "matchup/" + encodeURIComponent(value) : "matchup";
  };
  const today = snapshot
    ? selectGames(snapshot, snapshot.data_date, "", "all")
    : [];
  const summary = slateSummary(today);
  const games = snapshot
    ? selectGames(snapshot, day || snapshot.data_date, query, status)
    : [];
  return (
    <div className="app-shell">
      <aside className={"sidebar " + (menu ? "visible" : "")}>
        <div className="brand">
          <span className="brand-icon">
            <ChartNoAxesCombined size={24} />
          </span>
          <span>
            NBA<span className="brand-second">PREDICTION LAB</span>
          </span>
        </div>

        <nav>
          {nav.map(({ key, label, icon: Icon }) => (
            <a
              key={key}
              href={"#" + key}
              className={page === key ? "active" : ""}
              aria-current={page === key ? "page" : undefined}
            >
              <Icon size={19} />
              {label}
            </a>
          ))}
        </nav>
        <div className="sidebar-end">
          <div className="environment">
            <span
              className={"dot " + (snapshot?.source === "live" && snapshot.status !== "ready" ? "red" : "")}
            />
            <div>
              <strong>
                {snapshot?.source === "synthetic"
                  ? "Synthetic workspace"
                  : snapshot?.source === "live"
                    ? (snapshot.status === "ready" ? "Live candidate" : snapshot.status === "stale" ? "Live stale" : "Live unavailable")
                    : "Local workspace"}
              </strong>
            </div>
          </div>
          <div className="account">
            <span className="avatar">
              {session.username.slice(0, 1).toUpperCase()}
            </span>
            <div>
              <strong>{session.username}</strong>
              <small>{session.role}</small>
            </div>
            <button
              aria-label="Sign out"
              title="Sign out"
              onClick={async () => {
                try {
                  await api("/auth/logout", {});
                  forget();
                } catch (e) {
                  if (e instanceof ApiError && e.status === 401) forget();
                  else setError("Sign out failed; try again");
                }
              }}
            >
              <LogOut size={18} />
            </button>
          </div>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <button
            className="mobile-menu"
            aria-label={menu ? "Close navigation" : "Open navigation"}
            onClick={() => setMenu((v) => !v)}
          >
            {menu ? <X /> : <Menu />}
          </button>
          <span className="breadcrumb">
            Prediction Lab <ChevronRight size={14} />{" "}
            <b>{nav.find((n) => n.key === page)?.label}</b>
          </span>
          <div className="top-actions">
            <ThemeToggle />
            <Tag tone={snapshot?.source === "synthetic" ? "amber" : "neutral"}>
              {snapshot?.source === "synthetic"
                ? "DEMO DATA"
                : snapshot?.source === "live"
                  ? (snapshot.status === "ready" ? "LIVE CANDIDATE" : snapshot.status === "stale" ? "LIVE STALE" : "LIVE UNAVAILABLE")
                  : "OFFLINE"}
            </Tag>
            <button
              className="icon-button"
              onClick={refresh}
              disabled={busy}
              aria-label="Refresh view"
              title="Refresh view"
            >
              <RefreshCw size={17} className={busy ? "spinning" : ""} />
            </button>
          </div>
        </header>
        <div className="content">
          {error && (
            <div className="notice error" role="alert">
              {error}
            </div>
          )}
          {!snapshot ? (
            <Empty
              message={
                busy
                  ? "Loading workspace…"
                  : "No data available. Refresh to retry."
              }
            />
          ) : (
            <>
              <div
                className={
                  "notice " + (snapshot.status === "ready" ? "" : "warning")
                }
              >
                <CircleAlert size={17} />
                <span>{snapshot.message}</span>
              </div>
              {page === "dashboard" && (
                <>
                  <div className="page-heading">
                    <div>
                      <h1>Forecast overview</h1>
                      <p>{dateLabel(snapshot.data_date)} · Eastern Time</p>
                    </div>
                    <button
                      className="primary"
                      onClick={() => (location.hash = "predictions")}
                    >
                      View predictions <ArrowRight size={16} />
                    </button>
                  </div>
                  <div className="stats-grid">
                    <div className="stat">
                      <div>
                        <small>Games on slate</small>
                      </div>
                      <h2>{summary.games}</h2>
                    </div>
                    <div className="stat">
                      <div>
                        <small>Forecasts ready</small>
                      </div>
                      <h2>
                        {summary.ready}
                        <em> / {summary.games}</em>
                      </h2>
                    </div>
                    <div className="stat">
                      <div>
                        <small>Postponed</small>
                      </div>
                      <h2>{summary.postponed}</h2>
                    </div>
                    <div className="stat">
                      <div>
                        <small>Data health</small>
                      </div>
                      <h2 className={"health-value " + snapshot.status}>
                        {snapshot.status === "ready"
                          ? "Ready"
                          : snapshot.status === "stale"
                            ? "Stale"
                            : "Unavailable"}
                      </h2>
                    </div>
                  </div>
                  <div className="section-heading">
                    <div>
                      <h2>Today's matchups</h2>
                    </div>
                    <span className="muted">{today.length} games</span>
                  </div>
                  {today.length ? (
                    <ForecastTable games={today} open={open} />
                  ) : (
                    <Empty message="No fixtures available for this date." />
                  )}
                </>
              )}
              {page === "predictions" && (
                <>
                  <div className="page-heading">
                    <div>
                      <h1>Predictions</h1>
                      {snapshot.source === "live" && <p>Advance estimates use the latest observed form; accuracy may decline further out.</p>}
                    </div>
                  </div>
                  <PredictionDaySummary snapshot={snapshot} day={day || snapshot.data_date} openDay={setDay} onAuthLost={forget}/>
                  <div className="filter-bar">
                    <label>
                      Date
                      <select
                        value={day}
                        onChange={(e) => setDay(e.target.value)}
                      >
                        <option value="next14">Next 14 days</option>
                        <option value="all">All dates</option>
                        {[
                          ...new Set([
                            snapshot.data_date,
                            ...snapshot.games.map((g) => g.date),
                          ]),
                        ]
                          .sort()
                          .map((d) => (
                            <option key={d} value={d}>
                              {dateLabel(d)}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      Status
                      <select
                        value={status}
                        onChange={(e) => setStatus(e.target.value)}
                      >
                        <option value="all">All statuses</option>
                        <option value="scheduled">Scheduled</option>
                        <option value="final">Final</option>
                        <option value="postponed">Postponed</option>
                        <option value="in_progress">In progress</option>
                        <option value="cancelled">Cancelled</option>
                      </select>
                    </label>
                    <label className="search-label">
                      Team search
                      <div className="search">
                        <Search size={17} />
                        <input
                          value={query}
                          onChange={(e) => setQuery(e.target.value)}
                          placeholder="Team name or abbreviation"
                        />
                      </div>
                    </label>
                    <button
                      className="secondary"
                      onClick={() => {
                        setDay(snapshot.source === "live" ? "next14" : snapshot.data_date);
                        setStatus("all");
                        setQuery("");
                      }}
                    >
                      Reset filters
                    </button>
                  </div>
                  <p className="muted result-count">{games.length} games</p>
                  {games.length ? (
                    <ForecastTable
                      games={games}
                      open={open}
                      showDate={day === "all" || day === "next14"}
                    />
                  ) : (
                    <Empty message="No games match your filters." />
                  )}
                </>
              )}
              {page === "matchup" && (
                <MatchupPage
                  id={id}
                  snapshot={snapshot}
                  open={open}
                  onAuthLost={forget}
                />
              )}
              {page === "history" && (
                <HistoryPage snapshot={snapshot} onAuthLost={forget} />
              )}
              {page === "historical" && <HistoricalPage onAuthLost={forget} />}
              {page === "performance" && (
                <PerformancePage snapshot={snapshot} onAuthLost={forget} />
              )}
              {page === "registry" && (
                <RegistryPage
                  snapshot={snapshot}
                  session={session}
                  onAuthLost={forget}
                />
              )}
              {page === "health" && (
                <>
                  <div className="page-heading">
                    <div>
                      <h1>System status</h1>
                      <p>Local application and data availability.</p>
                    </div>
                  </div>
                  <div className="panel">
                    <h2>
                      <Activity size={20} /> Data provider
                    </h2>
                    <dl className="details">
                      <dt>Mode</dt>
                      <dd>{snapshot.source}</dd>
                      <dt>Scenario</dt>
                      <dd>{snapshot.scenario}</dd>
                      <dt>Status</dt>
                      <dd>{snapshot.status}</dd>
                      <dt>Snapshot observed</dt>
                      <dd>
                        {snapshot.snapshot_at_utc
                          ? new Date(snapshot.snapshot_at_utc).toISOString()
                          : "Unavailable"}
                      </dd>
                      <dt>Contract</dt>
                      <dd>{snapshot.contract_version}</dd>
                      <dt>Game records</dt>
                      <dd>{snapshot.games.length}</dd>
                      <dt>NBA database</dt>
                      <dd>{snapshot.source === "live" ? "Read-only operational projection" : "Not connected"}</dd>
                    </dl>
                  </div>
                  <div className="panel">
                    <h2>
                      <ShieldCheck size={20} /> Access and forecasting
                    </h2>
                    <dl className="details">
                      <dt>Account</dt>
                      <dd>
                        {session.username} ({session.role})
                      </dd>
                      <dt>Account storage</dt>
                      <dd>
                        {session.account_storage === "sqlite"
                          ? "Private local SQLite"
                          : "Temporary, process-only"}
                      </dd>
                      <dt>Transport</dt>
                      <dd>
                        {session.secure_transport
                          ? "HTTPS"
                          : "HTTP (loopback only)"}
                      </dd>
                      <dt>Session persistence</dt>
                      <dd>Temporary, process-only</dd>
                      <dt>Live predictions</dt>
                      <dd>{snapshot.source === "live" ? "Read-only candidate forecasts; no issuance" : "Disabled in synthetic mode"}</dd>
                      <dt>Model training</dt>
                      <dd>Disabled</dd>
                    </dl>
                  </div>
                  {session.role === "admin" && (
                    <AdminState onAuthLost={forget} />
                  )}
                </>
              )}
            </>
          )}
          <footer>NBA Prediction Lab · Private development preview</footer>
        </div>
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </StrictMode>,
);
