import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import PageHeader from "../components/PageHeader";
import { useSourceLogs, useSources } from "../lib/hooks";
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

export default function SourcesPage() {
  const { data: sources, isLoading } = useSources();
  const [selected, setSelected] = useState<string | null>(null);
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
                  <span className={`badge ${s.enabled ? statusBadge("success") : statusBadge("skipped")}`}>
                    {s.enabled ? "Active" : "Off"}
                  </span>
                </div>
                <div className="mt-2 text-sm text-muted">{s.name}</div>
                <div className="mt-3 text-xs text-muted font-mono truncate">
                  {s.connector}
                </div>
                {isActive && (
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
              <div className="text-xs">
                <span className={statusBadge(syncMutation.data.status)}>
                  {syncMutation.data.status}
                </span>
                <span className="ml-2 text-muted">
                  {syncMutation.data.records ?? 0} records
                </span>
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
