import { useState } from "react";
import PageHeader from "../components/PageHeader";
import { usePreviewReport, useReportStatus, useSendReport } from "../lib/hooks";
import { cn } from "../lib/cn";

type Kind = "daily" | "weekly";

export default function ReportsPage() {
  const { data: status, isLoading: statusLoading } = useReportStatus();
  const [previewKind, setPreviewKind] = useState<Kind | null>("daily");
  const preview = usePreviewReport(previewKind);
  const send = useSendReport();
  const [sendMsg, setSendMsg] = useState<string | null>(null);

  function handleSend(kind: Kind) {
    setSendMsg(null);
    send.mutate(kind, {
      onSuccess: (r) =>
        setSendMsg(
          `Sent ${r.kind} digest to ${r.recipients.join(", ")} — ${r.alerts_fired} alerts, ${r.movers} movers.`
        ),
      onError: (e: unknown) => {
        const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data
          ?.detail;
        setSendMsg(detail ?? "Failed to send report");
      },
    });
  }

  return (
    <>
      <PageHeader
        title="Reports"
        subtitle="Daily and weekly macro digests delivered to your inbox."
      />
      <div className="px-8 py-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="card p-5 space-y-3 h-fit">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
            Configuration
          </h2>
          {statusLoading && <div className="text-xs text-muted">Loading…</div>}
          {status && (
            <>
              <Row label="Status">
                <span
                  className={cn(
                    "text-xs font-mono px-2 py-0.5 rounded",
                    status.enabled
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-bg/60 text-muted"
                  )}
                >
                  {status.enabled ? "ENABLED" : "DISABLED"}
                </span>
              </Row>
              <Row label="SMTP">
                <span className="font-mono text-xs">
                  {status.smtp_host ? `${status.smtp_host}:${status.smtp_port}` : "—"}
                </span>
              </Row>
              <Row label="From">
                <span className="font-mono text-xs">{status.smtp_from || "—"}</span>
              </Row>
              <Row label="Recipients">
                {status.recipients.length ? (
                  <ul className="space-y-0.5">
                    {status.recipients.map((r) => (
                      <li key={r} className="font-mono text-xs">
                        {r}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <span className="text-xs text-muted">None configured</span>
                )}
              </Row>
              <div className="pt-3 border-t border-border space-y-2">
                <button
                  onClick={() => handleSend("daily")}
                  disabled={send.isPending || !status.enabled}
                  className="btn-primary w-full disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {send.isPending ? "Sending…" : "Send daily digest now"}
                </button>
                <button
                  onClick={() => handleSend("weekly")}
                  disabled={send.isPending || !status.enabled}
                  className="btn-ghost w-full disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  Send weekly digest
                </button>
                {sendMsg && (
                  <div
                    className={cn(
                      "text-xs",
                      send.isError ? "text-danger" : "text-emerald-300"
                    )}
                  >
                    {sendMsg}
                  </div>
                )}
                {!status.enabled && (
                  <div className="text-xs text-muted">
                    Set <code className="font-mono">SMTP_HOST</code>,{" "}
                    <code className="font-mono">SMTP_FROM</code>, and{" "}
                    <code className="font-mono">REPORT_RECIPIENTS</code> in the
                    backend env to enable.
                  </div>
                )}
              </div>
            </>
          )}
        </section>

        <section className="card p-0 overflow-hidden lg:col-span-2 flex flex-col">
          <div className="flex items-center justify-between px-5 py-3 border-b border-border">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
              Preview
            </h2>
            <div className="flex gap-1">
              {(["daily", "weekly"] as const).map((k) => (
                <button
                  key={k}
                  onClick={() => setPreviewKind(k)}
                  className={cn(
                    "text-xs px-2.5 py-1 rounded font-medium",
                    previewKind === k
                      ? "bg-accent/15 text-accent border border-accent/40"
                      : "bg-bg/60 text-muted hover:text-text"
                  )}
                >
                  {k === "daily" ? "Past 24h" : "Past 7 days"}
                </button>
              ))}
            </div>
          </div>
          <div className="flex-1 overflow-auto bg-bg/40">
            {preview.isLoading && (
              <div className="p-8 text-center text-muted text-sm">Rendering preview…</div>
            )}
            {preview.isError && (
              <div className="p-8 text-center text-danger text-sm">
                Failed to load preview.
              </div>
            )}
            {preview.data && (
              <iframe
                title="report-preview"
                srcDoc={preview.data.html}
                className="w-full h-[640px] bg-white"
                sandbox=""
              />
            )}
          </div>
        </section>
      </div>
    </>
  );
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4">
      <span className="text-xs uppercase tracking-wider text-muted">{label}</span>
      <div className="text-right">{children}</div>
    </div>
  );
}
