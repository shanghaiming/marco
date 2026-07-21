import { useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { fmtDate } from "../lib/format";
import {
  useCreateDashboard,
  useDashboards,
  useDeleteDashboard,
} from "../lib/hooks";

export default function DashboardsPage() {
  const { data, isLoading } = useDashboards();
  const create = useCreateDashboard();
  const remove = useDeleteDashboard();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const dashboards = data ?? [];

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setErr(null);
    try {
      const created = await create.mutateAsync({
        name: name.trim(),
        description: description.trim() || null,
      });
      setName("");
      setDescription("");
      // Navigate via link instead of imperative to keep it simple
      window.location.href = `/dashboards/${created.id}`;
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErr(detail ?? "Failed to create dashboard");
    }
  }

  async function handleDelete(id: number, name: string) {
    if (!confirm(`Delete dashboard "${name}"? This removes all its panels.`)) return;
    remove.mutate(id);
  }

  return (
    <>
      <PageHeader
        title="Dashboards"
        subtitle="Custom layouts of indicator panels you curate."
      />
      <div className="px-8 py-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
        <form
          onSubmit={handleCreate}
          className="card p-5 space-y-3 lg:col-span-1 h-fit"
        >
          <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
            New dashboard
          </h2>
          <input
            className="input"
            placeholder="Name (e.g. Rates Dashboard)"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={128}
            required
          />
          <textarea
            className="input min-h-[80px]"
            placeholder="Description (optional)"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          {err && <div className="text-xs text-danger">{err}</div>}
          <button
            type="submit"
            className="btn-primary w-full"
            disabled={create.isPending || !name.trim()}
          >
            {create.isPending ? "Creating…" : "Create"}
          </button>
        </form>

        <div className="lg:col-span-2 space-y-3">
          {isLoading && <div className="card p-8 text-center text-muted">Loading…</div>}
          {!isLoading && dashboards.length === 0 && (
            <div className="card p-8 text-center text-muted">
              No dashboards yet. Create one on the left.
            </div>
          )}
          {dashboards.map((d) => (
            <div
              key={d.id}
              className="card p-5 flex items-start justify-between gap-4"
            >
              <div className="min-w-0">
                <Link
                  to={`/dashboards/${d.id}`}
                  className="text-lg font-semibold text-text hover:text-accent"
                >
                  {d.name}
                </Link>
                {d.description && (
                  <p className="text-sm text-muted mt-1">{d.description}</p>
                )}
                <div className="mt-3 flex gap-4 text-xs text-muted">
                  <span>
                    <span className="font-mono text-text">{d.panel_count}</span> panel
                    {d.panel_count === 1 ? "" : "s"}
                  </span>
                  <span>Updated {fmtDate(d.updated_at)}</span>
                </div>
              </div>
              <button
                onClick={() => handleDelete(d.id, d.name)}
                className="text-xs text-danger hover:underline shrink-0"
              >
                Delete
              </button>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
