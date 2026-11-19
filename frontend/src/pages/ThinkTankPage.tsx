import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import MiniSpark from "../components/MiniSpark";
import { useInsights } from "../lib/hooks";
import { cn } from "../lib/cn";

const SEVERITY_STYLE: Record<string, { dot: string; box: string; label: string }> = {
  critical: {
    dot: "bg-danger",
    box: "border-danger/40 bg-danger/5",
    label: "危险",
  },
  warn: { dot: "bg-warning", box: "border-warning/40 bg-warning/5", label: "预警" },
  info: { dot: "bg-accent", box: "border-border bg-bg/40", label: "关注" },
};

function fmtNum(v: number | null, digits = 2): string {
  if (v === null || v === undefined || !isFinite(v)) return "—";
  return v.toLocaleString("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function fmtPctSigned(v: number | null, digits = 1): string {
  if (v === null || v === undefined || !isFinite(v)) return "—";
  return `${v >= 0 ? "+" : ""}${v.toFixed(digits)}%`;
}

/** Percentile → color: extremes red/blue-ish, mid neutral. */
function pctColor(p: number | null): string {
  if (p === null) return "#6b7a8f";
  if (p >= 80) return "#f87171";
  if (p >= 60) return "#fbbf24";
  if (p > 40) return "#5eead4";
  if (p > 20) return "#60a5fa";
  return "#3b82f6";
}

function MoverRow({ m, up }: { m: import("../lib/types").Mover; up: boolean }) {
  const color = up ? "#f87171" : "#5eead4"; // 红涨绿跌 per CN convention
  return (
    <Link
      to={`/indicators/${m.code}`}
      className="flex items-center gap-3 px-4 py-2.5 border-t border-border hover:bg-bg/40 transition-colors"
    >
      <div className="w-24 shrink-0">
        <div className="text-sm text-text truncate">{m.label}</div>
        <div className="font-mono text-[10px] text-muted">{m.code}</div>
      </div>
      <div className="flex-1 min-w-0">
        <MiniSpark values={m.spark} color={color} height={30} />
      </div>
      <div className="text-right shrink-0 w-28">
        <div className="font-mono text-sm text-text">{fmtNum(m.latest)}</div>
        <div
          className="font-mono text-xs"
          style={{ color: up ? "#f87171" : "#5eead4" }}
        >
          {fmtPctSigned(m.pct_5d)}
        </div>
      </div>
      <div
        className={cn(
          "shrink-0 w-14 text-right font-mono text-xs",
          Math.abs(m.sigma_5d ?? 0) >= 2 ? "text-warning" : "text-muted"
        )}
        title="5日变动，以历史标准差标准化"
      >
        {(m.sigma_5d ?? 0) >= 0 ? "+" : ""}
        {(m.sigma_5d ?? 0).toFixed(1)}σ
      </div>
    </Link>
  );
}

function ThermometerRow({ row }: { row: import("../lib/types").ThermometerRow }) {
  const pct = row.percentile;
  return (
    <Link
      to={`/indicators/${row.code}`}
      className="block px-4 py-2.5 border-t border-border hover:bg-bg/40 transition-colors"
    >
      <div className="flex items-baseline justify-between gap-2">
        <div className="text-sm text-text truncate">{row.label}</div>
        <div className="font-mono text-sm text-text shrink-0">
          {fmtNum(row.latest)}
          <span className="text-muted text-xs ml-0.5">{row.unit}</span>
        </div>
      </div>
      <div className="mt-1.5 flex items-center gap-2">
        <div className="relative flex-1 h-1.5 rounded-full bg-bg overflow-hidden">
          <div
            className="absolute inset-y-0 left-0 rounded-full transition-all"
            style={{
              width: `${Math.max(2, Math.min(100, pct ?? 0))}%`,
              background: pctColor(pct),
            }}
          />
        </div>
        <div className="font-mono text-[10px] text-muted w-20 text-right">
          {pct === null ? "—" : `${pct.toFixed(0)}%分位`}
          {row.stale_days && row.stale_days > 7 ? (
            <span className="text-warning"> ·{row.stale_days}天</span>
          ) : null}
        </div>
      </div>
    </Link>
  );
}

export default function ThinkTankPage() {
  const { data, isLoading, error } = useInsights();

  if (isLoading) {
    return (
      <>
        <PageHeader title="智库" subtitle="每日宏观研判" />
        <div className="px-8 py-16 text-center text-muted">分析引擎计算中…</div>
      </>
    );
  }
  if (error || !data) {
    return (
      <>
        <PageHeader title="智库" subtitle="每日宏观研判" />
        <div className="px-8 py-16 text-center text-danger">
          加载失败：{(error as Error)?.message ?? "未知错误"}
        </div>
      </>
    );
  }

  const groups = [...new Set(data.thermometer.map((r) => r.group))];
  const nCritical = data.signals.filter((s) => s.severity === "critical").length;
  const nWarn = data.signals.filter((s) => s.severity === "warn").length;

  return (
    <>
      <PageHeader
        title="智库"
        subtitle={`基于 ${data.as_of.slice(0, 10)} 收盘数据的自动研判 · 数据经标准差标准化跨资产可比`}
        actions={
          <div className="flex gap-2 text-xs">
            <span className="badge bg-danger/10 text-danger">
              危险 {nCritical}
            </span>
            <span className="badge bg-warning/10 text-warning">
              预警 {nWarn}
            </span>
            <span className="badge bg-bg text-muted">
              关注 {data.signals.length - nCritical - nWarn}
            </span>
          </div>
        }
      />
      <div className="px-8 py-6 space-y-6">
        {/* 宏观简报 */}
        <section className="card p-5">
          <h2 className="text-xs uppercase tracking-[0.2em] text-muted mb-3">
            宏观简报
          </h2>
          <div className="space-y-2.5">
            {data.narrative.map((p, i) => (
              <p key={i} className={cn("text-sm leading-relaxed", i === 0 ? "text-text" : "text-muted")}>
                {p}
              </p>
            ))}
          </div>
          {data.data_notes.length > 0 && (
            <div className="mt-3 pt-3 border-t border-border text-xs text-warning">
              数据备注：{data.data_notes.join("；")}
            </div>
          )}
        </section>

        {/* 信号面板 */}
        <section>
          <h2 className="text-xs uppercase tracking-[0.2em] text-muted mb-3 px-1">
            信号面板
          </h2>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            {data.signals.map((s) => {
              const st = SEVERITY_STYLE[s.severity] ?? SEVERITY_STYLE.info;
              return (
                <div key={s.id} className={cn("card p-4 border", st.box)}>
                  <div className="flex items-center gap-2">
                    <span className={cn("w-2 h-2 rounded-full shrink-0", st.dot)} />
                    <span className="text-[10px] uppercase tracking-wider text-muted">
                      {st.label}
                    </span>
                  </div>
                  <div className="mt-1.5 text-sm font-medium text-text">{s.title}</div>
                  <p className="mt-1 text-xs leading-relaxed text-muted">{s.detail}</p>
                  {s.refs.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {s.refs.map((code) => (
                        <Link
                          key={code}
                          to={`/indicators/${code}`}
                          className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-bg text-muted hover:text-accent"
                        >
                          {code}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* 今日焦点 */}
        <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="card overflow-hidden">
            <h2 className="px-4 py-3 text-xs uppercase tracking-[0.2em] text-muted border-b border-border">
              领涨（5日 σ 排序）
            </h2>
            {data.movers_up.map((m) => (
              <MoverRow key={m.code} m={m} up />
            ))}
            {data.movers_up.length === 0 && (
              <div className="px-4 py-6 text-center text-muted text-sm">暂无数据</div>
            )}
          </div>
          <div className="card overflow-hidden">
            <h2 className="px-4 py-3 text-xs uppercase tracking-[0.2em] text-muted border-b border-border">
              领跌（5日 σ 排序）
            </h2>
            {data.movers_down.map((m) => (
              <MoverRow key={m.code} m={m} up={false} />
            ))}
            {data.movers_down.length === 0 && (
              <div className="px-4 py-6 text-center text-muted text-sm">暂无数据</div>
            )}
          </div>
        </section>

        {/* 宏观温度计 */}
        <section>
          <h2 className="text-xs uppercase tracking-[0.2em] text-muted mb-3 px-1">
            宏观温度计 — 各序列在其 10 年历史中的位置
          </h2>
          <div
            className="grid gap-3"
            style={{ gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))" }}
          >
            {groups.map((g) => (
              <div key={g} className="card overflow-hidden">
                <h3 className="px-4 py-2.5 text-sm font-medium text-text border-b border-border bg-bg/40">
                  {g}
                </h3>
                {data.thermometer
                  .filter((r) => r.group === g)
                  .map((r) => (
                    <ThermometerRow key={r.code} row={r} />
                  ))}
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
