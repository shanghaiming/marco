import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import PageHeader from "../components/PageHeader";
import { useSourceLogs, useSources } from "../lib/hooks";
import { useAuth } from "../lib/auth";
import { api } from "../lib/api";
import { fmtDateTime, fmtNumber } from "../lib/format";
import type { SyncTriggerResponse } from "../lib/types";
import { cn } from "../lib/cn";

function statusBadge(status: string) {
  const colors: Record<string, string> = {
    success: "bg-accent/15 text-accent",
    failed: "bg-danger/15 text-danger",
    skipped: "bg-bg text-muted",
    running: "bg-accent2/15 text-accent2",
  };
  return colors[status] ?? "bg-bg text-muted";
}

function healthBadge(failureCount: number, lastSuccessAt: string | null) {
  if (failureCount === 0 && lastSuccessAt) {
    return { label: "Healthy", cls: "bg-accent/15 text-accent" };
  }
  if (failureCount > 0 && !lastSuccessAt) {
    return { label: "Failing", cls: "bg-danger/15 text-danger" };
  }
  if (failureCount > 0) {
    return { label: "Degraded", cls: "bg-accent2/15 text-accent2" };
  }
  return { label: "Idle", cls: "bg-bg text-muted" };
}

function fmtRelative(iso: string | null | undefined): string {
  if (!iso) return "never";
  const d = new Date(iso);
  if (isNaN(d.getTime())) return "never";
  const diff = Date.now() - d.getTime();
  const min = Math.floor(diff / 60000);
  if (min < 1) return "just now";
  if (min < 60) return `${min}m ago`;
  const hr = Math.floor(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const day = Math.floor(hr / 24);
  if (day < 30) return `${day}d ago`;
  return d.toISOString().slice(0, 10);
}

export default function SourcesPage() {
  const { data: sources, isLoading } = useSources();
  const [selected, setSelected] = useState<string | null>(null);
  const [backfillOpen, setBackfillOpen] = useState<string | null>(null);
  const [backfillStart, setBackfillStart] = useState("");
  const [backfillEnd, setBackfillEnd] = useState("");
  const isAdmin = useAuth((s) => s.isAdmin);
  const qc = useQueryClient();
  const active = selected ?? sources?.[0]?.code ?? null;

  const { data: logs } = useSourceLogs(active ?? undefined, 100);

  const syncMutation = useMutation({
    mutationFn: async (code: string) => {
      const { data } = await api.post<SyncTriggerResponse>(`/sources/${code}/sync`);
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sources"] });
      qc.invalidateQueries({ queryKey: ["source-logs"] });
    },
  });

  const backfillMutation = useMutation({
    mutationFn: async (params: { code: string; start: string; end?: string }) => {
      const body: { start: string; end?: string } = { start: params.start };
      if (params.end) body.end = params.end;
      const { data } = await api.post<SyncTriggerResponse>(
        `/sources/${params.code}/backfill`,
        body
      );
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["sources"] });
      qc.invalidateQueries({ queryKey: ["source-logs"] });
      setBackfillOpen(null);
      setBackfillStart("");
      setBackfillEnd("");
    },
  });

  return (
    <>
      <PageHeader
        title="Sources"
        subtitle="Connectors, status, and recent ingestion logs."
      />
      <div className="px-8 py-6 grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-6">
        <div className="space-y-3">
          {isLoading && <div className="text-muted">Loading…</div>}
          {(sources ?? []).map((s) => {
            const isActive = s.code === active;
            const health = healthBadge(s.failure_count, s.last_success_at);
            return (
              <div
                key={s.code}
                className={cn(
                  "card p-5 cursor-pointer transition-colors",
                  isActive ? "border-accent bg-accent/5" : "hover:border-border"
                )}
                onClick={() => setSelected(s.code)}
              >
                <div className="flex items-center justify-between">
                  <div className="font-mono text-text uppercase">{s.code}</div>
                  <div className="flex items-center gap-1.5">
                    {s.enabled && (
                      <span className={`badge ${health.cls}`}>{health.label}</span>
                    )}
                    <span className={`badge ${s.enabled ? statusBadge("success") : statusBadge("skipped")}`}>
                      {s.enabled ? "Active" : "Off"}
                    </span>
                  </div>
                </div>
                <div className="mt-2 text-sm text-muted">{s.name}</div>
                <div className="mt-3 text-xs text-muted font-mono truncate">
                  {s.connector}
                </div>
                {s.enabled && (
                  <div className="mt-3 grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <div className="text-muted">Last success</div>
                      <div className="text-text font-mono" title={s.last_success_at ?? ""}>
                        {fmtRelative(s.last_success_at)}
                      </div>
                    </div>
                    <div>
                      <div className="text-muted">Records</div>
                      <div className="text-text font-mono tabular-nums">
                        {fmtNumber(s.last_records_fetched, 0)}
                      </div>
                    </div>
                  </div>
                )}
                {s.enabled && s.failure_count > 0 && s.last_error_message && (
                  <div
                    className="mt-3 text-xs text-danger font-mono truncate"
                    title={s.last_error_message}
                  >
                    {s.failure_count} failure(s) · {s.last_error_message}
                  </div>
                )}
                {isActive && (
                  <>
                    <button
                      className="btn-primary w-full justify-center mt-4 disabled:opacity-50"
                      disabled={syncMutation.isPending}
                      onClick={(e) => {
                        e.stopPropagation();
                        syncMutation.mutate(s.code);
                      }}
                    >
                      {syncMutation.isPending && syncMutation.variables === s.code
                        ? "Syncing…"
                        : "Trigger sync"}
                    </button>
                    {isAdmin && (
                      <div className="mt-2" onClick={(e) => e.stopPropagation()}>
                        {!backfillOpen || backfillOpen !== s.code ? (
                          <button
                            className="text-xs text-muted hover:text-accent2 underline-offset-2 hover:underline"
                            onClick={() => {
                              setBackfillOpen(s.code);
                              const today = new Date();
                              const tenYearsAgo = new Date(
                                today.getFullYear() - 10,
                                today.getMonth(),
                                today.getDate()
                              );
                              setBackfillStart(tenYearsAgo.toISOString().slice(0, 10));
                              setBackfillEnd("");
                            }}
                          >
                            Backfill custom range…
                          </button>
                        ) : (
                          <div className="mt-2 p-3 rounded border border-border bg-surface/60 space-y-2">
                            <div className="text-xs text-muted">Custom date range</div>
                            <div className="grid grid-cols-2 gap-2">
                              <label className="text-xs text-muted">
                                Start
                                <input
                                  type="date"
                                  className="block w-full mt-1 bg-bg border border-border rounded px-2 py-1 text-text font-mono text-xs"
                                  value={backfillStart}
                                  onChange={(e) => setBackfillStart(e.target.value)}
                                />
                              </label>
                              <label className="text-xs text-muted">
                                End (optional)
                                <input
                                  type="date"
                                  className="block w-full mt-1 bg-bg border border-border rounded px-2 py-1 text-text font-mono text-xs"
                                  value={backfillEnd}
                                  onChange={(e) => setBackfillEnd(e.target.value)}
                                />
                              </label>
                            </div>
                            <div className="flex items-center gap-2">
                              <button
                                className="btn-primary text-xs px-3 py-1 disabled:opacity-50"
                                disabled={
                                  !backfillStart ||
                                  (backfillMutation.isPending &&
                                    backfillMutation.variables?.code === s.code)
                                }
                                onClick={() =>
                                  backfillMutation.mutate({
                                    code: s.code,
                                    start: backfillStart,
                                    end: backfillEnd || undefined,
                                  })
                                }
                              >
                                {backfillMutation.isPending &&
                                backfillMutation.variables?.code === s.code
                                  ? "Backfilling…"
                                  : "Run backfill"}
                              </button>
                              <button
                                className="text-xs text-muted hover:text-text"
                                onClick={() => setBackfillOpen(null)}
                              >
                                Cancel
                              </button>
                            </div>
                            {backfillMutation.isError &&
                              backfillMutation.variables?.code === s.code && (
                                <div className="text-xs text-danger">
                                  {backfillMutation.error instanceof Error
                                    ? backfillMutation.error.message
                                    : "Backfill failed"}
                                </div>
                              )}
                          </div>
                        )}
                      </div>
                    )}
                  </>
                )}
              </div>
            );
          })}
        </div>

        <div className="card overflow-hidden">
          <div className="px-5 py-4 border-b border-border flex items-center justify-between">
            <div>
              <div className="text-xs uppercase tracking-wider text-muted">
                Recent ingestion logs
              </div>
              <div className="mt-0.5 text-text font-mono">{active ?? "—"}</div>
            </div>
            {syncMutation.data && (
              <div className="text-xs flex items-center gap-2">
                <span className={`badge ${statusBadge(syncMutation.data.status)}`}>
                  {syncMutation.data.status}
                </span>
                <span className="text-muted">
                  {syncMutation.data.records ?? 0} records
                </span>
                {syncMutation.data.failures && syncMutation.data.failures > 0 && (
                  <span className="badge bg-danger/15 text-danger">
                    {syncMutation.data.failures} failures
                  </span>
                )}
              </div>
            )}
          </div>
          <table className="w-full text-sm">
            <thead className="bg-bg/60 text-xs uppercase tracking-wider text-muted">
              <tr>
                <th className="text-left px-4 py-3 font-medium">Started</th>
                <th className="text-left px-4 py-3 font-medium">Status</th>
                <th className="text-right px-4 py-3 font-medium">Records</th>
                <th className="text-left px-4 py-3 font-medium">Series</th>
                <th className="text-left px-4 py-3 font-medium">Error</th>
              </tr>
            </thead>
            <tbody>
              {(logs ?? []).length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-muted">
                    No logs yet.
                  </td>
                </tr>
              )}
              {(logs ?? []).map((l) => (
                <tr key={l.id} className="border-t border-border">
                  <td className="px-4 py-3 font-mono text-xs text-muted">
                    {fmtDateTime(l.started_at)}
                  </td>
                  <td className="px-4 py-3">
                    <span className={`badge ${statusBadge(l.status)}`}>{l.status}</span>
                  </td>
                  <td className="px-4 py-3 text-right font-mono tabular-nums">
                    {fmtNumber(l.records_fetched, 0)}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">
                    {l.series_id ?? "—"}
                  </td>
                  <td className="px-4 py-3 text-xs text-danger truncate max-w-md">
                    {l.error_message ?? ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
