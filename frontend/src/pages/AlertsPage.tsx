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
  { value: "crosses_above", label: "上穿 ↑" },
  { value: "crosses_below", label: "下穿 ↓" },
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
      setErr(detail ?? "创建规则失败");
    }
  }

  return (
    <form onSubmit={submit} className="card p-5 space-y-3 h-fit">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
        新建预警规则
      </h2>
      <input
        className="input"
        placeholder="规则名称（如：10Y 收益率 > 5%）"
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
        <option value="">选择指标…</option>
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
        placeholder="描述（可选）"
        value={description}
        onChange={(e) => setDescription(e.target.value)}
      />
      {err && <div className="text-xs text-danger">{err}</div>}
      <button
        type="submit"
        className="btn-primary w-full"
        disabled={create.isPending || !name.trim() || !code}
      >
        {create.isPending ? "创建中…" : "创建规则"}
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
        {rule.enabled ? "开" : "关"}
      </button>
      <div className="flex-1 min-w-0">
        <div className="font-semibold text-text">{rule.name}</div>
        <div className="text-xs text-muted font-mono mt-0.5">
          {rule.indicator_code} {opLabel} {rule.threshold}
        </div>
        {rule.last_fired_at && (
          <div className="text-xs text-muted mt-0.5">
            上次触发：{fmtDate(rule.last_fired_at)}
          </div>
        )}
      </div>
      <button
        onClick={() => {
          if (confirm(`确定删除规则「${rule.name}」？`)) remove.mutate(rule.id);
        }}
        className="text-xs text-danger hover:underline"
      >
        删除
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
          最近事件
        </h2>
        <button
          onClick={() => scan.mutate()}
          disabled={scan.isPending}
          className="btn-ghost text-xs"
        >
          {scan.isPending ? "扫描中…" : "立即扫描"}
        </button>
      </div>
      <div className="card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-bg/60 text-xs uppercase tracking-wider text-muted">
            <tr>
              <th className="text-left px-4 py-3 font-medium">触发时间</th>
              <th className="text-left px-4 py-3 font-medium">规则</th>
              <th className="text-left px-4 py-3 font-medium">消息</th>
              <th className="text-left px-4 py-3 font-medium">状态</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-muted">
                  加载中…
                </td>
              </tr>
            )}
            {!isLoading && events.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-8 text-center text-muted">
                  暂无事件。在上方定义规则或点击「立即扫描」。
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
                  <div className="text-text">{ev.rule_name ?? `规则 #${ev.rule_id}`}</div>
                  <div className="text-xs text-muted font-mono">
                    {ev.indicator_code ?? "—"}
                  </div>
                </td>
                <td className="px-4 py-3 text-text">{ev.message}</td>
                <td className="px-4 py-3">
                  {ev.acknowledged ? (
                    <span className="text-xs text-emerald-300 font-mono">已确认</span>
                  ) : (
                    <button
                      onClick={() => ack.mutate(ev.id)}
                      className="text-xs text-accent hover:underline"
                    >
                      确认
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
        title="预警"
        subtitle="当指标越过你设置的阈值时自动触发事件。"
      />
      <div className="px-8 py-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
        <RuleForm />
        <div className="lg:col-span-2 space-y-3">
          {rules.length === 0 ? (
            <div className="card p-8 text-center text-muted">
              还没有规则，在左侧创建一条。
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
