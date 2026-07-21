import { useMemo, useState } from "react";
import PageHeader from "../components/PageHeader";
import { fmtDate } from "../lib/format";
import {
  useAckAlertEvent,
  useAlertEvents,
  useAlertRules,
  useCreateAlertRule,
  useDeleteAlertRule,
  useIndicators,
  useScanAlerts,
  useUpdateAlertRule,
} from "../lib/hooks";
import type { AlertOperator, AlertRuleOut } from "../lib/types";
import { cn } from "../lib/cn";

const OPERATORS: { value: AlertOperator; label: string }[] = [
  { value: "gt", label: ">" },
  { value: "lt", label: "<" },
  { value: "gte", label: ">=" },
  { value: "lte", label: "<=" },
  { value: "crosses_above", label: "crosses ↑" },
  { value: "crosses_below", label: "crosses ↓" },
];

function RuleForm({ onCreated }: { onCreated?: () => void }) {
  const indicators = useIndicators({ limit: 1000 });
  const create = useCreateAlertRule();
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [operator, setOperator] = useState<AlertOperator>("gt");
  const [threshold, setThreshold] = useState("0");
  const [description, setDescription] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const sortedIndicators = useMemo(() => {
    const items = indicators.data?.items ?? [];
    return [...items].sort((a, b) => a.code.localeCompare(b.code));
  }, [indicators.data]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || !code) return;
    setErr(null);
    try {
      await create.mutateAsync({
        name: name.trim(),
        indicator_code: code,
        operator,
        threshold: Number(threshold),
        description: description.trim() || null,
      });
      setName("");
      setDescription("");
      onCreated?.();
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response
        ?.data?.detail;
      setErr(detail ?? "Failed to create rule");
    }
  }

  return (
    <form onSubmit={submit} className="card p-5 space-y-3 h-fit">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
        New alert rule
      </h2>
      <input
        className="input"
        placeholder="Rule name (e.g. 10Y yield > 5%)"
        value={name}
        onChange={(e) => setName(e.target.value)}
        maxLength={128}
        required
      />
      <select
        className="input"
        value={code}
        onChange={(e) => setCode(e.target.value)}
      >
        <option value="">Select indicator…</option>
        {sortedIndicators.map((i) => (
          <option key={i.code} value={i.code}>
            {i.code} — {i.name}
          </option>
        ))}
      </select>
      <div className="flex gap-2">
        <select
          className="input flex-1"
          value={operator}
          onChange={(e) => setOperator(e.target.value as AlertOperator)}
        >
          {OPERATORS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
        <input
          type="number"
          step="any"
          className="input w-32"
          value={threshold}
          onChange={(e) => setThreshold(e.target.value)}
          required
        />
      </div>
      <input
        className="input"
        placeholder="Description (optional)"
        value={description}
        onChange={(e) => setDescription(e.target.value)}
      />
      {err && <div className="text-xs text-danger">{err}</div>}
      <button
        type="submit"
        className="btn-primary w-full"
        disabled={create.isPending || !name.trim() || !code}
      >
        {create.isPending ? "Creating…" : "Create rule"}
      </button>
    </form>
  );
}

function RuleRow({ rule }: { rule: AlertRuleOut }) {
  const update = useUpdateAlertRule(rule.id);
  const remove = useDeleteAlertRule();
  const opLabel = OPERATORS.find((o) => o.value === rule.operator)?.label ?? rule.operator;
  return (
    <div className="card p-4 flex items-center gap-4">
      <button
        onClick={() => update.mutate({ enabled: !rule.enabled })}
        className={cn(
          "text-xs px-2 py-1 rounded font-mono",
          rule.enabled
            ? "bg-emerald-500/15 text-emerald-300"
            : "bg-bg/60 text-muted"
        )}
      >
        {rule.enabled ? "ON" : "OFF"}
      </button>
      <div className="flex-1 min-w-0">
        <div className="font-semibold text-text">{rule.name}</div>
        <div className="text-xs text-muted font-mono mt-0.5">
          {rule.indicator_code} {opLabel} {rule.threshold}
        </div>
        {rule.last_fired_at && (
          <div className="text-xs text-muted mt-0.5">
            Last fired: {fmtDate(rule.last_fired_at)}
          </div>
        )}
      </div>
      <button
        onClick={() => {
          if (confirm(`Delete rule "${rule.name}"?`)) remove.mutate(rule.id);
        }}
        className="text-xs text-danger hover:underline"
      >
        Delete
      </button>
    </div>
  );
}

function EventsTable() {
  const { data, isLoading } = useAlertEvents(100);
  const ack = useAckAlertEvent();
  const scan = useScanAlerts();
  const events = data ?? [];

  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
          Recent events
        </h2>
        <button
          onClick={() => scan.mutate()}
          disabled={scan.isPending}
          className="btn-ghost text-xs"
        >
          {scan.isPending ? "Scanning…" : "Scan now"}
        </button>
      </div>
      <div className="card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-bg/60 text-xs uppercase tracking-wider text-muted">
            <tr>
              <th className="text-left px-4 py-3 font-medium">Fired</th>
              <th className="text-left px-4 py-3 font-medium">Rule</th>
              <th className="text-left px-4 py-3 font-medium">Message</th>
              <th className="text-left px-4 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-muted">
                  Loading…
                </td>
              </tr>
            )}
            {!isLoading && events.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-muted">
                  No events. Define rules above or click "Scan now".
                </td>
              </tr>
            )}
            {events.map((ev) => (
              <tr
                key={ev.id}
                className="border-t border-border hover:bg-bg/40 transition-colors"
              >
                <td className="px-4 py-3 font-mono text-xs text-muted">
                  {fmtDate(ev.fired_at)}
                </td>
                <td className="px-4 py-3">
                  <div className="text-text">{ev.rule_name ?? `Rule #${ev.rule_id}`}</div>
                  <div className="text-xs text-muted font-mono">
                    {ev.indicator_code ?? "—"}
                  </div>
                </td>
                <td className="px-4 py-3 text-text">{ev.message}</td>
                <td className="px-4 py-3">
                  {ev.acknowledged ? (
                    <span className="text-xs text-emerald-300 font-mono">ACK</span>
                  ) : (
                    <button
                      onClick={() => ack.mutate(ev.id)}
                      className="text-xs text-accent hover:underline"
                    >
                      Acknowledge
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default function AlertsPage() {
  const { data } = useAlertRules();
  const rules = data ?? [];

  return (
    <>
      <PageHeader
        title="Alerts"
        subtitle="Threshold rules fire events when indicators cross your triggers."
      />
      <div className="px-8 py-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
        <RuleForm />
        <div className="lg:col-span-2 space-y-3">
          {rules.length === 0 ? (
            <div className="card p-8 text-center text-muted">
              No rules yet. Create one on the left.
            </div>
          ) : (
            rules.map((r) => <RuleRow key={r.id} rule={r} />)
          )}
          <EventsTable />
        </div>
      </div>
    </>
  );
}
