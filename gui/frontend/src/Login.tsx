import { useState } from "react";
import { ArrowRight, ChartNoAxesCombined } from "lucide-react";
import { api } from "./api";
import type { Session } from "./contracts";
import { Tag } from "./components";
export function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [username, setUser] = useState("admin"),
    [password, setPass] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  return (
    <main className="login-screen">
      <div className="login-side">
        <div className="brand big">
          <span className="brand-icon">
            <ChartNoAxesCombined />
          </span>
          <span>
            NBA<span className="brand-second">PREDICTION LAB</span>
          </span>
        </div>
        <div>
          <Tag tone="amber">Local development</Tag>
          <h1>
            Numbers.
            <br />
            Not narratives.
          </h1>
          <p>
            Explore basketball forecasting, compare matchups, and inspect the
            inputs behind each forecast.
          </p>
        </div>
        <p className="muted">
          Private workspace · No live provider connection required
        </p>
      </div>
      <div className="login-panel">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setBusy(true);
            setError("");
            try {
              onLogin(
                await api<Session>("/auth/login", { username, password }),
              );
            } catch (err) {
              setError(
                err instanceof Error ? err.message : "Unable to sign in",
              );
            } finally {
              setBusy(false);
              setPass("");
            }
          }}
        >
          <h2>Sign in</h2>
          <p className="muted">
            Use an account provisioned from your local terminal.
          </p>
          <label>
            Username
            <input
              autoComplete="username"
              value={username}
              onChange={(e) => setUser(e.target.value)}
              required
              maxLength={64}
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPass(e.target.value)}
              autoComplete="current-password"
              required
              maxLength={256}
            />
          </label>
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button className="primary" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
            <ArrowRight size={16} />
          </button>
        </form>
      </div>
    </main>
  );
}
