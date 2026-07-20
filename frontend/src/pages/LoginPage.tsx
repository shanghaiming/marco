import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { getToken } from "../lib/api";

export default function LoginPage() {
  const navigate = useNavigate();
  const { login, isLoading, error, clearError } = useAuth();
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");

  useEffect(() => {
    if (getToken()) navigate("/", { replace: true });
  }, [navigate]);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const ok = await login(username, password);
    if (ok) navigate("/", { replace: true });
  }

  return (
    <div className="min-h-screen grid place-items-center px-6">
      <div className="w-full max-w-md">
        <div className="mb-10 text-center">
          <div className="font-mono text-xs uppercase tracking-[0.4em] text-accent">
            Marco
          </div>
          <h1 className="mt-3 text-4xl font-semibold tracking-tight">
            Macro Intelligence
          </h1>
          <p className="mt-2 text-sm text-muted">
            Aggregate, query, and visualize the world's macroeconomic data.
          </p>
        </div>
        <form onSubmit={onSubmit} className="card p-6 space-y-4">
          <div>
            <label className="block text-xs uppercase tracking-wider text-muted mb-1">
              Username
            </label>
            <input
              className="input w-full"
              value={username}
              onChange={(e) => {
                setUsername(e.target.value);
                clearError();
              }}
              autoFocus
              autoComplete="username"
            />
          </div>
          <div>
            <label className="block text-xs uppercase tracking-wider text-muted mb-1">
              Password
            </label>
            <input
              type="password"
              className="input w-full"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                clearError();
              }}
              autoComplete="current-password"
            />
          </div>
          {error && (
            <div className="text-sm text-danger bg-danger/10 border border-danger/30 rounded-md px-3 py-2">
              {error}
            </div>
          )}
          <button
            type="submit"
            disabled={isLoading}
            className="btn-primary w-full justify-center disabled:opacity-50"
          >
            {isLoading ? "Signing in…" : "Sign in →"}
          </button>
        </form>
        <p className="mt-6 text-center text-xs text-muted">
          Configure admin via{" "}
          <code className="font-mono text-text">ADMIN_USERNAME</code> /{" "}
          <code className="font-mono text-text">ADMIN_PASSWORD</code> env vars.
        </p>
      </div>
    </div>
  );
}
