import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { cn } from "../lib/cn";

const navItems = [
  { to: "/", label: "Overview", end: true },
  { to: "/markets", label: "Markets", end: false },
  { to: "/indicators", label: "Indicators", end: false },
  { to: "/dashboards", label: "Dashboards", end: false },
  { to: "/correlation", label: "Correlation", end: false },
  { to: "/alerts", label: "Alerts", end: false },
  { to: "/reports", label: "Reports", end: false },
  { to: "/sources", label: "Sources", end: false },
];

export default function Layout() {
  const { username, logout } = useAuth();
  const navigate = useNavigate();

  function handleLogout() {
    logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="min-h-screen grid grid-cols-[260px_1fr]">
      <aside className="border-r border-border bg-surface/50 backdrop-blur-sm flex flex-col">
        <div className="px-6 py-5 border-b border-border">
          <div className="font-mono text-xs uppercase tracking-[0.2em] text-muted">
            Marco
          </div>
          <div className="mt-1 text-lg font-semibold text-text">
            Macro Intelligence
          </div>
        </div>
        <nav className="flex-1 py-4 px-3 flex flex-col gap-1">
          {navItems.map((it) => (
            <NavLink
              key={it.to}
              to={it.to}
              end={it.end}
              className={({ isActive }) =>
                cn(
                  "px-3 py-2 rounded-lg text-sm font-medium transition-colors",
                  isActive
                    ? "bg-accent/10 text-accent border border-accent/30"
                    : "text-muted hover:text-text hover:bg-bg"
                )
              }
            >
              {it.label}
            </NavLink>
          ))}
        </nav>
        <div className="border-t border-border p-4 text-xs">
          <div className="text-muted">Signed in as</div>
          <div className="font-mono text-text">{username ?? "—"}</div>
          <button
            onClick={handleLogout}
            className="mt-3 w-full text-left text-danger hover:underline"
          >
            Sign out →
          </button>
        </div>
      </aside>
      <main className="overflow-x-hidden">
        <Outlet />
      </main>
    </div>
  );
}
