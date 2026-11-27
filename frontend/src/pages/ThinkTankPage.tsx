import { createContext, useCallback, useContext, useEffect, useId, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import ReactECharts from "echarts-for-react";
import PageHeader from "../components/PageHeader";
import MiniSpark from "../components/MiniSpark";
import { useAlertEvents, useIndicatorSeries, useInsights, useScanAlerts } from "../lib/hooks";
import type {
  ChartSpec,
  CorrMatrix,
  MLBlock,
  Mover,
  ObservationPoint,
  ProbPoint,
  RatioRow,
  RecessionOut,
  RegimeState,
  Scorecard,
  ThermometerRow as ThermoRow,
} from "../lib/types";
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

const LINE_COLORS = ["#5eead4", "#f87171", "#fbbf24", "#60a5fa"];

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

// ---------------------------------------------------------------------------
// ECharts pieces (absorb the old dashboards / correlation pages)
// ---------------------------------------------------------------------------

function InsightChart({ spec }: { spec: ChartSpec }) {
  const option = {
    grid: { top: 30, right: 14, bottom: 26, left: 46 },
    xAxis: {
      type: "category",
      data: spec.dates,
      axisLine: { lineStyle: { color: "rgba(255,255,255,0.1)" } },
      axisLabel: {
        color: "#94a3b8",
        fontSize: 10,
        formatter: (v: string) => v.slice(2, 7),
      },
      boundaryGap: false,
    },
    yAxis: {
      type: "value",
      scale: true,
      axisLine: { show: false },
      splitLine: { lineStyle: { color: "rgba(255,255,255,0.05)" } },
      axisLabel: { color: "#94a3b8", fontSize: 10 },
    },
    tooltip: {
      trigger: "axis",
      backgroundColor: "rgba(15,23,42,0.95)",
      borderColor: "rgba(255,255,255,0.1)",
      textStyle: { color: "#e2e8f0", fontSize: 11 },
    },
    legend: {
      top: 0,
      textStyle: { color: "#cbd5e1", fontSize: 11 },
      itemWidth: 12,
      itemHeight: 8,
    },
    series: spec.series.map((s, i) => ({
      name: s.label,
      type: "line",
      data: s.values,
      showSymbol: false,
      connectNulls: false,
      lineStyle: { color: LINE_COLORS[i % LINE_COLORS.length], width: 1.8 },
      itemStyle: { color: LINE_COLORS[i % LINE_COLORS.length] },
      markLine:
        spec.ref_line === null || i > 0
          ? undefined
          : {
              silent: true,
              symbol: "none",
              lineStyle: { color: "rgba(255,255,255,0.35)", type: "dashed" },
              label: { show: false },
              data: [{ yAxis: spec.ref_line }],
            },
    })),
  };
  return <ReactECharts style={{ height: 260, width: "100%" }} option={option} opts={{ renderer: "svg" }} />;
}

function ChartCard({ spec }: { spec: ChartSpec }) {
  return (
    <div className="card p-4">
      <div className="flex items-baseline justify-between gap-2 mb-1">
        <h3 className="text-sm font-medium text-text">{spec.title}</h3>
        <span className="font-mono text-[10px] text-muted shrink-0">{spec.unit}</span>
      </div>
      {spec.note && <p className="text-[10px] text-muted mb-1">{spec.note}</p>}
      <InsightChart spec={spec} />
    </div>
  );
}

function CorrHeatmap({ m }: { m: CorrMatrix }) {
  const data: [number, number, number][] = [];
  m.matrix.forEach((row, i) =>
    row.forEach((v, j) => {
      if (v !== null && v !== undefined) data.push([j, i, v]);
    })
  );
  const option = {
    grid: { top: 8, right: 60, bottom: 56, left: 90 },
    xAxis: {
      type: "category",
      data: m.labels,
      axisLine: { lineStyle: { color: "rgba(255,255,255,0.1)" } },
      axisLabel: { color: "#94a3b8", fontSize: 9, rotate: 40 },
    },
    yAxis: {
      type: "category",
      data: m.labels,
      axisLine: { lineStyle: { color: "rgba(255,255,255,0.1)" } },
      axisLabel: { color: "#94a3b8", fontSize: 9 },
    },
    visualMap: {
      min: -1,
      max: 1,
      calculable: false,
      orient: "vertical",
      right: 0,
      top: "center",
      itemHeight: 90,
      textStyle: { color: "#94a3b8", fontSize: 9 },
      inRange: { color: ["#5eead4", "#16202e", "#f87171"] },
    },
    tooltip: {
      backgroundColor: "rgba(15,23,42,0.95)",
      borderColor: "rgba(255,255,255,0.1)",
      textStyle: { color: "#e2e8f0", fontSize: 11 },
      formatter: (p: { data: [number, number, number] }) =>
        `${m.labels[p.data[1]]} × ${m.labels[p.data[0]]}：${p.data[2].toFixed(2)}`,
    },
    series: [
      {
        type: "heatmap",
        data,
        label: { show: true, color: "#e2e8f0", fontSize: 8, formatter: (p: { data: [number, number, number] }) => p.data[2].toFixed(2).replace(/^0\./, ".").replace(/^-0\./, "-.") },
        itemStyle: { borderColor: "#0b1220", borderWidth: 1 },
        emphasis: { itemStyle: { shadowBlur: 4 } },
      },
    ],
  };
  return (
    <div className="card p-4">
      <h3 className="text-sm font-medium text-text mb-0.5">跨资产相关性矩阵</h3>
      <p className="text-[10px] text-muted mb-1">{m.window}；空白为数据重叠不足</p>
      <ReactECharts style={{ height: 420, width: "100%" }} option={option} opts={{ renderer: "svg" }} />
    </div>
  );
}

function ScorecardPanel({ sc }: { sc: Scorecard }) {
  const levelStyle =
    sc.level === "高"
      ? "bg-danger/15 text-danger"
      : sc.level === "中"
        ? "bg-warning/15 text-warning"
        : "bg-accent/15 text-accent";
  return (
    <div className="card p-4 flex flex-col">
      <div className="flex items-center justify-between mb-1">
        <h3 className="text-sm font-medium text-text">衰退 / 风险记分卡</h3>
        <span className={cn("px-2 py-0.5 rounded-full text-xs font-medium", levelStyle)}>
          风险 {sc.level} · {sc.red}/{sc.total}
        </span>
      </div>
      <p className="text-xs text-muted leading-relaxed mb-2">{sc.headline}</p>
      <div className="flex-1">
        {sc.rules.map((r) => (
          <div
            key={r.id}
            className="flex items-center gap-2 py-1.5 border-t border-border text-xs"
            title={r.detail}
          >
            <span
              className={cn(
                "w-1.5 h-1.5 rounded-full shrink-0",
                r.triggered ? (r.severity === "critical" ? "bg-danger" : "bg-warning") : "bg-line"
              )}
            />
            <span className={cn("flex-1 truncate", r.triggered ? "text-text" : "text-muted")}>
              {r.label}
            </span>
            <span className={cn("font-mono shrink-0", r.triggered ? "text-text" : "text-muted")}>
              {r.current}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function RatioCard({ r }: { r: RatioRow }) {
  return (
    <div className="card p-4">
      <div className="flex items-baseline justify-between">
        <h3 className="text-sm font-medium text-text">{r.label}</h3>
        <div className="font-mono text-sm text-text">
          {fmtNum(r.latest, 2)}
          <span className="text-muted text-xs ml-0.5">{r.unit}</span>
        </div>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <div className="relative flex-1 h-1.5 rounded-full bg-bg overflow-hidden">
          <div
            className="absolute inset-y-0 left-0 rounded-full"
            style={{
              width: `${Math.max(2, Math.min(100, r.percentile_5y ?? 0))}%`,
              background: pctColor(r.percentile_5y),
            }}
          />
        </div>
        <span className="font-mono text-[10px] text-muted w-16 text-right">
          {r.percentile_5y === null ? "—" : `${r.percentile_5y.toFixed(0)}%分位`}
        </span>
      </div>
      {r.note && <p className="mt-2 text-[11px] text-muted leading-relaxed">{r.note}</p>}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Alert events (absorb the old alerts page summary)
// ---------------------------------------------------------------------------

function AlertsPanel() {
  const { data: events, isLoading } = useAlertEvents(10);
  const scan = useScanAlerts();

  return (
    <div className="card overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-border">
        <h2 className="text-xs uppercase tracking-[0.2em] text-muted">预警中心</h2>
        <div className="flex items-center gap-3">
          <button
            className="text-xs text-accent hover:text-accent/80 disabled:opacity-50"
            onClick={() => scan.mutate()}
            disabled={scan.isPending}
          >
            {scan.isPending ? "扫描中…" : "立即扫描"}
          </button>
          <Link to="/alerts" className="text-xs text-muted hover:text-accent">
            全部规则 →
          </Link>
        </div>
      </div>
      {isLoading && <div className="px-4 py-8 text-center text-muted text-sm">加载中…</div>}
      {!isLoading && (!events || events.length === 0) && (
        <div className="px-4 py-8 text-center text-muted text-sm">
          暂无预警事件 —— 可先在{" "}
          <Link to="/alerts" className="text-accent hover:underline">
            预警
          </Link>{" "}
          页配置规则。
        </div>
      )}
      {(events ?? []).map((e) => (
        <div key={e.id} className="flex items-center gap-3 px-4 py-2.5 border-t border-border">
          <span
            className={cn(
              "w-1.5 h-1.5 rounded-full shrink-0",
              e.acknowledged ? "bg-line" : "bg-warning animate-pulse"
            )}
          />
          <div className="flex-1 min-w-0">
            <div className="text-sm text-text truncate">{e.rule_name ?? e.indicator_code}</div>
            <div className="text-[11px] text-muted truncate">{e.message}</div>
          </div>
          <div className="text-right shrink-0">
            <div className="font-mono text-xs text-text">{fmtNum(e.value)}</div>
            <div className="font-mono text-[10px] text-muted">
              {e.fired_at.slice(0, 16).replace("T", " ")}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Existing panels (movers / thermometer), thermometer upgraded with spark+trend
// ---------------------------------------------------------------------------

function MoverRow({ m, up }: { m: Mover; up: boolean }) {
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

function ThermoRowView({ row }: { row: ThermoRow }) {
  const pct = row.percentile;
  return (
    <Link
      to={`/indicators/${row.code}`}
      className="flex items-center gap-3 px-4 py-2.5 border-t border-border hover:bg-bg/40 transition-colors"
    >
      <div className="w-28 shrink-0">
        <div className="text-sm text-text truncate">{row.label}</div>
        <div className="font-mono text-[10px]">
          <span className="text-text">{fmtNum(row.latest)}</span>
          <span className="text-muted ml-0.5">{row.unit}</span>
          {row.trend !== null && row.trend !== 0 && (
            <span
              className="ml-1"
              style={{ color: row.trend > 0 ? "#f87171" : "#5eead4" }}
              title="近3个月趋势"
            >
              {row.trend > 0 ? "▲" : "▼"}
            </span>
          )}
        </div>
      </div>
      <div className="flex-1 min-w-0">
        <MiniSpark values={row.spark} color={pctColor(pct)} height={26} />
      </div>
      <div className="w-32 shrink-0">
        <div className="relative h-1.5 rounded-full bg-bg overflow-hidden">
          <div
            className="absolute inset-y-0 left-0 rounded-full transition-all"
            style={{
              width: `${Math.max(2, Math.min(100, pct ?? 0))}%`,
              background: pctColor(pct),
            }}
          />
        </div>
        <div className="font-mono text-[10px] text-muted mt-1 text-right">
          {pct === null ? "—" : `${pct.toFixed(0)}%分位`}
          {row.stale_days && row.stale_days > 7 ? (
            <span className="text-warning"> ·{row.stale_days}天</span>
          ) : null}
        </div>
      </div>
    </Link>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Macro regime banner (rule model + walk-forward backtest)
// ---------------------------------------------------------------------------

const REGIME_CHIP: Record<string, string> = {
  "危机/高压": "bg-danger/10 text-danger",
  滞胀: "bg-danger/10 text-warning",
  增长担忧: "bg-accent/10 text-accent",
  通胀过热: "bg-warning/10 text-warning",
  金发姑娘: "bg-accent/10 text-[#5eead4]",
};

const REGIME_COLOR: Record<string, string> = {
  "危机/高压": "#f87171",
  滞胀: "#fb923c",
  增长担忧: "#60a5fa",
  通胀过热: "#fbbf24",
  金发姑娘: "#5eead4",
};

function RegimeBanner({ r }: { r: RegimeState }) {
  const color = REGIME_COLOR[r.label] ?? "#94a3b8";
  return (
    <section className="card p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-[260px]">
          <div className="flex items-center gap-3">
            <span
              className={cn("badge text-sm font-semibold", REGIME_CHIP[r.label])}
              style={{ boxShadow: `inset 0 0 0 1px ${color}55` }}
            >
              宏观状态 · {r.label}
            </span>
            <span className="text-xs text-muted">
              {r.as_of} 起 {r.since && r.since !== r.as_of ? `（自 ${r.since}）` : ""}
            </span>
          </div>
          <p className="mt-2 text-sm leading-relaxed text-muted max-w-xl">{r.description}</p>
          {r.score !== null && (
            <div className="mt-3 flex items-center gap-2">
              <span className="text-xs text-muted shrink-0">风险偏好 {r.score.toFixed(0)}/100</span>
              <div className="h-1.5 w-40 rounded-full bg-white/10 overflow-hidden">
                <div
                  className="h-full rounded-full"
                  style={{ width: `${Math.min(100, Math.max(0, r.score))}%`, background: color }}
                />
              </div>
            </div>
          )}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-2">
          {r.features.map((f) => (
            <div key={f.id} title={f.detail} className="min-w-[120px]">
              <div className="text-[10px] text-muted">{f.label}</div>
              <div className="font-mono text-xs text-text">{f.value}</div>
            </div>
          ))}
        </div>
      </div>

      {/* walk-forward backtest: forward SPX stats per regime (no lookahead) */}
      {r.backtest.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-[11px]">
            <thead>
              <tr className="text-muted text-left">
                <th className="font-normal py-1 pr-3">历史回测（{r.n_total} 个交易日）</th>
                <th className="font-normal pr-3">天数</th>
                <th className="font-normal pr-3">前瞻20日均值</th>
                <th className="font-normal pr-3">胜率</th>
                <th className="font-normal pr-3">前瞻60日波动</th>
                <th className="font-normal pr-3">120日回撤(均值)</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {r.backtest.map((b) => (
                <tr key={b.regime} className="border-t border-border/60">
                  <td className="py-1 pr-3 font-sans" style={{ color: REGIME_COLOR[b.regime] ?? "#e2e8f0" }}>
                    {b.regime}
                    {b.regime === r.label ? " ←当前" : ""}
                  </td>
                  <td className="pr-3">{b.days}</td>
                  <td className={cn("pr-3", (b.fwd20_mean_pct ?? 0) < 0 && "text-danger")}>
                    {fmtPctSigned(b.fwd20_mean_pct)}
                  </td>
                  <td className="pr-3">{b.fwd20_hit === null ? "—" : `${b.fwd20_hit.toFixed(0)}%`}</td>
                  <td className="pr-3">{b.fwd60_vol_pct === null ? "—" : `${b.fwd60_vol_pct.toFixed(1)}%`}</td>
                  <td>{b.fwd120_maxdd_pct === null ? "—" : `${b.fwd120_maxdd_pct.toFixed(1)}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* last 24 months regime strip */}
      {r.history.length > 0 && (
        <div className="mt-4 flex items-center gap-1.5 flex-wrap">
          <span className="text-[10px] text-muted shrink-0 mr-1">近{r.history.length}个月</span>
          {r.history.map((h) => (
            <span
              key={h.month}
              title={`${h.month}：${h.regime}`}
              className="inline-block w-4 h-3 rounded-sm"
              style={{ background: REGIME_COLOR[h.regime] ?? "#334155" }}
            />
          ))}
        </div>
      )}
    </section>
  );
}

const HMM_STATE_COLOR: Record<string, string> = {
  低波平静: "#5eead4",
  常态: "#93c5fd",
  高波紧张: "#fbbf24",
  危机: "#f87171",
};

function MLPanel({ ml }: { ml: MLBlock }) {
  const hmm = ml.hmm;
  const pca = ml.pca;
  const curIdx = hmm && hmm.probs.length > 0 ? hmm.probs.indexOf(Math.max(...hmm.probs)) : -1; // 原始状态编号
  // 转移矩阵的行列都按 states 顺序（已按波动排序）展示需要原 state 下标，
  // 这里直接按返回的 K×K 原始顺序渲染，标签取排序后的第 K 列。
  return (
    <section className="card p-5 space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h2 className="text-base font-medium text-text">
          统计学习模型
          <span className="ml-2 text-[10px] text-muted font-mono">HMM + PCA</span>
        </h2>
        <span className="text-[10px] text-muted">数据自己说话 —— 与左侧规则模型互为对照</span>
      </div>

      {hmm && (
        <div className="space-y-3">
          <div className="flex items-center gap-3 flex-wrap">
            <span
              className="px-2.5 py-1 rounded-full text-xs font-medium"
              style={{
                background: (HMM_STATE_COLOR[hmm.current_label ?? ""] ?? "#94a3b8") + "22",
                color: HMM_STATE_COLOR[hmm.current_label ?? ""] ?? "#94a3b8",
                border: `1px solid ${(HMM_STATE_COLOR[hmm.current_label ?? ""] ?? "#94a3b8")}55`,
              }}
            >
              当前隐状态：{hmm.current_label ?? "—"}
            </span>
            <span className="text-[11px] text-muted">
              样本 {hmm.sample_start} → {hmm.sample_end}（{hmm.n_obs.toLocaleString()} 个交易日）
              {hmm.rule_agreement !== null && (
                <> · 与规则模型月度一致率 {(hmm.rule_agreement * 100).toFixed(0)}%</>
              )}
            </span>
          </div>

          {/* 当日状态概率 */}
          <div className="space-y-1.5">
            {hmm.states.map((s) => {
              const p = hmm.probs[s.state] ?? 0;
              const c = HMM_STATE_COLOR[s.label] ?? "#94a3b8";
              return (
                <div key={s.label} className="flex items-center gap-2">
                  <span className="text-[11px] w-16 shrink-0" style={{ color: c }}>
                    {s.label}
                  </span>
                  <div className="flex-1 h-2 rounded bg-[#1e293b] overflow-hidden">
                    <div className="h-full rounded" style={{ width: `${p * 100}%`, background: c }} />
                  </div>
                  <span className="font-mono text-[11px] text-muted w-12 text-right">
                    {(p * 100).toFixed(0)}%
                  </span>
                  {s.state === curIdx && <span className="text-accent text-[10px]">◀</span>}
                </div>
              );
            })}
          </div>

          {/* 状态统计表 */}
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-muted text-left border-b border-line">
                  <th className="py-1.5 pr-3 font-normal">隐状态</th>
                  <th className="py-1.5 pr-3 font-normal">天数</th>
                  <th className="py-1.5 pr-3 font-normal">占比</th>
                  <th className="py-1.5 pr-3 font-normal" title="状态内平均20日已实现波动（年化）">
                    波动率
                  </th>
                  <th className="py-1.5 pr-3 font-normal" title="状态日后20日标普平均收益">
                    前瞻20日
                  </th>
                  <th className="py-1.5 pr-3 font-normal">胜率</th>
                  <th className="py-1.5 font-normal" title="1/(1-自转移概率)，期望持续交易日">
                    持续期
                  </th>
                </tr>
              </thead>
              <tbody>
                {hmm.states.map((s) => (
                  <tr key={s.label} className="border-b border-line/50">
                    <td className="py-1.5 pr-3" style={{ color: HMM_STATE_COLOR[s.label] }}>
                      {s.label}
                    </td>
                    <td className="py-1.5 pr-3 font-mono">{s.days.toLocaleString()}</td>
                    <td className="py-1.5 pr-3 font-mono">{(s.share * 100).toFixed(0)}%</td>
                    <td className="py-1.5 pr-3 font-mono">{s.vol20.toFixed(1)}%</td>
                    <td
                      className={`py-1.5 pr-3 font-mono ${
                        (s.fwd20_mean ?? 0) >= 0 ? "text-danger" : "text-success"
                      }`}
                    >
                      {s.fwd20_mean === null ? "—" : `${s.fwd20_mean.toFixed(2)}%`}
                    </td>
                    <td className="py-1.5 pr-3 font-mono">
                      {s.fwd20_hit === null ? "—" : `${(s.fwd20_hit * 100).toFixed(0)}%`}
                    </td>
                    <td className="py-1.5 font-mono">{s.duration.toFixed(0)}天</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* 转移矩阵 */}
          {hmm.transition.length > 0 && (
            <div className="flex items-start gap-3 flex-wrap">
              <div>
                <div className="text-[10px] text-muted mb-1">状态转移矩阵 P(next | current)</div>
                <div className="inline-block">
                  {hmm.transition.map((row, i) => (
                    <div key={i} className="flex gap-0.5 mb-0.5">
                      {row.map((v, j) => (
                        <span
                          key={j}
                          title={`P(${hmm.states.find((s) => s.state === j)?.label ?? j} | ${
                            hmm.states.find((s) => s.state === i)?.label ?? i
                          }) = ${(v * 100).toFixed(1)}%`}
                          className="inline-block w-9 h-5 rounded-sm text-center leading-5 font-mono text-[9px]"
                          style={{
                            background: `rgba(96, 165, 250, ${v * 0.85})`,
                            color: v > 0.5 ? "#0b1220" : "#94a3b8",
                          }}
                        >
                          {(v * 100).toFixed(0)}
                        </span>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
              <p className="text-[11px] text-muted leading-relaxed max-w-md flex-1 min-w-[240px]">
                {hmm.note} 持续期=1/(1−自转移概率)。深蓝越深转移概率越高；
                状态间切换稀疏（对角占优）意味着状态有惯性、可跟踪。
              </p>
            </div>
          )}
        </div>
      )}

      {pca && (
        <div className="pt-3 border-t border-line space-y-2">
          <div className="flex items-baseline gap-3 flex-wrap">
            <h3 className="text-sm font-medium text-text">相关性吸收比（PCA 第一主因子）</h3>
            <span
              className="font-mono text-lg"
              style={{ color: pca.absorption > 0.5 ? "#f87171" : "#5eead4" }}
            >
              {(pca.absorption * 100).toFixed(0)}%
            </span>
            {pca.absorption_avg !== null && (
              <span className="text-[11px] text-muted">
                近三年均值 {(pca.absorption_avg * 100).toFixed(0)}% / 峰值{" "}
                {(pca.absorption_max ?? 0) * 100 > 0
                  ? `${((pca.absorption_max ?? 0) * 100).toFixed(0)}%`
                  : "—"}
              </span>
            )}
          </div>
          <p className="text-[11px] text-muted leading-relaxed">{pca.note}</p>
        </div>
      )}

      {ml.recession && <RecessionPanel rm={ml.recession} />}
    </section>
  );
}

/** walk-forward 衰退概率史：SVG 折线 + 衰退期红色阴影 + 0.3 预警线。 */
function RecessionProbChart({ history }: { history: ProbPoint[] }) {
  const W = 760;
  const H = 130;
  const PAD = 6;
  const n = history.length;
  if (n < 2) return null;
  const x = (i: number) => PAD + (i / (n - 1)) * (W - 2 * PAD);
  const y = (p: number) => H - PAD - p * (H - 2 * PAD);
  const pts = history.map((d, i) => `${x(i).toFixed(1)},${y(d.p).toFixed(1)}`).join(" ");
  // 连续 rec=1 的月份合并成衰退阴影带
  const bands: Array<[number, number]> = [];
  let bandStart = -1;
  history.forEach((d, i) => {
    if (d.rec === 1 && bandStart < 0) bandStart = i;
    if (d.rec !== 1 && bandStart >= 0) {
      bands.push([bandStart, i - 1]);
      bandStart = -1;
    }
  });
  if (bandStart >= 0) bands.push([bandStart, n - 1]);
  const last = history[n - 1];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: 130 }} preserveAspectRatio="none">
      {bands.map(([a, b], k) => (
        <rect
          key={k}
          x={x(a) - 0.5}
          y={PAD}
          width={Math.max(x(b) - x(a) + 1.5, 1)}
          height={H - 2 * PAD}
          fill="#f87171"
          opacity={0.1}
        />
      ))}
      {/* 网格线 50% */}
      <line x1={PAD} x2={W - PAD} y1={y(0.5)} y2={y(0.5)} stroke="#3b4252" strokeDasharray="2 4" strokeWidth={0.6} />
      {/* 0.3 预警线 */}
      <line x1={PAD} x2={W - PAD} y1={y(0.3)} y2={y(0.3)} stroke="#fbbf24" strokeDasharray="4 3" strokeWidth={0.8} opacity={0.7} />
      <polyline points={pts} fill="none" stroke="#93c5fd" strokeWidth={1.2} />
      <circle cx={x(n - 1)} cy={y(last.p)} r={2.4} fill={last.p > 0.3 ? "#f87171" : "#5eead4"} />
      <text x={W - PAD - 2} y={Math.max(y(last.p) - 5, 10)} textAnchor="end" fontSize={10} fill={last.p > 0.3 ? "#f87171" : "#5eead4"}>
        {(last.p * 100).toFixed(0)}%
      </text>
      <text x={PAD + 2} y={H - 1} fontSize={9} fill="#6b7280">
        {history[0].month}
      </text>
      <text x={W - PAD - 2} y={H - 1} textAnchor="end" fontSize={9} fill="#6b7280">
        {last.month}
      </text>
    </svg>
  );
}

function RecessionPanel({ rm }: { rm: RecessionOut }) {
  const maxAbs = Math.max(...rm.importances.map((r) => Math.abs(r.weight)), 0.001);
  const top = rm.importances.slice(0, 8);
  const probColor = rm.current_prob > 0.5 ? "#f87171" : rm.current_prob > 0.3 ? "#fbbf24" : "#5eead4";
  return (
    <div className="pt-3 border-t border-line space-y-3">
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">衰退概率（walk-forward 分类模型）</h3>
        <span className="font-mono text-lg" style={{ color: probColor }}>
          未来 12 个月：{(rm.current_prob * 100).toFixed(0)}%
        </span>
        <span className="text-[11px] text-muted">
          样本 {rm.start} → {rm.end}（{rm.n_obs} 月 / {rm.n_recessions} 段衰退） · 样本外 AUC
          逻辑 {rm.auc_logit.toFixed(2)} / 梯度提升 {rm.auc_gbm.toFixed(2)} · Brier{" "}
          {rm.brier.toFixed(2)}
        </span>
        {rm.sahm !== null && (
          <span
            className="text-[11px] font-mono"
            style={{ color: rm.sahm >= 0.5 ? "#f87171" : "#94a3b8" }}
          >
            Sahm {rm.sahm.toFixed(2)}（触发线 0.50）
          </span>
        )}
      </div>

      <RecessionProbChart history={rm.prob_history} />

      <div className="space-y-1">
        <p className="text-[11px] font-medium text-muted">特征重要性（标准化系数，正=推高衰退概率）</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1">
          {top.map((r) => (
            <div key={r.feature} className="flex items-center gap-2 text-[11px]">
              <span className="w-36 shrink-0 text-right text-muted truncate" title={r.label}>
                {r.label}
              </span>
              <div className="flex-1 h-3.5 relative rounded bg-black/20">
                <div
                  className="absolute top-0 bottom-0 rounded"
                  style={{
                    width: `${(Math.abs(r.weight) / maxAbs) * 50}%`,
                    left: r.weight >= 0 ? "50%" : undefined,
                    right: r.weight >= 0 ? undefined : "50%",
                    background: r.weight >= 0 ? "#f8717155" : "#5eead455",
                    borderRight: r.weight >= 0 ? "none" : undefined,
                  }}
                />
                <div className="absolute left-1/2 top-0 bottom-0 w-px bg-line" />
              </div>
              <span
                className="w-12 shrink-0 font-mono"
                style={{ color: r.weight >= 0 ? "#f87171" : "#5eead4" }}
              >
                {r.weight >= 0 ? "+" : ""}
                {r.weight.toFixed(2)}
              </span>
            </div>
          ))}
        </div>
      </div>
      <p className="text-[11px] text-muted leading-relaxed">{rm.note}</p>
    </div>
  );
}

/* ---------------------------------------------------------------------------
 * 研究仪表盘（v4–v6 因子检验成果落地）
 * ------------------------------------------------------------------------- */

/** 连续 rec=1 的月份合并成 [起, 止] 索引带（供 SVG 阴影）。 */
function recessionBands(history: ProbPoint[]): Array<[number, number]> {
  const bands: Array<[number, number]> = [];
  let bandStart = -1;
  history.forEach((d, i) => {
    if (d.rec === 1 && bandStart < 0) bandStart = i;
    if (d.rec !== 1 && bandStart >= 0) {
      bands.push([bandStart, i - 1]);
      bandStart = -1;
    }
  });
  if (bandStart >= 0) bands.push([bandStart, history.length - 1]);
  return bands;
}

function obsToNums(obs: ObservationPoint[] | undefined): number[] {
  return (obs ?? [])
    .map((o) => (o.value === null ? NaN : Number(o.value)))
    .filter((v) => isFinite(v));
}

/** v4-15.7：分析师调查衰退概率 vs 本平台 walk-forward 模型概率对照。 */
function SurveyVsModelCard({ history }: { history: ProbPoint[] }) {
  const survey = useIndicatorSeries("SURVEY_REC_PROB", { limit: 700 });
  const smap = new Map<string, number>();
  (survey.data?.observations ?? []).forEach((o) => {
    if (o.value !== null) smap.set(o.timestamp.slice(0, 7), Number(o.value));
  });

  const W = 760;
  const H = 140;
  const PAD = 6;
  const n = history.length;
  const x = (i: number) => PAD + (i / (n - 1)) * (W - 2 * PAD);
  const y = (p: number) => H - PAD - p * (H - 2 * PAD);
  const modelPts = history.map((d, i) => `${x(i).toFixed(1)},${y(d.p).toFixed(1)}`).join(" ");
  // 调查概率与模型月对齐（调查是季度/月度混合，缺月断开）
  const surveySegs: string[][] = [[]];
  history.forEach((d, i) => {
    const v = smap.get(d.month);
    if (v !== undefined && v >= 0 && v <= 1) {
      surveySegs[surveySegs.length - 1].push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    } else if (surveySegs[surveySegs.length - 1].length > 0) {
      surveySegs.push([]);
    }
  });
  const bands = recessionBands(history);
  const lastModel = history[n - 1];
  const lastSurveyObs = (survey.data?.observations ?? []).filter((o) => o.value !== null).slice(-1)[0];
  const lastSurvey = lastSurveyObs ? Number(lastSurveyObs.value) : null;
  const gap = lastSurvey !== null ? lastSurvey - lastModel.p : null;

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">衰退概率对照：分析师调查 vs 本平台模型</h3>
        {lastSurvey !== null && (
          <span className="font-mono text-lg" style={{ color: lastSurvey > 0.3 ? "#fbbf24" : "#94a3b8" }}>
            调查 {(lastSurvey * 100).toFixed(0)}%
          </span>
        )}
        <span className="font-mono text-lg" style={{ color: lastModel.p > 0.3 ? "#f87171" : "#5eead4" }}>
          模型 {(lastModel.p * 100).toFixed(0)}%
        </span>
        {gap !== null && Math.abs(gap) > 0.1 && (
          <span className="badge bg-warning/10 text-warning">
            背离 {(gap * 100).toFixed(0)}pp —— 共识更悲观（软数据领先、硬数据未确认）
          </span>
        )}
      </div>

      {n >= 2 && (
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: 140 }} preserveAspectRatio="none">
          {bands.map(([a, b], k) => (
            <rect
              key={k}
              x={x(a) - 0.5}
              y={PAD}
              width={Math.max(x(b) - x(a) + 1.5, 1)}
              height={H - 2 * PAD}
              fill="#f87171"
              opacity={0.1}
            />
          ))}
          <line x1={PAD} x2={W - PAD} y1={y(0.3)} y2={y(0.3)} stroke="#fbbf24" strokeDasharray="4 3" strokeWidth={0.8} opacity={0.7} />
          {surveySegs
            .filter((seg) => seg.length > 1)
            .map((seg, k) => (
              <polyline key={k} points={seg.join(" ")} fill="none" stroke="#fbbf24" strokeWidth={1.1} strokeDasharray="3 2" opacity={0.9} />
            ))}
          <polyline points={modelPts} fill="none" stroke="#93c5fd" strokeWidth={1.2} />
          <circle cx={x(n - 1)} cy={y(lastModel.p)} r={2.2} fill={lastModel.p > 0.3 ? "#f87171" : "#5eead4"} />
          <text x={PAD + 2} y={H - 1} fontSize={9} fill="#6b7280">
            {history[0].month}
          </text>
          <text x={W - PAD - 2} y={H - 1} textAnchor="end" fontSize={9} fill="#6b7280">
            {lastModel.month}
          </text>
        </svg>
      )}

      <div className="mt-1 flex gap-4 text-[11px] text-muted flex-wrap">
        <span>
          <span className="inline-block w-4 h-0.5 bg-[#93c5fd] align-middle mr-1" />
          模型（walk-forward）
        </span>
        <span>
          <span className="inline-block w-4 h-0.5 bg-[#fbbf24] align-middle mr-1" style={{ backgroundImage: "linear-gradient(90deg,#fbbf24 60%,transparent 40%)" }} />
          调查（专业共识）
        </span>
        <span>12 个月前瞻 AUC：调查 0.88 vs 模型 0.80/0.73</span>
      </div>
      <p className="mt-1 text-[11px] text-muted leading-relaxed">
        调查（SPF/WSJ 经济学家预期）胜在校准与共识，模型胜在月频更新与特征归因（曲线、Sahm、工业、信贷）。
        两者大幅背离时本身是信号：调查领先于软数据情绪，模型等硬数据确认。
      </p>
    </div>
  );
}

const CLI_DEFS = [
  { code: "CLI_US", label: "美国", color: "#5eead4" },
  { code: "CLI_CN", label: "中国", color: "#f87171" },
  { code: "CLI_JP", label: "日本", color: "#fbbf24" },
  { code: "CLI_DE", label: "德国", color: "#60a5fa" },
];

/** v4-15.1：OECD 综合领先指标（CLI）全球时钟，100 以下且下行=转空。 */
function GlobalClockCard() {
  const queries = CLI_DEFS.map((d) => ({
    def: d,
    nums: obsToNums(useIndicatorSeries(d.code, { start: "2008-01-01" }).data?.observations),
  }));
  const us = queries[0].nums;
  const W = 360;
  const H = 150;
  const PAD = 6;
  const all = queries.flatMap((q) => q.nums);
  if (all.length < 4) {
    return <div className="text-xs text-muted py-8 text-center">CLI 数据加载中…</div>;
  }
  const lo = Math.min(...all);
  const hi = Math.max(...all);
  const n = us.length;
  const x = (i: number) => PAD + (i / (n - 1)) * (W - 2 * PAD);
  const y = (v: number) => PAD + (H - 2 * PAD) - ((v - lo) / (hi - lo || 1)) * (H - 2 * PAD);

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">全球时钟：OECD 综合领先指标（CLI）</h3>
        <span className="text-[11px] text-muted">2008→今 · 基准线 100</span>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" style={{ height: 150 }} preserveAspectRatio="none">
        <line x1={PAD} x2={W - PAD} y1={y(100)} y2={y(100)} stroke="#3b4252" strokeDasharray="3 4" strokeWidth={0.8} />
        {queries.map(({ def, nums }) => {
          // 各国按月对齐美国横轴：等频月度序列，取与美国的公共长度映射
          const m = Math.min(nums.length, n);
          const off = n - m;
          const pts = nums
            .slice(-m)
            .map((v, i) => `${x(off + i).toFixed(1)},${y(v).toFixed(1)}`)
            .join(" ");
          return <polyline key={def.code} points={pts} fill="none" stroke={def.color} strokeWidth={1.1} opacity={0.9} />;
        })}
      </svg>
      <div className="grid grid-cols-2 gap-1.5 mt-1">
        {queries.map(({ def, nums }) => {
          const last = nums[nums.length - 1];
          const mom3 = nums.length > 3 ? last - nums[nums.length - 4] : 0;
          const bearish = last < 100 && mom3 < 0;
          const style = bearish
            ? "text-danger"
            : last < 100
              ? "text-warning"
              : "text-accent";
          return (
            <div key={def.code} className="flex items-baseline gap-2 text-[11px]">
              <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: def.color }} />
              <span className="text-muted w-8 shrink-0">{def.label}</span>
              <span className={`font-mono ${style}`}>{last.toFixed(1)}</span>
              <span className={mom3 < 0 ? "text-danger" : "text-accent"}>
                3m {mom3 >= 0 ? "▲" : "▼"} {Math.abs(mom3).toFixed(2)}
              </span>
              {bearish && <span className="badge bg-danger/10 text-danger !py-0">转空</span>}
            </div>
          );
        })}
      </div>
      <p className="mt-1.5 text-[11px] text-muted leading-relaxed">
        规则（1955+，n=218）：CLI&lt;100 且 3 个月动量为负 → 未来 12 个月衰退概率 54%（其他月份 15%）。
        中国 CLI 转空 → 6 个月后 PPI 承压（转空期均值 −0.32% vs 其他 +1.44%）。
        四国同步转空 {queries.filter(({ nums }) => {
          const last = nums[nums.length - 1];
          return last < 100 && last - (nums.length > 3 ? nums[nums.length - 4] : last) < 0;
        }).length}/4——历史上四国同空 → 美国 12 月衰退 66%（v14 全球同步族）。
      </p>
    </div>
  );
}

function GaugeCard({
  title,
  subtitle,
  values,
  current,
  fmt,
  status,
  note,
  color,
}: {
  title: string;
  subtitle?: string;
  values: number[];
  current: number | null;
  fmt: (v: number) => string;
  status: { label: string; tone: "danger" | "warn" | "ok" };
  note: string;
  color: string;
}) {
  const register = useContext(GaugeRegistryCtx);
  const regKey = useId();
  const loading = status.label === "加载中";
  useEffect(() => {
    register?.(regKey, status.tone, loading);
  }, [register, regKey, status.tone, loading]);
  const toneCls =
    status.tone === "danger"
      ? "bg-danger/10 text-danger"
      : status.tone === "warn"
        ? "bg-warning/10 text-warning"
        : "bg-accent/10 text-accent";
  return (
    <div className="rounded-lg border border-border bg-bg/40 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] text-muted">
          {title}
          {subtitle && <span className="ml-1 text-muted/70">· {subtitle}</span>}
        </span>
        <span className={cn("badge !py-0 text-[10px] shrink-0", toneCls)}>{status.label}</span>
      </div>
      <div className="flex items-end justify-between gap-2 mt-1">
        <span className="font-mono text-xl leading-none" style={{ color }}>
          {current === null ? "—" : fmt(current)}
        </span>
        <MiniSpark values={values} width={150} height={34} color={color} />
      </div>
      <p className="mt-1.5 text-[10px] text-muted leading-snug">{note}</p>
    </div>
  );
}

// ---- 研究仪表盘：可折叠分组 + 卡片状态登记（分组头汇总 危险/警戒/加载 计数） ----
type GaugeTone = "danger" | "warn" | "ok";
type GaugeRegister = (key: string, tone: GaugeTone, loading: boolean) => void;
const GaugeRegistryCtx = createContext<GaugeRegister | null>(null);

const GAUGE_OPEN_KEY = "marco_gauge_groups_open";
const GAUGE_GROUPS: { id: string; title: string }[] = [
  { id: "gauge-us", title: "美股" },
  { id: "gauge-cn", title: "A 股" },
  { id: "gauge-bond", title: "债与曲线" },
  { id: "gauge-fx", title: "汇率与美元" },
  { id: "gauge-cmd", title: "商品" },
  { id: "gauge-gold", title: "黄金" },
  { id: "gauge-intl", title: "跨境与国际" },
  { id: "gauge-synth", title: "合成仪表" },
];

type GaugeGroupsState = {
  open: Record<string, boolean>;
  defaultId: string;
  toggle: (id: string) => void;
  setAll: (v: boolean) => void;
  jumpTo: (id: string) => void;
};
const GaugeGroupsCtx = createContext<GaugeGroupsState | null>(null);

function GaugeGroupsProvider({ defaultId, children }: { defaultId: string; children: ReactNode }) {
  const [open, setOpen] = useState<Record<string, boolean>>(() => {
    try {
      const raw = localStorage.getItem(GAUGE_OPEN_KEY);
      if (raw) return { ...(JSON.parse(raw) as Record<string, boolean>) };
    } catch {
      /* ignore */
    }
    return {};
  });
  const persist = (m: Record<string, boolean>) => {
    try {
      localStorage.setItem(GAUGE_OPEN_KEY, JSON.stringify(m));
    } catch {
      /* ignore */
    }
  };
  const toggle = useCallback(
    (id: string) =>
      setOpen((p) => {
        const n = { ...p, [id]: !(p[id] ?? id === defaultId) };
        persist(n);
        return n;
      }),
    [defaultId],
  );
  const setAll = useCallback(
    (v: boolean) => {
      const n: Record<string, boolean> = {};
      GAUGE_GROUPS.forEach((g) => (n[g.id] = v));
      setOpen(n);
      persist(n);
    },
    [],
  );
  const jumpTo = useCallback((id: string) => {
    setOpen((p) => {
      const n = { ...p, [id]: true };
      persist(n);
      return n;
    });
    requestAnimationFrame(() =>
      document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }),
    );
  }, []);
  return (
    <GaugeGroupsCtx.Provider value={{ open, defaultId, toggle, setAll, jumpTo }}>
      {children}
    </GaugeGroupsCtx.Provider>
  );
}

function GaugeGroup({ id, title, truth, children }: { id: string; title: string; truth: string; children: ReactNode }) {
  const g = useContext(GaugeGroupsCtx);
  const [tones, setTones] = useState<Record<string, { tone: GaugeTone; loading: boolean }>>({});
  const register = useCallback<GaugeRegister>((key, tone, loading) => {
    setTones((p) => {
      const prev = p[key];
      if (prev && prev.tone === tone && prev.loading === loading) return p;
      return { ...p, [key]: { tone, loading } };
    });
  }, []);
  const counts = useMemo(() => {
    let danger = 0;
    let warn = 0;
    let loading = 0;
    let total = 0;
    for (const v of Object.values(tones)) {
      total += 1;
      if (v.loading) loading += 1;
      else if (v.tone === "danger") danger += 1;
      else if (v.tone === "warn") warn += 1;
    }
    return { danger, warn, loading, total };
  }, [tones]);
  const open = g ? (g.open[id] ?? id === g.defaultId) : true;
  return (
    <section id={id} className="card p-4 scroll-mt-4">
      <button
        type="button"
        onClick={() => g?.toggle(id)}
        aria-expanded={open}
        className="w-full flex items-start justify-between gap-4 text-left cursor-pointer"
      >
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-base font-medium text-text">{title}</span>
            {counts.total > 0 && <span className="badge bg-bg text-muted">{counts.total} 张</span>}
            {counts.danger > 0 && <span className="badge bg-danger/10 text-danger">危险 {counts.danger}</span>}
            {counts.warn > 0 && <span className="badge bg-warning/10 text-warning">警戒 {counts.warn}</span>}
            {counts.loading > 0 && <span className="badge bg-bg text-muted">加载 {counts.loading}</span>}
          </div>
          <div className="mt-1 text-xs text-muted leading-relaxed">{truth}</div>
        </div>
        <span className="shrink-0 text-xs text-muted mt-1">{open ? "收起 ▲" : "展开 ▼"}</span>
      </button>
      <div className={cn("mt-3", !open && "hidden")}>
        <GaugeRegistryCtx.Provider value={register}>{children}</GaugeRegistryCtx.Provider>
      </div>
    </section>
  );
}

function GaugeSub({ title, slots, children }: { title: string; slots?: ReactNode; children: ReactNode }) {
  return (
    <div className="mt-3 first:mt-0">
      <h4 className="mb-2 text-[11px] uppercase tracking-[0.15em] text-muted">{title}</h4>
      {slots && <div className="mb-2 space-y-2">{slots}</div>}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">{children}</div>
    </div>
  );
}

const GLOSSARY: [string, string][] = [
  ["CLI", "OECD 综合领先指标（100 以下 = 低于趋势）"],
  ["CFNAI", "芝加哥联储全国活动指数（85 指标加权；MA3 <−0.7 = 衰退线）"],
  ["NFCI / ANFCI", "芝加哥联储金融条件指数（负 = 偏松）；ANFCI 为剔除权重版"],
  ["SLOOS", "美联储高级信贷员调查（银行净收紧比例）"],
  ["EPU", "经济政策不确定性指数（Baker-Bloom-Davis）"],
  ["ERP", "股权风险溢价 = 盈利收益率 − 10 年国债收益率"],
  ["Shibor", "上海银行间同业拆借利率"],
  ["SOFR / IORB", "担保隔夜融资利率 / 央行准备金利率；两者利差 = 回购市场抢钱仪表"],
  ["OAS", "债券期权调整利差（高收益债利差）"],
  ["Baa / Aaa", "穆迪公司债评级（Baa−Aaa = 质量利差）"],
  ["VIX", "标普 500 期权隐含 30 天波动率（恐慌指数）"],
  ["RV20", "20 日已实现波动率"],
  ["V/U", "职位空缺 ÷ 失业人数（贝弗里奇曲线位置）"],
  ["quits", "离职率（敢辞 = 劳动市场热）"],
  ["LFPR", "劳动参与率"],
  ["ICSA", "初请失业金人数"],
  ["AHE / ULC", "平均时薪 / 单位劳动成本（工资 ÷ 生产率）"],
  ["TIPS", "通胀保值债券；其与名义债之差 = 盈亏平衡通胀预期"],
  ["RRP / WALCL / TGA", "逆回购余额 / 美联储总资产 / 财政部一般账户（净流动性三件套）"],
  ["HICP", "欧元区调和消费者物价指数"],
  ["NEER", "名义有效汇率指数"],
  ["GSR", "金银比（黄金价 ÷ 白银价）"],
  ["MV", "货币量 × 流通速度 = 名义支出"],
  ["r − g", "实际利率 − 名义增长率（债务滚雪球条件）"],
  ["COMEX", "纽约商品交易所（「纽约金」）"],
  ["IF", "沪深300 股指期货"],
  ["BDI", "波罗的海干散货指数（航运运价）"],
  ["ρ", "相关系数；「分位」= 当前值在历史序列中的百分位"],
  ["n / 半样本", "样本数；把样本切前后两半分别检验是否同向"],
];

function Glossary() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="badge bg-bg text-muted hover:text-accent cursor-pointer"
        onClick={() => setOpen((o) => !o)}
      >
        术语表 {open ? "▲" : "▼"}
      </button>
      {open && (
        <div className="card p-4 mt-2 grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-x-6 gap-y-1.5 text-xs">
          {GLOSSARY.map(([k, v]) => (
            <div key={k} className="flex gap-2">
              <span className="font-mono text-muted shrink-0">{k}</span>
              <span className="text-text">{v}</span>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

function GaugeNav() {
  const g = useContext(GaugeGroupsCtx);
  return (
    <div className="flex flex-wrap items-center gap-2 px-1">
      {GAUGE_GROUPS.map((x) => (
        <button
          key={x.id}
          type="button"
          onClick={() => g?.jumpTo(x.id)}
          className="badge bg-bg text-muted hover:text-accent cursor-pointer"
        >
          {x.title}
        </button>
      ))}
      <span className="mx-1 h-4 w-px bg-border" />
      <button type="button" className="badge bg-bg text-muted hover:text-accent cursor-pointer" onClick={() => g?.setAll(true)}>
        全部展开
      </button>
      <button type="button" className="badge bg-bg text-muted hover:text-accent cursor-pointer" onClick={() => g?.setAll(false)}>
        全部收起
      </button>
      <Glossary />
    </div>
  );
}

function pctOf(values: number[], v: number): number {
  if (!values.length) return 0;
  return (values.filter((x) => x <= v).length / values.length) * 100;
}

/** v5-15.9/v6-15.10：美元回购利差 + 中国资金面（SHIBOR）压力仪表。 */
function FundingPressureCard() {
  const iorb = obsToNums(useIndicatorSeries("SOFR_IORB_SPREAD", { start: "2021-07-01" }).data?.observations);
  const ioer = obsToNums(useIndicatorSeries("SOFR_IOER_SPREAD", {}).data?.observations);
  const sh1 = obsToNums(useIndicatorSeries("CN_SHIBOR_1W", { start: "2020-01-01" }).data?.observations);
  const sh3 = obsToNums(useIndicatorSeries("CN_SHIBOR_3M", { start: "2020-01-01" }).data?.observations);

  const iorbLast = iorb.length ? iorb[iorb.length - 1] : null;
  const ioerPeak = ioer.length ? Math.max(...ioer) : null;
  const sh1Last = sh1.length ? sh1[sh1.length - 1] : null;
  const sh3Last = sh3.length ? sh3[sh3.length - 1] : null;
  const sh3Pct = sh3Last !== null ? pctOf(sh3, sh3Last) : 0;
  const sh1Pct = sh1Last !== null ? pctOf(sh1, sh1Last) : 0;

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">货币市场压力（美国回购利差 / 中国银行间利率）</h3>
        <span className="text-[11px] text-muted">
          SOFR−准备金利息（美元回购） · SHIBOR（中国资金面） —— 危机专用，平时贴近零
        </span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-2">
        <GaugeCard
          title="美国回购利差（SOFR−IORB，2021-07 起）"
          values={iorb}
          current={iorbLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}pp`}
          status={
            iorbLast === null
              ? { label: "加载中", tone: "warn" }
              : iorbLast > 0.3
                ? { label: "回购抢钱", tone: "danger" }
                : iorbLast > 0.1
                  ? { label: "偏紧", tone: "warn" }
                  : { label: "平稳", tone: "ok" }
          }
          note="持续 >+10bp = 准备金稀缺信号；SVB 信用危机时反而为负（−0.03pp），不误报。"
          color={iorbLast !== null && iorbLast > 0.1 ? "#f87171" : "#5eead4"}
        />
        <GaugeCard
          title="美国回购利差（SOFR−IOER，2018-04 至 2021-07 段）"
          values={ioer}
          current={ioerPeak}
          fmt={(v) => `峰 +${v.toFixed(2)}pp`}
          status={{ label: "历史段", tone: "warn" }}
          note="2019-09 回购危机利差飙至 +3.15pp（QE 缩表过头）；本段已由 IORB 接续。"
          color="#fbbf24"
        />
        <GaugeCard
          title="中国银行间拆借利率 1 周（Shibor）"
          values={sh1}
          current={sh1Last}
          fmt={(v) => `${v.toFixed(2)}%`}
          status={
            sh1Last === null
              ? { label: "加载中", tone: "warn" }
              : sh1Pct > 90
                ? { label: "偏紧", tone: "warn" }
                : sh1Pct < 10
                  ? { label: "极松", tone: "ok" }
                  : { label: "中性", tone: "ok" }
          }
          note={`2020+ 窗口内 ${sh1Pct.toFixed(0)} 分位；历史极值 11.0%（2013-06 钱荒）。`}
          color={sh1Pct > 90 ? "#f87171" : "#5eead4"}
        />
        <GaugeCard
          title="中国银行间拆借利率 3 个月（Shibor）"
          values={sh3}
          current={sh3Last}
          fmt={(v) => `${v.toFixed(2)}%`}
          status={
            sh3Last === null
              ? { label: "加载中", tone: "warn" }
              : sh3Pct > 90
                ? { label: "偏紧", tone: "warn" }
                : sh3Pct < 10
                  ? { label: "极松", tone: "ok" }
                  : { label: "中性", tone: "ok" }
          }
          note={`2020+ 窗口内 ${sh3Pct.toFixed(0)} 分位 —— 央行维持极宽松，资金面无压力。`}
          color={sh3Pct > 90 ? "#f87171" : "#5eead4"}
        />
      </div>
      <p className="mt-2 text-[11px] text-muted leading-relaxed">
        用法：这两个仪表平时没有信息量（贴零/低位），只在流动性事件瞬间飙升 —— 监控意义是"突然报警"而非趋势跟踪。
      </p>
    </div>
  );
}

/** v7/v8 风险定价与调查族仪表。 */
function CreditSurveyCard() {
  const qs = obsToNums(useIndicatorSeries("QUALITY_SPREAD", { limit: 720 }).data?.observations);
  const sloos = obsToNums(useIndicatorSeries("SLOOS", { limit: 40 }).data?.observations);
  const ism = obsToNums(useIndicatorSeries("US_ISM_PMI", { limit: 240 }).data?.observations);
  const hy = obsToNums(useIndicatorSeries("HY_OAS", {}).data?.observations);

  const qsLast = qs.length ? qs[qs.length - 1] : null;
  const sloosLast = sloos.length ? sloos[sloos.length - 1] : null;
  const ismLast = ism.length ? ism[ism.length - 1] : null;
  const hyLast = hy.length ? hy[hy.length - 1] : null;
  const hyPct = hyLast !== null ? pctOf(hy, hyLast) : 0;

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">美国信用与调查仪表</h3>
        <span className="text-[11px] text-muted">
          质量利差（1953+）· SLOOS（1990+）· ISM（1970+，源停更 2025-09）· HY OAS（3 年窗口）
        </span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-2">
        <GaugeCard
          title="公司债质量利差（Baa 级 − Aaa 级）"
          values={qs}
          current={qsLast}
          fmt={(v) => `${v.toFixed(2)}pp`}
          status={
            qsLast === null
              ? { label: "加载中", tone: "warn" }
              : qsLast > 0.55
                ? { label: "结构崩", tone: "danger" }
                : { label: "平静", tone: "ok" }
          }
          note=">0.55pp → 12 月衰退 28% vs 7%；BAA 高但质量利差低 = 衰退率 0%（v7 结构差胜水平值）。"
          color={qsLast !== null && qsLast > 0.55 ? "#f87171" : "#5eead4"}
        />
        <GaugeCard
          title="银行信贷标准净紧缩（SLOOS 调查，季度）"
          values={sloos}
          current={sloosLast}
          fmt={(v) => `${v.toFixed(0)}%`}
          status={
            sloosLast === null
              ? { label: "加载中", tone: "warn" }
              : sloosLast > 50
                ? { label: "骤紧", tone: "danger" }
                : sloosLast > 30
                  ? { label: "偏紧", tone: "warn" }
                  : { label: "宽松", tone: "ok" }
          }
          note=">30% → 4 季内衰退 48%、>50% → 73%（2020 外生冲击例外）；信贷渠道传导工业 −0.4% vs +2.0%。"
          color={sloosLast !== null && sloosLast > 30 ? "#f87171" : "#5eead4"}
        />
        <GaugeCard
          title="美国制造业 PMI（ISM，月）"
          values={ism}
          current={ismLast}
          fmt={(v) => v.toFixed(1)}
          status={
            ismLast === null
              ? { label: "加载中", tone: "warn" }
              : ismLast < 45
                ? { label: "深度收缩", tone: "danger" }
                : ismLast < 50
                  ? { label: "收缩", tone: "warn" }
                  : { label: "扩张", tone: "ok" }
          }
          note="<45 → 12 月衰退 67%（状态概率器非定时器，2008 前不触发）。东财通道 2025-09 后停更。"
          color={ismLast !== null && ismLast < 45 ? "#f87171" : ismLast !== null && ismLast < 50 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="高收益债利差（OAS，3 年窗口）"
          values={hy}
          current={hyLast}
          fmt={(v) => `${v.toFixed(2)}%`}
          status={
            hyLast === null
              ? { label: "加载中", tone: "warn" }
              : hyLast > 6
                ? { label: "危机区", tone: "danger" }
                : hyPct > 90
                  ? { label: "偏贵", tone: "warn" }
                  : { label: "中性", tone: "ok" }
          }
          note={`FRED 的 ICE OAS 历史被截为 2023-11 起；窗口内 ${hyPct.toFixed(0)} 分位（z≈+1.4），绝对水平远离 >6% 危机区。`}
          color={hyLast !== null && hyLast > 6 ? "#f87171" : "#fbbf24"}
        />
      </div>
      <p className="mt-2 text-[11px] text-muted leading-relaxed">
        三条互补的"风险价格"：结构差看信用市场如何给脆弱借款人定价，SLOOS 看银行愿不愿放贷，ISM 看采购经理的景气调查——
        同时安静才是真的安静。
      </p>
    </div>
  );
}


/** v9–v12 成本冲击与家庭压力仪表。 */
function CostShockCard() {
  const ppi = obsToNums(useIndicatorSeries("PPI", { limit: 720 }).data?.observations);
  const cpi = obsToNums(useIndicatorSeries("CPIAUCSL", { limit: 720 }).data?.observations);
  const mich = obsToNums(useIndicatorSeries("MICH_INFL_1Y", { limit: 360 }).data?.observations);
  const ahe = obsToNums(useIndicatorSeries("AHE", { limit: 720 }).data?.observations);

  // 月度同比序列（需 ≥13 点）；两序列按尾部对齐做差
  const yoy = (v: number[]): number[] =>
    v.length >= 13 ? v.slice(12).map((x, i) => (x / v[i] - 1) * 100) : [];
  const diffTail = (a: number[], b: number[]): number[] => {
    const n = Math.min(a.length, b.length);
    return n ? a.slice(-n).map((x, i) => x - b.slice(-n)[i]) : [];
  };
  const ppiYoy = yoy(ppi);
  const cpiYoy = yoy(cpi);
  const aheYoy = yoy(ahe);
  const scissors = diffTail(ppiYoy, cpiYoy);
  const realWage = diffTail(aheYoy, cpiYoy);

  const ppiLast = ppiYoy.length ? ppiYoy[ppiYoy.length - 1] : null;
  const scLast = scissors.length ? scissors[scissors.length - 1] : null;
  const michLast = mich.length ? mich[mich.length - 1] : null;
  const rwLast = realWage.length ? realWage[realWage.length - 1] : null;

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">美国成本与家庭压力仪表</h3>
        <span className="text-[11px] text-muted">
          PPI 同比（1913+）· 剪刀差 PPI−CPI · 密歇根 1 年预期（1978+）· 实际时薪（1964+）
        </span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-2">
        <GaugeCard
          title="美国 PPI 同比"
          values={ppiYoy}
          current={ppiLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
          status={
            ppiLast === null
              ? { label: "加载中", tone: "warn" }
              : ppiLast > 5
                ? { label: "上游冲击", tone: "danger" }
                : ppiLast < -2
                  ? { label: "工业通缩", tone: "warn" }
                  : { label: "中性", tone: "ok" }
          }
          note=">5% → 12 个月后核心 CPI 5.6% vs 3.0%（上游传导）；<-2% 工业通缩 → 衰退 48% vs 32%。"
          color={ppiLast !== null && ppiLast > 5 ? "#f87171" : ppiLast !== null && ppiLast < -2 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="美国 PPI−CPI 剪刀差"
          values={scissors}
          current={scLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}pp`}
          status={
            scLast === null
              ? { label: "加载中", tone: "warn" }
              : scLast > 2
                ? { label: "挤压中游", tone: "warn" }
                : { label: "正常", tone: "ok" }
          }
          note=">2pp → 此后 4 季企业利润 +6.2% vs +8.3%（上游涨价吃中游毛利）；当前处于历史极端挤压带。"
          color={scLast !== null && scLast > 2 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="密歇根 1 年通胀预期"
          values={mich}
          current={michLast}
          fmt={(v) => `${v.toFixed(1)}%`}
          status={
            michLast === null
              ? { label: "加载中", tone: "warn" }
              : michLast > 4.5
                ? { label: "脱锚预警", tone: "danger" }
                : michLast > 3.5
                  ? { label: "偏高", tone: "warn" }
                  : { label: "锚定", tone: "ok" }
          }
          note=">4.5% → 此后 12 月 CPI 8.1% vs 2.7%、联储被迫加息 +0.6pp、衰退 53% vs 15%（最强预期规则）。"
          color={michLast !== null && michLast > 4.5 ? "#f87171" : michLast !== null && michLast > 3.5 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="美国实际时薪同比"
          values={realWage}
          current={rwLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
          status={
            rwLast === null
              ? { label: "加载中", tone: "warn" }
              : rwLast < 0
                ? { label: "购买力侵蚀", tone: "warn" }
                : { label: "改善", tone: "ok" }
          }
          note="<0 → 此后 12 月实际零售减半（+1.2% vs +2.4%）；与卡拖欠、房贷冲击同向的家庭端 K 型承压。"
          color={rwLast !== null && rwLast < 0 ? "#fbbf24" : "#5eead4"}
        />
      </div>
      <p className="mt-2 text-[11px] text-muted leading-relaxed">
        滞胀 Lite 检查器：上游 PPI 与通胀预期（价格端）和实际时薪（购买力端）同向恶化时，
        出现"成本推动型衰退"的尾部风险——通胀先恶化、购买力先崩、衰退后至。
      </p>
    </div>
  );
}


/** v13/v15 研究成果：中国货币活化（M1/剪刀差/CLI）+ 美国财富侧唯一有效规则（净资产缩水）。 */
function CNActivationCard({ modelHistory }: { modelHistory: ProbPoint[] }) {
  // v22：剪刀差按月对齐——M1/M2 数据端点不同步（M2 停更早），尾部对齐会把相隔
  // 数月的值相减。这里按 "YYYY-MM" 键对齐后再作差。
  const m1Obs = useIndicatorSeries("CN_M1_YOY", { limit: 240 }).data?.observations;
  const m2Obs = useIndicatorSeries("CN_M2_YOY", { limit: 240 }).data?.observations;
  const m1Map = new Map<string, number>();
  (m1Obs ?? []).forEach((o) => {
    if (o.value !== null) m1Map.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const m2Map = new Map<string, number>();
  (m2Obs ?? []).forEach((o) => {
    if (o.value !== null) m2Map.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const scMonths = Array.from(m1Map.keys()).filter((k) => m2Map.has(k)).sort();
  const m1 = scMonths.map((k) => m1Map.get(k) as number);
  const scissors = scMonths.map((k) => (m1Map.get(k) as number) - (m2Map.get(k) as number));
  const cli = obsToNums(useIndicatorSeries("CLI_CN", { limit: 240 }).data?.observations);
  // HH_NET_WORTH 为季度序列：每个观测点即一季度，同比 = 4 步回看
  const nw = obsToNums(useIndicatorSeries("HH_NET_WORTH", { limit: 200 }).data?.observations);
  // v27：70 城房价同比（序列本身即 yoy%）与 M2 水平（1998+ 双源拼接）
  const hp = obsToNums(useIndicatorSeries("CN_HOUSE_PRICE_1C", { limit: 240 }).data?.observations);
  const m2 = scMonths.map((k) => m2Map.get(k) as number);
  // v28：PPI 动量（成本冲击反向规则）与出口动能（诚实否定）按月对齐；
  // 央行黄金储备月增量 = 金价确认器（v26「无免费源」结论翻案）
  const ppiObs = useIndicatorSeries("CN_PPI_YOY", { limit: 260 }).data?.observations;
  const ppiMap = new Map<string, number>();
  (ppiObs ?? []).forEach((o) => {
    if (o.value !== null) ppiMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const ppiMonths = Array.from(ppiMap.keys()).sort();
  const ppi = ppiMonths.map((k) => ppiMap.get(k) as number);
  const exObs = useIndicatorSeries("CN_EXPORTS_YOY_USD", { limit: 260 }).data?.observations;
  const exMap = new Map<string, number>();
  (exObs ?? []).forEach((o) => {
    if (o.value !== null) exMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const exMonths = Array.from(exMap.keys()).sort();
  const ex = exMonths.map((k) => exMap.get(k) as number);
  const gold = obsToNums(useIndicatorSeries("CN_GOLD_RESERVES", { limit: 24 }).data?.observations);
  // v29：CNBS 杠杆周期（季度，上游滞后约一年——按新鲜度纪律不设记分卡规则，仅画像）
  const hhLev = obsToNums(useIndicatorSeries("CN_LEVERAGE_HH", { limit: 20 }).data?.observations);
  const govLev = obsToNums(useIndicatorSeries("CN_LEVERAGE_GOV", { limit: 20 }).data?.observations);
  // v30：央行资产负债表（月度，新鲜）——乘数与主动投放
  const baseM = obsToNums(useIndicatorSeries("CN_PBOC_BASE_MONEY", { limit: 30 }).data?.observations);
  const m2Lv = obsToNums(useIndicatorSeries("CN_M2_LEVEL", { limit: 30 }).data?.observations);
  const odcLv = obsToNums(useIndicatorSeries("CN_PBOC_ODC_CLAIMS", { limit: 30 }).data?.observations);
  // v31：中美 10Y 利差（两日频序列末端对齐作差）
  const us10 = obsToNums(useIndicatorSeries("US_YIELD_10Y", { limit: 260 }).data?.observations);
  const cn10 = obsToNums(useIndicatorSeries("CN_YIELD_10Y", { limit: 260 }).data?.observations);
  // v33：银行间流动性体制（Shibor 3M 月末，日频取月内最后值）
  const shiborObs = useIndicatorSeries("CN_SHIBOR_3M", { limit: 40 }).data?.observations;
  const shiborMonthMap = new Map<string, number>();
  (shiborObs ?? []).forEach((o) => {
    if (o.value !== null) shiborMonthMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const shibor = Array.from(shiborMonthMap.keys()).sort().map((k) => shiborMonthMap.get(k) as number);
  const shiborLast = shibor.length ? shibor[shibor.length - 1] : null;
  // v34：股债性价比 ERP = 100/PE − 10Y（月度对齐，10Y 取月内最后值）
  const peMap = new Map<string, number>();
  (useIndicatorSeries("CN_SHCOMP_PE", { limit: 80 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) peMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const y10Obs = useIndicatorSeries("CN_YIELD_10Y", { limit: 5000 }).data?.observations;
  const y10Map = new Map<string, number>();
  (y10Obs ?? []).forEach((o) => {
    if (o.value !== null) y10Map.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  // v35：上证已实现波动率 RV20（日频自算：20 日滚动 std 年化%，取月末 → 滚动 60 月分位 + 6 月均线）
  const shcompObs = useIndicatorSeries("CN_SHCOMP", { limit: 1500 }).data?.observations;
  const shcompDaily = (shcompObs ?? [])
    .filter((o) => o.value !== null)
    .map((o) => ({ d: o.timestamp.slice(0, 10), v: Number(o.value) }));
  const rvMonthMap = new Map<string, number>();
  for (let i = 20; i < shcompDaily.length; i++) {
    const rets: number[] = [];
    for (let j = i - 19; j <= i; j++) {
      const prev = shcompDaily[j - 1].v;
      if (prev > 0) rets.push(shcompDaily[j].v / prev - 1);
    }
    if (rets.length < 19) continue;
    const mean = rets.reduce((a, b) => a + b, 0) / rets.length;
    const varr = rets.reduce((a, b) => a + (b - mean) ** 2, 0) / (rets.length - 1);
    rvMonthMap.set(shcompDaily[i].d.slice(0, 7), Math.sqrt(varr) * Math.sqrt(252) * 100);
  }
  const rvKeys = Array.from(rvMonthMap.keys()).sort();
  const rvArr = rvKeys.map((k) => rvMonthMap.get(k) as number);
  const rvLast = rvArr.length ? rvArr[rvArr.length - 1] : null;
  const rvMa6 = rvArr.length >= 6 ? rvArr.slice(-6).reduce((a, b) => a + b, 0) / 6 : null;
  const rvRising = rvLast !== null && rvMa6 !== null ? rvLast > rvMa6 : null;
  const rvPct =
    rvArr.length >= 61
      ? (() => {
          const past = rvArr.slice(-61, -1);
          return past.filter((x) => x < (rvLast as number)).length / past.length;
        })()
      : null;
  // v38：铜金比（IMF 月频全史 1992+，两序列月末对齐取比值 → 滚动 60 月分位）
  const cuMap = new Map<string, number>();
  (useIndicatorSeries("IMF_COPPER", { limit: 500 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) cuMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const auMap = new Map<string, number>();
  (useIndicatorSeries("IMF_GOLD", { limit: 500 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) auMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const cgMonths = Array.from(cuMap.keys()).filter((k) => auMap.has(k)).sort();
  const cgSeries = cgMonths.map((k) => (cuMap.get(k) as number) / (auMap.get(k) as number));
  const cgLast = cgSeries.length ? cgSeries[cgSeries.length - 1] : null;
  const cgPct =
    cgSeries.length >= 61
      ? (() => {
          const past = cgSeries.slice(-61, -1);
          return past.filter((x) => x < (cgLast as number)).length / past.length;
        })()
      : null;
  const cg12 = cgSeries.length >= 13 ? (cgSeries[cgSeries.length - 1] / cgSeries[cgSeries.length - 13] - 1) * 100 : null;
  // v39：人民币→A 股传导（USDCNY 月末 + 滚动分位；美元指数 12 月变化算特有成分，回归系数取自 battery）
  const fxMonthMap = new Map<string, number>();
  (useIndicatorSeries("USDCNY", { limit: 1600 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) fxMonthMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const fxKeys = Array.from(fxMonthMap.keys()).sort();
  const fxArr = fxKeys.map((k) => fxMonthMap.get(k) as number);
  const fxLast = fxArr.length ? fxArr[fxArr.length - 1] : null;
  const fxPct =
    fxArr.length >= 61
      ? (() => {
          const past = fxArr.slice(-61, -1);
          return past.filter((x) => x < (fxLast as number)).length / past.length;
        })()
      : null;
  const fx12 = fxArr.length >= 13 ? (fxArr[fxArr.length - 1] / fxArr[fxArr.length - 13] - 1) * 100 : null;
  const fx3 = fxArr.length >= 4 ? (fxArr[fxArr.length - 1] / fxArr[fxArr.length - 4] - 1) * 100 : null;
  const dxyMap = new Map<string, number>();
  (useIndicatorSeries("BROAD_DOLLAR", { limit: 1600 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) dxyMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const dxyArr = fxKeys
    .map((k) => dxyMap.get(k))
    .filter((v): v is number => v !== undefined);
  const dxy12 =
    dxyArr.length >= 13 && fx12 !== null
      ? (dxyArr[dxyArr.length - 1] / dxyArr[dxyArr.length - 13] - 1) * 100
      : null;
  // 特有成分 = 人民币 12 月变化 − (−0.011 + 0.36 × 美元 12 月变化)×100，回归系数取自 validate39
  const fxIdio = fx12 !== null && dxy12 !== null ? fx12 - (-1.1 + 0.36 * dxy12) : null;
  // v40：10Y 实际利率×金价（DFII10 月末 → 滚动 60 月分位；金价复用 auMap）
  const rrMap = new Map<string, number>();
  (useIndicatorSeries("DFII10", { limit: 1600 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) rrMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const rrKeys = Array.from(rrMap.keys()).sort();
  const rrArr = rrKeys.map((k) => rrMap.get(k) as number);
  const rrLast = rrArr.length ? rrArr[rrArr.length - 1] : null;
  const rrPct =
    rrArr.length >= 61
      ? (() => {
          const past = rrArr.slice(-61, -1);
          return past.filter((x) => x < (rrLast as number)).length / past.length;
        })()
      : null;
  const rr12 = rrArr.length >= 13 ? rrArr[rrArr.length - 1] - rrArr[rrArr.length - 13] : null;
  const auArr = rrKeys
    .map((k) => auMap.get(k))
    .filter((v): v is number => v !== undefined);
  const au12v = auArr.length >= 13 ? (auArr[auArr.length - 1] / auArr[auArr.length - 13] - 1) * 100 : null;
  // v42：量能体制（CN_SHCOMP_VOLUME 日频 → 月均日成交量 → 量比 = 月均 / 12 月均值 → 滚动 60 月分位 + 量价四象限）
  const volMonthAgg = new Map<string, [number, number]>(); // 月 → [sum, count]
  (useIndicatorSeries("CN_SHCOMP_VOLUME", { limit: 1700 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null && Number(o.value) > 0) {
      const k = o.timestamp.slice(0, 7);
      const agg = volMonthAgg.get(k) ?? [0, 0];
      agg[0] += Number(o.value);
      agg[1] += 1;
      volMonthAgg.set(k, agg);
    }
  });
  const volKeys = Array.from(volMonthAgg.keys())
    .filter((k) => (volMonthAgg.get(k) as [number, number])[1] >= 15)
    .sort();
  const volArr = volKeys.map((k) => {
    const [s, c] = volMonthAgg.get(k) as [number, number];
    return s / c;
  });
  const vrArr: number[] = [];
  volArr.forEach((v, i) => {
    if (i >= 12) {
      const base = volArr.slice(i - 12, i).reduce((a, b) => a + b, 0) / 12;
      if (base > 0) vrArr.push(v / base);
    }
  });
  const vrLast = vrArr.length ? vrArr[vrArr.length - 1] : null;
  const vrPct =
    vrArr.length >= 61
      ? (() => {
          const past = vrArr.slice(-61, -1);
          return past.filter((x) => x < (vrLast as number)).length / past.length;
        })()
      : null;
  // 价 12 月：用 shcompDaily 取各月末收盘（与 v35 同源）
  const shMonthMap = new Map<string, number>();
  shcompDaily.forEach((o) => shMonthMap.set(o.d.slice(0, 7), o.v));
  const shKeys = Array.from(shMonthMap.keys()).sort();
  const prc12 =
    shKeys.length >= 13
      ? ((shMonthMap.get(shKeys[shKeys.length - 1]) as number) /
          (shMonthMap.get(shKeys[shKeys.length - 13]) as number) -
          1) *
        100
      : null;
  // v43：两融杠杆（融资余额 + 维持担保比例，月频取月末 → 滚动 60 月分位）
  const mgMap = new Map<string, number>();
  (useIndicatorSeries("CN_MARGIN_BALANCE", { limit: 4000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) mgMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const mtMap = new Map<string, number>();
  (useIndicatorSeries("CN_MARGIN_MAINT", { limit: 4000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) mtMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const mtKeys = Array.from(mtMap.keys()).sort();
  const mtArr = mtKeys.map((k) => mtMap.get(k) as number);
  const mtLast = mtArr.length ? mtArr[mtArr.length - 1] : null;
  const mtPct =
    mtArr.length >= 61
      ? (() => {
          const past = mtArr.slice(-61, -1);
          return past.filter((x) => x < (mtLast as number)).length / past.length;
        })()
      : null;
  const mgKeys = Array.from(mgMap.keys()).sort();
  const mgArr = mgKeys.map((k) => mgMap.get(k) as number);
  const mgLast = mgArr.length ? mgArr[mgArr.length - 1] : null;
  const mg12 = mgArr.length >= 13 ? (mgArr[mgArr.length - 1] / mgArr[mgArr.length - 13] - 1) * 100 : null;
  const mgPeak = mgArr.length ? Math.max(...mgArr) : null;
  // v44：中国官方 PMI（月频 2008+，反向温度计：过热=风险、深收缩=刺激预期但 episode 驱动）
  const pmiMap = new Map<string, number>();
  (useIndicatorSeries("CN_PMI_MANUFACTURING", { limit: 400 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) pmiMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const npmiMap = new Map<string, number>();
  (useIndicatorSeries("CN_PMI_NON_MANUFACTURING", { limit: 400 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) npmiMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const pmiKeys = Array.from(pmiMap.keys()).sort();
  const pmiArr = pmiKeys.map((k) => pmiMap.get(k) as number);
  const pmiLast = pmiArr.length ? pmiArr[pmiArr.length - 1] : null;
  const npmiLast = npmiMap.size ? (npmiMap.get(Array.from(npmiMap.keys()).sort().slice(-1)[0]) as number) : null;
  const pmiMom3 = pmiArr.length >= 4 ? pmiArr[pmiArr.length - 1] - pmiArr[pmiArr.length - 4] : null;
  // v45：中国能源指数（周更 → 月频化 → 12 月变化滚动 60 月分位）
  const enMap = new Map<string, number>();
  (useIndicatorSeries("CN_ENERGY_INDEX", { limit: 4000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) enMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const enKeys = Array.from(enMap.keys()).sort();
  const enArr = enKeys.map((k) => enMap.get(k) as number);
  const enChgArr: number[] = [];
  enArr.forEach((v, i) => {
    if (i >= 12 && enArr[i - 12] > 0) enChgArr.push(v / enArr[i - 12] - 1);
  });
  const enChgLast = enChgArr.length ? enChgArr[enChgArr.length - 1] : null;
  const enPct =
    enChgArr.length >= 61
      ? (() => {
          const past = enChgArr.slice(-61, -1);
          return past.filter((x) => x < (enChgLast as number)).length / past.length;
        })()
      : null;
  // v46：螺纹钢主连（日频 → 月频化；12 月变化滚动 60 月分位；与能源 spread = 需求−成本）
  const rbMap = new Map<string, number>();
  (useIndicatorSeries("CN_REBAR_CLOSE", { limit: 4500 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) rbMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const rbKeys = Array.from(rbMap.keys()).sort();
  const rbArr = rbKeys.map((k) => rbMap.get(k) as number);
  const rbChgArr: number[] = [];
  rbArr.forEach((v, i) => {
    if (i >= 12 && rbArr[i - 12] > 0) rbChgArr.push(v / rbArr[i - 12] - 1);
  });
  const rbChgLast = rbChgArr.length ? rbChgArr[rbChgArr.length - 1] : null;
  const rbPct =
    rbChgArr.length >= 61
      ? (() => {
          const past = rbChgArr.slice(-61, -1);
          return past.filter((x) => x < (rbChgLast as number)).length / past.length;
        })()
      : null;
  const rbPeak = rbArr.length ? Math.max(...rbArr) : null;
  // spread：螺纹 12 月变化 − 能源 12 月变化（同月对齐）——需求相对成本的超额动量
  const enChgMap = new Map<string, number>();
  enArr.forEach((v, i) => {
    if (i >= 12 && enArr[i - 12] > 0) enChgMap.set(enKeys[i], v / enArr[i - 12] - 1);
  });
  const rbChgMap = new Map<string, number>();
  rbKeys.forEach((k, i) => {
    if (i >= 12 && rbArr[i - 12] > 0) rbChgMap.set(k, rbArr[i] / rbArr[i - 12] - 1);
  });
  const spArr: number[] = [];
  Array.from(rbChgMap.keys())
    .sort()
    .forEach((k) => {
      const enC = enChgMap.get(k);
      if (enC !== undefined) spArr.push((rbChgMap.get(k) as number) - enC);
    });
  const spLast = spArr.length ? spArr[spArr.length - 1] : null;
  const spPct =
    spArr.length >= 61
      ? (() => {
          const past = spArr.slice(-61, -1);
          return past.filter((x) => x < (spLast as number)).length / past.length;
        })()
      : null;
  // v47：IF 股指期货基差（双腿日频对齐 → 基差 → 250 日滚动分位；月均基差抹换月跳价）
  const ifObs = useIndicatorSeries("CN_IF_CLOSE", { limit: 2500 }).data?.observations ?? [];
  const csiObs = useIndicatorSeries("CN_CSI300", { limit: 2500 }).data?.observations ?? [];
  const csiDayMap = new Map<string, number>();
  csiObs.forEach((o) => {
    if (o.value !== null) csiDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const bArr: number[] = [];
  const bMonthAgg = new Map<string, number[]>();
  ifObs.forEach((o) => {
    if (o.value === null) return;
    const spot = csiDayMap.get(o.timestamp.slice(0, 10));
    if (spot !== undefined && spot > 0) {
      const b = Number(o.value) / spot - 1;
      bArr.push(b);
      const m = o.timestamp.slice(0, 7);
      const arr = bMonthAgg.get(m);
      if (arr) arr.push(b);
      else bMonthAgg.set(m, [b]);
    }
  });
  const bLast = bArr.length ? bArr[bArr.length - 1] : null;
  const bPct =
    bArr.length >= 251
      ? (() => {
          const past = bArr.slice(-251, -1);
          return past.filter((x) => x < (bLast as number)).length / past.length;
        })()
      : null;
  const bMonthKeys = Array.from(bMonthAgg.keys()).sort();
  const bMonthMeans = bMonthKeys.map((k) => {
    const a = bMonthAgg.get(k) as number[];
    return a.reduce((s, x) => s + x, 0) / a.length;
  });
  // v48：信用利差（AAA 中票 3Y − 国债 3Y，日频 → 月内日均 → 滚动 60 月分位）
  const csMonthAgg = new Map<string, number[]>();
  (useIndicatorSeries("CN_CREDIT_SPREAD", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value === null) return;
    const m = o.timestamp.slice(0, 7);
    const arr = csMonthAgg.get(m);
    if (arr) arr.push(Number(o.value));
    else csMonthAgg.set(m, [Number(o.value)]);
  });
  const csMonthKeys = Array.from(csMonthAgg.keys()).sort();
  const csArr = csMonthKeys.map((k) => {
    const a = csMonthAgg.get(k) as number[];
    return a.reduce((s, x) => s + x, 0) / a.length;
  });
  const csLast = csArr.length ? csArr[csArr.length - 1] : null;
  const csPct =
    csArr.length >= 61
      ? (() => {
          const past = csArr.slice(-61, -1);
          return past.filter((x) => x < (csLast as number)).length / past.length;
        })()
      : null;
  // v49：全球航运温度计（BDI/BCI 日频 → 月频化 → 12 月变化滚动 60 月分位 + BCI/BDI 结构比）
  const bdiMap = new Map<string, number>();
  (useIndicatorSeries("GL_BDI", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) bdiMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const bciMap = new Map<string, number>();
  (useIndicatorSeries("GL_BCI", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) bciMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const bdiKeys = Array.from(bdiMap.keys()).sort();
  const bdiArr = bdiKeys.map((k) => bdiMap.get(k) as number);
  const bdiChgArr: number[] = [];
  bdiArr.forEach((v, i) => {
    if (i >= 12 && bdiArr[i - 12] > 0) bdiChgArr.push(v / bdiArr[i - 12] - 1);
  });
  const bdiChgLast = bdiChgArr.length ? bdiChgArr[bdiChgArr.length - 1] : null;
  const bdiPct =
    bdiChgArr.length >= 61
      ? (() => {
          const past = bdiChgArr.slice(-61, -1);
          return past.filter((x) => x < (bdiChgLast as number)).length / past.length;
        })()
      : null;
  const bciLastVal = bciMap.size ? (bciMap.get(Array.from(bciMap.keys()).sort().slice(-1)[0]) as number) : null;
  const bdiRatio = bciLastVal !== null && bdiArr.length ? bciLastVal / bdiArr[bdiArr.length - 1] : null;
  // v50：人民币中间价压力（市场价 − 央行中间价，日度双腿对齐 → 仅工作日 → 月均 → 滚动 60 月分位）
  const fixDayMap = new Map<string, number>();
  (useIndicatorSeries("USDCNY", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) fixDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const spotDayMap = new Map<string, number>();
  (useIndicatorSeries("CN_USDCNY_SPOT", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) spotDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const fxpMonthAgg = new Map<string, number[]>();
  spotDayMap.forEach((sv, day) => {
    const fv = fixDayMap.get(day);
    const dow = new Date(day + "T00:00:00Z").getUTCDay();
    if (fv === undefined || fv <= 0 || dow === 0 || dow === 6) return; // 中间价仅工作日发布
    const spread = (sv / fv - 1) * 100;
    const m = day.slice(0, 7);
    const arr = fxpMonthAgg.get(m);
    if (arr) arr.push(spread);
    else fxpMonthAgg.set(m, [spread]);
  });
  const fxpKeys = Array.from(fxpMonthAgg.keys()).sort();
  const fxpArr = fxpKeys.map((k) => {
    const a = fxpMonthAgg.get(k) as number[];
    return a.reduce((s, x) => s + x, 0) / a.length;
  });
  const fxpLast = fxpArr.length ? fxpArr[fxpArr.length - 1] : null;
  const fxpPct =
    fxpArr.length >= 61
      ? (() => {
          const past = fxpArr.slice(-61, -1);
          return past.filter((x) => x < (fxpLast as number)).length / past.length;
        })()
      : null;
  // v51：沪金溢价（AU0 沪金 元/克 vs COMEX GC 美元/盎司 × USDCNY/31.1035，日度三腿 → 月均 → 滚动 60 月分位）
  const auDayMap = new Map<string, number>();
  (useIndicatorSeries("CN_GOLD_CLOSE", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) auDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const gcDayMap = new Map<string, number>();
  (useIndicatorSeries("GL_GOLD_COMEX", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) gcDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const gpMonthAgg = new Map<string, number[]>();
  auDayMap.forEach((av, day) => {
    const gv = gcDayMap.get(day);
    const fv = fixDayMap.get(day);
    if (gv === undefined || gv <= 0 || fv === undefined || fv <= 0) return;
    const prem = (av / ((gv * fv) / 31.1035) - 1) * 100;
    const m = day.slice(0, 7);
    const arr = gpMonthAgg.get(m);
    if (arr) arr.push(prem);
    else gpMonthAgg.set(m, [prem]);
  });
  const gpKeys = Array.from(gpMonthAgg.keys()).sort();
  const gpArr = gpKeys.map((k) => {
    const a = gpMonthAgg.get(k) as number[];
    return a.reduce((s, x) => s + x, 0) / a.length;
  });
  const gpLast = gpArr.length ? gpArr[gpArr.length - 1] : null;
  const gpPct =
    gpArr.length >= 61
      ? (() => {
          const past = gpArr.slice(-61, -1);
          return past.filter((x) => x < (gpLast as number)).length / past.length;
        })()
      : null;
  // v52：金银比（COMEX 金/银日度比 → 月均 → 滚动 60 月分位）——避险 vs 工业的相对定价
  const siDayMap = new Map<string, number>();
  (useIndicatorSeries("GL_SILVER_COMEX", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) siDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const gsrMonthAgg = new Map<string, number[]>();
  gcDayMap.forEach((gv, day) => {
    const sv = siDayMap.get(day);
    if (sv === undefined || sv <= 0) return;
    const ratio = gv / sv;
    const m = day.slice(0, 7);
    const arr = gsrMonthAgg.get(m);
    if (arr) arr.push(ratio);
    else gsrMonthAgg.set(m, [ratio]);
  });
  const gsrKeys = Array.from(gsrMonthAgg.keys()).sort();
  const gsrArr = gsrKeys.map((k) => {
    const a = gsrMonthAgg.get(k) as number[];
    return a.reduce((s, x) => s + x, 0) / a.length;
  });
  const gsrLast = gsrArr.length ? gsrArr[gsrArr.length - 1] : null;
  const gsrPct =
    gsrArr.length >= 61
      ? (() => {
          const past = gsrArr.slice(-61, -1);
          return past.filter((x) => x < (gsrLast as number)).length / past.length;
        })()
      : null;
  // v53：猪周期（周频成交均价 → 月均 → 滚动 60 月分位；成本线约 13 元/公斤）
  const hogMonthAgg = new Map<string, number[]>();
  (useIndicatorSeries("CN_HOG_SPOT", { limit: 700 }).data?.observations ?? []).forEach((o) => {
    if (o.value === null) return;
    const m = o.timestamp.slice(0, 7);
    const arr = hogMonthAgg.get(m);
    if (arr) arr.push(Number(o.value));
    else hogMonthAgg.set(m, [Number(o.value)]);
  });
  const hogKeys = Array.from(hogMonthAgg.keys()).sort();
  const hogArr = hogKeys.map((k) => {
    const a = hogMonthAgg.get(k) as number[];
    return a.reduce((s, x) => s + x, 0) / a.length;
  });
  const hogLast = hogArr.length ? hogArr[hogArr.length - 1] : null;
  const hogPct =
    hogArr.length >= 61
      ? (() => {
          const past = hogArr.slice(-61, -1);
          return past.filter((x) => x < (hogLast as number)).length / past.length;
        })()
      : null;
  const hogMin = hogArr.length ? Math.min(...hogArr) : null;
  // v54：PPI−CPI 剪刀差（上下游利润分配温度计：PPI 月 map 已有，补 CPI 腿按月对齐 → 滚动 60 月分位）
  const cpiObs = useIndicatorSeries("CN_CPI_YOY", { limit: 260 }).data?.observations;
  const cpiMap = new Map<string, number>();
  (cpiObs ?? []).forEach((o) => {
    if (o.value !== null) cpiMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const pscMonths = ppiMonths.filter((m) => cpiMap.has(m));
  const pscArr = pscMonths.map((m) => (ppiMap.get(m) as number) - (cpiMap.get(m) as number));
  const pscLast = pscArr.length ? pscArr[pscArr.length - 1] : null;
  const pscPct =
    pscArr.length >= 61
      ? (() => {
          const past = pscArr.slice(-61, -1);
          return past.filter((x) => x < (pscLast as number)).length / past.length;
        })()
      : null;
  const ppiL = ppi.length ? ppi[ppi.length - 1] : null;
  const cpiL = cpiMap.size ? (cpiMap.get(Array.from(cpiMap.keys()).sort().slice(-1)[0]) as number) : null;
  // v55：全社会用电量（克强指数成分的实体硬温度计：月度同比直读 + 滚动 60 月分位 + 二产腿画像）
  const eleMap = new Map<string, number>();
  (useIndicatorSeries("CN_ELECTRICITY_YOY", { limit: 260 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) eleMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const eleKeys = Array.from(eleMap.keys()).sort();
  const eleArr = eleKeys.map((k) => eleMap.get(k) as number);
  const eleLast = eleArr.length ? eleArr[eleArr.length - 1] : null;
  const elePct =
    eleArr.length >= 61
      ? (() => {
          const past = eleArr.slice(-61, -1);
          return past.filter((x) => x < (eleLast as number)).length / past.length;
        })()
      : null;
  const ele2Obs = useIndicatorSeries("CN_ELECTRICITY_SEC2_YOY", { limit: 260 }).data?.observations;
  const ele2Last =
    ele2Obs && ele2Obs.length && ele2Obs[ele2Obs.length - 1].value !== null
      ? Number(ele2Obs[ele2Obs.length - 1].value)
      : null;
  // v56：国债期货 T0（债市微观结构：价格月线 + 滚动 60 月分位 + 12 月动量 × 持仓 12 月增速四象限）
  const tfDayMap = new Map<string, number>();
  const tfOiDayMap = new Map<string, number>();
  useIndicatorSeries("CN_T_FUTURES_CLOSE", { limit: 5000 }).data?.observations?.forEach((o) => {
    if (o.value !== null) tfDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  useIndicatorSeries("CN_T_FUTURES_OI", { limit: 5000 }).data?.observations?.forEach((o) => {
    if (o.value !== null) tfOiDayMap.set(o.timestamp.slice(0, 10), Number(o.value));
  });
  const tfMonthAgg = new Map<string, number>();
  const tfOiMonthAgg = new Map<string, number>();
  tfDayMap.forEach((v, d) => {
    const m = d.slice(0, 7);
    tfMonthAgg.set(m, v); // 升序遍历，月末值覆盖
  });
  tfOiDayMap.forEach((v, d) => {
    const m = d.slice(0, 7);
    tfOiMonthAgg.set(m, v);
  });
  const tfKeys = Array.from(tfMonthAgg.keys()).sort();
  const tfArr = tfKeys.map((k) => tfMonthAgg.get(k) as number);
  const tfLast = tfArr.length ? tfArr[tfArr.length - 1] : null;
  const tfPct =
    tfArr.length >= 61
      ? (() => {
          const past = tfArr.slice(-61, -1);
          return past.filter((x) => x < (tfLast as number)).length / past.length;
        })()
      : null;
  const tf12 = tfArr.length >= 13 ? tfArr[tfArr.length - 1] / tfArr[tfArr.length - 13] - 1 : null;
  const oiKeys = Array.from(tfOiMonthAgg.keys()).sort();
  const oiArr = oiKeys.map((k) => tfOiMonthAgg.get(k) as number);
  const oi12 = oiArr.length >= 13 ? oiArr[oiArr.length - 1] / oiArr[oiArr.length - 13] - 1 : null;
  const cn10L = cn10.length ? cn10[cn10.length - 1] : null;
  // v57：猪粮比（养殖利润 = 猪价 ÷ 玉米价；发改委官方口径）+ 豆粕/玉米比价（蛋白 vs 能量）
  const cornMonthAgg = new Map<string, number>();
  const mealMonthAgg = new Map<string, number>();
  useIndicatorSeries("CN_CORN_CLOSE", { limit: 5000 }).data?.observations?.forEach((o) => {
    if (o.value !== null) cornMonthAgg.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  useIndicatorSeries("CN_SOYBMEAL_CLOSE", { limit: 5000 }).data?.observations?.forEach((o) => {
    if (o.value !== null) mealMonthAgg.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const pgKeys = hogKeys.filter((k) => cornMonthAgg.has(k));
  const pgArr = pgKeys.map((k) => {
    const a = hogMonthAgg.get(k) as number[];
    const h = a.reduce((s, x) => s + x, 0) / a.length;
    return h / ((cornMonthAgg.get(k) as number) / 1000);
  });
  const pgLast = pgArr.length ? pgArr[pgArr.length - 1] : null;
  const pgPct =
    pgArr.length >= 61
      ? (() => {
          const past = pgArr.slice(-61, -1);
          return past.filter((x) => x < (pgLast as number)).length / past.length;
        })()
      : null;
  const pgMin = pgArr.length ? Math.min(...pgArr) : null;
  const mealKeys = Array.from(mealMonthAgg.keys()).sort();
  const mealCornRatio = (() => {
    const arr: number[] = [];
    mealKeys.forEach((k) => {
      const c = cornMonthAgg.get(k);
      const m = mealMonthAgg.get(k);
      if (c && m) arr.push(m / c);
    });
    return arr;
  })();
  const mcrLast = mealCornRatio.length ? mealCornRatio[mealCornRatio.length - 1] : null;
  const mcrPct =
    mealCornRatio.length >= 61
      ? (() => {
          const past = mealCornRatio.slice(-61, -1);
          return past.filter((x) => x < (mcrLast as number)).length / past.length;
        })()
      : null;
  // v58：中国实际利率（10Y 月末 − CPI 同比，按月对齐 → 滚动 60 月分位）
  const crrY10Month = new Map<string, number>();
  (useIndicatorSeries("CN_YIELD_10Y", { limit: 1400 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) crrY10Month.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const crrMonths = Array.from(cpiMap.keys())
    .filter((k) => crrY10Month.has(k))
    .sort();
  const crrArr = crrMonths.map((k) => (crrY10Month.get(k) as number) - (cpiMap.get(k) as number));
  const crrLast = crrArr.length ? crrArr[crrArr.length - 1] : null;
  const crrPct =
    crrArr.length >= 61
      ? (() => {
          const past = crrArr.slice(-61, -1);
          return past.filter((x) => x < (crrLast as number)).length / past.length;
        })()
      : null;
  const crr12 = crrArr.length >= 13 ? crrArr[crrArr.length - 1] - crrArr[crrArr.length - 13] : null;
  // v59：大小盘轮动（CSI300 ÷ 创业板指，双腿月末对齐 → 滚动 60 月分位）
  const mxrCsiMonth = new Map<string, number>();
  (useIndicatorSeries("CN_CSI300", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) mxrCsiMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const mxrCxMonth = new Map<string, number>();
  (useIndicatorSeries("CN_CHINEXT", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) mxrCxMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const mxrMonths = Array.from(mxrCsiMonth.keys())
    .filter((k) => mxrCxMonth.has(k))
    .sort();
  const mxrArr = mxrMonths.map(
    (k) => (mxrCsiMonth.get(k) as number) / (mxrCxMonth.get(k) as number),
  );
  const mxrLast = mxrArr.length ? mxrArr[mxrArr.length - 1] : null;
  const mxrPct =
    mxrArr.length >= 61
      ? (() => {
          const past = mxrArr.slice(-61, -1);
          return past.filter((x) => x < (mxrLast as number)).length / past.length;
        })()
      : null;
  const mxr12 = mxrArr.length >= 13 ? mxrArr[mxrArr.length - 1] - mxrArr[mxrArr.length - 13] : null;
  // v60：铜博士双圈（沪铜收盘 + 持仓，月末对齐 → 12 月动量 + 滚动 60 月分位）
  const cdtCuMonth = new Map<string, number>();
  (useIndicatorSeries("CN_CU_CLOSE", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) cdtCuMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const cdtOiMonth = new Map<string, number>();
  (useIndicatorSeries("CN_CU_OI", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) cdtOiMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const cdtKeys = Array.from(cdtCuMonth.keys()).sort();
  const cdtArr = cdtKeys.map((k) => cdtCuMonth.get(k) as number);
  const cdtLast = cdtArr.length ? cdtArr[cdtArr.length - 1] : null;
  const cdt12 =
    cdtArr.length >= 13 ? cdtArr[cdtArr.length - 1] / cdtArr[cdtArr.length - 13] - 1 : null;
  const cdtOi12 =
    cdtKeys.length >= 13
      ? (cdtOiMonth.get(cdtKeys[cdtKeys.length - 1]) as number) /
          (cdtOiMonth.get(cdtKeys[cdtKeys.length - 13]) as number) -
        1
      : null;
  // v61：沪银双圈（AG0 收盘 + 持仓月末对齐 → 12 月动量 + 滚动 60 月分位 + 沪版金银比）
  const agtAgMonth = new Map<string, number>();
  (useIndicatorSeries("CN_AG_CLOSE", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) agtAgMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const agtOiMonth = new Map<string, number>();
  (useIndicatorSeries("CN_AG_OI", { limit: 5000 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) agtOiMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 升序覆盖 = 月末
  });
  const agtAuMonth = new Map<string, number>();
  auDayMap.forEach((v, day) => agtAuMonth.set(day.slice(0, 7), v)); // 日 map 升序 → 月末覆盖
  const agtKeys = Array.from(agtAgMonth.keys()).sort();
  const agtArr = agtKeys.map((k) => agtAgMonth.get(k) as number);
  const agtLast = agtArr.length ? agtArr[agtArr.length - 1] : null;
  const agtFullPct =
    agtLast !== null && agtArr.length > 12 ? agtArr.filter((x) => x < agtLast).length / agtArr.length : null;
  const agtPct =
    agtArr.length >= 61
      ? (() => {
          const past = agtArr.slice(-61, -1);
          return past.filter((x) => x < (agtLast as number)).length / past.length;
        })()
      : null;
  const agt12 =
    agtArr.length >= 13 ? agtArr[agtArr.length - 1] / agtArr[agtArr.length - 13] - 1 : null;
  const agtGsrLast =
    agtKeys.length && agtAuMonth.size
      ? ((agtAuMonth.get(agtKeys[agtKeys.length - 1]) as number) * 1000) /
        (agtAgMonth.get(agtKeys[agtKeys.length - 1]) as number)
      : null;
  // v62：盈利分解（E = 上证 ÷ PE，月末对齐 → 盈利/估值 12 月动量 + 双击双杀象限）
  const edcPeMonth = new Map<string, number>();
  (useIndicatorSeries("CN_SHCOMP_PE", { limit: 400 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) edcPeMonth.set(o.timestamp.slice(0, 7), Number(o.value)); // 周频升序覆盖 = 月末
  });
  const edcShMonth = new Map<string, number>();
  shcompDaily.forEach((x) => edcShMonth.set(x.d.slice(0, 7), x.v)); // 日频升序覆盖 = 月末
  const edcKeys = Array.from(edcPeMonth.keys())
    .filter((k) => edcShMonth.has(k))
    .sort();
  const edcEArr = edcKeys.map(
    (k) => (edcShMonth.get(k) as number) / (edcPeMonth.get(k) as number),
  );
  const edcELast = edcEArr.length ? edcEArr[edcEArr.length - 1] : null;
  const edcPeLast = edcKeys.length ? (edcPeMonth.get(edcKeys[edcKeys.length - 1]) as number) : null;
  const edcE12 = edcKeys.length >= 13 ? edcEArr[edcEArr.length - 1] / edcEArr[edcEArr.length - 13] - 1 : null;
  const edcV12 =
    edcKeys.length >= 13
      ? (edcPeMonth.get(edcKeys[edcKeys.length - 1]) as number) /
          (edcPeMonth.get(edcKeys[edcKeys.length - 13]) as number) -
        1
      : null;
  // v63：外汇占款（央行国外资产，资本流动暗河 → 12 月动量 + 占基础货币比）
  const fxaObs = useIndicatorSeries("CN_PBOC_FX_ASSETS", { limit: 400 }).data?.observations ?? [];
  const fxaMonth = new Map<string, number>();
  fxaObs.forEach((o) => {
    if (o.value !== null) fxaMonth.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const fxaKeys = Array.from(fxaMonth.keys()).sort();
  const fxaArr = fxaKeys.map((k) => fxaMonth.get(k) as number);
  const fxaLast = fxaArr.length ? fxaArr[fxaArr.length - 1] : null;
  const fxa12 =
    fxaArr.length >= 13 ? fxaArr[fxaArr.length - 1] / fxaArr[fxaArr.length - 13] - 1 : null;
  const fxaBaseMonth = new Map<string, number>();
  (useIndicatorSeries("CN_PBOC_BASE_MONEY", { limit: 400 }).data?.observations ?? []).forEach((o) => {
    if (o.value !== null) fxaBaseMonth.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const fxaBaseLast = fxaBaseMonth.get(fxaKeys[fxaKeys.length - 1]);
  const fxaShare =
    fxaLast !== null && fxaBaseLast !== undefined && fxaBaseLast > 0 ? fxaLast / fxaBaseLast : null;

  // v64：消费温度计（社零同比 → 实际增速 + 冰点段长度）
  const csrObs = useIndicatorSeries("CN_RETAIL_YOY", { limit: 400 }).data?.observations ?? [];
  const csrMonth = new Map<string, number>();
  csrObs.forEach((o) => {
    if (o.value !== null) csrMonth.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const csrCpiObs = useIndicatorSeries("CN_CPI_YOY", { limit: 400 }).data?.observations ?? [];
  const csrCpiMonth = new Map<string, number>();
  csrCpiObs.forEach((o) => {
    if (o.value !== null) csrCpiMonth.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const csrKeys = Array.from(csrMonth.keys()).sort();
  const csrArr = csrKeys.map((k) => csrMonth.get(k) as number);
  const csrLast = csrArr.length ? csrArr[csrArr.length - 1] : null;
  const csrCpiLast = csrCpiMonth.get(csrKeys[csrKeys.length - 1]);
  const csrReal = csrLast !== null && csrCpiLast !== undefined ? csrLast - csrCpiLast : null;
  const csrPct =
    csrArr.length > 24
      ? csrArr.slice(0, -1).filter((v) => v < (csrLast as number)).length / (csrArr.length - 1)
      : null;
  // 冰点段：连续 <4% 的月数（从尾部倒数）
  let csrIce = 0;
  for (let i = csrArr.length - 1; i >= 0; i -= 1) {
    if (csrArr[i] < 4) csrIce += 1;
    else break;
  }
  const csr12 =
    csrArr.length >= 13 ? csrArr[csrArr.length - 1] - csrArr[csrArr.length - 13] : null;

  // v65：增速悖论温度计（GDP 同比季频 → 水平 + 4 季动能）
  const gdpObs = useIndicatorSeries("CN_GDP_YOY", { limit: 400 }).data?.observations ?? [];
  const gdpMonth = new Map<string, number>();
  gdpObs.forEach((o) => {
    if (o.value !== null) gdpMonth.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const gdpKeys = Array.from(gdpMonth.keys()).sort();
  const gdpArr = gdpKeys.map((k) => gdpMonth.get(k) as number);
  const gdpLast = gdpArr.length ? gdpArr[gdpArr.length - 1] : null;
  const gdpPct =
    gdpArr.length > 12
      ? gdpArr.slice(0, -1).filter((v) => v < (gdpLast as number)).length / (gdpArr.length - 1)
      : null;
  // 4 季（读数）动能：同比的 4 读数变化
  const gdp4 =
    gdpArr.length >= 5 ? gdpArr[gdpArr.length - 1] - gdpArr[gdpArr.length - 5] : null;

  // v66：实体过热指数（6 成分滚动 60 月 z 合成 → 大反向元验证，记分卡第 39 条）
  const OH_W = 60;
  const OH_MIN = 36;
  const ohSpecs: Array<[string, string, number]> = [
    ["PMI", "CN_PMI_MANUFACTURING", 50],
    ["工业", "CN_IP_YOY", 0],
    ["社零", "CN_RETAIL_YOY", 0],
    ["用电", "CN_ELECTRICITY_YOY", 0],
    ["PPI", "CN_PPI_YOY", 0],
    ["出口", "CN_EXPORTS_YOY_USD", 0],
  ];
  // 每成分：排序数组 + 前缀和（O(n log n) 一次建好，查询 O(log n)）
  const ohComps = ohSpecs.map(([nm, code, off]) => {
    const obs = useIndicatorSeries(code, { limit: 500 }).data?.observations ?? [];
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value !== null) m.set(o.timestamp.slice(0, 7), Number(o.value) - off);
    });
    const ks = Array.from(m.keys()).sort();
    const kh = ks.map((k) => {
      const p = k.split("-").map(Number);
      return p[0] * 12 + p[1];
    });
    const vs = ks.map((k) => m.get(k) as number);
    const S: number[] = [0];
    const S2: number[] = [0];
    vs.forEach((v, i) => {
      S.push(S[i] + v);
      S2.push(S2[i] + v * v);
    });
    return { nm, ks, kh, vs, S, S2 };
  });
  const ohZAt = (
    c: { kh: number[]; vs: number[]; S: number[]; S2: number[] },
    target: number,
  ): number | null => {
    // ≤ target 的最大下标（二分）
    let lo = 0;
    let hi = c.kh.length - 1;
    let idx = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (c.kh[mid] <= target) {
        idx = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    if (idx < 0) return null;
    if (c.kh[idx] !== target) return null; // 该月无读数则跳过（不做前值填充，与 battery 口径一致）
    const a = Math.max(0, idx - OH_W + 1);
    const w = idx - a + 1;
    if (w < OH_MIN) return null;
    const mu = (c.S[idx + 1] - c.S[a]) / w;
    const variance = (c.S2[idx + 1] - c.S2[a]) / w - mu * mu;
    const sd = Math.sqrt(Math.max(0, variance));
    if (sd < 1e-9) return null;
    return (c.vs[idx] - mu) / sd;
  };
  const ohAllKeys = new Set<string>();
  ohComps.forEach((c) => c.ks.forEach((k) => ohAllKeys.add(k)));
  const ohKeys = Array.from(ohAllKeys).sort();
  const ohHeat: number[] = [];
  const ohCompZ: Record<string, number> = {};
  ohKeys.forEach((k, ki) => {
    const p = k.split("-").map(Number);
    const target = p[0] * 12 + p[1];
    const zsRaw = ohComps.map((c) => ohZAt(c, target));
    const zs = zsRaw.filter((z): z is number => z !== null);
    if (zs.length >= 4) {
      ohHeat.push(zs.reduce((a, b) => a + b, 0) / zs.length);
      if (ki === ohKeys.length - 1) {
        ohComps.forEach((c, ci) => {
          const z = zsRaw[ci];
          if (z !== null) ohCompZ[c.nm] = z;
        });
      }
    }
  });
  const ohLast = ohHeat.length ? ohHeat[ohHeat.length - 1] : null;
  // M1 z（象限用）
  const ohM1Obs = useIndicatorSeries("CN_M1_YOY", { limit: 500 }).data?.observations ?? [];
  let ohM1Z: number | null = null;
  {
    const m = new Map<string, number>();
    ohM1Obs.forEach((o) => {
      if (o.value !== null) m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const arr = Array.from(m.keys()).sort().map((k) => m.get(k) as number);
    if (arr.length >= OH_MIN) {
      const h = arr.slice(-OH_W);
      const mu = h.reduce((a, b) => a + b, 0) / h.length;
      const sd = Math.sqrt(h.reduce((a, b) => a + (b - mu) ** 2, 0) / h.length);
      if (sd > 1e-9) ohM1Z = (arr[arr.length - 1] - mu) / sd;
    }
  }

  // v67：货币宽松指数（政策腿×传导腿 5 成分滚动 60 月 z，宽松钝化画像；买侧 era 翻转不进记分卡，判读用）
  const ME_W = 60;
  const ME_MIN = 36;
  // [名, code, 符号, 拉取条数]：符号 −1 = 值低为松（利率/RRR/SHIBOR），+1 = 值高为松（M1/M2）
  const meSpecs: Array<[string, string, number, number]> = [
    ["政策利率", "CN_POLICY_RATE_1Y", -1, 2000],
    ["RRR", "CN_RRR_LARGE_BANKS", -1, 100],
    ["M1", "CN_M1_YOY", 1, 400],
    ["M2", "CN_M2_YOY", 1, 800],
    ["SHIBOR3M", "CN_SHIBOR_3M", -1, 6000],
  ];
  const meComps = meSpecs.map(([nm, code, sg, lim]) => {
    const obs = useIndicatorSeries(code, { limit: lim }).data?.observations ?? [];
    const m = new Map<string, number>();
    const tm = new Map<string, string>();
    obs.forEach((o) => {
      if (o.value === null) return;
      const k = o.timestamp.slice(0, 7);
      // API 按时间降序返回：月内取时间戳最大者（= 月末值，与 battery resample last 对齐）
      if (!tm.has(k) || o.timestamp > (tm.get(k) as string)) {
        tm.set(k, o.timestamp);
        m.set(k, sg * Number(o.value)); // 符号吸收进值：统一「越大越松」
      }
    });
    const ks = Array.from(m.keys()).sort();
    const kh = ks.map((k) => {
      const p = k.split("-").map(Number);
      return p[0] * 12 + p[1];
    });
    const vs = ks.map((k) => m.get(k) as number);
    const S: number[] = [0];
    const S2: number[] = [0];
    vs.forEach((v, i) => {
      S.push(S[i] + v);
      S2.push(S2[i] + v * v);
    });
    return { nm, ks, kh, vs, S, S2 };
  });
  const meZAt = (
    c: { kh: number[]; vs: number[]; S: number[]; S2: number[] },
    target: number,
  ): number | null => {
    let lo = 0;
    let hi = c.kh.length - 1;
    let idx = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (c.kh[mid] <= target) {
        idx = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    if (idx < 0) return null;
    if (c.kh[idx] !== target) return null; // 该月无读数则跳过（与 battery 口径一致）
    const a = Math.max(0, idx - ME_W + 1);
    const w = idx - a + 1;
    if (w < ME_MIN) return null;
    const mu = (c.S[idx + 1] - c.S[a]) / w;
    let variance = (c.S2[idx + 1] - c.S2[a]) / w - mu * mu;
    variance *= w / (w - 1); // pandas rolling std 默认 ddof=1（样本方差），与 battery 对齐
    const sd = Math.sqrt(Math.max(0, variance));
    if (sd < 1e-9) return null;
    return (c.vs[idx] - mu) / sd;
  };
  const meAllKeys = new Set<string>();
  meComps.forEach((c) => c.ks.forEach((k) => meAllKeys.add(k)));
  const meKeys = Array.from(meAllKeys).sort();
  const meEase: number[] = [];
  const meEaseKeys: string[] = [];
  let meCompZ: Record<string, number> = {};
  let mePol = null as number | null;
  let meTra = null as number | null;
  meKeys.forEach((k) => {
    const p = k.split("-").map(Number);
    const target = p[0] * 12 + p[1];
    const zsRaw = meComps.map((c) => meZAt(c, target));
    const zs = zsRaw.filter((z): z is number => z !== null);
    if (zs.length >= 3) {
      meEase.push(zs.reduce((a, b) => a + b, 0) / zs.length);
      meEaseKeys.push(k);
      const pz = [0, 1].map((i) => zsRaw[i]).filter((z): z is number => z !== null);
      const tz = [2, 3, 4].map((i) => zsRaw[i]).filter((z): z is number => z !== null);
      mePol = pz.length ? pz.reduce((a, b) => a + b, 0) / pz.length : null;
      meTra = tz.length ? tz.reduce((a, b) => a + b, 0) / tz.length : null;
      meCompZ = {};
      meComps.forEach((c, ci) => {
        const z = zsRaw[ci];
        if (z !== null) meCompZ[c.nm] = z;
      });
    }
  });
  const meLast = meEase.length ? meEase[meEase.length - 1] : null;
  const mePct =
    meLast !== null && meEase.length > 24
      ? (meEase.filter((v) => v < meLast).length / meEase.length) * 100
      : null;
  const mePath = meEaseKeys
    .slice(-6)
    .map((k, i) => `${k.slice(2)}:${(meEase[meEase.length - Math.min(6, meEaseKeys.length) + i] >= 0 ? "+" : "") + meEase[meEase.length - Math.min(6, meEaseKeys.length) + i].toFixed(2)}`)
    .join(" ");

  // v68：中证500——三档风格谱系温度计（大/中/小；周期含量证伪 + 中盘 z 大反向第四证，判读用）
  const CSI_W = 60;
  const CSI_MIN = 36;
  // 日线 → 月末值 Map（API 降序：月内取时间戳最大者）
  const csiMonthMap = (code: string, lim: number) => {
    const obs = useIndicatorSeries(code, { limit: lim }).data?.observations ?? [];
    const m = new Map<string, number>();
    const tm = new Map<string, string>();
    obs.forEach((o) => {
      if (o.value === null) return;
      const k = o.timestamp.slice(0, 7);
      if (!tm.has(k) || o.timestamp > (tm.get(k) as string)) {
        tm.set(k, o.timestamp);
        m.set(k, Number(o.value));
      }
    });
    return m;
  };
  const csi5Map = csiMonthMap("CN_CSI500", 6000);
  const csi3Map = csiMonthMap("CN_CSI300", 6200);
  const csiCxMap = csiMonthMap("CN_CHINEXT", 4200);
  const csiKeysOf = (m: Map<string, number>) => Array.from(m.keys()).sort();
  const csi5Keys = csiKeysOf(csi5Map);
  const csi5Vals = csi5Keys.map((k) => csi5Map.get(k) as number);
  // 中盘 z：价格对自身 60 月均值的偏离（与 battery rolling z 口径一致，ddof=1）
  let csiZ: number | null = null;
  {
    const w = Math.min(CSI_W, csi5Vals.length);
    if (csi5Vals.length >= CSI_MIN && w >= 2) {
      const h = csi5Vals.slice(-w);
      const mu = h.reduce((a, b) => a + b, 0) / w;
      const variance =
        h.reduce((a, b) => a + (b - mu) ** 2, 0) / (w - 1);
      const sd = Math.sqrt(Math.max(0, variance));
      if (sd > 1e-9) csiZ = (csi5Vals[csi5Vals.length - 1] - mu) / sd;
    }
  }
  const csiLast = csi5Vals.length ? csi5Vals[csi5Vals.length - 1] : null;
  const csiPct =
    csiLast !== null && csi5Vals.length > 24
      ? (csi5Vals.filter((v) => v < csiLast).length / csi5Vals.length) * 100
      : null;
  const csi12 =
    csi5Vals.length >= 13 ? (csiLast as number) / csi5Vals[csi5Vals.length - 13] - 1 : null;
  const csi3m =
    csi5Vals.length >= 4 ? (csiLast as number) / csi5Vals[csi5Vals.length - 4] - 1 : null;
  // 中/大钟与 10 年分位秩；三档年内涨跌
  const csiRelKeys = csi5Keys.filter((k) => csi3Map.has(k));
  const csiRel = csiRelKeys.map((k) => (csi5Map.get(k) as number) / (csi3Map.get(k) as number));
  const csiRelLast = csiRel.length ? csiRel[csiRel.length - 1] : null;
  let csiRelPct: number | null = null;
  if (csiRel.length >= 60) {
    const w = csiRel.slice(-120);
    csiRelPct = (w.filter((v) => v <= (csiRelLast as number)).length / w.length) * 100;
  }
  const csiYtd = (m: Map<string, number>) => {
    const ks = csiKeysOf(m);
    if (!ks.length) return null;
    const lk = ks[ks.length - 1];
    const y = Number(lk.slice(0, 4));
    const prevDec = ks.find((k) => k === `${y - 1}-12`);
    if (!prevDec || !m.has(lk)) return null;
    return (m.get(lk) as number) / (m.get(prevDec) as number) - 1;
  };

  // v69：EPU 政策不确定性——买恐慌的政策版（日频月均 + expanding 分位，无前视口径，判读用）
  const epuObs = useIndicatorSeries("EPU", { limit: 16000 }).data?.observations ?? [];
  const epuSum = new Map<string, number>();
  const epuCnt = new Map<string, number>();
  epuObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    epuSum.set(k, (epuSum.get(k) ?? 0) + Number(o.value));
    epuCnt.set(k, (epuCnt.get(k) ?? 0) + 1);
  });
  const epuKeys = Array.from(epuCnt.keys()).sort();
  const epuVals = epuKeys.map((k) => (epuSum.get(k) as number) / (epuCnt.get(k) as number));
  // expanding 分位（≥60 月，只看历史，无前视）
  const epuPctOf = (i: number) => {
    if (i < 59) return null;
    const v = epuVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (epuVals[j] <= v) c++;
    return c / (i + 1);
  };
  const epuLastIdx = epuVals.length - 1;
  const epuLast = epuLastIdx >= 0 ? epuVals[epuLastIdx] : null;
  const epuPct = epuPctOf(epuLastIdx);
  // 2026 年均
  let epuY26: number | null = null;
  {
    const v26 = epuKeys.map((k, i) => (k.startsWith("2026") ? epuVals[i] : null)).filter((v): v is number => v !== null);
    if (v26.length) epuY26 = v26.reduce((a, b) => a + b, 0) / v26.length;
  }
  const vixObs = useIndicatorSeries("VIX", { limit: 10000 }).data?.observations ?? [];
  const vixM = new Map<string, number>();
  const vixTm = new Map<string, string>();
  vixObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    // 月末值：月内时间戳最大者胜出（与 battery resample last 对齐，顺序无关）
    if (!vixTm.has(k) || o.timestamp > (vixTm.get(k) as string)) {
      vixTm.set(k, o.timestamp);
      vixM.set(k, Number(o.value));
    }
  });
  const vixKeys = Array.from(vixM.keys()).sort();
  const vixVals = vixKeys.map((k) => vixM.get(k) as number);
  const vixLast = vixVals.length ? vixVals[vixVals.length - 1] : null;
  const vixPct =
    vixLast !== null && vixVals.length > 24
      ? (vixVals.filter((v) => v < vixLast).length / vixVals.length) * 100
      : null;
  const spxObs = useIndicatorSeries("US_SPX", { limit: 6000 }).data?.observations ?? [];
  const spxM = new Map<string, number>();
  const spxTm = new Map<string, string>();
  spxObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    if (!spxTm.has(k) || o.timestamp > (spxTm.get(k) as string)) {
      spxTm.set(k, o.timestamp);
      spxM.set(k, Number(o.value));
    }
  });
  const spxKeys = Array.from(spxM.keys()).sort();
  const spxVals = spxKeys.map((k) => spxM.get(k) as number);
  const spx12 = spxVals.length >= 13 ? spxVals[spxVals.length - 1] / spxVals[spxVals.length - 13] - 1 : null;

  // v70：产能利用率——通胀之源已死版 + 美联储反应计（月频 expanding 分位，判读用）
  const cuObs = useIndicatorSeries("CAP_UTIL", { limit: 800 }).data?.observations ?? [];
  const cuM = new Map<string, number>();
  const cuTm = new Map<string, string>();
  cuObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    if (!cuTm.has(k) || o.timestamp > (cuTm.get(k) as string)) {
      cuTm.set(k, o.timestamp);
      cuM.set(k, Number(o.value));
    }
  });
  const cuKeys = Array.from(cuM.keys()).sort();
  const cuVals = cuKeys.map((k) => cuM.get(k) as number);
  const cuPctOf = (i: number) => {
    if (i < 59) return null;
    const v = cuVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (cuVals[j] <= v) c++;
    return c / (i + 1);
  };
  const cuLastIdx = cuVals.length - 1;
  const cuLast = cuLastIdx >= 0 ? cuVals[cuLastIdx] : null;
  const cuPct = cuPctOf(cuLastIdx);
  const cu12 = cuVals.length >= 13 ? cuVals[cuLastIdx] - cuVals[cuLastIdx - 12] : null;
  // CPI 同比（水平 → 12 月变化）与政策利率现值
  const cuCpiObs = useIndicatorSeries("CPIAUCSL", { limit: 1000 }).data?.observations ?? [];
  const cuCpiM = new Map<string, number>();
  const cuCpiTm = new Map<string, string>();
  cuCpiObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    if (!cuCpiTm.has(k) || o.timestamp > (cuCpiTm.get(k) as string)) {
      cuCpiTm.set(k, o.timestamp);
      cuCpiM.set(k, Number(o.value));
    }
  });
  const cuCpiKeys = Array.from(cuCpiM.keys()).sort();
  // CPI 同比：取最近一个「本月与去年同月都有值」的月（2025-10 有单行 NULL，跳过）
  let cpiYoY: number | null = null;
  for (let i = cuCpiKeys.length - 1; i >= 12; i--) {
    const k = cuCpiKeys[i];
    const prevK = `${Number(k.slice(0, 4)) - 1}${k.slice(4)}`;
    const pv = cuCpiM.get(prevK);
    if (pv !== undefined) {
      cpiYoY = ((cuCpiM.get(k) as number) / pv - 1) * 100;
      break;
    }
  }
  const ffObs = useIndicatorSeries("FEDFUNDS", { limit: 60 }).data?.observations ?? [];
  let ffLast: number | null = null;
  {
    let ffT = "";
    ffObs.forEach((o) => {
      if (o.value === null) return;
      if (o.timestamp > ffT) {
        ffT = o.timestamp;
        ffLast = Number(o.value);
      }
    });
  }

  // v71：库存销售比——基钦周期温度计（月频 expanding 分位 + 四相定位，判读用）
  const ivObs = useIndicatorSeries("INV_SALES_RATIO", { limit: 500 }).data?.observations ?? [];
  const ivM = new Map<string, number>();
  const ivTm = new Map<string, string>();
  ivObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    if (!ivTm.has(k) || o.timestamp > (ivTm.get(k) as string)) {
      ivTm.set(k, o.timestamp);
      ivM.set(k, Number(o.value));
    }
  });
  const ivKeys = Array.from(ivM.keys()).sort();
  const ivVals = ivKeys.map((k) => ivM.get(k) as number);
  const ivPctOf = (i: number) => {
    if (i < 59) return null;
    const v = ivVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (ivVals[j] <= v) c++;
    return c / (i + 1);
  };
  const ivLastIdx = ivVals.length - 1;
  const ivLast = ivLastIdx >= 0 ? ivVals[ivLastIdx] : null;
  const ivPct = ivPctOf(ivLastIdx);
  const ivMom3 = ivVals.length >= 4 ? ivVals[ivLastIdx] - ivVals[ivLastIdx - 3] : null;
  const retObs = useIndicatorSeries("RETAIL_SALES", { limit: 500 }).data?.observations ?? [];
  const retM = new Map<string, number>();
  const retTm = new Map<string, string>();
  retObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    if (!retTm.has(k) || o.timestamp > (retTm.get(k) as string)) {
      retTm.set(k, o.timestamp);
      retM.set(k, Number(o.value));
    }
  });
  const retKeys = Array.from(retM.keys()).sort();
  const retVals = retKeys.map((k) => retM.get(k) as number);
  const retMom12All: number[] = [];
  for (let i = 12; i < retVals.length; i++) retMom12All.push((retVals[i] / retVals[i - 12] - 1) * 100);
  const retMom12 = retMom12All.length ? retMom12All[retMom12All.length - 1] : null;
  let retMed: number | null = null;
  if (retMom12All.length) {
    const s = [...retMom12All].sort((a, b) => a - b);
    retMed = s[Math.floor(s.length / 2)];
  }

  // v72：中国 10Y−2Y 曲线——美债曲线定律的中国版检验（月频 expanding 分位，判读用）
  const ncObs = useIndicatorSeries("CN_10Y_2Y_SPREAD", { limit: 7000 }).data?.observations ?? [];
  const ncM = new Map<string, number>();
  const ncTm = new Map<string, string>();
  ncObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    if (!ncTm.has(k) || o.timestamp > (ncTm.get(k) as string)) {
      ncTm.set(k, o.timestamp);
      ncM.set(k, Number(o.value));
    }
  });
  const ncKeys = Array.from(ncM.keys()).sort();
  const ncVals = ncKeys.map((k) => ncM.get(k) as number);
  const ncPctOf = (i: number) => {
    if (i < 59) return null;
    const v = ncVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (ncVals[j] <= v) c++;
    return c / (i + 1);
  };
  const ncLastIdx = ncVals.length - 1;
  const ncLast = ncLastIdx >= 0 ? ncVals[ncLastIdx] : null;
  const ncPct = ncPctOf(ncLastIdx);
  const ncMom3 = ncVals.length >= 4 ? ncVals[ncLastIdx] - ncVals[ncLastIdx - 3] : null;
  // 上证 12 月动量（复用 shcompDaily 月图）
  const ncShM = new Map<string, number>();
  shcompDaily.forEach(({ d, v }) => ncShM.set(d.slice(0, 7), v));
  const ncShKeys = Array.from(ncShM.keys()).sort();
  const ncSh12 =
    ncShKeys.length >= 13
      ? (ncShM.get(ncShKeys[ncShKeys.length - 1]) as number) / (ncShM.get(ncShKeys[ncShKeys.length - 13]) as number) - 1
      : null;
  // 画像对照：美曲线 + 中美 10Y 利差（各取最新日）
  const ncLatestVal = (obs: { timestamp: string; value: string | null }[]): number | null => {
    let best: number | null = null;
    let bt = "";
    obs.forEach((o) => {
      if (o.value === null) return;
      if (o.timestamp > bt) {
        bt = o.timestamp;
        best = Number(o.value);
      }
    });
    return best;
  };
  const ncUsY10 = ncLatestVal(useIndicatorSeries("US_YIELD_10Y", { limit: 3 }).data?.observations ?? []);
  const ncUsY2 = ncLatestVal(useIndicatorSeries("US_YIELD_2Y", { limit: 3 }).data?.observations ?? []);
  const ncCnY10 = ncLatestVal(useIndicatorSeries("CN_YIELD_10Y", { limit: 3 }).data?.observations ?? []);

  // v73：进口同比——内需外购腿（月频 expanding 分位，风险侧进记分卡第 40 条）
  const impObs = useIndicatorSeries("CN_IMPORTS_YOY_USD", { limit: 420 }).data?.observations ?? [];
  const impM = new Map<string, number>();
  impObs.forEach((o) => {
    if (o.value === null) return;
    impM.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const impKeys = Array.from(impM.keys()).sort();
  const impVals = impKeys.map((k) => impM.get(k) as number);
  const impPctOf = (i: number) => {
    if (i < 59) return null;
    const v = impVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (impVals[j] <= v) c++;
    return c / (i + 1);
  };
  const impLastIdx = impVals.length - 1;
  const impLast = impLastIdx >= 0 ? impVals[impLastIdx] : null;
  const impPct = impPctOf(impLastIdx);
  const expObs = useIndicatorSeries("CN_EXPORTS_YOY_USD", { limit: 460 }).data?.observations ?? [];
  const expM = new Map<string, number>();
  expObs.forEach((o) => {
    if (o.value === null) return;
    expM.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const expKeys = Array.from(expM.keys()).sort();
  const expLast = expKeys.length ? (expM.get(expKeys[expKeys.length - 1]) as number) : null;
  const impScis = impLast !== null && expLast !== null && impKeys[impLastIdx] === expKeys[expKeys.length - 1]
    ? impLast - expLast
    : null;

  // v74 密歇根消费者信心（1952+ 888 行，1977 前季频缺口自动跳 NULL；分位仅 1978+ 月频段）
  const mcObs = useIndicatorSeries("UMCSENT", { limit: 1000 }).data?.observations ?? [];
  const mcM = new Map<string, number>();
  mcObs.forEach((o) => {
    if (o.value === null) return;
    mcM.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const mcKeys = Array.from(mcM.keys()).sort();
  const mcVals = mcKeys.map((k) => mcM.get(k) as number);
  const mcStart = mcKeys.findIndex((k) => k >= "1978");
  const mcPctOf = (i: number) => {
    if (mcStart < 0 || i < mcStart + 59) return null;
    const v = mcVals[i];
    let c = 0;
    for (let j = mcStart; j <= i; j++) if (mcVals[j] <= v) c++;
    return c / (i - mcStart + 1);
  };
  const mcLastIdx = mcVals.length - 1;
  const mcLast = mcLastIdx >= 0 ? mcVals[mcLastIdx] : null;
  const mcPct = mcPctOf(mcLastIdx);
  const mcMom12 = mcLastIdx - 12 >= 0 ? mcVals[mcLastIdx] - mcVals[mcLastIdx - 12] : null;
  let mcColdRun = 0;
  for (let i = mcLastIdx; i >= 0 && mcVals[i] < 60; i--) mcColdRun++;

  // v75 金融条件指数 ANFCI（周频 1971+ 2915 行；月均口径与 battery 一致）
  const fcObs = useIndicatorSeries("ANFCI", { limit: 3000 }).data?.observations ?? [];
  const fcSum = new Map<string, number>();
  const fcCnt = new Map<string, number>();
  fcObs.forEach((o) => {
    if (o.value === null) return;
    const k = o.timestamp.slice(0, 7);
    fcSum.set(k, (fcSum.get(k) ?? 0) + Number(o.value));
    fcCnt.set(k, (fcCnt.get(k) ?? 0) + 1);
  });
  const fcKeys = Array.from(fcCnt.keys()).sort();
  const fcVals = fcKeys.map((k) => (fcSum.get(k) as number) / (fcCnt.get(k) as number));
  const fcPctOf = (i: number) => {
    if (i < 59) return null;
    const v = fcVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (fcVals[j] <= v) c++;
    return c / (i + 1);
  };
  const fcLastIdx = fcVals.length - 1;
  const fcLast = fcLastIdx >= 0 ? fcVals[fcLastIdx] : null;
  const fcPct = fcPctOf(fcLastIdx);
  const fcMom6 = fcLastIdx - 6 >= 0 ? fcVals[fcLastIdx] - fcVals[fcLastIdx - 6] : null;
  // NFCI 当前值对照（非增长调整版）
  const nfciObs = useIndicatorSeries("NFCI", { limit: 3000 }).data?.observations ?? [];
  const nfciLast = nfciObs.length && nfciObs[nfciObs.length - 1].value !== null
    ? Number(nfciObs[nfciObs.length - 1].value)
    : null;

  // v76 平均时薪 AHE（月频 1964+ 754 行无 NULL；YoY 同日历月配对，核心 CPI 同法）
  const whObs = useIndicatorSeries("AHE", { limit: 800 }).data?.observations ?? [];
  const whM = new Map<string, number>();
  whObs.forEach((o) => {
    if (o.value === null) return;
    whM.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const whKeys = Array.from(whM.keys()).sort();
  const whYoY = (i: number) => {
    const k = whKeys[i];
    const y = Number(k.slice(0, 4)) - 1;
    const pk = `${y}${k.slice(4)}`;
    const pv = whM.get(pk);
    return pv !== undefined ? (whM.get(k) as number / pv - 1) * 100 : null;
  };
  const whVals = whKeys.map((_, i) => whYoY(i));
  const whPctOf = (i: number) => {
    if (i < 59) return null;
    const v = whVals[i];
    if (v === null) return null;
    let c = 0;
    let n = 0;
    for (let j = 0; j <= i; j++) {
      if (whVals[j] !== null) {
        n++;
        if ((whVals[j] as number) <= v) c++;
      }
    }
    return n >= 60 ? c / n : null;
  };
  const whLastIdx = whVals.length - 1;
  const whLast = whLastIdx >= 0 ? whVals[whLastIdx] : null;
  const whPct = whPctOf(whLastIdx);
  const whCoreObs = useIndicatorSeries("CPILFESL", { limit: 900 }).data?.observations ?? [];
  const whCoreM = new Map<string, number>();
  whCoreObs.forEach((o) => {
    if (o.value === null) return;
    whCoreM.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const whCoreKeys = Array.from(whCoreM.keys()).sort();
  let whCoreYoY: number | null = null;
  for (let i = whCoreKeys.length - 1; i >= 12; i--) {
    const k = whCoreKeys[i];
    const y = Number(k.slice(0, 4)) - 1;
    const pv = whCoreM.get(`${y}${k.slice(4)}`);
    if (pv !== undefined) {
      whCoreYoY = ((whCoreM.get(k) as number) / pv - 1) * 100;
      break;
    }
  }

  // v77 通胀预期三轴（日频→月均：sum/cnt 两 Map，与 battery 口径一致）
  const ieMonthlyMean = (obs: { timestamp: string; value: string | null }[]) => {
    const sum = new Map<string, number>();
    const cnt = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      const k = o.timestamp.slice(0, 7);
      sum.set(k, (sum.get(k) ?? 0) + Number(o.value));
      cnt.set(k, (cnt.get(k) ?? 0) + 1);
    });
    const keys = Array.from(cnt.keys()).sort();
    return { keys, vals: keys.map((k) => (sum.get(k) as number) / (cnt.get(k) as number)) };
  };
  const ieBe = ieMonthlyMean(useIndicatorSeries("T5YIE", { limit: 6300 }).data?.observations ?? []);
  const ieFw = ieMonthlyMean(useIndicatorSeries("T5YIFR", { limit: 6300 }).data?.observations ?? []);
  const ieRe = ieMonthlyMean(useIndicatorSeries("DFII5", { limit: 6300 }).data?.observations ?? []);
  const iePctOf = (i: number) => {
    if (i < 35) return null;
    const v = ieBe.vals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (ieBe.vals[j] <= v) c++;
    return c / (i + 1);
  };
  const ieLastIdx = ieBe.vals.length - 1;
  const ieLast = ieLastIdx >= 0 ? ieBe.vals[ieLastIdx] : null;
  const iePct = iePctOf(ieLastIdx);
  const ieFwLast = ieFw.vals.length ? ieFw.vals[ieFw.vals.length - 1] : null;
  const ieReLast = ieRe.vals.length ? ieRe.vals[ieRe.vals.length - 1] : null;
  const ieTerm = ieLast !== null && ieFwLast !== null ? ieLast - ieFwLast : null;

  // v78 美国流动性三件套（周频→月末 last：升序覆盖即 max-wins；单位 百万→万亿 /1e6）
  const nlMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value) / 1e6);
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const nlW = nlMonthLast(useIndicatorSeries("WALCL", { limit: 1300 }).data?.observations ?? []);
  const nlR = nlMonthLast(useIndicatorSeries("RRP", { limit: 1300 }).data?.observations ?? []);
  const nlT = nlMonthLast(useIndicatorSeries("TGA", { limit: 2200 }).data?.observations ?? []);
  const nlKeys = nlW.keys.filter((k) => nlR.m.has(k) && nlT.m.has(k));
  const nlVals = nlKeys.map((k) => (nlW.m.get(k) as number) - (nlT.m.get(k) as number) - (nlR.m.get(k) as number));
  const nlLastIdx = nlVals.length - 1;
  const nlLast = nlLastIdx >= 0 ? nlVals[nlLastIdx] : null;
  const nl12 = nlLastIdx >= 12 ? nlVals[nlLastIdx] - nlVals[nlLastIdx - 12] : null;
  const nlPctOf = (i: number) => {
    if (i < 35) return null;
    const v = nlVals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (nlVals[j] <= v) c++;
    return c / (i + 1);
  };
  const nlPct = nlPctOf(nlLastIdx);
  const nlWLast = nlW.vals.length ? nlW.vals[nlW.vals.length - 1] : null;
  const nlRLast = nlR.vals.length ? nlR.vals[nlR.vals.length - 1] : null;
  const nlTLast = nlT.vals.length ? nlT.vals[nlT.vals.length - 1] : null;

  // v79 日元套息×平仓计（DEXJPUS 日频 1971+→月末 last；GS10/JP_10Y 月频组美日 10Y 利差）
  const jpMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const jpFx = jpMonthLast(useIndicatorSeries("DEXJPUS", { limit: 15000 }).data?.observations ?? []);
  const jpUs = jpMonthLast(useIndicatorSeries("GS10", { limit: 1000 }).data?.observations ?? []);
  const jpJp = jpMonthLast(useIndicatorSeries("JP_10Y", { limit: 500 }).data?.observations ?? []);
  const jpLastIdx = jpFx.vals.length - 1;
  const jpLast = jpLastIdx >= 0 ? jpFx.vals[jpLastIdx] : null;
  const jp3 = jpLastIdx >= 3 ? (jpFx.vals[jpLastIdx] / jpFx.vals[jpLastIdx - 3] - 1) * 100 : null;
  const jpPctOf = (i: number) => {
    if (i < 59) return null;
    const v = jpFx.vals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (jpFx.vals[j] <= v) c++;
    return c / (i + 1);
  };
  const jpPct = jpPctOf(jpLastIdx);
  const jpSpKeys = jpUs.keys.filter((k) => jpJp.m.has(k));
  const jpSpread = jpSpKeys.length
    ? (jpUs.m.get(jpSpKeys[jpSpKeys.length - 1]) as number) - (jpJp.m.get(jpSpKeys[jpSpKeys.length - 1]) as number)
    : null;

  // v80 劳动市场全景（LFPR/UNRATE 月频 last；ICSA 周频月均存绝对人数 → /1000 千人）
  const lbMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const lbL = lbMonthLast(useIndicatorSeries("LFPR", { limit: 1000 }).data?.observations ?? []);
  const lbU = lbMonthLast(useIndicatorSeries("UNRATE", { limit: 1000 }).data?.observations ?? []);
  const lbIM = ieMonthlyMean(useIndicatorSeries("ICSA", { limit: 3300 }).data?.observations ?? []);
  const lbIcsa = lbIM.vals.map((v) => v / 1000);
  // 萨姆 = 失业率 3 月均值 − 12 月低点（全史）
  const lbSahmOf = (i: number) => {
    if (i < 14) return null;
    let s3 = 0;
    for (let j = i - 2; j <= i; j++) s3 += lbU.vals[j];
    let lo = Infinity;
    for (let j = i - 11; j <= i; j++) lo = Math.min(lo, lbU.vals[j]);
    return s3 / 3 - lo;
  };
  const lbUIdx = lbU.vals.length - 1;
  const lbSahm = lbSahmOf(lbUIdx);
  const lbLfpr = lbL.vals.length ? lbL.vals[lbL.vals.length - 1] : null;
  const lbLfpr12 = lbL.vals.length >= 13 ? lbL.vals[lbL.vals.length - 1] - lbL.vals[lbL.vals.length - 13] : null;
  const lbIcsaLast = lbIcsa.length ? lbIcsa[lbIcsa.length - 1] : null;
  const lbIcsaPctOf = (i: number) => {
    if (i < 119) return null;
    const v = lbIcsa[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (lbIcsa[j] <= v) c++;
    return c / (i + 1);
  };
  const lbIcsaPct = lbIcsaPctOf(lbIcsa.length - 1);
  const lbUnrate = lbUIdx >= 0 ? lbU.vals[lbUIdx] : null;

  // v81 美国消费引擎（PSAVERT/REAL_DISP_INCOME 月频 last 全史；REAL_PCE 源仅 2007+ 非空）
  const ceMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const ceS = ceMonthLast(useIndicatorSeries("PSAVERT", { limit: 900 }).data?.observations ?? []);
  const ceI = ceMonthLast(useIndicatorSeries("REAL_DISP_INCOME", { limit: 900 }).data?.observations ?? []);
  const ceP = ceMonthLast(useIndicatorSeries("REAL_PCE", { limit: 900 }).data?.observations ?? []);
  // 同日历月配对 YoY（v70/v74/v76 教训）
  const ceYoYOf = (vals: number[], keys: string[], i: number) => {
    const pk = String(Number(keys[i].slice(0, 4)) - 1) + keys[i].slice(4);
    const j = keys.indexOf(String(pk));
    return j >= 0 ? (vals[i] / vals[j] - 1) * 100 : null;
  };
  const ceLastIdx = ceS.vals.length - 1;
  const ceSav = ceLastIdx >= 0 ? ceS.vals[ceLastIdx] : null;
  const ceSav3Arr = ceS.vals.map((_, i) => (i >= 2 ? (ceS.vals[i - 2] + ceS.vals[i - 1] + ceS.vals[i]) / 3 : null));
  const ceSav12 = ceLastIdx >= 12 && ceSav3Arr[ceLastIdx - 12] !== null
    ? (ceSav3Arr[ceLastIdx] as number) - (ceSav3Arr[ceLastIdx - 12] as number) : null;
  const ceSavPctOf = (i: number) => {
    if (i < 59) return null;
    const v = ceS.vals[i];
    let c = 0;
    for (let j = 0; j <= i; j++) if (ceS.vals[j] <= v) c++;
    return c / (i + 1);
  };
  const ceSavPct = ceSavPctOf(ceLastIdx);
  const ceIncY = ceI.vals.length > 12 ? ceYoYOf(ceI.vals, ceI.keys, ceI.vals.length - 1) : null;
  const cePceY = ceP.vals.length > 12 ? ceYoYOf(ceP.vals, ceP.keys, ceP.vals.length - 1) : null;
  const ceGap = ceIncY !== null && cePceY !== null ? ceIncY - cePceY : null;

  // v82 贝弗里奇族（JOLTS 空缺/离职 + 失业率复用 lbU + 劳动力 → V/U；MFG 每周工时）
  const bvMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const bvJ = bvMonthLast(useIndicatorSeries("JOB_OPENINGS", { limit: 400 }).data?.observations ?? []);
  const bvQ = bvMonthLast(useIndicatorSeries("QUITS_RATE", { limit: 400 }).data?.observations ?? []);
  const bvL = bvMonthLast(useIndicatorSeries("LABOR_FORCE", { limit: 1000 }).data?.observations ?? []);
  const bvH = bvMonthLast(useIndicatorSeries("MFG_WEEKLY_HOURS", { limit: 1200 }).data?.observations ?? []);
  // V/U：空缺（千）/ 失业人数（失业率% × 劳动力千人）——按月对齐取三者共有最新月
  const bvKeys = bvJ.keys.filter((k) => bvL.m.has(k) && lbU.m.has(k));
  const bvVU = bvKeys.length
    ? (bvJ.m.get(bvKeys[bvKeys.length - 1]) as number) /
      (((lbU.m.get(bvKeys[bvKeys.length - 1]) as number) / 100) * (bvL.m.get(bvKeys[bvKeys.length - 1]) as number))
    : null;
  const bvJoLast = bvJ.vals.length ? bvJ.vals[bvJ.vals.length - 1] / 1000 : null;
  const bvQuits = bvQ.vals.length ? bvQ.vals[bvQ.vals.length - 1] : null;
  const bvHLast = bvH.vals.length ? bvH.vals[bvH.vals.length - 1] : null;
  const bvH3 = bvH.vals.length >= 4 ? bvH.vals[bvH.vals.length - 1] - bvH.vals[bvH.vals.length - 4] : null;

  // v83 财政赤字族（利息负担/债务/赤字/GDP 季频 + GS10 复用 jpUs → r−g 滚雪球计）
  const fbQ = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const fbIb = fbQ(useIndicatorSeries("INTEREST_BURDEN", { limit: 400 }).data?.observations ?? []);
  const fbDebt = fbQ(useIndicatorSeries("US_DEBT_GDP", { limit: 400 }).data?.observations ?? []);
  const fbD = fbQ(useIndicatorSeries("FED_DEFICIT", { limit: 400 }).data?.observations ?? []);
  const fbG = fbQ(useIndicatorSeries("GDP", { limit: 400 }).data?.observations ?? []);
  const fbKeys = fbIb.keys.filter((k) => fbDebt.m.has(k) && fbG.m.has(k) && jpUs.m.has(k));
  const fbK = fbKeys.length ? fbKeys[fbKeys.length - 1] : null;
  const fbIbLast = fbK ? (fbIb.m.get(fbK) as number) : null;
  const fbDebtLast = fbK ? (fbDebt.m.get(fbK) as number) : null;
  // g = 名义 GDP 同季 YoY（日历配对：4 季前 = 去年同月）；赤字源序列为负，翻正
  const fbPk = fbK ? String(Number(fbK.slice(0, 4)) - 1) + fbK.slice(4) : null;
  const fbGY =
    fbK && fbPk && fbG.m.has(fbPk) && (fbG.m.get(fbPk) as number) !== 0
      ? ((fbG.m.get(fbK) as number) / (fbG.m.get(fbPk) as number) - 1) * 100
      : null;
  // GS10 取该季三月均值（季键 YYYY-04=Q2 等，与电池 QE.mean 对齐）
  const fbGs = (() => {
    if (!fbK) return null;
    const qm: number[] = [];
    const mo = Number(fbK.slice(5, 7));
    const starts = mo === 1 ? 1 : mo === 4 ? 4 : mo === 7 ? 7 : mo === 10 ? 10 : 0;
    if (!starts) return fbK && jpUs.m.has(fbK) ? (jpUs.m.get(fbK) as number) : null;
    for (let j = 0; j < 3; j++) {
      const mm = starts + j;
      const k = fbK.slice(0, 4) + "-" + String(mm).padStart(2, "0");
      const v = jpUs.m.get(k);
      if (v !== undefined) qm.push(v);
    }
    return qm.length ? qm.reduce((a, x) => a + x, 0) / qm.length : null;
  })();
  const fbRg = fbGs !== null && fbGY !== null ? fbGs - fbGY : null;
  const fbDefR =
    fbK && fbD.m.has(fbK) && (fbG.m.get(fbK) as number) !== 0
      ? (-(fbD.m.get(fbK) as number) / (fbG.m.get(fbK) as number)) * 100
      : null;

  // v84 货币流通速度族（M2_VELOCITY 季频 + M2/CPIAUCSL 月频 → 季末月对齐 + GDP → MV 动量）
  const vvQ = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  // 季起始键 01/04/07/10 → 季末月键 03/06/09/12（月频序列对齐用）
  const vvQEnd = (k: string) => {
    const mo = Number(k.slice(5, 7));
    const em = mo === 1 ? "03" : mo === 4 ? "06" : mo === 7 ? "09" : mo === 10 ? "12" : "";
    return em ? k.slice(0, 4) + "-" + em : k;
  };
  const vvV = vvQ(useIndicatorSeries("M2_VELOCITY", { limit: 400 }).data?.observations ?? []);
  const vvM = vvQ(useIndicatorSeries("M2", { limit: 1000 }).data?.observations ?? []);
  const vvC = vvQ(useIndicatorSeries("CPIAUCSL", { limit: 1000 }).data?.observations ?? []);
  const vvOg = vvQ(useIndicatorSeries("OUTPUT_GAP", { limit: 400 }).data?.observations ?? []);
  const vvKeys = vvV.keys.filter((k) => vvM.m.has(vvQEnd(k)) && vvM.m.has(vvQEnd(String(Number(k.slice(0, 4)) - 1) + k.slice(4))) && vvV.m.has(String(Number(k.slice(0, 4)) - 1) + k.slice(4)));
  const vvK = vvKeys.length ? vvKeys[vvKeys.length - 1] : null;
  const vvVLast = vvK ? (vvV.m.get(vvK) as number) : null;
  const vvPk = vvK ? String(Number(vvK.slice(0, 4)) - 1) + vvK.slice(4) : null;
  const vvV4 = vvK && vvPk && (vvV.m.get(vvPk) as number) !== 0 ? ((vvV.m.get(vvK) as number) / (vvV.m.get(vvPk) as number) - 1) * 100 : null;
  const vvM4 =
    vvK && vvPk && vvM.m.has(vvQEnd(vvK)) && vvM.m.has(vvQEnd(vvPk)) && (vvM.m.get(vvQEnd(vvPk)) as number) !== 0
      ? ((vvM.m.get(vvQEnd(vvK)) as number) / (vvM.m.get(vvQEnd(vvPk)) as number) - 1) * 100
      : null;
  const vvMv = vvM4 !== null && vvV4 !== null ? vvM4 + vvV4 : null;
  const vvCpi =
    vvK && vvPk && vvC.m.has(vvQEnd(vvK)) && vvC.m.has(vvQEnd(vvPk)) && (vvC.m.get(vvQEnd(vvPk)) as number) !== 0
      ? ((vvC.m.get(vvQEnd(vvK)) as number) / (vvC.m.get(vvQEnd(vvPk)) as number) - 1) * 100
      : null;
  const vvOgLast = vvK && vvOg.m.has(vvK) ? (vvOg.m.get(vvK) as number) : null;

  // v85 曲线倒挂族（2s10s/DGS 三点/FF → un-inversion 计时器 + butterfly）
  const cvM = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const cvSp = cvM(useIndicatorSeries("US_2Y10Y_SPREAD", { limit: 1600 }).data?.observations ?? []);
  const cv2 = cvM(useIndicatorSeries("DGS2", { limit: 1600 }).data?.observations ?? []);
  const cv10 = cvM(useIndicatorSeries("DGS10", { limit: 1600 }).data?.observations ?? []);
  const cv30 = cvM(useIndicatorSeries("DGS30", { limit: 1600 }).data?.observations ?? []);
  const cvFf = cvM(useIndicatorSeries("FEDFUNDS", { limit: 900 }).data?.observations ?? []);
  const cvKeys = cvSp.keys.filter((k) => cv10.m.has(k) && cv30.m.has(k) && cv2.m.has(k));
  const cvK = cvKeys.length ? cvKeys[cvKeys.length - 1] : null;
  const cvSpLast = cvK ? (cvSp.m.get(cvK) as number) : null;
  const cvD12 = cvSp.vals.length >= 13 ? cvSp.vals[cvSp.vals.length - 1] - cvSp.vals[cvSp.vals.length - 13] : null;
  const cvBf = (() => {
    if (!cvK) return null;
    const a = cv30.m.get(cvK), b = cv10.m.get(cvK), c = cv2.m.get(cvK);
    if (a === undefined || b === undefined || c === undefined) return null;
    return a - b - (b - c);
  })();
  const cvG10 = cvK && cv10.m.has(cvK) ? (cv10.m.get(cvK) as number) : null;
  const cvG2 = cvK && cv2.m.has(cvK) ? (cv2.m.get(cvK) as number) : null;
  const cvG30 = cvK && cv30.m.has(cvK) ? (cv30.m.get(cvK) as number) : null;
  const cvFfLast = cvFf.vals.length ? cvFf.vals[cvFf.vals.length - 1] : null;
  const cvWasInv = cvSp.vals.length >= 13 ? cvSp.vals[cvSp.vals.length - 13] < 0 : false;

  // v86 住房族（HOUST/PERMITS 月末 + MORTGAGE30 周频月均 → 利率传导计）
  const hsMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const hsH = hsMonthLast(useIndicatorSeries("HOUST", { limit: 900 }).data?.observations ?? []);
  const hsP = hsMonthLast(useIndicatorSeries("PERMITS", { limit: 900 }).data?.observations ?? []);
  const hsMMean = (obs: { timestamp: string; value: string | null }[]) => {
    const sum = new Map<string, number>();
    const cnt = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      const k = o.timestamp.slice(0, 7);
      sum.set(k, (sum.get(k) ?? 0) + Number(o.value));
      cnt.set(k, (cnt.get(k) ?? 0) + 1);
    });
    const keys = Array.from(cnt.keys()).sort();
    const m = new Map<string, number>();
    keys.forEach((k) => m.set(k, (sum.get(k) as number) / (cnt.get(k) as number)));
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const hsM = hsMMean(useIndicatorSeries("MORTGAGE30", { limit: 3000 }).data?.observations ?? []);
  const hsYoyOf = (vals: number[], keys: string[], i: number) => {
    const pk = String(Number(keys[i].slice(0, 4)) - 1) + keys[i].slice(4);
    const j = keys.indexOf(pk);
    return j >= 0 && vals[j] !== 0 ? (vals[i] / vals[j] - 1) * 100 : null;
  };
  const hsKeys = hsH.keys.filter((k) => hsP.m.has(k) && hsM.m.has(k) && hsH.keys.indexOf(String(Number(k.slice(0, 4)) - 1) + k.slice(4)) >= 0);
  const hsK = hsKeys.length ? hsKeys[hsKeys.length - 1] : null;
  const hsHy = hsK ? hsYoyOf(hsH.vals, hsH.keys, hsH.keys.indexOf(hsK)) : null;
  const hsPy = hsK ? hsYoyOf(hsP.vals, hsP.keys, hsP.keys.indexOf(hsK)) : null;
  const hsMLast = hsK ? (hsM.m.get(hsK) as number) : null;
  const hsMD12 = (() => {
    if (!hsK) return null;
    const pk = String(Number(hsK.slice(0, 4)) - 1) + hsK.slice(4);
    if (!hsM.m.has(pk)) return null;
    return (hsM.m.get(hsK) as number) - (hsM.m.get(pk) as number);
  })();

  // v87 实体活动综合族（CFNAI/ISM 月 + INDPRO 月末 → CFNAI-MA3 官方带衰退计）
  const raMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const raCf = raMonthLast(useIndicatorSeries("CFNAI", { limit: 900 }).data?.observations ?? []);
  const raPmi = raMonthLast(useIndicatorSeries("US_ISM_PMI", { limit: 900 }).data?.observations ?? []);
  const raIp = raMonthLast(useIndicatorSeries("INDPRO", { limit: 900 }).data?.observations ?? []);
  const raCf3 = raCf.vals.length >= 3 ? raCf.vals.slice(-3).reduce((a, b) => a + b, 0) / 3 : null;
  const raCfLast = raCf.vals.length ? raCf.vals[raCf.vals.length - 1] : null;
  const raPmiLast = raPmi.vals.length ? raPmi.vals[raPmi.vals.length - 1] : null;
  const raIpY = (() => {
    if (!raIp.keys.length) return null;
    const k = raIp.keys[raIp.keys.length - 1];
    const pk = String(Number(k.slice(0, 4)) - 1) + k.slice(4);
    const a = raIp.m.get(k);
    const b = raIp.m.get(pk);
    return a !== undefined && b !== undefined && b !== 0 ? (a / b - 1) * 100 : null;
  })();

  // v88 信贷周期族（CONSUMER_CREDIT 月末 + BANK_CREDIT 周频月均 + CREDIT_TO_GDP 季频 → 金融化计）
  const bkMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const bkMean = (obs: { timestamp: string; value: string | null }[]) => {
    const sum = new Map<string, number>();
    const cnt = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      const k = o.timestamp.slice(0, 7);
      sum.set(k, (sum.get(k) ?? 0) + Number(o.value));
      cnt.set(k, (cnt.get(k) ?? 0) + 1);
    });
    const keys = Array.from(cnt.keys()).sort();
    const m = new Map<string, number>();
    keys.forEach((k) => m.set(k, (sum.get(k) as number) / (cnt.get(k) as number)));
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const bkCc = bkMonthLast(useIndicatorSeries("CONSUMER_CREDIT", { limit: 900 }).data?.observations ?? []);
  const bkBc = bkMean(useIndicatorSeries("BANK_CREDIT", { limit: 900 }).data?.observations ?? []);
  const bkCg = bkMean(useIndicatorSeries("CREDIT_TO_GDP", { limit: 900 }).data?.observations ?? []);
  const bkYoyOf = (vals: number[], keys: string[], i: number) => {
    const pk = String(Number(keys[i].slice(0, 4)) - 1) + keys[i].slice(4);
    const j = keys.indexOf(pk);
    return j >= 0 && vals[j] !== 0 ? (vals[i] / vals[j] - 1) * 100 : null;
  };
  const bkCcKeys = bkCc.keys.filter((k) => bkCc.keys.indexOf(String(Number(k.slice(0, 4)) - 1) + k.slice(4)) >= 0);
  const bkCcK = bkCcKeys.length ? bkCcKeys[bkCcKeys.length - 1] : null;
  const bkCcY = bkCcK ? bkYoyOf(bkCc.vals, bkCc.keys, bkCc.keys.indexOf(bkCcK)) : null;
  const bkBcY = (() => {
    if (!bkBc.keys.length) return null;
    const i = bkBc.keys.length - 1;
    return bkYoyOf(bkBc.vals, bkBc.keys, i);
  })();
  const bkGap = (() => {
    // 季频腿：取最近 40 个季度观测（约 10 年）滚动均值缺口
    const q = bkCg.vals;
    if (q.length < 20) return null;
    const last = q[q.length - 1];
    const win = q.slice(-40);
    return win.length >= 20 ? last - win.reduce((a, b) => a + b, 0) / win.length : null;
  })();
  const bkCgLast = bkCg.vals.length ? bkCg.vals[bkCg.vals.length - 1] : null;

  // v89 核心通胀族（PCEPILFE/PCEPI 月末 → 供给冲击计；DURABLES_PCE 真实耐用品）
  const pcMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const pcCore = pcMonthLast(useIndicatorSeries("PCEPILFE", { limit: 900 }).data?.observations ?? []);
  const pcTot = pcMonthLast(useIndicatorSeries("PCEPI", { limit: 900 }).data?.observations ?? []);
  const pcDur = pcMonthLast(useIndicatorSeries("DURABLES_PCE", { limit: 900 }).data?.observations ?? []);
  const pcYoyOf = (vals: number[], keys: string[], i: number) => {
    const pk = String(Number(keys[i].slice(0, 4)) - 1) + keys[i].slice(4);
    const j = keys.indexOf(pk);
    return j >= 0 && vals[j] !== 0 ? (vals[i] / vals[j] - 1) * 100 : null;
  };
  const pcKeys = pcCore.keys.filter(
    (k) => pcTot.m.has(k) && pcDur.m.has(k) && pcCore.keys.indexOf(String(Number(k.slice(0, 4)) - 1) + k.slice(4)) >= 0
      && pcTot.m.has(String(Number(k.slice(0, 4)) - 1) + k.slice(4)) && pcDur.m.has(String(Number(k.slice(0, 4)) - 1) + k.slice(4)));
  const pcK = pcKeys.length ? pcKeys[pcKeys.length - 1] : null;
  const pcCoreY = pcK ? pcYoyOf(pcCore.vals, pcCore.keys, pcCore.keys.indexOf(pcK)) : null;
  const pcTotY = pcK ? pcYoyOf(pcTot.vals, pcTot.keys, pcTot.keys.indexOf(pcK)) : null;
  const pcSc = pcCoreY !== null && pcTotY !== null ? pcTotY - pcCoreY : null;
  const pcDurRY = (() => {
    if (!pcK) return null;
    const pk = String(Number(pcK.slice(0, 4)) - 1) + pcK.slice(4);
    const aT = pcTot.m.get(pcK), bT = pcTot.m.get(pk);
    const aD = pcDur.m.get(pcK), bD = pcDur.m.get(pk);
    if (aT === undefined || bT === undefined || aD === undefined || bD === undefined || bD / bT === 0) return null;
    return ((aD / aT) / (bD / bT) - 1) * 100;
  })();

  // v90 企业利润族（CORP_PROFITS/GDP 季频 → 资本份额计）
  const pfQLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const pfCp = pfQLast(useIndicatorSeries("CORP_PROFITS", { limit: 400 }).data?.observations ?? []);
  const pfG = pfQLast(useIndicatorSeries("GDP", { limit: 400 }).data?.observations ?? []);
  const pfKeys = pfCp.keys.filter(
    (k) => pfG.m.has(k) && pfCp.keys.indexOf(String(Number(k.slice(0, 4)) - 1) + k.slice(4)) >= 0);
  const pfK = pfKeys.length ? pfKeys[pfKeys.length - 1] : null;
  const pfY = (() => {
    if (!pfK) return null;
    const pk = String(Number(pfK.slice(0, 4)) - 1) + pfK.slice(4);
    const a = pfCp.m.get(pfK), b = pfCp.m.get(pk);
    return a !== undefined && b !== undefined && b !== 0 ? (a / b - 1) * 100 : null;
  })();
  const pfShare = (() => {
    if (!pfK) return null;
    const a = pfCp.m.get(pfK), g = pfG.m.get(pfK);
    return a !== undefined && g !== undefined && g !== 0 ? (a / g) * 100 : null;
  })();
  const pfSharePct = (() => {
    // 80 年全史分位：用全量 keys 计算（利润/份额比历史）
    if (!pfCp.keys.length) return null;
    const rows: number[] = [];
    pfCp.keys.forEach((k) => {
      const g = pfG.m.get(k);
      const p = pfCp.m.get(k);
      if (g !== undefined && p !== undefined && g !== 0) rows.push((p / g) * 100);
    });
    if (!rows.length || pfShare === null) return null;
    return (rows.filter((x) => x <= pfShare).length / rows.length) * 100;
  })();

  // v91 中美联动族（CN_SHCOMP/US_SPX 月末 → 滚动相关 + 相对比值脱钩计）
  const lnMonthLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const lnSh = lnMonthLast(useIndicatorSeries("CN_SHCOMP", { limit: 900 }).data?.observations ?? []);
  const lnSpx = lnMonthLast(useIndicatorSeries("US_SPX", { limit: 900 }).data?.observations ?? []);
  const lnKeys = lnSh.keys.filter((k) => lnSpx.m.has(k));
  const lnK = lnKeys.length ? lnKeys[lnKeys.length - 1] : null;
  const lnCorr = (() => {
    if (lnKeys.length < 14) return null;
    const ks = lnKeys.slice(-13); // 当月 + 前 12 月
    const a: number[] = [], u: number[] = [];
    ks.forEach((k, i) => {
      if (i === 0) return;
      const pk = ks[i - 1];
      const a0 = lnSh.m.get(pk), a1 = lnSh.m.get(k), u0 = lnSpx.m.get(pk), u1 = lnSpx.m.get(k);
      if (a0 !== undefined && a1 !== undefined && u0 !== undefined && u1 !== undefined && a0 !== 0 && u0 !== 0) {
        a.push(a1 / a0 - 1);
        u.push(u1 / u0 - 1);
      }
    });
    if (a.length < 10) return null;
    const ma = a.reduce((x, y) => x + y, 0) / a.length;
    const mu = u.reduce((x, y) => x + y, 0) / u.length;
    let cov = 0, va = 0, vu = 0;
    for (let i = 0; i < a.length; i++) {
      cov += (a[i] - ma) * (u[i] - mu);
      va += (a[i] - ma) ** 2;
      vu += (u[i] - mu) ** 2;
    }
    return va > 0 && vu > 0 ? cov / Math.sqrt(va * vu) : null;
  })();
  const lnRatio = (() => {
    if (!lnK) return null;
    const a = lnSh.m.get(lnK), u = lnSpx.m.get(lnK);
    return a !== undefined && u !== undefined && u !== 0 ? a / u : null;
  })();
  const lnRatioPct = (() => {
    // 22 年可评窗滚动分位（全史 20/80 线 0.84/2.06 由 battery 定）
    if (lnRatio === null) return null;
    const rows: number[] = [];
    lnKeys.forEach((k) => {
      const a = lnSh.m.get(k), u = lnSpx.m.get(k);
      if (a !== undefined && u !== undefined && u !== 0) rows.push(a / u);
    });
    if (!rows.length) return null;
    return (rows.filter((x) => lnRatio !== null && x <= lnRatio).length / rows.length) * 100;
  })();
  const lnSh12 = lnKeys.length >= 13 ? (lnSh.m.get(lnK as string) as number) / (lnSh.m.get(lnKeys[lnKeys.length - 13]) as number) - 1 : null;
  const lnSpx12 = lnKeys.length >= 13 ? (lnSpx.m.get(lnK as string) as number) / (lnSpx.m.get(lnKeys[lnKeys.length - 13]) as number) - 1 : null;

  // v92 估值世纪钟族（BUFFETT 巴菲特指标/EARNINGS_YIELD 季频 1947+ 315 季 × GS10 → 棘轮计）
  const bfQLast = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value)); // 季频 → 月键，末月即季值
    });
    const keys = Array.from(m.keys()).sort();
    return { m, keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const bfBf = bfQLast(useIndicatorSeries("BUFFETT", { limit: 400 }).data?.observations ?? []);
  const bfEy = bfQLast(useIndicatorSeries("EARNINGS_YIELD", { limit: 400 }).data?.observations ?? []);
  const bfGs = bfQLast(useIndicatorSeries("GS10", { limit: 120 }).data?.observations ?? []);
  const bfLast = bfBf.vals.length ? bfBf.vals[bfBf.vals.length - 1] : null;
  const bfPct = bfLast !== null && bfBf.vals.length > 24 ? (bfBf.vals.filter((x) => bfLast !== null && x <= bfLast).length / bfBf.vals.length) * 100 : null;
  const bfEyLast = bfEy.vals.length ? bfEy.vals[bfEy.vals.length - 1] : null;
  const bfGsLast = bfGs.vals.length ? bfGs.vals[bfGs.vals.length - 1] : null;
  const bfFed = bfEyLast !== null && bfGsLast !== null ? bfEyLast - bfGsLast : null;

  // v93 生产率族（PROD_NFB 生产率/ULC_NFB 单位劳动成本/REAL_COMP 实际报酬，季频 1947+ 319 季 → 引擎计；季度取数复用 v92 的 bfQLast）
  const prProd = bfQLast(useIndicatorSeries("PROD_NFB", { limit: 400 }).data?.observations ?? []);
  const prUlc = bfQLast(useIndicatorSeries("ULC_NFB", { limit: 400 }).data?.observations ?? []);
  const prComp = bfQLast(useIndicatorSeries("REAL_COMP", { limit: 400 }).data?.observations ?? []);
  const prYoY = (vals: number[]) => (vals.length >= 5 ? (vals[vals.length - 1] / vals[vals.length - 5] - 1) * 100 : null);
  const prP4 = prYoY(prProd.vals);
  const prU4 = prYoY(prUlc.vals);
  const prC4 = prYoY(prComp.vals);
  const prP4Series = prProd.vals.length >= 5 ? prProd.vals.slice(4).map((v, i) => (v / prProd.vals[i] - 1) * 100) : [];
  const prLabMonths = prComp.keys.filter((k) => prProd.m.has(k));
  const prLabSeries = prLabMonths.map((k) => ((prComp.m.get(k) as number) / (prProd.m.get(k) as number)) * 100);
  const prLabLast = prLabSeries.length ? prLabSeries[prLabSeries.length - 1] : null;
  const prLabPct = prLabLast !== null && prLabSeries.length > 24 ? (prLabSeries.filter((x) => prLabLast !== null && x <= prLabLast).length / prLabSeries.length) * 100 : null;
  const prGap = prP4 !== null && prC4 !== null ? prP4 - prC4 : null;

  // v94 政策利率族（FEDFUNDS 1954+ 868 月 72 年 × CPIAUCSL × GS10 → 驼峰计；尾部对齐后求实际利率/规则残差/期限溢价）
  const irFf = obsToNums(useIndicatorSeries("FEDFUNDS", { limit: 900 }).data?.observations);
  const irCpi = obsToNums(useIndicatorSeries("CPIAUCSL", { limit: 900 }).data?.observations);
  const irGs = obsToNums(useIndicatorSeries("GS10", { limit: 900 }).data?.observations);
  const irN = Math.min(irFf.length, irCpi.length, irGs.length);
  const irFfLast = irN >= 13 ? irFf[irFf.length - 1] : null;
  const irCpi12 = irN >= 13 ? (irCpi[irCpi.length - 1] / irCpi[irCpi.length - 13] - 1) * 100 : null;
  const irGsLast = irN >= 1 ? irGs[irGs.length - 1] : null;
  const irR = irFfLast !== null && irCpi12 !== null ? irFfLast - irCpi12 : null;
  const irTaylor = irR !== null ? irR - 2 : null;
  const irTp = irFfLast !== null && irGsLast !== null ? irGsLast - irFfLast : null;
  const irD12 = irN >= 13 ? irFf[irFf.length - 1] - irFf[irFf.length - 13] : null;

  // v95 油价族（WTI 1986+ 40 年 × GASOLINE × NATGAS → 毒带计；日频按月键覆盖即月末值，12 月动量带 + 滚动 60 月分位）
  const olMon = (obs: { timestamp: string; value: string | null }[]) => {
    const m = new Map<string, number>();
    obs.forEach((o) => {
      if (o.value === null) return;
      m.set(o.timestamp.slice(0, 7), Number(o.value));
    });
    const keys = Array.from(m.keys()).sort();
    return { keys, vals: keys.map((k) => m.get(k) as number) };
  };
  const olW = olMon(useIndicatorSeries("WTI", { limit: 8000 }).data?.observations ?? []);
  const olG = olMon(useIndicatorSeries("GASOLINE", { limit: 8000 }).data?.observations ?? []);
  const olNgm = olMon(useIndicatorSeries("NATGAS", { limit: 8000 }).data?.observations ?? []);
  const olWti = olW.vals;
  const olW12 = olW.vals.length >= 13 ? (olW.vals[olW.vals.length - 1] / olW.vals[olW.vals.length - 13] - 1) * 100 : null;
  const olW12Series = olW.vals.length >= 13 ? olW.vals.slice(12).map((v, i) => (v / olW.vals[i] - 1) * 100) : [];
  const olWPct =
    olW12Series.length >= 60
      ? (() => {
          const past = olW12Series.slice(-61, -1);
          return (past.filter((x) => x < (olW12 as number)).length / past.length) * 100;
        })()
      : null;
  const olGas12 = olG.vals.length >= 13 ? (olG.vals[olG.vals.length - 1] / olG.vals[olG.vals.length - 13] - 1) * 100 : null;
  const olNg12 = olNgm.vals.length >= 13 ? (olNgm.vals[olNgm.vals.length - 13] ? (olNgm.vals[olNgm.vals.length - 1] / olNgm.vals[olNgm.vals.length - 13] - 1) * 100 : null) : null;

  // v96 汇率族（DEXJPUS×GBPUSD 1971+ 56 年 → 套息风暴计；日频按月键取月末，日元 3 月动量=套息平仓开关，12 月动量与英镑世纪斜坡佐证）
  const fxJ = olMon(useIndicatorSeries("DEXJPUS", { limit: 8000 }).data?.observations ?? []);
  const fxG = olMon(useIndicatorSeries("GBPUSD", { limit: 8000 }).data?.observations ?? []);
  const fxJpy = fxJ.vals;
  const fxJ3 = fxJpy.length >= 4 ? (fxJpy[fxJpy.length - 1] / fxJpy[fxJpy.length - 4] - 1) * 100 : null;
  const fxJ12 = fxJpy.length >= 13 ? (fxJpy[fxJpy.length - 1] / fxJpy[fxJpy.length - 13] - 1) * 100 : null;
  const fxJ3Series = fxJpy.length >= 4 ? fxJpy.slice(3).map((v, i) => (v / fxJpy[i] - 1) * 100) : [];
  const fxG12 = fxG.vals.length >= 13 ? (fxG.vals[fxG.vals.length - 1] / fxG.vals[fxG.vals.length - 13] - 1) * 100 : null;

  // v97 公司债世纪族（AAA/BAA 1919+ 107 年月频 → 世纪利差计；两腿同月频同端点尾对齐，质量利差 + 全史分位 + 12 月 Δ）
  const cbAaa = obsToNums(useIndicatorSeries("AAA_YIELD", { limit: 1400 }).data?.observations ?? []);
  const cbBaa = obsToNums(useIndicatorSeries("BAA_YIELD", { limit: 1400 }).data?.observations ?? []);
  const cbN = Math.min(cbAaa.length, cbBaa.length);
  const cbSpreadSeries: number[] = [];
  for (let i = 0; i < cbN; i++) {
    const a = cbAaa[cbAaa.length - 1 - i];
    const b = cbBaa[cbBaa.length - 1 - i];
    cbSpreadSeries.unshift(b - a);
  }
  const cbSpread = cbSpreadSeries.length ? cbSpreadSeries[cbSpreadSeries.length - 1] : null;
  const cbPct =
    cbSpread !== null && cbSpreadSeries.length > 60
      ? (cbSpreadSeries.filter((x) => x < cbSpread).length / cbSpreadSeries.length) * 100
      : null;
  const cbD12 = cbSpreadSeries.length >= 13 ? cbSpreadSeries[cbSpreadSeries.length - 1] - cbSpreadSeries[cbSpreadSeries.length - 13] : null;
  const cbBaaLast = cbBaa.length ? cbBaa[cbBaa.length - 1] : null;

  // v98 工业百年族（INDPRO 1919+ 107 年 × MFG_WEEKLY_HOURS × PAYEMS × PPI → 工业收缩计；月频腿，IP 12 月动量带 + 工时/非农/PPI 画像）
  const inIp = obsToNums(useIndicatorSeries("INDPRO", { limit: 1400 }).data?.observations ?? []);
  const inWh = obsToNums(useIndicatorSeries("MFG_WEEKLY_HOURS", { limit: 1200 }).data?.observations ?? []);
  const inPe = obsToNums(useIndicatorSeries("PAYEMS", { limit: 1200 }).data?.observations ?? []);
  const inPpi = obsToNums(useIndicatorSeries("PPI", { limit: 1400 }).data?.observations ?? []);
  const inIpy = inIp.length >= 13 ? (inIp[inIp.length - 1] / inIp[inIp.length - 13] - 1) * 100 : null;
  const inIpySeries = inIp.length >= 13 ? inIp.slice(12).map((v, i) => (v / inIp[i] - 1) * 100) : [];
  const inWh12 = inWh.length >= 13 ? inWh[inWh.length - 1] - inWh[inWh.length - 13] : null;
  const inPe12 = inPe.length >= 13 ? (inPe[inPe.length - 1] / inPe[inPe.length - 13] - 1) * 100 : null;
  const inPpi12 = inPpi.length >= 13 ? (inPpi[inPpi.length - 1] / inPpi[inPpi.length - 13] - 1) * 100 : null;

  // v99 家庭部门族（PSAVERT 1959+ 68 年 × REAL_DISP_INCOME × CONSUMER_CREDIT 1943+ 84 年 → 家庭弹药计；月频腿，储蓄率水平带 + 收入/信贷 12 月画像）
  const psvSav = obsToNums(useIndicatorSeries("PSAVERT", { limit: 900 }).data?.observations ?? []);
  const psvInc = obsToNums(useIndicatorSeries("REAL_DISP_INCOME", { limit: 900 }).data?.observations ?? []);
  const psvCc = obsToNums(useIndicatorSeries("CONSUMER_CREDIT", { limit: 1100 }).data?.observations ?? []);
  const psvSavLast = psvSav.length ? psvSav[psvSav.length - 1] : null;
  const psvSavPct = psvSav.length && psvSavLast !== null ? (psvSav.filter((v) => v < psvSavLast).length / psvSav.length) * 100 : null;
  const psvInc12 = psvInc.length >= 13 ? (psvInc[psvInc.length - 1] / psvInc[psvInc.length - 13] - 1) * 100 : null;
  const psvCc12 = psvCc.length >= 13 ? (psvCc[psvCc.length - 1] / psvCc[psvCc.length - 13] - 1) * 100 : null;

  // v100 复合共振族（百族收官）：八旗标全部复用页内既有 hooks（v36 VIX/v95 油/v97 利差/v98 IP/v99 信贷与储蓄），零新数据线——危险共振 D1~D4 与买点共振 P1~P4 计数
  const rsD1 = olW12 !== null && olW12 > 20;
  const rsD2 = inIpy !== null && inIpy >= 5;
  const rsD3 = psvCc12 !== null && psvCc12 > 8;
  const rsD4 = psvSavLast !== null && psvSavLast < 3;
  const rsP1 = vixLast !== null && vixLast > 40;
  const rsP2 = cbSpread !== null && cbSpread > 2.5;
  const rsP3 = olW12 !== null && olW12 < -20;
  const rsP4 = inIpy !== null && inIpy < -5;
  const rsDn = (rsD1 ? 1 : 0) + (rsD2 ? 1 : 0) + (rsD3 ? 1 : 0) + (rsD4 ? 1 : 0);
  const rsPn = (rsP1 ? 1 : 0) + (rsP2 ? 1 : 0) + (rsP3 ? 1 : 0) + (rsP4 ? 1 : 0);

  // v101 财政世纪族（FED_OUTLAYS/RECEIPTS 1947+ 79 年季 × US_DEBT 1966+ × GDPC1×GDP_POTENTIAL 产出缺口 → 财政世纪计；季频腿，盈余率带 + 债务/缺口画像）
  const fsOut = obsToNums(useIndicatorSeries("FED_OUTLAYS_M", { limit: 400 }).data?.observations ?? []);
  const fsRct = obsToNums(useIndicatorSeries("FED_RECEIPTS_M", { limit: 400 }).data?.observations ?? []);
  const fsGdp = obsToNums(useIndicatorSeries("GDP", { limit: 400 }).data?.observations ?? []);
  const fsDebt = obsToNums(useIndicatorSeries("US_DEBT", { limit: 400 }).data?.observations ?? []);
  const fsRgd = obsToNums(useIndicatorSeries("GDPC1", { limit: 400 }).data?.observations ?? []);
  const fsPot = obsToNums(useIndicatorSeries("GDP_POTENTIAL", { limit: 400 }).data?.observations ?? []);
  const fsNq = Math.min(fsOut.length, fsRct.length, fsGdp.length);
  const fsDefSeries: number[] = [];
  for (let i = 0; i < fsNq; i++) {
    const o = fsOut[fsOut.length - 1 - i];
    const r = fsRct[fsRct.length - 1 - i];
    const g = fsGdp[fsGdp.length - 1 - i];
    if (g > 0) fsDefSeries.unshift(((r - o) / g) * 100);
  }
  const fsDef = fsDefSeries.length ? fsDefSeries[fsDefSeries.length - 1] : null;
  const fsDebtG = fsDebt.length && fsGdp.length && fsGdp[fsGdp.length - 1] > 0 ? (fsDebt[fsDebt.length - 1] / 1000 / fsGdp[fsGdp.length - 1]) * 100 : null;
  const fsGap = fsRgd.length && fsPot.length && fsPot[fsPot.length - 1] > 0 ? (fsRgd[fsRgd.length - 1] / fsPot[fsPot.length - 1] - 1) * 100 : null;
  const fsOutY = fsOut.length >= 5 ? (fsOut[fsOut.length - 1] / fsOut[fsOut.length - 5] - 1) * 100 : null;

  // v102 国际验证族（JP_N225 日经 1949+ 78 年 FRED 镜像 × EA_HICP × JP_10Y × DE_10Y → 定律出境计；
  // 美国定律的跨国审判：反向恐慌失效 × 水平不择时复制）
  const ivN225 = obsToNums(useIndicatorSeries("JP_N225", { limit: 600 }).data?.observations ?? []);
  const ivEaHicp = obsToNums(useIndicatorSeries("EA_HICP", { limit: 400 }).data?.observations ?? []);
  const ivJp10 = obsToNums(useIndicatorSeries("JP_10Y", { limit: 400 }).data?.observations ?? []);
  const ivDe10 = obsToNums(useIndicatorSeries("DE_10Y", { limit: 400 }).data?.observations ?? []);
  const ivChg12 = ivN225.length >= 253 ? (ivN225[ivN225.length - 1] / ivN225[ivN225.length - 253] - 1) * 100 : null;
  const ivVol63 = (() => {
    if (ivN225.length < 64) return null;
    const rets: number[] = [];
    for (let i = ivN225.length - 63; i < ivN225.length; i++) rets.push(ivN225[i] / ivN225[i - 1] - 1);
    const mu = rets.reduce((a, b) => a + b, 0) / rets.length;
    const varr = rets.reduce((a, b) => a + (b - mu) ** 2, 0) / (rets.length - 1);
    return Math.sqrt(varr) * Math.sqrt(252) * 100;
  })();
  const ivMa200 = ivN225.length >= 200 ? (ivN225[ivN225.length - 1] / (ivN225.slice(-200).reduce((a, b) => a + b, 0) / 200) - 1) * 100 : null;
  const ivEaCpi12 = ivEaHicp.length >= 13 ? (ivEaHicp[ivEaHicp.length - 1] / ivEaHicp[ivEaHicp.length - 13] - 1) * 100 : null;
  const ivJp10Last = ivJp10.length ? ivJp10[ivJp10.length - 1] : null;
  const ivDe10Last = ivDe10.length ? ivDe10[ivDe10.length - 1] : null;

  // v103 外储长波族（CN_FX_RESERVES 1978+ 48 年 × CN_GOLD_RESERVES × IMF_GOLD × USDCNY × 基础货币 → 外储长波计；
  // 热钱-股市 V 型、外储→汇率传导律、金储世纪转向）
  const rxFx = obsToNums(useIndicatorSeries("CN_FX_RESERVES", { limit: 600 }).data?.observations ?? []);
  const rxGold = obsToNums(useIndicatorSeries("CN_GOLD_RESERVES", { limit: 600 }).data?.observations ?? []);
  const rxGp = obsToNums(useIndicatorSeries("IMF_GOLD", { limit: 600 }).data?.observations ?? []);
  const rxCny = obsToNums(useIndicatorSeries("USDCNY", { limit: 300 }).data?.observations ?? []);
  const rxBase = obsToNums(useIndicatorSeries("CN_PBOC_BASE_MONEY", { limit: 600 }).data?.observations ?? []);
  const rxFx12 = rxFx.length >= 13 ? (rxFx[rxFx.length - 1] / rxFx[rxFx.length - 13] - 1) * 100 : null;
  const rxCny12 = rxCny.length >= 13 ? (rxCny[rxCny.length - 1] / rxCny[rxCny.length - 13] - 1) * 100 : null;
  const rxGoldShare = (() => {
    if (!rxFx.length || !rxGold.length || !rxGp.length) return null;
    return (rxGold[rxGold.length - 1] * 1e4 * rxGp[rxGp.length - 1] / 1e8 / rxFx[rxFx.length - 1]) * 100;
  })();
  const rxCover = (() => {
    if (!rxFx.length || !rxBase.length || !rxBase[rxBase.length - 1]) return null;
    return (rxFx[rxFx.length - 1] / (rxBase[rxBase.length - 1] / 7.2)) * 100;
  })();

  // v104 欧洲世纪面板族（OECD 股指月度镜像 FR/GB/DE/EZ 39-72 年 → 欧洲世纪计；
  // 反向恐慌族欧洲复活、波动恐慌四国全活、10 月均线冷带跑赢热带）
  const epFr = obsToNums(useIndicatorSeries("FR_SP", { limit: 900 }).data?.observations ?? []);
  const epGb = obsToNums(useIndicatorSeries("GB_SP", { limit: 900 }).data?.observations ?? []);
  const epDe = obsToNums(useIndicatorSeries("DE_SP", { limit: 900 }).data?.observations ?? []);
  const epFr12 = epFr.length >= 13 ? (epFr[epFr.length - 1] / epFr[epFr.length - 13] - 1) * 100 : null;
  const epGb12 = epGb.length >= 13 ? (epGb[epGb.length - 1] / epGb[epGb.length - 13] - 1) * 100 : null;
  const epDe12 = epDe.length >= 13 ? (epDe[epDe.length - 1] / epDe[epDe.length - 13] - 1) * 100 : null;

  // v105 大宗商品世纪族（IMF PCPS 14 商品 1992-2026 同窗面板 → 商品世纪计；
  // 商品实际世纪回报榜、中美镜像传导、螺纹钢毒带、均值回归律）
  const cmCu = obsToNums(useIndicatorSeries("IMF_COPPER", { limit: 450 }).data?.observations ?? []);
  const cmOil = obsToNums(useIndicatorSeries("IMF_OIL", { limit: 450 }).data?.observations ?? []);
  const cmGold = obsToNums(useIndicatorSeries("IMF_GOLD", { limit: 450 }).data?.observations ?? []);
  const cmWheat = obsToNums(useIndicatorSeries("IMF_WHEAT", { limit: 450 }).data?.observations ?? []);
  const cmIron = obsToNums(useIndicatorSeries("IMF_IRON", { limit: 450 }).data?.observations ?? []);
  const cmCu12 = cmCu.length >= 13 ? (cmCu[cmCu.length - 1] / cmCu[cmCu.length - 13] - 1) * 100 : null;
  const cmOil12 = cmOil.length >= 13 ? (cmOil[cmOil.length - 1] / cmOil[cmOil.length - 13] - 1) * 100 : null;
  const cmGold12 = cmGold.length >= 13 ? (cmGold[cmGold.length - 1] / cmGold[cmGold.length - 13] - 1) * 100 : null;
  const cmWheat12 = cmWheat.length >= 13 ? (cmWheat[cmWheat.length - 1] / cmWheat[cmWheat.length - 13] - 1) * 100 : null;
  const cmIron12 = cmIron.length >= 13 ? (cmIron[cmIron.length - 1] / cmIron[cmIron.length - 13] - 1) * 100 : null;

  // v106 美元周期族（H.10 双边 56 年 + 广义贸易加权美元 → 美元周期计；
  // 金美元镜像死亡、商品负传导、A 股 0/17 弱美元死刑带、利差锚否定）
  const dlDxy = obsToNums(useIndicatorSeries("BROAD_DOLLAR", { limit: 600 }).data?.observations ?? []);
  const dlJpy = obsToNums(useIndicatorSeries("DEXJPUS", { limit: 600 }).data?.observations ?? []);
  const dlGold = obsToNums(useIndicatorSeries("IMF_GOLD", { limit: 450 }).data?.observations ?? []);
  const dlDxy12 = dlDxy.length >= 253 ? (dlDxy[dlDxy.length - 1] / dlDxy[dlDxy.length - 253] - 1) * 100 : null;
  const dlJpy12 = dlJpy.length >= 253 ? (dlJpy[dlJpy.length - 1] / dlJpy[dlJpy.length - 253] - 1) * 100 : null;
  const dlGold12 = dlGold.length >= 13 ? (dlGold[dlGold.length - 1] / dlGold[dlGold.length - 13] - 1) * 100 : null;

  // v107 商品超级周期解剖族（v105 五腿迷你等权的相位钟：偏离 60 月均线 → 超级周期计；
  // 深坑 3 年窗 +20%/96%、中性带=下跌中继、金是唯一动量商品、油铜识别器反转）
  const scLegs = [cmCu, cmOil, cmGold, cmWheat, cmIron];
  const scMini: number[] = [];
  if (scLegs.every((a) => a.length >= 61)) {
    const n = Math.min(...scLegs.map((a) => a.length));
    for (let i = 0; i < n; i++) {
      scMini.push(scLegs.reduce((acc, a) => acc + a[a.length - n + i] / a[a.length - n], 0) / 5);
    }
  }
  const scDevArr: number[] = [];
  for (let i = 60; i < scMini.length; i++) {
    const ma = scMini.slice(i - 60, i).reduce((a, b) => a + b, 0) / 60;
    scDevArr.push((scMini[i] / ma - 1) * 100);
  }
  const scDev = scDevArr.length ? scDevArr[scDevArr.length - 1] : null;
  const scPct = scDev !== null && scDevArr.length > 24 ? (scDevArr.filter((x) => x < scDev).length / scDevArr.length) * 100 : null;

  // v108 金的三重锚族（动量锚×实际利率锚×体制切换 → 金三锚计；
  // 标普熊市带金 +28.1%/100%、实际利率锚 2022+ 翻转、金银比白银信号）
  const gmGold = obsToNums(useIndicatorSeries("IMF_GOLD", { limit: 450 }).data?.observations ?? []);
  const gmCpi = obsToNums(useIndicatorSeries("CPIAUCSL", { limit: 450 }).data?.observations ?? []);
  const gm10y = obsToNums(useIndicatorSeries("DGS10", { limit: 450 }).data?.observations ?? []);
  const gmAu = obsToNums(useIndicatorSeries("CN_GOLD_CLOSE", { limit: 450 }).data?.observations ?? []);
  const gmAg = obsToNums(useIndicatorSeries("CN_AG_CLOSE", { limit: 450 }).data?.observations ?? []);
  const gmGold12 = gmGold.length >= 13 ? (gmGold[gmGold.length - 1] / gmGold[gmGold.length - 13] - 1) * 100 : null;
  const gmMa10 =
    gmGold.length >= 10
      ? gmGold[gmGold.length - 1] > gmGold.slice(-10).reduce((a, b) => a + b, 0) / 10
      : null;
  const gmReal =
    gm10y.length >= 1 && gmCpi.length >= 13
      ? gm10y[gm10y.length - 1] - (gmCpi[gmCpi.length - 1] / gmCpi[gmCpi.length - 13] - 1) * 100
      : null;
  const gmRatio = gmAu.length >= 1 && gmAg.length >= 1 ? (gmAu[gmAu.length - 1] * 1000) / gmAg[gmAg.length - 1] : null;

  // v109 商品波动率结构族（波动冲击×聚集×传染×赌场解剖 → 波动解剖计；
  // 麦高波动 −19.3%/11% 毒 vs 工业品买点、金夏普 0.36 一骑绝尘）
  const volOf = (a: number[]) => {
    const out: number[] = [];
    for (let i = 12; i < a.length; i++) {
      const rs: number[] = [];
      for (let j = i - 11; j <= i; j++) rs.push(a[j] / a[j - 1] - 1);
      const m = rs.reduce((x, y) => x + y, 0) / rs.length;
      out.push(Math.sqrt(rs.reduce((x, y) => x + (y - m) ** 2, 0) / rs.length) * Math.sqrt(12) * 100);
    }
    return out;
  };
  const vlCuVol = volOf(cmCu);
  const vlOilVol = volOf(cmOil);
  const vlWhVol = volOf(cmWheat);
  const vlPct = (arr: number[], v: number) => (arr.filter((x) => x < v).length / arr.length) * 100;
  const vlCuV = vlCuVol.length ? vlCuVol[vlCuVol.length - 1] : null;
  const vlOilV = vlOilVol.length ? vlOilVol[vlOilVol.length - 1] : null;
  const vlWhV = vlWhVol.length ? vlWhVol[vlWhVol.length - 1] : null;
  const vlCuP = vlCuV !== null ? vlPct(vlCuVol, vlCuV) : null;
  const vlOilP = vlOilV !== null ? vlPct(vlOilVol, vlOilV) : null;
  const vlWhP = vlWhV !== null ? vlPct(vlWhVol, vlWhV) : null;

  // v110 股债相关体制族（滚动 36 月 ρ(股,10Y 债) → 对冲健康计；
  // 债券月收益常数久期近似 ret = y/12 − 8·Δy；2022+ ρ 翻正=对冲失效体制）
  const sbBnd = lnMonthLast(useIndicatorSeries("DGS10", { limit: 17000 }).data?.observations ?? []);
  const sbSpx = lnMonthLast(useIndicatorSeries("US_SPX", { limit: 6000 }).data?.observations ?? []);
  const sbKeys = sbBnd.keys.filter((k) => sbSpx.m.has(k) && k > "2004-01");
  const sbRho: number[] = [];
  for (let i = 37; i < sbKeys.length; i++) {
    const xs: number[] = [], ys: number[] = [];
    for (let j = i - 35; j <= i; j++) {
      const pk = sbKeys[j - 1], ck = sbKeys[j];
      const s0 = sbSpx.m.get(pk), s1 = sbSpx.m.get(ck), y0 = sbBnd.m.get(pk), y1 = sbBnd.m.get(ck);
      if (s0 && s1 && y0 !== undefined && y1 !== undefined) {
        xs.push(s1 / s0 - 1);
        ys.push(y0 / 12 / 100 - 8 * (y1 - y0) / 100);
      }
    }
    if (xs.length === 36) {
      const mx = xs.reduce((a, b) => a + b, 0) / 36, my = ys.reduce((a, b) => a + b, 0) / 36;
      let num = 0, dx = 0, dy = 0;
      for (let j = 0; j < 36; j++) { num += (xs[j] - mx) * (ys[j] - my); dx += (xs[j] - mx) ** 2; dy += (ys[j] - my) ** 2; }
      if (dx > 0 && dy > 0) sbRho.push(num / Math.sqrt(dx * dy));
    }
  }
  const sbCur = sbRho.length ? sbRho[sbRho.length - 1] : null;
  const sbPct = sbCur !== null ? (sbRho.filter((x) => x < sbCur).length / sbRho.length) * 100 : null;
  const sbY10 = sbKeys.length ? sbBnd.m.get(sbKeys[sbKeys.length - 1]) ?? null : null;

  // v111 总记分卡族（40 条规则 → 复合风险分 R = 危险比例 − 恐慌比例 → 总记分卡计；
  // 前端 8 旗快版实时面板，电池 14 旗全版校准：R>0 无收益杀伤只有胜率杀伤）
  const tmFlags: [string, boolean, "D" | "P"][] = [
    ["油毒带", cmOil12 !== null && cmOil12 > 20, "D"],
    ["估值棘轮", bfPct !== null && bfPct > 95, "D"],
    ["资本份额极值", pfShare !== null && pfShare > 12.5, "D"],
    ["储蓄透支", psvSav.length > 0 && psvSav[psvSav.length - 1] < 3, "D"],
    ["曲线倒挂", cvSpLast !== null && cvSpLast < 0, "D"],
    ["对冲失效", sbCur !== null && sbCur > 0.2, "D"],
    ["VIX 恐慌", vixLast !== null && vixLast > 40, "P"],
    ["股深跌", spx12 !== null && spx12 * 100 < -20, "P"],
  ];
  const tmDn = tmFlags.filter((f) => f[2] === "D" && f[1]).length;
  const tmPn = tmFlags.filter((f) => f[2] === "P" && f[1]).length;
  const tmOn = tmFlags.filter((f) => f[1]).map((f) => f[0]);

  const nwYoy = nw.length >= 5 ? nw.slice(4).map((x, i) => (x / nw[i] - 1) * 100) : [];

  const m1Last = m1.length ? m1[m1.length - 1] : null;
  const scLast = scissors.length ? scissors[scissors.length - 1] : null;
  const cliLast = cli.length ? cli[cli.length - 1] : null;
  const cliMom3 = cli.length >= 4 ? cli[cli.length - 1] - cli[cli.length - 4] : null;
  const nwLast = nwYoy.length ? nwYoy[nwYoy.length - 1] : null;
  const hpLast = hp.length ? hp[hp.length - 1] : null;
  const m2Last = m2.length ? m2[m2.length - 1] : null;
  const m2Pct = m2Last !== null && m2.length > 24 ? (m2.filter((x) => x < m2Last).length / m2.length) * 100 : null;
  const ppiLast = ppi.length ? ppi[ppi.length - 1] : null;
  const ppiChg3 = ppi.length >= 4 ? ppi[ppi.length - 1] - ppi[ppi.length - 4] : null;
  const exLast = ex.length ? ex[ex.length - 1] : null;
  const exPct = exLast !== null && ex.length > 24 ? (ex.filter((x) => x < exLast).length / ex.length) * 100 : null;
  const goldLast = gold.length ? gold[gold.length - 1] : null;
  const gold12 = gold.length >= 13 ? gold[gold.length - 1] - gold[gold.length - 13] : null;
  const hhChg4 = hhLev.length >= 5 ? hhLev[hhLev.length - 1] - hhLev[hhLev.length - 5] : null;
  const govChg4 = govLev.length >= 5 ? govLev[govLev.length - 1] - govLev[govLev.length - 5] : null;
  // 乘数 = M2/储备货币（两条序列同月对齐取比值）；主动投放 12 月增量（亿元 → 万亿）
  const multSeries: number[] = [];
  for (let i = 0; i < m2Lv.length && i < baseM.length; i++) {
    // 两条 limit 相同且观测均按时间升序，末段对齐：从尾部倒数同月比较
    const m2v = m2Lv[m2Lv.length - 1 - i];
    const bv = baseM[baseM.length - 1 - i];
    if (bv > 0) multSeries.unshift(m2v / bv);
  }
  const multLast = multSeries.length ? multSeries[multSeries.length - 1] : null;
  const odc12 = odcLv.length >= 13 ? (odcLv[odcLv.length - 1] - odcLv[odcLv.length - 13]) / 1e4 : null;
  const spreadSeries: number[] = [];
  const nPair = Math.min(us10.length, cn10.length);
  for (let i = 0; i < nPair; i++) {
    spreadSeries.unshift(us10[us10.length - 1 - i] - cn10[cn10.length - 1 - i]);
  }
  const spreadLast = spreadSeries.length ? spreadSeries[spreadSeries.length - 1] : null;
  // ERP 序列（两表共同月份）与滚动 60 月分位
  const erpMonths = Array.from(peMap.keys())
    .filter((k) => y10Map.has(k))
    .sort();
  const erpSeries = erpMonths.map((k) => 100 / (peMap.get(k) as number) - (y10Map.get(k) as number));
  const erpLast = erpSeries.length ? erpSeries[erpSeries.length - 1] : null;
  const erpPct =
    erpSeries.length >= 60
      ? (() => {
          const past = erpSeries.slice(-61, -1);
          return past.filter((x) => x < (erpLast as number)).length / past.length;
        })()
      : null;

  return (
    <div className="space-y-4">
      <GaugeGroup
        id="gauge-us"
        title="美股（美）"
        truth="恐慌底有制度兜底（联储 + 财政），V 型是结构不是运气；估值贵不是卖点；R 是仪表不是方向盘"
      >
        <GaugeSub title="衰退与增长"
          slots={
            <>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <GlobalClockCard />
              </div>
            </>
          }
        >
                    <GaugeCard
                      title="美国库存周期温度计（基钦钟）"
                      subtitle="供给侧第二腿"
                      values={ivVals.slice(-60)}
                      current={ivLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        ivPct === null
                          ? { label: "加载中", tone: "warn" }
                          : ivPct > 0.8
                            ? { label: "极高·复苏燃料带", tone: "ok" }
                            : ivPct > 0.6
                              ? { label: "偏高·消化中", tone: "ok" }
                              : ivPct > 0.4
                                ? { label: "中带", tone: "ok" }
                                : ivPct > 0.2
                                  ? { label: "偏低·晚周期", tone: "warn" }
                                  : { label: "极低·精益极限", tone: "warn" }
                      }
                      note={`v71 库存销售比（制造业库存/销售比，月频 1992+ 417 行，零新数据）+ 零售销售需求腿：基钦周期（3-4 年最短宏观周期）正典检验。**四相时钟对股市无分辨力（诚实否定）**：累库/去库 × 强/弱需求四象限的标普 12 月前瞻 +8.5%~+14.8%、正比例 79-84% 几乎无差——教科书库存时钟不择时股市，主动去库（周期底形态）两半 +8.2%/+15.5% 方向同但幅度翻倍只算弱分辨。**水平带反向（样本一边倒诚实注记）**：极高 >80% 分位 → 标普 12 月 +16.3%/85%（n=89）vs 偏低 20-40% 最弱 +3.2%/57%——高库存/销售比集中出现在衰退谷（销售崩得比库存快），本质是「危机后=复苏燃料」大反向家族；但前半样本仅 n=4（1990s-2000s 精益革命期水平单边下、expanding 高分位几乎不触发），n=85 全在后半 = 2015+ 时代现象，era 集中不入信号。**库存与产能正交（ρ=−0.06）**：v70 产能利用率与本族是两条独立供给侧时钟（一个管开工、一个管流转）；对 CPI 各滞后 ρ 仅 +0.10~+0.21 = **库存周期不是通胀周期**——供给侧对通胀的解释力整体坍塌（产能腿 v70 死 + 库存腿本族死），通胀只剩供给冲击腿（v45 能源）与关税腿。极高库存月标普 12 月最差 10% 分位 −6.7% vs 全样本 −8.5% = 高库存不恶化尾部。当前 ${ivLast !== null ? ivLast.toFixed(2) : ""}（expanding ${ivPct !== null ? Math.round(ivPct * 100) + "% 分位" : ""}，3 月动量 ${ivMom3 !== null ? (ivMom3 >= 0 ? "+" : "") + ivMom3.toFixed(2) : ""}）× 零售 12 月 ${retMom12 !== null ? (retMom12 >= 0 ? "+" : "") + retMom12.toFixed(1) + "%" : ""}（${retMom12 !== null && retMed !== null ? (retMom12 > retMed ? "强需求" : "弱需求") : ""}）= **${ivMom3 !== null && retMom12 !== null && retMed !== null ? (ivMom3 > 0 ? "累库" : "去库") + "×" + (retMom12 > retMed ? "强需求" : "弱需求") : ""}（被动去库形态）**；叠加 v70 产能 20% 分位闲置 = 供给双闲（产能闲+库存消化）× 需求强 = 复苏三重确认，唯标普 12 月 +4.8% 已price——盯库存分位跌破 60%（消化完成）与零售动量转弱（被动去库→主动累库的相变）。`}
                      color={ivPct !== null && ivPct > 0.6 ? "#34d399" : "#fbbf24"}
                    />
                    <GaugeCard
                      title="美国产能利用率温度计（美联储反应计）"
                      subtitle="通胀之源已死版"
                      values={cuVals.slice(-60)}
                      current={cuLast}
                      fmt={(v) => v.toFixed(1)}
                      status={
                        cuPct === null
                          ? { label: "加载中", tone: "warn" }
                          : cuPct > 0.8
                            ? { label: "热运转·加息计活", tone: "warn" }
                            : cuPct > 0.6
                              ? { label: "偏热·政策观望", tone: "warn" }
                              : cuPct > 0.4
                                ? { label: "中带·通胀中性", tone: "ok" }
                                : { label: "闲置·反向甜区", tone: "ok" }
                      }
                      note={`v70 产能利用率（制造业，月频 1967+ 718 行，零新数据）：供给侧的硬温度计——年代中枢 83.6→76.7 结构性下移（制造业空心化），当前读数要跟 expanding 分位比不是绝对值。**旧框架「热运转→通胀」已死（诚实否定）**：CAP 领先 CPI 6 月 ρ=+0.46 领先结构仍真，但水平传导 1996 后翻转——前半（1967–96）热运转 >82 此后 12 月 CPI +0.9pp 经典兑现，后半 −0.1pp 归零；更反直觉的是**后半闲置 <75 此后 CPI +1.3pp（2020 供应链教训：闲置≠通缩）**——美联储教科书框架在全球化+供给冲击时代失效。股市前瞻（2004+ n=263）单调反向：闲置 <40% 分位 → 标普 12 月 **+15.4%/正比例 95%**（两半 92%/98% 全同向，全研究最强正比例带）vs 热运转 >80% → +5.8%/64%（但两半翻转 −0.9/+6.1 不入信号，只留闲置买侧）。**美联储反应函数（最硬的发现）**：产能高分位后 12 月利率 +1.49pp vs 其余 −0.05pp——美联储对产能加息、对通胀本身反而降息（CPI 高分位后 12 月 −0.56pp，通胀顶=政策顶）；机制：vs EPU ρ=−0.49、vs 工业动量 +0.59（真实体同步器）、vs 失业仅 −0.32。**EPU×产能象限（v69 之谜的钥匙）**：高 EPU×产能闲置 = 全象限最优前瞻 +20.9%/94%（n=47 两半 91%/100%、2018+ 段 +23.3%/100%）；低 EPU×产能高（平静繁荣）最差 +4.8%/67%——v69 当前段弱兑现（+4.8%）的补偿条件在产能腿不在估值腿。当前 ${cuLast !== null ? cuLast.toFixed(1) : ""}（expanding ${cuPct !== null ? Math.round(cuPct * 100) + "% 分位" : ""}，12 月 ${cu12 !== null ? (cu12 >= 0 ? "+" : "") + cu12.toFixed(1) + "pp" : ""}）× CPI ${cpiYoY !== null ? cpiYoY.toFixed(1) + "%" : ""} × FEDFUNDS ${ffLast !== null ? ffLast.toFixed(2) + "%" : ""} × EPU ${epuPct !== null ? Math.round(epuPct * 100) + "% 分位" : ""} = **高不确定×闲置象限**（历史最优）但 CPI 3.7% 不低——后闲置时代的滞胀形态，盯产能分位回升穿过 40%（甜区结束信号）与加息计重启。`}
                      color={cuPct !== null && cuPct > 0.6 ? "#f87171" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国实体活动指数（CFNAI）· 衰退计"
                      subtitle="CFNAI-MA3 × ISM × 工业生产"
                      values={raCf.vals.slice(-120)}
                      current={raCfLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2)}
                      status={
                        raCf3 === null
                          ? { label: "加载中", tone: "warn" }
                          : raCf3 < -0.7
                            ? { label: "衰退级增长带", tone: "danger" }
                            : raCf3 < -0.2
                              ? { label: "趋势下带", tone: "warn" }
                              : raCf3 > 0.2
                                ? { label: "趋势上带", tone: "ok" }
                                : { label: "趋势正中带", tone: "ok" }
                      }
                      note={`v87 实体活动综合族（CFNAI 1967+ 715 月 0 null = 85 指标加权 everything index + US_ISM_PMI 1970+ 669 月 + INDPRO 1919+ 1294 月世纪腿，零新数据）：衰退计工业标准的全面史检。**主发现一（NBER 捕捉 8/8 零误报）**：CFNAI-MA3 <−0.7 官方衰退线在 8 场 NBER 衰退 ±3 月窗内全部触发、且 1967+ 无一次无衰退支持的触发段——零误报确认器；但它与衰退同爆而非领先（确认器不是警报器），触发时平均已处衰退下半场。**主发现二（实体越差股市越好，完美单调）**：MA3 带 vs 标普 12 月前瞻单调递增——<−0.7 带 **+22.2%/68%**（n=19）→ 趋势下 +13.3%/80% → 趋势中 +13.1%/86% → **趋势上反而最弱 +7.6%/75%**；ISM 更极致：PMI<45 深衰带 **+26.7%/100%**（前半 +22.9%/100% 后半 +38.4%/100% 零例外）→ >55 强带 +6.8% 最差；IP 世纪腿同款（<−5% +23.5%/96% → >+4% +6.1%）——与 v81 消费过热/v84 MV 过热同构的反向家族第 5 员：实体深衰=股市买点（买恐慌轴第 8 员），实体过热=股市平庸。**主发现三（机制链闭合）**：CFNAI vs 失业 6 月Δ ρ−0.59（实体-劳动链 ✓）；PMI vs CFNAI ρ+0.72 快慢一致；ISM 制造 vs 非制造 ρ+0.70~0.78（制造业占 GDP 仅 11% 但信号未失效、结构转移下仍同步）；非制 <45 带 +30.0%/100%（n=9）。**诚实项**：<−0.7 带后半 n=4 基本是 2020 V 型（n=19 样本小且事件聚集）；可评窗 2004+ 仅含 3 场衰退；ISM 已停更 2025-09（交付滞后，卡片 ISM 读数为 14 月前）。**当前画像**：CFNAI ${raCfLast !== null ? (raCfLast >= 0 ? "+" : "") + raCfLast.toFixed(2) : ""} / MA3 ${raCf3 !== null ? (raCf3 >= 0 ? "+" : "") + raCf3.toFixed(2) : ""}（2026-09，官方线 −0.70/−0.20，**趋势正中——实体既不过热也无衰退迹象**）× ISM 制造 ${raPmiLast !== null ? raPmiLast.toFixed(1) : ""}（2025-09 停更前读数，收缩区）× IP YoY ${raIpY !== null ? (raIpY >= 0 ? "+" : "") + raIpY.toFixed(1) + "%" : ""} 正常——三腿与 v80 劳动极强、v86 住房回 2019 一致：**实体面平稳、衰退计安静**；盯 MA3 破 −0.2（趋势下=逼近线）与 −0.7（衰退级=8/8 确认器触发，历史此后 12 月 +22% 是反弹起点而非卖点）。`}
                      color={raCf3 !== null && raCf3 < -0.7 ? "#f87171" : raCf3 !== null && raCf3 < -0.2 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国工业收缩计（百年工业生产）"
                      subtitle="INDPRO 107 年 12 月动量"
                      values={inIpySeries.slice(-120)}
                      current={inIpy}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%"}
                      status={
                        inIpy === null
                          ? { label: "加载中", tone: "warn" }
                          : inIpy < -5
                            ? { label: "深收缩买点窗", tone: "ok" }
                            : inIpy < 0
                              ? { label: "温和收缩带", tone: "ok" }
                              : inIpy < 5
                                ? { label: "扩张带", tone: "ok" }
                                : { label: "过热带", tone: "warn" }
                      }
                      note={`v98 工业百年族（INDPRO 1919-01+ 107 年 × MFG_WEEKLY_HOURS 1939+ 87 年 NBER 鼻祖 × PAYEMS 1939+ 87 年 × PPI 1913+ 113 年全库最长，零新数据）：实体腿拉满一个世纪——v87 只做 CFNAI 1961+，PPI 美侧本体首检（v45/v54 只做中国侧）。**主发现一（实体深收缩=强买点，引擎级）**：IP YoY <−5% 深收缩带 → 股权市值 4 季 **+26.8%/92%**（n=25，半样本 26.8%/94% 与 28.3%/88% 完全一致）vs 过热带 >5% +6.6%/69%——20pp 中位差；标普腿收缩带 +15.5%/89% vs 过热带 +2.8%/50%——与 v36/v95/v96/v97 同构（反向恐慌族第五员），机制支撑：IP 动量自相关 ρ−0.06 零惯性（深收缩自带均值回归）；过热带半样本翻号（前半 +4.9%/63% 后半 +21.2%/90%）不进记分卡。**主发现二（百年减速线）**：IP YoY 年代中枢黄金时代 +4.3~+6.0 → 1980s +1.4 → **2020s +0.6 百年最慢代**；非农 2~3% → 2020s +1.1；周工时 40.2~41.8 窄带无趋势（「工时不撒谎」）。**主发现三（周工时领先计诚实检验，对照 v97 同步计死亡）**：仅扩张月条件化，工时缓降 −0.5~0h → 入衰退概率 **30% vs 基准 17%**（+13pp 唯一温和存活信号，NBER 鼻祖的现代遗产）；深降 >−0.5h 仅 22%（被复苏期污染）、非农裁员 <0 反而 11%（裁员月多在衰退尾）。**应力测试**：大萧条 IP −51.4% vs 二战动员 +106%（非农 +34.9%）vs 1946 复员 −33.9%（史上最陡供给侧塌方）vs COVID −16.6% 但 2 年 V 型 +20%（大萧条谷后 5 年仅 +1%）。**大诚实否定**：IP 过热带此后 CPI +3.4% vs 深收缩带 +2.3%（+1.1pp 弱前瞻）；同期 IP vs PPI ρ+0.44 vs CPI ρ**−0.04**——产能热传导 PPI 不传导 CPI（传导链断在消费端，呼应 v89）；菲利普斯就业版 ρ+0.22 弱存活（失业版 v89 已死）。**当前画像**：IP YoY ${inIpy !== null ? (inIpy >= 0 ? "+" : "") + inIpy.toFixed(1) + "%" : ""}（分位 42% 温和）× 周工时 ${inWh.length ? inWh[inWh.length - 1].toFixed(1) + "h" : ""}（12 月 ${inWh12 !== null ? (inWh12 >= 0 ? "+" : "") + inWh12.toFixed(1) + "h" : ""}，分位 88% 偏高）× 非农 YoY ${inPe12 !== null ? (inPe12 >= 0 ? "+" : "") + inPe12.toFixed(1) + "%" : ""}（慢）× **PPI YoY ${inPpi12 !== null ? (inPpi12 >= 0 ? "+" : "") + inPpi12.toFixed(1) + "%" : ""}（分位 90% 热）**——实体温、生产端通胀热（与 v95 油毒带联动）——盯 IP YoY 跌破 −5%（深收缩买点窗）与工时缓降持续（领先信号）。`}
                      color={inIpy !== null && inIpy < -5 ? "#34d399" : inIpy !== null && inIpy >= 5 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="美国住房温度计（利率传导计）"
                      subtitle="开工 × 许可 × 房贷利率"
                      values={hsH.vals.slice(-120)}
                      current={hsH.m.get(hsK ?? "") ?? null}
                      fmt={(v) => Math.round(v).toString() + "k"}
                      status={
                        hsHy === null
                          ? { label: "加载中", tone: "warn" }
                          : hsHy < -20
                            ? { label: "住房衰退带", tone: "danger" }
                            : hsPy !== null && hsPy < -15 && hsHy < 0
                              ? { label: "双降·预警带", tone: "warn" }
                              : hsHy > 15
                                ? { label: "景气带", tone: "ok" }
                                : { label: "平稳带", tone: "ok" }
                      }
                      note={`v86 住房族（HOUST 1959+ 814 月 0 null + PERMITS 1960+ 802 月 + MORTGAGE30 1971+ 2904 周 0 null，零新数据）：利率传导最敏感部门 × 最大乘数部门。**主发现一（住房是衰退放大器非触发器）**：8 场衰退中 6 场衰退内开工最深跌 **−38%~−55%**（1969 −38.7 / 1973 −48.4 / 1980 −50.6 / 1981 −45.5 / 1990 −48.5 / 2007 −54.8）；例外两场：2001 仅 −0.9%（科技衰退住房旁观）、2020 −26.4%（封锁机械效应）；2007 是唯一住房先触发（前 12 月已 −17.3%）——住房崩通常与衰退同爆而非领先。**主发现二（升息压住房不压股市）**：房贷利率 12 月升 >+1pp → 开工 YoY 中位 **−8.2%**（n=24）但标普 12 月 **+18.0%/96%**——利率传导到实体住房而不传导到股市（2004-06/2013-14/2021 温和升息期股市皆强）；利率敏感度年代减半：开工 vs GS10 ρ 1980s **−0.40** → 2010s+ **−0.20**（供给约束年代住房钝化）；实际房贷利率 vs 开工 ρ+0.04 无信号（名义利率动量才是传导腿）。**主发现三（衰败带前坏后好翻转，不进引擎）**：开工 YoY<−20% 住房衰退带前半 −0.7%/50%（n=34，GFC 段）→ 后半 +24.2%/100%（n=3 仅疫情 V）；许可崩 <−15% 同款翻转（前半 −0.7%/50% n=42 → 后半 +22.7%/100% n=7）——半样本不一致，判读级；许可 vs 开工同期 ρ+0.88 领先性 0 月（现代供应链下纸面与开工同步，许可不是领先腿）；开工景气带 >+15% 两半都好（+14.5%/97% & +13.5%/75% 顺流确认器）。**当前画像**：开工 ${hsK && hsH.m.get(hsK) !== undefined ? Math.round(hsH.m.get(hsK) as number) + "k" : ""}（YoY ${hsHy !== null ? (hsHy >= 0 ? "+" : "") + hsHy.toFixed(1) + "%" : ""}，**vs 2019 均值 1292k 缺口 +1%——7.19% 高利率下开工竟回到疫情前水平，「住房冻结」叙事未兑现**）× 许可 ${hsK && hsP.m.get(hsK) !== undefined ? Math.round(hsP.m.get(hsK) as number) + "k" : ""}（YoY ${hsPy !== null ? (hsPy >= 0 ? "+" : "") + hsPy.toFixed(1) + "%" : ""} 转降 = 短周期暗线）× 房贷利率 ${hsMLast !== null ? hsMLast.toFixed(2) + "%" : ""}（12 月 Δ ${hsMD12 !== null ? (hsMD12 >= 0 ? "+" : "") + hsMD12.toFixed(2) + "pp" : ""}）× 实际房贷利率 +3.1%（vs 1983 峰 +11.4%）——与 v82 慢降温一致：住房不冷不热；盯开工 YoY 破 −20%（住房衰退带）与许可 YoY 破 −15% 且开工转负（双降预警）。`}
                      color={hsHy !== null && hsHy < -20 ? "#f87171" : hsPy !== null && hsPy < -15 && hsHy !== null && hsHy < 0 ? "#fbbf24" : "#34d399"}
                    />
        </GaugeSub>
        <GaugeSub title="劳动"
          slots={
            <>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <LaborMomentumCard />
              </div>
            </>
          }
        >
                    <GaugeCard
                      title="美国劳动市场温度计（萨姆衰退计）"
                      subtitle="衰退触发器 11/12 · 初请最快信号"
                      values={lbU.vals.slice(-60)}
                      current={lbSahm}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "pp"}
                      status={
                        lbSahm === null
                          ? { label: "加载中", tone: "warn" }
                          : lbSahm >= 0.5
                            ? { label: "萨姆触发·衰退确认", tone: "danger" }
                            : lbSahm >= 0.25
                              ? { label: "预警带 0.25–0.50", tone: "warn" }
                              : lbIcsaPct !== null && lbIcsaPct > 0.9
                                ? { label: "初请恐慌·买点带", tone: "ok" }
                                : { label: "安静带", tone: "ok" }
                      }
                      note={`v80 劳动市场全景（LFPR 参与率 1948+ 946 月 + UNRATE + ICSA 初请周频 1967+ 3124 行，零新数据）：v19 失业率主族的两个盲区拆解。**萨姆法则（诚实定案：衰退时点器，不是股市方向器）**——Sahm = 失业率 3 月均值 − 12 月低点 ≥0.50 触发：全史 14 时点捕捉 NBER 衰退 **11/12**（4 月内，仅 1959/2003 两假信号）**但股市 episode 完全抵消**：2008-01 触发后 12 月 **−40.1%** vs 2020-04 触发后 **+43.6%**（恐慌中继 vs 恐慌底），两半正比例 67%→100% 翻转——按引擎规则门槛（episode 一致性）否决，降级判读级：触发 = 衰退确认（宏观意义），不等于股市方向。**参与率崩 = 买恐慌第 6 成员（两半稳，98%）**：LFPR 12 月降 >0.5pp → 标普 12 月 **+14.6%/98%**（n=42，前半 +11.7%/97%、后半 +28.6%/100%）——工人被推出劳动力 = 联储宽松启动；带间 V 形：崩 98% > 升 72% > 平稳 77%。**初请 = 最快买恐慌信号（两半 95%/93%）**：ICSA >90% 分位 → 标普 **+21.6%/94%**（n=33）vs <20% 仅 +13.0%；2020 年初请首触比萨姆**领先 1 月**（周频 vs 月频）。隐性失业：失业率降 >0.3pp 的月份 21% 时间参与率同降（假改善嫌疑 n=72/348）；广义失业（加灰心工人）当前 6.3% vs 官方 4.1%（隐性 2.2pp）但前瞻力不优于官方（>8% 时 +14.0%/84% vs +14.2%/94%）——诚实否定；LFPR vs UNRATE 同期 ρ+0.27（水平同向漂移：老龄化结构主导，周期性只在变动层 −0.18）。当前 LFPR ${lbLfpr !== null ? lbLfpr.toFixed(1) + "%" : ""}（12 月 ${lbLfpr12 !== null ? (lbLfpr12 >= 0 ? "+" : "") + lbLfpr12.toFixed(1) + "pp" : ""}，疫情缺口 1.4pp 结构性退休）× 失业 ${lbUnrate !== null ? lbUnrate.toFixed(1) + "%" : ""} × **Sahm ${lbSahm !== null ? (lbSahm >= 0 ? "+" : "") + lbSahm.toFixed(2) + "pp" : ""}（离触发线 0.47pp 深度安静）** × 初请 ${lbIcsaLast !== null ? lbIcsaLast.toFixed(0) + "k" : ""}（${lbIcsaPct !== null ? Math.round(lbIcsaPct * 100) + "% 分位" : ""}，54 年人均最低区 = 劳动市场极强）——实体强 × 情绪冷（v74 信心冰点）的 2026 分裂画像：衰退触发器弹药充足，盯 Sahm 爬上 0.25 预警带与初请分位回升穿 80%（历史上最快警报）。`}
                      color={lbSahm !== null && lbSahm >= 0.5 ? "#f87171" : lbSahm !== null && lbSahm >= 0.25 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国贝弗里奇温度计（匹配效率计）"
                      subtitle="空缺×失业曲线 · quits 微观信心"
                      values={bvQ.vals.slice(-60)}
                      current={bvQuits}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        bvQuits === null
                          ? { label: "加载中", tone: "warn" }
                          : bvQuits > 2.5
                            ? { label: "敢辞过热·顶带", tone: "warn" }
                            : bvQuits <= 2.0
                              ? { label: "冰封带·降温", tone: "warn" }
                              : bvVU !== null && bvVU > 1.5
                                ? { label: "偏热带", tone: "warn" }
                                : { label: "平衡带", tone: "ok" }
                      }
                      note={`v82 贝弗里奇族（JOLTS 空缺/离职/雇佣 2000-12+ 310 月 + MFG 每周工时 1138 月 + 失业率组 V/U，零新数据）：v80 检验了就业数量，本族检验匹配效率与边际调整——2022-23 软着陆大辩论的复盘。**主发现一（贝弗里奇软着陆实锤）**：空缺-失业曲线 ρ 2010-19 **−0.98**（教科书）→ 2020-22 −0.65（疫情外移混乱）→ 2023+ **−0.86 回归**；空缺从 12.3M 峰（2022-03）降 39% 至 ${bvJoLast !== null ? bvJoLast.toFixed(2) + "M" : ""} 而失业仅 3.4→4.1%——Figura-Powell「空缺先降失业不升」路径真实兑现（萨姆规则也未触发，两者相容）。**主发现二（quits 反向顶带，era 锁定）**：离职率 >2.5%（劳动者最敢辞 = 实体最热）→ 标普 12 月 **−1.4%/45%**（n=22，集中 2021-22 通胀顶）——与 v81 消费 >3% 过热带 +1.7%/55% 同构：实体过热 = 股市顶，⚠ 单事件集中判读级；正常带 2–2.5% 最好 +13.6%/87%（n=113）。**主发现三（当前 quits 逼冰封线 = 微观信心同步降温）**：quits ${bvQuits !== null ? bvQuits.toFixed(1) + "%" : ""}（2021 峰 3.0% → 冰封线 2.0% 边缘，vs 疫情前 ~2.3% 偏低）——微观信心实值版（敢辞）与 v74 宏观信心冰点终于同向（ρ+0.24 弱但方向同步）；quits vs 空缺 ρ+0.78 景气双簧、vs EPU −0.11。**诚实否定**：V/U 水平带无强信号（松带两半 +10.4%/80% 与 +15.4%/84% 平庸）；MFG 工时 3 月降 >0.3h 衰退捕捉 4/26 太弱（但增 >+0.2h 衰退 0/49 + 正比例 92% 平稳顺风）；失业持续 27.1 周偏高（错配）但失业率 4.1% 低——长失业占比与总量低并存 = 结构错配非周期弱。当前 V/U ${bvVU !== null ? bvVU.toFixed(2) : ""} 平衡 × 工时 ${bvHLast !== null ? bvHLast.toFixed(1) + "h" : ""}（3 月 ${bvH3 !== null ? (bvH3 >= 0 ? "+" : "") + bvH3.toFixed(1) + "h" : ""} 无裁员首信号）× 初请 3% 分位（v80）——慢降温不是衰退型；盯 quits 跌破 2.0% 冰封线（微观信心确认）与工时 3 月降 >0.3h（零裁员调整首信号，历史后 6 月衰退月 4/26 + 标普 +19.6% 买点前例）。`}
                      color={bvQuits !== null && bvQuits > 2.5 ? "#f87171" : bvQuits !== null && bvQuits <= 2.0 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国平均时薪温度计（工资-通胀螺旋计）"
                      subtitle="通胀之人腿 · 三部曲终章"
                      values={whVals.slice(-60).map((v) => (v === null ? 0 : v))}
                      current={whLast}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        whPct === null
                          ? { label: "加载中", tone: "warn" }
                          : whPct > 0.8
                            ? { label: "极高·螺旋警报带", tone: "warn" }
                            : whPct > 0.6
                              ? { label: "偏高", tone: "warn" }
                              : whPct > 0.4
                                ? { label: "中带", tone: "ok" }
                                : whPct > 0.2
                                  ? { label: "偏低·降速带", tone: "ok" }
                                  : { label: "极低", tone: "warn" }
                      }
                      note={`v76 平均时薪 AHE（私人部门，月频 1964+ 754 行无 NULL，YoY 同日历月配对法，零新数据）：工资 = 通胀的「人腿」——供给侧三部曲终章（机器腿产能 v70 已死、货腿库存 v71 已死、人腿本族）。**工资→通胀传导同样死亡（era 检验）**：工资 expanding >80% 分位后 12 月 CPI 前半 **+0.60pp**（螺旋活）→ 后半 **−1.61pp**（n=12 全是 2021-22 段，工资高 = 通胀已见顶）——工资跟通胀走、不领通胀走；同期 ρ 仍 +0.40~+0.75（共存不因果）。**工资菲利普斯曲线三段完整叙事**：1964–85 大通胀 ρ=+0.14 **正斜率**（滞胀期失业高工资也高，螺旋自我实现、曲线失灵）→ 1986–2007 大缓和 ρ=−0.74（最陡最标准）→ 2008+ 平化 −0.38→−0.21。**美联储反应函数三部落齐（最硬）**：工资高分位后 12 月 FEDFUNDS **+2.05pp** vs 产能 +1.49pp（v70）vs 通胀本身 −0.56pp（v70）——**盯工资 > 盯产能 >> 盯通胀**：工资是联储就业使命的真实代理变量，通胀顶=政策顶而工资顶=加息计。股市前瞻弱：无前视极高 >80% 仅 −4.2%/50%（n=12 单段污染不立规则）、极低 <20% +11.4%/89%（n=118 但零界 era 集中，判读级）。机制：vs T5YIE 盈亏平衡 ρ+0.38（与交易通胀预期弱耦合）、vs 产能 ρ+0.34（人腿机器腿松耦合）。当前工资 YoY ${whLast !== null ? whLast.toFixed(1) + "%" : ""}（expanding ${whPct !== null ? Math.round(whPct * 100) + "% 分位" : ""}）——2025-10 4.0% → 2026-10 ${whLast !== null ? whLast.toFixed(1) + "%" : ""} **降速中**，低于 CPI ${cpiYoY !== null ? cpiYoY.toFixed(1) + "%" : ""} = **实际工资负增长**（${whLast !== null && cpiYoY !== null ? (whLast - cpiYoY).toFixed(1) + "pp" : ""}）：70s 螺旋的必要条件（工资追通胀）不存在 × 核心 CPI ${whCoreYoY !== null ? whCoreYoY.toFixed(1) + "%" : ""} vs 头条裂口（供给侧而非工资驱动）× 信心 0% 分位——工资降速 = 联储加息计（+2.05pp 前例）解除，与 v75 条件偏松互证；盯工资回升穿 4.5%（螺旋警报）与 CPI−工资裂口收敛（供给冲击消退）。`}
                      color={whPct !== null && whPct > 0.8 ? "#f87171" : "#94a3b8"}
                    />
        </GaugeSub>
        <GaugeSub title="通胀"
          slots={
            <>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <CostShockCard />
              </div>
            </>
          }
        >
                    <GaugeCard
                      title="美国核心通胀温度计（供给冲击计）"
                      subtitle="核心 PCE × 总−核心剪刀差 × 真实耐用品"
                      values={pcCore.vals.slice(-120)}
                      current={pcCoreY}
                      fmt={(v) => v.toFixed(2) + "%"}
                      status={
                        pcSc === null || pcCoreY === null
                          ? { label: "加载中", tone: "warn" }
                          : pcSc > 1
                            ? { label: "供给冲击带", tone: "danger" }
                            : pcSc < -1
                              ? { label: "供给侧通缩带", tone: "warn" }
                              : pcCoreY >= 3.5
                                ? { label: "热通胀·目标远带", tone: "warn" }
                                : { label: "目标上方·中性带", tone: "ok" }
                      }
                      note={`v89 核心通胀族（PCEPILFE 1959+ 813 月 0 null = 美联储 2% 目标官方口径 + PCEPI + DURABLES_PCE，零新数据）：政策 anchor 指标本体首次直检。**主发现一（通胀水平不定价，大诚实否定）**：核心 PCE 带对标普 12 月前瞻几乎零分辨——通缩 <1.5% +13.2%/87% / 目标区 +10.8%/81% / 偏热 +14.8%/88% / 热通胀 ≥3.5% +12.0%/66%，无单调结构；与 v84「通胀由 V 主导不由水平主导」呼应：盯通胀动量别盯通胀水平。**主发现二（剪刀差供给冲击计，本族最强）**：总−核心 >+1pp 供给冲击带标普 12 月 **+0.9%/52%** vs 中性带 +13.8%/88%——13pp 裂口；且冲击次年总 PCE −2.7pp（供给侧冲击自然消退 = transitory 一侧定量证据）；但前半 −9.4%/43%（n=21，油价冲击叠 GFC era 锁定）vs 后半 +6.1%/75%（n=8）半样本翻转，判读级不进引擎；供给侧通缩 <−1pp（能源跌）+12.1%/74% 且次年 +2.0pp（能源跌多在衰退后段=需求弱）。**主发现三（菲利普斯三段死亡 + Fed 不盯通胀第三证）**：核心 PCE vs 失业 ρ 1960-89 **+0.45** → 1990-2019 −0.02 → 2020-26 **−0.62**（现代反转=滞胀形态，与 v76 工资→通胀 era 死亡互证）；核心 PCE ≥2.5% 时 FF 12 月Δ 中位 **−0.09pp** vs <2.5% 时 +0.05pp——美联储对通胀本体无反应，反应函数在工资（v76 +2.05pp）与产能（v70 +1.49pp）；两口径 ρ+0.92（CPI 中位高 0.32pp 庇护所权重）。**耐用品腿（利率敏感第二部门）**：景气带 >+5% +2.9%/59% 最差（前半 +5.0%/100% n=8 vs 后半 −0.4%/48% n=33 翻转判读级）；8/8 衰退内真实耐用品全跌（−4.2%~−21.1%，同步放大器与 v86 住房同构不领先）；vs 房贷利率 ρ−0.21 比住房更钝。**当前画像**：核心 PCE ${pcCoreY !== null ? pcCoreY.toFixed(2) + "%" : ""}（目标上方 1.1pp、2020s 中枢 3.3% 新常态）× 总 PCE ${pcTotY !== null ? pcTotY.toFixed(2) + "%" : ""} × 剪刀差 ${pcSc !== null ? (pcSc >= 0 ? "+" : "") + pcSc.toFixed(2) + "pp" : ""} 温和供给压力（未到 +1pp 冲击带）× 真实耐用品 YoY ${pcDurRY !== null ? (pcDurRY >= 0 ? "+" : "") + pcDurRY.toFixed(1) + "%" : ""} 正常——与 v76 工资降速、v77 市场赌回落一致：通胀粘在 3% 但驱动在退；盯剪刀差破 +1pp（供给冲击带=52% 逆风带）与核心破 3.5%（热通胀·目标远带）。`}
                      color={pcSc !== null && pcSc > 1 ? "#f87171" : pcSc !== null && pcSc < -1 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国通胀预期温度计（盈亏平衡 / 远期锚）"
                      subtitle="三轴：盈亏平衡/远期锚/实际"
                      values={ieBe.vals.slice(-60)}
                      current={ieLast}
                      fmt={(v) => v.toFixed(2) + "%"}
                      status={
                        iePct === null
                          ? { label: "加载中", tone: "warn" }
                          : ieTerm !== null && ieTerm > 0.5
                            ? { label: "近端恐慌·风险带", tone: "warn" }
                            : ieLast !== null && ieLast <= 1.6
                              ? { label: "通缩带·买点带", tone: "ok" }
                              : ieLast !== null && ieLast > 2.6
                                ? { label: "恐慌带", tone: "warn" }
                                : iePct > 0.6
                                  ? { label: "偏高带", tone: "warn" }
                                  : { label: "中带·锚定区", tone: "ok" }
                      }
                      note={`v77 通胀预期三轴（T5YIE 盈亏平衡 / T5YIFR 5Y5Y 远期 / DFII5 实际利率，日频 2003+ 6232 行→287 月均，零新数据）：会计恒等 名义 = 实际 + 盈亏平衡，本族拆开看市场定价的通胀。**主发现一（通缩带买点，两半稳）**：盈亏平衡 <1.6% → 标普 12 月 **+14.5%/89%**（n=56，两半 +12.1/90% 与 +15.0/89% 同向）vs 恐慌带 >2.6% +6.4%/70%——通胀预期越崩未来越好（买恐慌的预期版，v36/v75 同族），全史通缩 7 段（2008-09 谷 **−1.40%** 唯一负值、2015-16、2020 谷 0.67）；恐慌带两半翻转（+9.7/100% → −5.5/42%，2004-06 石油时代 vs 2021-22）era 锁定不立。**主发现二（近端恐慌 term 风险带）**：term = 盈亏平衡−远期 >+0.5（通胀恐慌集中近端）→ 标普 **−9.3%/38%**（n=8，2021-22 单事件集中，薄样本判读级）；term<−0.5（远端崩 = 危机已定价）反而 +13.4%/90%。**主发现三（锚定三段叙事）**：5Y5Y 在 2.0–2.5% 锚定带占比 2003–09 68% → 2010–19 41%（Taper 时代最脱锚）→ **2020+ 86% 史上最锚定**（FAIT 框架+2022 加息后 credibility 反而最强）。**主发现四（TIPS 系统性低估）**：盈亏平衡 − 未来 12 月 CPI 均值 = **中位 −0.44pp、低估月份 71%**——TIPS 买方长期为通胀保护多付/市场长期不信通胀兑现（流动性+可信度双溢价）。机制：预期是同步器不是领先器（vs CPI 同期 ρ+0.79 → 领先 12 月衰减 +0.39）；名义 5Y 年变动中**实际利率贡献 71% vs 预期仅 29%**（r* 时代名义=实际）；金价 vs 实际 ρ+0.31 正号（v40「2022+ 脱钩」复认）、vs EPU ρ−0.03 正交。当前盈亏平衡 ${ieLast !== null ? ieLast.toFixed(2) + "%" : ""}（expanding ${iePct !== null ? Math.round(iePct * 100) + "% 分位" : ""}）× 远期 ${ieFwLast !== null ? ieFwLast.toFixed(2) + "%" : ""}（锚定带内）× 实际 ${ieReLast !== null ? (ieReLast >= 0 ? "+" : "") + ieReLast.toFixed(2) + "%" : ""} × term ${ieTerm !== null ? (ieTerm >= 0 ? "+" : "") + ieTerm.toFixed(2) + "pp" : ""}——CPI ${cpiYoY !== null ? cpiYoY.toFixed(1) + "%" : ""} × 核心 PCE 3.1% 而市场只定价 2.2% 上下 = **市场赌通胀回落**，但 −0.44pp 低估惯性前例反而支持实现通胀继续高于定价；金价 12 月 +1.2% 熄火 × 实际利率 2.5% 高位（v40 双轴都顶）——盯 term 升破 +0.5（近端恐慌警报，−9.3%/38% 前例）与盈亏平衡跌回 2.0 目标带（通胀交易退潮确认）。`}
                      color={ieLast !== null && ieLast <= 1.6 ? "#34d399" : ieTerm !== null && ieTerm > 0.5 ? "#f87171" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="原油价格毒带计（WTI 急涨带）"
                      subtitle="WTI 40 年动量 × 能源交叉"
                      values={olW12Series.slice(-120)}
                      current={olW12}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%"}
                      status={
                        olW12 === null
                          ? { label: "加载中", tone: "warn" }
                          : olW12 >= 20
                            ? { label: "急涨毒带", tone: "danger" }
                            : olW12 < -20
                              ? { label: "崩盘反弹窗", tone: "ok" }
                              : olW12 < 0
                                ? { label: "回落带", tone: "ok" }
                                : { label: "温和带", tone: "ok" }
                      }
                      note={`v95 油价族（WTI 1986-01+ 40 年 491 月 × GASOLINE × NATGAS，零新数据）：油价本体美侧首次直检（v45 只做中国侧生意社指数、v16 只做 Hamilton 冲击腿）——成本冲击 vs 需求信号两假说对撞。**主发现一（油价急涨=股市毒，引擎级）**：12 月涨幅 >20% 急涨带 → 标普 12 月 **+6.4%/69%**（n=88）vs 崩盘带 <−20% **+19.1%/89%**（n=54）——13pp 中位差/20pp 正比例差，半样本前后一致（急涨前半 +6.5%/73% 后半 +4.0%/64%，崩盘 +18.5%/100% 与 +19.6%/85%）；>95 分位油恐慌极值带（n=17）标普 12 月 **−1.2%/47%**——成本冲击假说完胜需求信号假说（美侧复现 v45 中国侧 PPI 结论），温和涨 0~20% 反而 +13.2%/90% 无害——**>20% 是毒性阈值**。**主发现二（大诚实否定：油不前瞻通胀）**：油价 12 月 vs CPI 同期 ρ+0.48 强，但前瞻传导近零——>20% 带此后 12 月 CPI +3.0% vs 其他带 +2.5~2.6%（仅 +0.4pp），滚动分位 >90 带此后 CPI +2.3% = <10 带 +2.2% 完全零差；油 vs 10Y 盈亏平衡 ρ**+0.05 零**（市场 40 年把油价当噪声不传导通胀预期）——「油是通胀之父」是同期会计关系不是前瞻因果。**主发现三（世纪平台）**：年代中枢 1990s $19.7 → 2000s $51.5（中国超级周期 +162%）→ 2010s $72.7 → 2020s $72.4 双代平台；12 月变化均值 +10.1% 长期正漂移；事件——2008-07 油 $147 峰后 12 月油 −44%×标普 −22%（双杀）、2020-04 负油价后油 +230%×标普 +43.6%（V 型）、2022-06 能源危机后油 −34%×标普 +17.6%。**机制**：油 vs 美元/欧元 ρ+0.19 弱（「弱美元油牛」证伪）；WTI vs 汽油 ρ+0.71（汽油是 CPI 传导通道）；vs 天然气 ρ+0.10（天然气独立市场）。**当前画像**：WTI $${olWti.length ? olWti[olWti.length - 1].toFixed(1) : ""} × 12 月 ${olW12 !== null ? (olW12 >= 0 ? "+" : "") + olW12.toFixed(1) + "%" : ""}（滚动分位 ${olWPct !== null ? Math.round(olWPct) + "" : ""}%）——**正处急涨毒带内**（历史同带标普 12 月仅 +6.4%/69%，全场最差带）；汽油 12 月 ${olGas12 !== null ? (olGas12 >= 0 ? "+" : "") + olGas12.toFixed(1) + "%" : ""} 跟涨（ρ0.71 通道已点燃）× 天然气 ${olNg12 !== null ? (olNg12 >= 0 ? "+" : "") + olNg12.toFixed(1) + "%" : ""} 独立——盯 12 月涨幅跌破 +20%（脱离毒带）与分位上穿 95（恐慌极值 −1.2%/47% 区）。`}
                      color={olW12 !== null && olW12 >= 20 ? "#f87171" : olW12 !== null && olW12 < -20 ? "#34d399" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="货币与信用"
          slots={
            <>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <FundingPressureCard />
              </div>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <CreditSurveyCard />
              </div>
            </>
          }
        >
                    <GaugeCard
                      title="美国政策利率温度计（驼峰计）"
                      subtitle="Fed Funds 72 年 × 实际利率 × 规则残差"
                      values={irFf.slice(-240)}
                      current={irFfLast}
                      fmt={(v) => v.toFixed(2) + "%"}
                      status={
                        irR === null
                          ? { label: "加载中", tone: "warn" }
                          : irR >= 2
                            ? { label: "限制带（胜率降）", tone: "warn" }
                            : irR >= 0
                              ? { label: "中性带", tone: "ok" }
                              : irR >= -2
                                ? { label: "温和压抑带", tone: "ok" }
                                : { label: "深负压抑带", tone: "warn" }
                      }
                      note={`v94 政策利率族（FEDFUNDS 有效联邦基金利率 1954-07+ 868 月 72 年 × CPIAUCSL × GS10，零新数据）：政策利率本体首次直检（v85 只做曲线形状、15.6 只做实际利率衰退腿一角）。**主发现一（世纪驼峰）**：年代中枢 2.4%（1950s）→ 4.2 → 7.1 → **10.0%（1980s 大通胀顶）**→ 5.1 → 3.0 → **0.6%（2010s ZIRP 谷）**→ 2.9（2020s）——一代驼峰；19.10%（1981-06 沃尔克峰）↔ 0.05%（2020-04 谷）**381 倍摆幅**；72 年 25 轮加息段/28 轮降息段。**主发现二（大诚实否定：利率水平不择时股市）**：零利率/中带/高带标普 12 月中位**全部 +13.6%**（正比例 81%/88%/74%）；「5%+ 压制股市」12 月尺度证伪；半样本完全翻转（前半 ≥3% +6.6%/61% vs 后半 ≥3% **+18.5%/100%**）判读级不稳定——与 v92 估值不择时同构：水平变量是背景不是择时器；世纪腿 vs 衰退同样内生（高利率带衰退月 16% 是政策反应函数不是预测器）。**主发现三（Friedman 世纪口径失败）**：实际利率 r<−2（深负压抑）→ 此后 12 月 CPI +3.3% vs r>2（限制性）→ **+3.3% 完全零差**——「高实际利率压通胀」12 月前瞻无信号（Volcker 通胀惯性 + 衰退后低通胀的内生滞后污染）；标普腿 r>2 正比例 67% vs r<0 83%——限制性利率胜率降 16pp 是本族唯一活弱信号。**周期腿（Fed put 真伪，n=5 事件级）**：首降后 12 月标普——衰退式两场 −13.0%/−20.4%（2007/2008）vs 保险式三场 +19.6%/+53.7%/+34.4%（2019/2020/2023）：**首降本身零信息，降息性质定方向**；加息起点后 12 月 3 涨 1 跌同样零方向。**机制**：期限溢价（GS10−FF）72 年 [−6.5pp（1981-01 沃尔克 FF>GS10）, +3.9pp（1992-12）]，年代 1970s +0.4 → 2010s +1.8 → 2020s +0.3 大起大落；FF vs CPI 同期 ρ+0.71 跟随；规则残差 FF−(CPI+2)：2022-03 **−10.4pp 史上最深落后曲线**（v89「Fed 不盯通胀」定量骨架）vs 1981-06 +7.4 沃尔克超额紧缩；残差 >2 后衰退月 15% vs 松带 12%（弱）。**当前画像**：FF ${irFfLast !== null ? irFfLast.toFixed(2) + "%" : ""}（中带）× 实际利率 ${irR !== null ? (irR >= 0 ? "+" : "") + irR.toFixed(1) + "%" : ""} 恰中性 × 规则残差 ${irTaylor !== null ? (irTaylor >= 0 ? "+" : "") + irTaylor.toFixed(1) + "pp" : ""}（对 CPI+2 规则仍松 2pp）× 期限溢价 ${irTp !== null ? (irTp >= 0 ? "+" : "") + irTp.toFixed(2) + "pp" : ""} 回归常态 × 近 12 月 Δ ${irD12 !== null ? (irD12 >= 0 ? "+" : "") + irD12.toFixed(2) + "pp" : ""} 平台——不松不紧的中间地带，无信号位。盯实际利率上穿 +2（限制带=胜率降）与规则残差转正（对规则由松转紧）。`}
                      color={irR !== null && irR >= 2 ? "#f87171" : irR !== null && irR < -2 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国公司债世纪利差计（Baa−Aaa）"
                      subtitle="BAA−AAA 107 年质量利差"
                      values={cbSpreadSeries.slice(-120)}
                      current={cbSpread}
                      fmt={(v) => v.toFixed(2) + "pp"}
                      status={
                        cbSpread === null
                          ? { label: "加载中", tone: "warn" }
                          : cbSpread >= 2.5
                            ? { label: "危机带（恐慌买点）", tone: "ok" }
                            : cbSpread >= 1.5
                              ? { label: "宽带", tone: "ok" }
                              : cbSpread >= 0.75
                                ? { label: "中位带", tone: "ok" }
                                : { label: "世纪压缩带", tone: "warn" }
                      }
                      note={`v97 公司债世纪族（AAA_YIELD×BAA_YIELD 1919-01+ 107 年 1294 月 + USREC 1900+ + INDPRO 1919+ 大萧条实体腿 + CORP_EQUITY_MV 1945+，零新数据）：质量利差（BAA−AAA）107 年本体首检——v88 只做 BAA−GS10 超额利差（1953+），大萧条段是 1953+ 窗永远补不上的唯一应力测试。**主发现一（利差是衰退同步计不是领先计，大诚实否定级）**：全样本 12 月跳升 >+1pp → 未来 12 月衰退概率 88% vs 基准 33% 看似预测器，但条件化到当时不在衰退的扩张月后信号塌缩——水平 >1.5pp 入衰退概率 19% vs 基准 20% 零信号、跳升 >+0.75pp 仅 29%（n=7）、压缩带 14% 弱——**88% 是「衰退已来」的会计事实不是前瞻**，世纪口径证伪「利差预测衰退」（Fama-French 式叙事在月度水平层面死亡）。**主发现二（宽利差=恐慌买点，反向恐慌族第四员）**：危机带 >2.5pp 市值 4 季 +42.8%/100%（n=3）、标普腿 >1.5pp 12 月 +22.2%/85% vs 压缩带 +10.6%/77%——与 v36 恐慌买点、v95 崩盘反弹窗、v96 套息风暴买点同构；压缩带弱拖累（+9.6%/73%）但不毒且半样本不稳。**主发现三（大萧条应力测试）**：1929-09 股市崩盘月利差仅 1.32pp（信用没先炸）→ 1932-05 峰 **5.64pp**（=2008 峰 3.38 的 1.7 倍）× 工业生产 −51.5%；1937-38 双底利差 1.31→3.17×IP −32.5%；2008 九个月 V 型回笼（窗内峰 3.38→1.89）vs 大萧条四年不回笼。**机制**：年代中枢 1930s 2.17 世纪最高代 → 1940s-60s 0.59~0.79（二战锚定/管制时代）→ 1980s 1.41 → 2020s 0.73；信息在结构（利差）不在水平——BAA>8% vs <5% 市值前瞻 +12.3% vs +9.4% 近零差（水平只是通胀年代镜像，与 v94 利率水平不择时同构）。**当前画像**：利差 ${cbSpread !== null ? cbSpread.toFixed(2) + "pp" : ""}（全史分位 ${cbPct !== null ? Math.round(cbPct) + "" : ""}%）× BAA ${cbBaaLast !== null ? cbBaaLast.toFixed(2) + "%" : ""} × 12 月 Δ ${cbD12 !== null ? (cbD12 >= 0 ? "+" : "") + cbD12.toFixed(2) + "pp" : ""}——**世纪自满区**（史低 0.32 于 1966；2022 加息冲击只推到 1.17 vs 2008 3.38 vs 1932 5.64）；但 C 节已证自满≠前瞻危险——水平不危险、压缩也无所谓，**唯跳升才是事件**：盯 12 月 Δ 上穿 +0.75pp（真前瞻唯一活信号）与水平上穿 1.5pp。`}
                      color={cbSpread !== null && cbSpread >= 2.5 ? "#34d399" : cbSpread !== null && cbSpread < 0.75 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="美国信贷周期温度计（金融化计）"
                      subtitle="消费信贷 × 银行信贷 × 信贷/GDP 缺口"
                      values={bkCc.vals.slice(-120)}
                      current={bkCcK ? (bkCc.m.get(bkCcK) ?? null) : null}
                      fmt={(v) => (v / 1e3).toFixed(0) + "k"}
                      status={
                        bkCcY === null
                          ? { label: "加载中", tone: "warn" }
                          : bkCcY >= 8
                            ? { label: "信贷热带", tone: "danger" }
                            : bkCcY < 0
                              ? { label: "去杠杆·买点带", tone: "ok" }
                              : bkCcY < 3
                                ? { label: "低增带", tone: "ok" }
                                : { label: "正常带", tone: "ok" }
                      }
                      note={`v88 信贷周期族（CONSUMER_CREDIT 1943+ 1005 月 0 null 世纪腿 + BANK_CREDIT 1973+ 2811 周 0 null + CREDIT_TO_GDP 季频 BIS 式缺口，零新数据）：金融周期 literature 核心主张的美国单国检验。**主发现一（信贷热=股市顶，反向家族第 6 员）**：消费信贷 YoY >8% 信贷热带标普 12 月 **−9.3%/38%**（n=8，后半 −9.3%/29%）vs 去杠杆 <0% 带 **+16.3%/97%**（前半 +14.2%/95% 后半 +26.1%/100% 两半稳）——信贷过热与 v81 消费过热/v84 MV 过热/v87 实体过热同构：融资端透支=股市顶，信贷收缩=买点（买恐慌轴第 9 员）；银行信贷同款（收缩 +17.3%/95% vs 强扩张 >8% +6.8%/68%）且收缩月 0% 处衰退内（收缩发生在衰退后修复期=确认器反向）。**主发现二（credit gap 衰退领先器在美国降级）**：信贷/GDP 缺口（10 年滚动偏离）去杠杆 <−3pp +16.3%/100% vs 繁荣 >+3pp +9.9%/75%，但衰退前 24 月曾处繁荣带仅 **3/8**——BIS 缺口主张源于跨国危机样本，美国单国仅 2007 一场信贷危机，缺口是画像不是警报器。**主发现三（金融化世纪斜率）**：信贷/GDP 40.6%（1973-83）→ 74.0%（2020 峰）→ 59.8%（当前）；消费信贷 YoY 年代中枢单调下台阶 12.1%（1950s）→ 3.4%（2020s）——消费者加杠杆速度结构性降速；世纪 4 段去杠杆（1944 战时管制谷 −17.9%、1991、2009-11 21 月、2020）。**机制诚实项**：银行信贷 vs 失业 ρ−0.17 弱、vs GS10 ρ+0.07 无（信贷不受利率驱动、也非实体主驱动——与 v86 住房钝化同构）；消费信贷 vs 零售 ρ+0.36 融资腿存在但不主导（v81 储蓄耗尽同框）；热带 n=8 小且前半 n=1。**当前画像**：消费信贷 YoY ${bkCcY !== null ? (bkCcY >= 0 ? "+" : "") + bkCcY.toFixed(1) + "%" : ""}（正常带下沿贴线）× 银行信贷 YoY ${bkBcY !== null ? (bkBcY >= 0 ? "+" : "") + bkBcY.toFixed(1) + "%" : ""} 正常 × 信贷/GDP ${bkCgLast !== null ? bkCgLast.toFixed(1) + "%" : ""}（缺口 ${bkGap !== null ? (bkGap >= 0 ? "+" : "") + bkGap.toFixed(1) + "pp" : ""} 首次深去杠杆区）——**后金融化时代画像：信贷不热**，与 v84 V 囤积解除、v81 储蓄耗尽一致；盯消费信贷 YoY 破 +8%（信贷热带=反向家族警报）与缺口回升破 +3pp（繁荣带）。`}
                      color={bkCcY !== null && bkCcY >= 8 ? "#f87171" : bkCcY !== null && bkCcY < 0 ? "#34d399" : "#fbbf24"}
                    />
                    <GaugeCard
                      title="美国流动性温度计（美联储资产负债表数量面）"
                      subtitle="放水叙事证伪 · RRP 弹药计"
                      values={nlVals.slice(-60)}
                      current={nlLast}
                      fmt={(v) => v.toFixed(2) + "T"}
                      status={
                        nlPct === null
                          ? { label: "加载中", tone: "warn" }
                          : nl12 !== null && nl12 > 0.3
                            ? { label: "放水段·无信号", tone: "ok" }
                            : nl12 !== null && nl12 < -0.3
                              ? { label: "收水段·无信号", tone: "warn" }
                              : nlPct > 0.8
                                ? { label: "缓注·平庸带", tone: "warn" }
                                : { label: "中带", tone: "ok" }
                      }
                      note={`v78 美国流动性三件套（WALCL 联储总资产 / TGA 财政部账户 / RRP 逆回购，周频 2002-12+ 1249 行→288 月末，零新数据）：净流动性 = WALCL − TGA − RRP，是 2020 时代风险资产的核心数量叙事。**主结论（大诚实否定）：「美联储放水 = 买股票」流行叙事全史证伪**——放水段（Δ12>+0.3T）标普 12 月 +13.8%/80% vs 收水段（Δ12<−0.3T）**+13.4%/93% 无差异**（收水正比例反而更高）；放水两半正比例翻转（94%→57%）；缓注平静带最平庸（+7.8%/72%）；水平分位 era 单调上行失效（2008+ 几乎总在 80%+ 分位，n=210 无信号）。机制三件：净流动性 vs 银行准备金 ρ+0.97 = **会计恒等镜像**（净流动性就是准备金，无新信息）；vs 标普同期 ρ**−0.33** = 放水是危机响应（同期股市在跌的救命钱，因果倒置）；vs 金融条件仅 −0.16（数量面与价格面 v75 弱耦合）。**RRP 是三件套唯一活信号**：RRP 大降（Δ12<−0.5T，货基资金流向风险资产）→ 标普 12 月 **+16.4%/100%**（n=17）vs RRP 大升 >+0.5T 仅 +1.0%/55%（对称两向）；收水段尾后 12 月 +13.0%/+27.9%（2019/2023 两段 = 收水结束即底部，n=2 定性）。当前 WALCL ${nlWLast !== null ? nlWLast.toFixed(2) + "T" : ""}（2022 峰 8.94T，QT −2.2T）− TGA ${nlTLast !== null ? nlTLast.toFixed(2) + "T" : ""} − RRP ${nlRLast !== null ? nlRLast.toFixed(2) + "T" : ""} = 净流动性 ${nlLast !== null ? nlLast.toFixed(2) + "T" : ""}（expanding ${nlPct !== null ? Math.round(nlPct * 100) + "% 分位" : ""}，12 月 Δ ${nl12 !== null ? (nl12 >= 0 ? "+" : "") + nl12.toFixed(2) + "T" : ""}）——QT 后缓注平庸带 × **RRP 已从 2.64T 峰归零至 ${nlRLast !== null ? nlRLast.toFixed(2) + "T" : ""} = 信号弹药耗尽**（未来 RRP 大降买点失效）× 准备金 ${"2.98T"}：数量面无信号时代，盯价格面（v75 金融条件）与 RRP 若重启回升（货基回流的逆风信号）。`}
                      color={nl12 !== null && nl12 > 0.3 ? "#94a3b8" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="美国金融条件指数（NFCI / ANFCI）· 联储之眼"
                      subtitle="105 价综合与买恐慌总开关"
                      values={fcVals.slice(-60)}
                      current={fcLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2)}
                      status={
                        fcPct === null
                          ? { label: "加载中", tone: "warn" }
                          : fcPct > 0.8
                            ? { label: "极紧·危机带", tone: "warn" }
                            : fcPct > 0.6
                              ? { label: "偏紧", tone: "warn" }
                              : fcPct > 0.4
                                ? { label: "中性", tone: "ok" }
                                : fcPct > 0.2
                                  ? { label: "偏松", tone: "ok" }
                                  : { label: "极松·平庸带", tone: "warn" }
                      }
                      note={`v75 金融条件指数 ANFCI（芝加哥联储增长调整版，周频 1971+ 2915 行→671 月，零新数据）：105 个金融价格（利差/曲线/波动率/量）的加权综合，正=紧、负=松——美联储视角的「一切金融价格」，是政策与市场之间的中介目标。**主信号（动量买恐慌总开关，正向买点带）**：条件 6 月急松（Δ<分位 20）→ 标普 12 月 **+14.2%/正比例 96%**（n=53，两半 95%/100% 全同向——全研究最干净的正比例族之一）vs 急紧 +6.8%/58%——金融条件急松 = 联储救市响应 = 跨资产买恐慌（v36 VIX/v39 汇率/v69 EPU）的综合版总开关；缓动量无差（缓松 +13.2% vs 缓紧 +11.6%），信号全在尾部。**水平前瞻 era 锁定（诚实否定）**：绝对带极松 <-0.6 两半翻转（前半 +10.3%/92% → 后半 −0.7%/48%）——QE 时代极松不再等于未来收益，归档；无前视极紧 >80% −9.4%/48% 但 n=21 全是 2008-09 单段（单一事件污染）不立规则。**综合指数的独立增量（定性发现）**：条件极紧月中 76% 质量利差同极紧、41% 曲线倒挂——但 ANFCI 独有极紧（利差曲线皆不显）n=8 月后 12 月标普 **−39.3%**——条件先于单指标喊狼来了 = 综合指数的存在意义（n 薄只做判读）。**实体传导（增长调整的代价）**：条件极紧（n=103）后 12 月失业 **+1.01pp** vs 极松（n=157）−0.45pp；vs 联邦基金 ρ+0.52（政策传导硬）、vs VIX +0.54、vs 质量利差 +0.52、vs 曲线 −0.35。**体制（时代级发现）**：紧缩峰（>1.0）全史 14 段全部在 1971–1987 大通胀/沃尔克时代与 2008-09——**2009 后 18 年零紧缩峰**（Fed put 时代条件被托底），峰谱 1974 5.15 / 1982 4.28 / 2008 3.83。当前 ANFCI ${fcLast !== null ? (fcLast >= 0 ? "+" : "") + fcLast.toFixed(2) : ""}（expanding ${fcPct !== null ? Math.round(fcPct * 100) + "% 分位" : ""}，6 月 Δ ${fcMom6 !== null ? (fcMom6 >= 0 ? "+" : "") + fcMom6.toFixed(2) : ""}）× NFCI ${nfciLast !== null ? (nfciLast >= 0 ? "+" : "") + nfciLast.toFixed(2) : ""}——CPI ${cpiYoY !== null ? cpiYoY.toFixed(1) + "%" : ""} × EPU ${epuPct !== null ? Math.round(epuPct * 100) + "% 分位" : ""} × 信心 ${mcPct !== null ? Math.round(mcPct * 100) + "% 分位" : ""} 的三重恶化下金融条件仍偏松（38% 分位偏松带）= **政策叙事与实际条件的背离活体**：若 70s 规律（通胀 4%+ → 条件紧到 >1.0）在今天兑现，当前 -0.50 距离紧缩峰还有一个沃尔克级距离——盯 6 月 Δ 转急紧（>+0.14）与分位穿 60%（条件转紧确认），急松重现则是买恐慌开关（96% 前例）。`}
                      color={fcMom6 !== null && fcMom6 < -0.15 ? "#34d399" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="美国货币流通速度温度计（名义过热计）"
                      subtitle="流通速度 × M2 × 产出缺口"
                      values={vvV.vals.slice(-100)}
                      current={vvVLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        vvV4 === null
                          ? { label: "加载中", tone: "warn" }
                          : vvMv !== null && vvMv > 8
                            ? { label: "名义过热带", tone: "warn" }
                            : vvV4 > 3
                              ? { label: "转手加速·过热带", tone: "warn" }
                              : vvV4 < -3
                                ? { label: "囤积·买点带", tone: "ok" }
                                : { label: "平稳带", tone: "ok" }
                      }
                      note={`v84 货币流通速度族（M2_VELOCITY 1959+ 271 季 0 null + M2 813 月 + CPIAUCSL + OUTPUT_GAP 311 季 + GDP/GS10，零新数据；月频序列按季末月对齐）：MV=PQ 恒等式的最后一项，v78 数量面/v83 财政面之后收口。**主发现一（通胀由 V 主导不由 M——2020-21 货币主义反例的定量定案）**：V 动量 vs CPI YoY ρ**+0.42** vs M2 动量仅 **+0.09**（n=267）；vs 名义增长 +0.54 vs +0.28——「印钱→通胀」在季度动量上基本死，转手意愿（需求热度）才是通胀腿；2020-21 案例复盘：M2 +25% 而 V 从 1.44 崩至 1.13（囤积/资产通胀非商品通胀），2022 V 回升才与通胀同爆。**主发现二（MV 名义过热带 = 股市顶，反向家族第 4 员）**：MV 合成动量 >+8%（名义 GDP 过热）→ 标普 4 季仅 **+2.4%/50%**（n=8 全在后半）vs 正常带 4–8% +11.4%/82%——与 v81 消费过热、v82 quits 过热同构：名义活动过热 = 股市顶；名义收缩 <0% 反而 +23.5%/100%（n=5，V 型买点）。**主发现三（V 两端带 U 形）**：V 动量 >+3%（转手加速）+21.1%/100%（n=10 后半）顺流；<−3%（囤积/陷阱）**+17.9%/91%**（n=23，前半 +15.7%/86% 后半 +19.4%/100% 两半稳——买恐慌同构）；最差是缓降带 −3~0 仅 +3.5%/59%（阴跌带）。**诚实否定**：产出缺口水平带区分度弱（偏热 +9.7% vs 偏冷 +11.6% 无序），缺口 >+2% 过热带可评窗口仅 1 季；V 水平分位无信号；V 动量 vs 标普前瞻 ρ−0.10。**机制**：Okun ρ−0.83 实锤（缺口-失业标准链）；V vs GS10 ρ+0.54（利率 = 持币机会成本方向正确）；V vs CPI 水平 ρ+0.17 弱（长期下行趋势污染）。**当前画像**：V ${vvVLast !== null ? vvVLast.toFixed(2) : ""}（2020 谷 1.13 回升 +26%，**vs 疫情前缺口 −1% 囤积已完全解除**——与 v81 储蓄耗尽同构）× 4 季动量 ${vvV4 !== null ? (vvV4 >= 0 ? "+" : "") + vvV4.toFixed(1) + "%" : ""} 平稳 × M2 动量 ${vvM4 !== null ? (vvM4 >= 0 ? "+" : "") + vvM4.toFixed(1) + "%" : ""} × MV 动量 ${vvMv !== null ? (vvMv >= 0 ? "+" : "") + vvMv.toFixed(1) + "%" : ""}（4–8% 正常带，离 8% 过热线远）× CPI YoY ${vvCpi !== null ? (vvCpi >= 0 ? "+" : "") + vvCpi.toFixed(1) + "%" : ""} × 缺口 ${vvOgLast !== null ? (vvOgLast >= 0 ? "+" : "") + vvOgLast.toFixed(1) + "%" : ""}（偏热未过热）——名义端健康不过热；盯 MV 动量破 +8%（名义过热带，历史上股市顶）与 V 动量破 −3%（囤积买点带）。`}
                      color={vvMv !== null && vvMv > 8 ? "#f87171" : vvV4 !== null && vvV4 < -3 ? "#34d399" : "#94a3b8"}
                    />
        </GaugeSub>
        <GaugeSub title="财政与分配"
        >
                    <GaugeCard
                      title="美国财政温度计（利率−增长率滚雪球计）"
                      subtitle="利息负担 × 债务 × 增长消化"
                      values={fbIb.vals.slice(-100)}
                      current={fbIbLast}
                      fmt={(v) => v.toFixed(2) + "%"}
                      status={
                        fbRg === null || fbIbLast === null
                          ? { label: "加载中", tone: "warn" }
                          : fbRg > 1
                            ? { label: "滚雪球带", tone: "danger" }
                            : fbIbLast > 4
                              ? { label: "重负回升带", tone: "warn" }
                              : fbRg < 0 && fbIbLast < 3
                                ? { label: "消化带", tone: "ok" }
                                : { label: "过渡带", tone: "ok" }
                      }
                      note={`v83 财政赤字族（INTEREST_BURDEN 利息/GDP 1947+ 319 季 + US_DEBT_GDP 债务/GDP 1966+ 242 季 + FED_DEFICIT/GDP 1947+ + GS10，零新数据；⚠ FED_DEFICIT 源序列按收−支存负值，已翻正为赤字口径）：MMT vs 财政主导之辩的数据面。**主发现一（Blanchard 滚雪球算术史检成立）**：r>g 季（n=102）债务/GDP 年变动 **+1.68pp**、78% 升 vs r<g 季（n=136）仅 **+0.18pp**、51% 升——r−g 差主导债务动态，赤字只是放大器（r>g 且赤字 +1.85pp vs r<g 且赤字 +0.52pp）；年代看仅 1980s 出现长正段（+2.0pp 滚雪球年代），2010s 最负（−2.9pp 大消化）。**主发现二（赤字顺风带单调，反向解读）**：赤字/GDP 4–8% 扩张带标普 4 季 **+16.3%/89%**（n=35）> 战争级 >8% +12.1%/73%（n=15，前半 +8.0%/78% 后半 +20.5%/67% 两半都正）> 常态 +9.6% > 收敛 <2% 仅 +6.6%/62%——大赤字 = 财政注入顺流，且赤字 vs 产出缺口 ρ**−0.55**（n=310）凯恩斯反周期实锤（大赤字集中衰退期 = 自动稳定器，顺风带含反弹混杂非因果利好）；「挤出警报」利息负担 >3% 带反而 +16.4%/100%（n=13 全在 2023+，era 锁定判读级）。**主发现三（机制三项）**：赤字 vs 2s10s ρ**+0.36**（供给挤压期限溢价 → 曲线陡，n=201）✓ 经典传导；赤字 vs 金价 4 季 ρ**+0.42**（n=134）财政主导计季度动量成立（v40 金价实际利率主导的补证）；利息负担 vs GS10 ρ+0.80（利率的财政后果传导实锤）。**当前画像**：债务/GDP ${fbDebtLast !== null ? fbDebtLast.toFixed(0) + "%" : ""}（超二战峰 119%，2020 峰 133% 回落）× 利息负担 ${fbIbLast !== null ? fbIbLast.toFixed(2) + "%" : ""}（2022 低谷 2.34% 后持续回升，距 90s 峰 4.99% 不到 1pp）× 赤字/GDP ${fbDefR !== null ? fbDefR.toFixed(1) + "%" : ""}（4–8% 扩张带）× r−g ${fbRg !== null ? (fbRg >= 0 ? "+" : "") + fbRg.toFixed(1) + "pp" : ""}（GS10 ${fbGs !== null ? fbGs.toFixed(2) + "%" : ""} < 名义增长 ${fbGY !== null ? fbGY.toFixed(1) + "%" : ""}，增长仍在消化）——Blanchard 条件未破但利息负担回升段最陡，盯 r−g 转正（滚雪球带触发）与利息负担破 4.5%（90s 峰区）。`}
                      color={fbRg !== null && fbRg > 1 ? "#f87171" : fbIbLast !== null && fbIbLast > 4 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国财政世纪计（79 年赤字）"
                      subtitle="80 年收支 × 债务/GDP × 产出缺口"
                      values={fsDefSeries}
                      current={fsDef}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%"}
                      status={
                        fsDef === null
                          ? { label: "加载中", tone: "warn" }
                          : fsDef < -6
                            ? { label: "深赤字刺激带", tone: "ok" }
                            : fsDef < -3
                              ? { label: "中赤字带", tone: "ok" }
                              : fsDef < 0
                                ? { label: "常赤字带", tone: "ok" }
                                : { label: "盈余危险带", tone: "warn" }
                      }
                      note={`v101 财政世纪族（FED_OUTLAYS/RECEIPTS 1947+ 79 年季 SAAR × GDP × GDPC1×GDP_POTENTIAL 产出缺口 1949+ × US_DEBT 1966+ 60 年，零新数据）：财政是最后一个没整族直检的 GDP 大部门（v29 只做中国杠杆脉冲、v83 只做美财政脉冲）。**主发现一（赤字顺周期利好，盈余是前瞻毒药）**：市值 4 季深赤字 <-6% → **+14.7%/89%**（后半 +15.1%/91% 一致）单调降至盈余 ≥0% → **−0.6%/48%**（前后两半皆负）——盈余带胜率接近抛硬币；缩支 <0 带 +19.4%/83% 全场最高（财政版反向恐慌）。**主发现二（扩张月盈余=衰退前夜，完全反直觉单调）**：仅扩张月条件化入衰退概率——深赤字 **0%** / 中赤字 8% / 常赤字 26% / 盈余 **40%**——财政越健康衰退越近（盈余=顶部过热的镜子：1969、1998-2001、2007 赤字都小）；和平时代唯一长盈余段 1998-2001 紧接科网熊+2001 衰退。**主发现三（产出缺口是活着的衰退领先计）**：缺口 >1% 过热 → 入衰退概率 **32%** vs 正常 8% vs 负缺口 5%；市值腿极端过热 >3% +3.2%/62% vs 负缺口深 +17.3%/83% 单调。**大诚实否定**：赤字→此后 CPI 深赤字 +2.9% vs 盈余 +3.0%（财政通胀假说 79 年无痕死亡，MMT 担忧的通道不存在）；**Reinhart-Rogoff 审判**——债务/GDP >90% 此后 4 季实际 GDP +2.4% vs <60% +3.2%，90% 悬崖不存在（仅 0.8pp 温和梯度）；债务/GDP 分位带市值 +11.9%/81% vs +12.1%/75% **水平零信号第五例**（v92/v94/v97/v99 同款）；赤字 vs 家庭信贷同期 ρ+0.46（顺周期非挤出）。**实验场**：2009 ARRA（和平最深 −9.0%）→ 后 4 季 +42.8%；2020 CARES（全史最深 −26.8%）→ +46.2%（转移支付→v99 储蓄率 31.8%→消费 V 型闭环）；战时 42% 峰值在库外（数据 1947 起，诚实标注）。**体制**：支出/GDP 年代线 1950s 17% → 2020s 24% 逐代抬升；赤字年代 1950s −0.5% → 2020s −6.1% 无一代逆转；债务/GDP 1966 40% → 1981 低点 31% → 2020 峰 133% → 当前回落。**当前画像**：支出/GDP 24% × 收入/GDP 19% × 盈余率 ${fsDef !== null ? (fsDef >= 0 ? "+" : "") + fsDef.toFixed(1) + "%" : ""} × 债务/GDP ${fsDebtG !== null ? fsDebtG.toFixed(0) + "%" : ""}（vs 峰 133%）× 产出缺口 ${fsGap !== null ? (fsGap >= 0 ? "+" : "") + fsGap.toFixed(1) + "%" : ""}（>1% 过热带，衰退概率 32% 区）× 支出冲动 ${fsOutY !== null ? (fsOutY >= 0 ? "+" : "") + fsOutY.toFixed(1) + "%" : ""}——**过热期仍深赤字的矛盾组合**：赤字带利好市值但缺口过热带利空且逆周期弹药已在消耗；盯产出缺口回落与盈余率走向 0（越健康越危险的反读法则）。`}
                      color={fsDef !== null && fsDef < -6 ? "#34d399" : fsDef !== null && fsDef >= 0 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="美国企业利润温度计（资本份额计）"
                      subtitle="NIPA 利润 × 利润/GDP 份额 × 80 年分位"
                      values={pfCp.vals.slice(-120)}
                      current={pfShare}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        pfY === null || pfShare === null
                          ? { label: "加载中", tone: "warn" }
                          : pfY >= 15
                            ? { label: "利润热·股市毒带", tone: "warn" }
                            : pfY < -10
                              ? { label: "利润衰退·买点带", tone: "ok" }
                              : { label: "正常带", tone: "ok" }
                      }
                      note={`v90 企业利润族（CORP_PROFITS NIPA 真值口径 1946+ 314 季 + GDP，零新数据）：v62 市场隐含盈利的美国真值对照。**主发现一（利润份额 80 年史高活体）**：利润/GDP ${pfShare !== null ? pfShare.toFixed(1) + "%GDP" : ""} = **1946 以来最高（${pfSharePct !== null ? Math.round(pfSharePct) + "" : ""}% 分位，1986 谷 3.7% → 2026 峰 13.1% 四十年翻倍）**——年代中枢 5.3%（1980s）→ 10.4%（2010s）→ 11.5%（2020s），与 v76 工资停滞完美镜像（劳动份额下降=资本份额上升）；机制腿：份额 vs GS10 ρ**−0.54**——高利率=资本份额谷（1980s 5.3% × GS10 两位数）、低利率=资本份额峰，「金融压制/低利率把分配从劳动转向资本」的定量骨架。**主发现二（利润热=股市毒，半样本翻转）**：利润 4 季 YoY >+15% 热带标普 12 月前半 +12.0%/98%（n=45）→ 后半 **−9.2%/27%**（n=15）——翻转不进引擎，但与 v62 市场口径「盈利顶 >+20% → 上证 −17.1%」同构：现代利润高增长不再推升股市（分配红利见顶 + 低基数效应）；当前利润 YoY ${pfY !== null ? (pfY >= 0 ? "+" : "") + pfY.toFixed(1) + "%" : ""} 正处热带 × 标普 12 月已实现仅 +0.9% = 后半模式活体现场。**主发现三（利润衰退=买点，买恐慌轴第 10 员）**：利润衰退 <−10% 带 +20.4%/100%（前半 100% 后半 100% n=12 零例外，分子崩=底部区）；12 场衰退 10 场衰退内利润崩 −9%~−46%（GFC −46% 最深，例外 1990 +4.3%/2020 −2.0% 现代韧性）；前 6 月利润动量 8/12 为正 = 利润与衰退同爆不领先（与 v87 CFNAI 同款确认器）；利润 β 4.4x 放大（std 15.6pp vs GDP 3.5pp）。**诚实项**：份额带对股市无单调（高份额 +14.0%/76% vs 低份额 +8.4%/83%，前半 +17.9%/100% 后半翻转）——分配失衡不伤害股市（股市就是资本）；当前 +26.6% 含 2025-06 低基数效应；热带 n=15 小。**当前画像**：利润 YoY ${pfY !== null ? (pfY >= 0 ? "+" : "") + pfY.toFixed(1) + "%" : ""}（${pfK ?? ""}）热带 × 份额 ${pfShare !== null ? pfShare.toFixed(1) + "%GDP" : ""} 80 年史高 × GS10 5.13%——**资本份额极值年代**（税改+低利率+议价权三红利叠加）；盯份额回落（分配再平衡拐点=股市结构逆风）与利润 YoY 破 −10%（衰退买点带）。`}
                      color={pfY !== null && pfY >= 15 ? "#fbbf24" : pfY !== null && pfY < -10 ? "#34d399" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国生产率引擎（引擎计）"
                      subtitle="NFB 生产率 78 年 × 分配缺口"
                      values={prP4Series.slice(-120)}
                      current={prP4}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%"}
                      status={
                        prP4 === null
                          ? { label: "加载中", tone: "warn" }
                          : prP4 >= 3
                            ? { label: "引擎全开", tone: "ok" }
                            : prP4 >= 2
                              ? { label: "强跑带", tone: "ok" }
                              : prP4 >= 1
                                ? { label: "中间带（最弱）", tone: "warn" }
                                : { label: "停滞反弹窗", tone: "warn" }
                      }
                      note={`v93 生产率族（PROD_NFB 非农企业产出/小时 × ULC_NFB 单位劳动成本 × REAL_COMP 实际报酬/小时，1947+ 319 季 78 年，零新数据）：工资（v76）+利润（v90）+生产率三角闭合——分配恒等式活体检验。**主发现一（世纪三线）**：黄金时代 1950s 生产率 +2.8×实际工资 +3.1（工资跑赢=劳动份额 1960 峰）→ 1970s 崩塌（生产率 1.9×ULC 6.1=滞胀根源，1974 生产率 −2.2 全史最差）→ 2000s IT 复兴尾焰 2.7 → 2010s 大停滞 1.3 → 2020s 回升 2.3；实际工资年代中枢 1950s 后 70 年从未重上 +1.3——**劳动的世纪失速**。**主发现二（引擎确认器，非单调 U 型）**：生产率 >3% 加速带 → 标普 12 月 **+14.2%/96% 正比例**（n=53 仅 2 次负，全场最高之一；半样本 100%/93% 稳健）；中间带 1~2% 反而最弱 +6.7%/74%，停滞带 <1% +14.2%/83%（多为衰退后反弹窗）——两端好中间弱，生产率是顺风确认器不是择时器（可评窗 2004+ 263 月，受标普序列起点限制）。**主发现三（分配恒等式闭合）**：缺口（生产率−实际工资增速）>1pp → 此后 12 月利润份额 **+4.6%**（n=403）vs 工资跑赢 >1pp **−7.6%**（n=150），ρ=+0.39（n=940）；劳动份额（实际报酬/生产率）当前 ${prLabLast !== null ? prLabLast.toFixed(1) : ""} = **1947 以来全史最低**（${prLabPct !== null ? Math.round(prLabPct) + "" : ""}% 分位，1960 峰 162.6 → −44%）——v90 利润份额 13.1% 史高的完美镜像。**ULC 腿**：ULC >3.5% → 此后 12 月 CPI +4.4% vs <0 带 +1.9%（v4「ULC 热是粘性 CPI 最强领先」世纪重确认）；股市正比例 94%→70% 成本挤压。**机制诚实项**：生产率 vs GS10 ρ=−0.15——「生产率抬自然利率」世纪口径不成立（加速多发生在衰退后宽松期，与利率周期混淆）；vs 利润 YoY ρ=+0.32；78 年 15 次加速 episode 含 2023-12。**当前画像**：AI 加速 2023-12 现形（峰 +3.5%）→ 已退潮至 ${prP4 !== null ? (prP4 >= 0 ? "+" : "") + prP4.toFixed(1) + "%" : ""}（强跑带非加速带）；ULC ${prU4 !== null ? (prU4 >= 0 ? "+" : "") + prU4.toFixed(1) + "%" : ""} 偏热下沿 × 实际工资 ${prC4 !== null ? (prC4 >= 0 ? "+" : "") + prC4.toFixed(1) + "%" : ""} → 缺口 ${prGap !== null ? (prGap >= 0 ? "+" : "") + prGap.toFixed(1) + "pp" : ""} 生产率跑赢=利润份额仍在扩张通道、劳动份额 ${prLabLast !== null ? prLabLast.toFixed(1) : ""} 史低续创新低。盯生产率重返 >3%（AI 第二波现形）与缺口转负（工资追上=利润份额拐点，v90 倍数坍塌引信）。`}
                      color={prP4 !== null && prP4 >= 3 ? "#34d399" : prP4 !== null && prP4 >= 2 ? "#5eead4" : "#fbbf24"}
                    />
                    <GaugeCard
                      title="美国家庭弹药计（储蓄 × 信贷）"
                      subtitle="PSAVERT 68 年 × 消费信贷 84 年"
                      values={psvSav.slice(-120)}
                      current={psvSavLast}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        psvSavLast === null
                          ? { label: "加载中", tone: "warn" }
                          : psvSavLast < 3
                            ? { label: "透支区", tone: "warn" }
                            : psvSavLast < 4.5
                              ? { label: "弹药耗尽带", tone: "warn" }
                              : psvSavLast < 8
                                ? { label: "正常储蓄带", tone: "ok" }
                                : { label: "高储蓄弹药带", tone: "ok" }
                      }
                      note={`v99 家庭部门族（PSAVERT 1959-01+ 68 年 × REAL_DISP_INCOME 1959+ 68 年 × CONSUMER_CREDIT 1943-01+ 84 年 × GDP 1947+，零新数据）：家庭部门占 GDP 70% 首次整族直检（v64/v81 消费只做水平与信心、v88 信贷只做非金融总部门）。**主发现一（家庭去杠杆=股市买点，反向恐慌族第六员）**：消费信贷 12 月增长 <0 去杠杆带 → 股权市值 4 季 **+14.7%/100%**（n=18）vs 信贷热 >8% +9.1%/66%；仅扩张月条件化信贷热入衰退概率 **25% vs 基准 18%**（+7pp 弱升温，v88 总部门结论的家庭版确认）。**主发现二（跨期选择计死亡）**：储蓄率水平对此后 12 月实际收入零分辨力（<3% +3.1% vs 3~6% +3.0% vs >10% +3.9%，四带皆 ~3%）——低储蓄≠透支未来收入；但股权腿反直觉单调：高储蓄 6~10% 带 +13.9%/82% vs <3% +6.9%/67%（高储蓄=股市弹药）——诚实标注：<3% 带是**单事件带**（37 月中 33 月集中在 2005-08 GFC 前夜，另 2022×3 通胀挤压），统计上等于「GFC 前夜」一个样本。**主发现三（信贷/GDP 水平零信号，v92/v94/v97 同款第四例）**：80 分位线 17.6% 上下带市值 4 季 +11.2%/77% vs +11.4%/76% 完全无差。**体制三线**：储蓄率世纪下台阶 1970s 12.4% 峰 → 2000s 4.3% 谷 → 2010s-20s ~6% 新中枢；信贷增长百年减速线 +11.1%（1970s 峰）→ **+2.7%（2020s 最慢代，八个年代无一回升）**；信贷/GDP 4.3%（1947）→ 18.1%（2008 峰）→ 20.6%（2020 疫情峰）→ 15.8%（当前，家庭真实去杠杆 18 年首降）。**实验场**：2005-07 储蓄荒谷 1.4% → 此后 6 季市值 **−32.9%**（GFC，全史唯一极低储蓄段对应最大股灾）；2020-04 储蓄率 31.8% 峰 → 2021 实际消费 12 月 +25.5% V 型（超储→消费 100% 兑现）→ 2022-04 回落 +3.0%。**大诚实否定**：低储蓄此后 12 月 CPI +3.6% vs 高储蓄 +4.5%（需求拉动假说死亡，高储蓄带 CPI 更高是 1970s 年代混杂）；储蓄率动量自相关 ρ+0.73（高惯性体制变量）vs 收入动量 ρ+0.16（收入加速不可预测）。**当前画像**：储蓄率 ${psvSavLast !== null ? psvSavLast.toFixed(1) + "%" : ""}（全史分位 ${psvSavPct !== null ? psvSavPct.toFixed(0) + "%" : ""}，距 2005 式透支区一步）× 实际收入 12 月 ${psvInc12 !== null ? (psvInc12 >= 0 ? "+" : "") + psvInc12.toFixed(1) + "%" : ""}（停滞）× 消费信贷 12 月 ${psvCc12 !== null ? (psvCc12 >= 0 ? "+" : "") + psvCc12.toFixed(1) + "%" : ""}（历史最慢区=冷信贷利好带 +13.1%/81%）× 信贷/GDP 15.8%（vs 峰 20.6%）——**家庭弹药耗尽态**：消费重启只能靠收入加速（而收入动量 ρ+0.16 不可预测），不能再靠储蓄或信贷；盯储蓄率跌破 3%（透支区，2005 式 GFC 前信号）。`}
                      color={psvSavLast !== null && psvSavLast < 3 ? "#fbbf24" : psvSavLast !== null && psvSavLast >= 8 ? "#34d399" : "#5eead4"}
                    />
                    <GaugeCard
                      title="美国消费温度计（储蓄垫计）"
                      subtitle="防御急升=买点 · 耗尽=虚假韧性"
                      values={ceS.vals.slice(-60)}
                      current={ceSav}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        ceSav === null
                          ? { label: "加载中", tone: "warn" }
                          : ceSav12 !== null && ceSav12 > 1.5
                            ? { label: "防御急升·买点带", tone: "ok" }
                            : ceSav12 !== null && ceSav12 < -1.5
                              ? { label: "耗储蓄带", tone: "danger" }
                              : ceSavPct !== null && ceSavPct > 0.8
                                ? { label: "高储蓄·蓄水带", tone: "ok" }
                                : ceSavPct !== null && ceSavPct <= 0.2
                                  ? { label: "耗尽区", tone: "warn" }
                                  : { label: "中带", tone: "ok" }
                      }
                      note={`v81 美国消费引擎（PSAVERT 储蓄率 1959+ 813 月全史 + REAL_DISP_INCOME 实际收入全史 + REAL_PCE 实际消费——⚠ 源数据仅 2007+ 非空，诚实披露；零新数据）：GDP 七成是消费，v74 检验了信心（说的），本族检验消费（做的）。**主发现（储蓄防御急升 = 买恐慌第 7 成员，两半稳）**：3 月均储蓄率 12 月升 >+1.5pp（防御模式启动）→ 标普 12 月 **+24.1%/91%**（n=46，前半 +20.4%/88%、后半 +25.7%/93%）vs 缓升带仅 +9.5%——居民集体囤垫子 = 恐慌顶点；储蓄率 >80% 分位 +28.6%/93%（n=14）同向。**耗储蓄带后半失效（翻转警报）**：12 月降 <−1.5pp（耗垫子）前半 +13.6%/100% → **后半 −0.4%/50%**——靠储蓄维持的消费在垫子变薄时失去股市顺风。**当前正处耗尽区（虚假消费韧性）**：储蓄率 ${ceSav !== null ? ceSav.toFixed(1) + "%" : ""}（vs 疫情前 2019 均值 7.3% = **−3.5pp**，12 月 Δ ${ceSav12 !== null ? (ceSav12 >= 0 ? "+" : "") + ceSav12.toFixed(1) + "pp" : ""} 仍在降）× 消费 YoY ${cePceY !== null ? (cePceY >= 0 ? "+" : "") + cePceY.toFixed(1) + "%" : ""} 稳 × 收入 YoY ${ceIncY !== null ? (ceIncY >= 0 ? "+" : "") + ceIncY.toFixed(1) + "%" : ""} 弱 × 缺口 ${ceGap !== null ? (ceGap >= 0 ? "+" : "") + ceGap.toFixed(1) + "pp" : ""}（消费远超收入）——**信心冰点（v74 说的）但没人多存钱（ρ−0.05 正交）**，消费稳靠垫子维持而垫子快没了：虚假韧性，收入回升或储蓄率触底是消费持续性的两个出口。**诚实否定**：消费是确认器不是领先器（vs GDP 同期 +0.68、GDP 领先 4 季 +0.69 > 消费领先 −0.14——投资先动消费后确认）；消费负增长衰退确认力弱（5/27，2020/2022 污染）vs 收入 YoY<0 稍强（14/93）；消费 >3% 过热带反而 +1.7%/55%（过热=顶部信号 n=49）；财富效应弱（vs 净资产 +0.35 同期、领先 −0.22 反号）。`}
                      color={ceSav12 !== null && ceSav12 > 1.5 ? "#34d399" : ceSavPct !== null && ceSavPct <= 0.2 ? "#f87171" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="美国家庭净资产 4 季同比"
                      values={nwYoy}
                      current={nwLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        nwLast === null
                          ? { label: "加载中", tone: "warn" }
                          : nwLast < 0
                            ? { label: "缩水冲击", tone: "danger" }
                            : nwLast < 2
                              ? { label: "失速", tone: "warn" }
                              : { label: "安全区", tone: "ok" }
                      }
                      note="<0 → 8 季衰退 53% vs 25%、实际消费 +0.4% vs +2.5%（财富侧唯一有效规则）；膨胀/高估值无预测力——弹性 40 年 2.9×，缩水杀伤在放大。"
                      color={nwLast !== null && nwLast < 0 ? "#f87171" : nwLast !== null && nwLast < 2 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="估值与情绪"
          slots={
            <>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <CreditPanicCard />
              </div>
            </>
          }
        >
                    <GaugeCard
                      title="美股估值世纪钟（巴菲特指标 · 棘轮计）"
                      subtitle="巴菲特指标 78 年 × 股债性价比"
                      values={bfBf.vals.slice(-120)}
                      current={bfPct}
                      fmt={(v) => v.toFixed(0) + "%"}
                      status={
                        bfPct === null
                          ? { label: "加载中", tone: "warn" }
                          : bfPct >= 99
                            ? { label: "史高棘轮带", tone: "warn" }
                            : bfPct >= 80
                              ? { label: "高位棘轮带", tone: "warn" }
                              : bfPct >= 20
                                ? { label: "中位带", tone: "ok" }
                                : { label: "深度价值带", tone: "ok" }
                      }
                      note={`v92 估值世纪钟族（BUFFETT 非金融股权市值/GDP 1947+ 315 季 78 年 × EARNINGS_YIELD × GS10，零新数据）：巴菲特称「任何时刻可能是最佳单一估值指标」——美股估值侧首次直检。**主发现一（世纪棘轮，不是钟摆）**：年代中枢 51%（1950s）→ 73 → 51 → 44（1980s 谷）→ 83（1990s）→ 106 → 128 → **194%（2020s）**——90 年代起每代都比上代贵，2020s 中枢 = 1950s 的 3.8 倍；1982 谷 32% → 当前 ${bfLast !== null ? bfLast.toFixed(0) + "%" : ""} **全史最高就是现在**（8 倍摆幅）。**主发现二（大诚实否定：估值不择时）**：>90% expanding 分位带（n=200）标普 12 月 **+12.0%/81%**——与市场整体无异，且前半 +9.0%/77% vs 后半 **+13.8%/83% 更贵反而更好**；FED model（E/Y−GS10 >+2pp 股远便宜带 n=239）+11.6%/80% vs 中性带 +15.8% 同样无分辨力；「高估值×高利率双杀」象限 12 月 +12.0%/84% vs 高估值×低利率 +12.4%/79% **双杀不存在**——估值是背景变量不是择时变量（12 月尺度零分辨力，世纪棘轮下 76% 时间都在 >90% 分位=分位被结构性污染）。**主发现三（机制三骨架）**：巴菲特 vs GS10 ρ**−0.59**——低利率抬估值 78 年定量证据，与 v90 利润份额 vs GS10 ρ−0.54 孪生（低利率同时抬资本份额×估值倍数=40 年金融化一体两面）；大牛市分解：标普 4 季涨 >15% 时（n=32）估值贡献 **+15.6%** vs 盈利贡献 +7.5%——**大牛市 2/3 靠估值扩张**（牛=估值现象非盈利现象）；均值回归死亡：高于均值连续 **142 季=36 年**（1990 至今未破）——「估值会回归均值」在世时间内从未发生。**当前画像**：巴菲特 ${bfLast !== null ? bfLast.toFixed(0) + "%" : ""}（${bfPct !== null ? Math.round(bfPct) + "" : ""}% 分位史高）× E/Y ${bfEyLast !== null ? bfEyLast.toFixed(2) + "%" : ""} ≈ GS10 ${bfGsLast !== null ? bfGsLast.toFixed(2) + "%" : ""}（股债差 ${bfFed !== null ? (bfFed >= 0 ? "+" : "") + bfFed.toFixed(2) + "pp" : ""} 打平）× 标普 12 月 +0.9% 横盘——贵且不涨；股债差从长期 +2pp 以上收窄到打平 = 相对口径吸引力正常化中；盯 E/Y 跌破 GS10（股债差转负=债优于股的历史罕见区）与利润份额回落（v90：分配拐点=倍数坍塌引信）。`}
                      color={bfPct !== null && bfPct >= 80 ? "#fbbf24" : "#34d399"}
                    />
                    <GaugeCard
                      title="美国政策不确定性指数（EPU）· 买恐慌的政策版"
                      values={epuVals.slice(-60)}
                      current={epuLast}
                      fmt={(v) => v.toFixed(0)}
                      status={
                        epuPct === null
                          ? { label: "加载中", tone: "warn" }
                          : epuPct > 0.8
                            ? { label: "极高·补偿带", tone: "ok" }
                            : epuPct > 0.6
                              ? { label: "偏高", tone: "ok" }
                              : epuPct > 0.4
                                ? { label: "中带", tone: "warn" }
                                : { label: "偏低·无补偿带", tone: "warn" }
                      }
                      note={`v69 EPU 政策不确定性（Baker-Bloom-Davis 日频 1985+ 15298 行，零新数据，从未做主族）：2025 年均 384 = **全史最高年**（超 2020 疫情 303），2025-04 峰 561 超 2020-04 的 555——关税时代把它从背景噪声变成主叙事。核心定律（买恐慌 v36 的政策版，全研究最干净的单调买侧信号）：EPU expanding 分位四档单调 → 标普 12 月——**极高 >80% → +18.9%（正比例 91%，无前视口径）** vs 极低 <20% → +5.3%/68%；两半样本同向（前半 +17.0/89%、后半 +19.3/93%）；episode 6 段 5 段兑现（2008-09 段尾后 +46.6%、2011 +27.3%、2020 +21.6%、2013 +19.0%）。与 v23/v33 第三次互证「水平有效动量无效」：急升/急降 12 月都是 +17% 无方向差。机制：EPU vs 产能利用率 ρ=−0.55（高不确定性=产能闲置）、高分位期金价 12 月 +24.8% vs 其余 +3.7%（**金价 2025-26 牛市的第二驱动**，与 v40 实际利率并行）、vs VIX ρ 仅 +0.31（政策不确定性与市场波动是两个轴）。诚实项：当前 2024-11→2025-11 段（史上最长 n=13）段尾后 12 月仅 **+4.8%** vs 历史 +19% = 唯一弱兑现段（1/6）；估值底座救不了解释（Buffett 分位 100% 下历史照样 +18.9%/94%，条件不改变定律）——高 EPU × 高估值 × 无崩盘底的组合是未走完的新形态。当前 EPU ${epuLast !== null ? epuLast.toFixed(0) : ""}（${epuPct !== null ? Math.round(epuPct * 100) + "% 分位" : ""}，2026 年均 ${epuY26 !== null ? epuY26.toFixed(0) : ""}）、VIX ${vixLast !== null ? vixLast.toFixed(1) : ""}（${vixPct !== null ? Math.round(vixPct) + "% 分位" : ""}）——EPU 与 VIX 双高而标普 12 月动量 ${spx12 !== null ? (spx12 >= 0 ? "+" : "") + (spx12 * 100).toFixed(1) + "%" : ""} 未崩 = 分歧活体：按定律是顺风（+19%/91%），按 2025 段前例只兑现 +4.8%——盯段位与产能利用率（ρ −0.55）而非恐慌本身。`}
                      color={epuPct !== null && epuPct <= 0.4 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="美国消费者信心指数（密歇根）· 家庭预期计"
                      subtitle="信心反向定律"
                      values={mcVals.slice(-60)}
                      current={mcLast}
                      fmt={(v) => v.toFixed(1)}
                      status={
                        mcPct === null
                          ? { label: "加载中", tone: "warn" }
                          : mcLast !== null && mcLast < 60
                            ? { label: "冰点·反向买点带", tone: "ok" }
                            : mcPct <= 0.2
                              ? { label: "极低·买点带", tone: "ok" }
                              : mcPct <= 0.4
                                ? { label: "偏低", tone: "ok" }
                                : mcPct > 0.8
                                  ? { label: "极高位·平庸带", tone: "warn" }
                                  : { label: "中高带", tone: "ok" }
                      }
                      note={`v74 密歇根消费者信心（1952-11 起 888 行，1977 前季频、1978+ 月频，dropna 678 读数，全库最长未用样本，零新数据）：信心 = 家庭部门的预期聚合器，行为金融经典「信心冰点 = 买点」的正面检验。**主定律（信心反向，正向买点带）**：冰点 <60 → 标普 12 月 **+15.4%/正比例 88%**（n=25），半样本 +18.8%/75% 与 +14.4%/94% 两半同向；绝对带全单调：冰点 +15.4% → 低位 +14.0% → 中带 +14.2% → 高位 +9.7% → 极高位 ≥95 仅 +7.5%（两端差 7.9pp，信心是美股少数单调的买侧轴）；无前视 expanding 版极低 <20% +14.0%/79% vs 极高 >80% +6.6%/79%，两半同向（极低前半 +8.0/后半 +17.0）。episode 4 段 3 大兑现：2008-09 段尾后 **+46.6%**、2011 +27.3%、2022 +26.3%，唯 2025-03 段仅 +4.8%（弱）。机制：**vs EPU ρ=−0.59 全场最强交叉 = v69 补偿定律的镜像面**（不确定性高 ⟺ 信心低，双温度计同源）、vs 失业率 −0.31、vs CPI 同比 −0.37（70s 滞胀：CPI>6%×信心<60 全史 15 月集中在 1974/1975/1980/2022）、vs 工业 +0.40。诚实三件：① 动量无分辨（6 月急降 +13.9%/64% vs 急升 +11.4%/85%，水平有效动量无效，v23/v33/v69 同构第四证）；② **信心的实体含金量低**：vs 零售同比 ρ仅 +0.18 且领先 3/6/12 月不增强（+0.13/+0.12/+0.11）——信心的信息含量在不确定性（EPU −0.59）不在消费计划，「问消费者买不买」不如「看不确定性高不高」；③ 极高位对照 episode 段尾选点脆弱（2016-12→2020-02 段尾恰停在疫情崩盘前夜 → +29%，非定律证据）。当前信心 ${mcLast !== null ? mcLast.toFixed(1) : ""}（expanding ${mcPct !== null ? Math.round(mcPct * 100) + "% 分位" : ""}，12 月 Δ ${mcMom12 !== null ? (mcMom12 >= 0 ? "+" : "") + mcMom12.toFixed(1) : ""}）——2026-05 谷 44.8 **全史最低**，2025-08 起连续 ${mcColdRun} 月 <60 = **全史最长冰点段** × EPU ${epuPct !== null ? Math.round(epuPct * 100) + "% 分位" : ""} 镜像同框 × CPI ${cpiYoY !== null ? cpiYoY.toFixed(1) + "%" : ""}（非滞胀型冰点：通胀不到 70s 双位数）× 标普 12 月 ${spx12 !== null ? (spx12 >= 0 ? "+" : "") + (spx12 * 100).toFixed(1) + "%" : ""}——与 v69 同款弱兑现分歧（双温度计同指未来 12 月上行，本轮至今只 +4.8%）：按定律是 +15%/88% 顺风带，历史唯二弱段（2025）都在关税时代——盯信心回升穿 60（买点带结束）与 EPU 分位回落（镜像确认），而非把信心当消费前瞻（ρ+0.18 传导弱）。`}
                      color={mcLast !== null && mcLast < 60 ? "#34d399" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="铜金比（增长 ÷ 恐慌）"
                      values={cgSeries.slice(-60)}
                      current={cgLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        cgLast === null
                          ? { label: "加载中", tone: "warn" }
                          : cgPct !== null && cgPct < 0.2
                            ? { label: "恐慌主导区·SPX 反向买点", tone: "ok" }
                            : cgPct !== null && cgPct > 0.8
                              ? { label: "增长过热区", tone: "warn" }
                              : { label: "中位区间", tone: "ok" }
                      }
                      note={`v38 铜博士/金恐慌（IMF 全史 1992+）：铜金比滚动 60 月分位 <20%（恐慌压倒增长）→ SPX 12 月中位 +16.1%（n=79）vs >80% +6.4%，ρ=−0.53——两半子样本 +17.0%/+15.5% 稳健、趋势免疫同比口径 ρ=−0.28 仍活，与 v36 VIX 买恐慌互证；诚实否定：对上证不稳定（前半极高桶 +33.4% vs 后半 −10.6% 翻转，不落地）；铜价单独 <20% 分位 → 上证 +8.1%（铜便宜=工业弱=刺激预期）。当前比值 ${cgLast !== null ? cgLast.toFixed(2) : ""}、滚动 ${cgPct !== null ? Math.round(cgPct * 100) + "%" : ""} 分位、12 月 ${cg12 !== null ? (cg12 >= 0 ? "+" : "") + cg12.toFixed(0) + "%" : ""}——2026-03 曾创历史最低 2.58（恐慌极值）后修复。`}
                      color={cgPct !== null && cgPct < 0.2 ? "#5eead4" : cgPct !== null && cgPct > 0.8 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="美股复合共振计（八旗）"
                      subtitle="百族收官 · 八旗共振（WTI 12M 驱动线）"
                      values={olW12Series}
                      current={rsDn}
                      fmt={(v) => v.toFixed(0)}
                      status={
                        rsPn >= 2
                          ? { label: "买点共振窗", tone: "ok" }
                          : rsDn >= 2
                            ? { label: "危险共振区", tone: "danger" }
                            : rsDn === 1
                              ? { label: "单旗偏暖带", tone: "warn" }
                              : { label: "无共振中性带", tone: "ok" }
                      }
                      note={`v100 复合共振族（百族里程碑收官）：把已各自检验过的家族阈值旗标组装成两台共振计，八旗全部复用页内既有数据线零新请求。危险共振 D——油毒 D1（v95 WTI 12M>+20%，命中率 31.7%）× IP 过热 D2（v98 ≥+5%，13.5%）× 家庭信贷热 D3（v99 >+8%，19.2%）× 储蓄透支 D4（v99 <3%，7.6%）；买点共振 P（反向恐慌族六员合唱）——VIX 恐慌 P1（v36 >40，2.3%）× 利差危机 P2（v97 >2.5pp，1.8%）× 油崩 P3（v95 <−20%，19.2%）× 深收缩 P4（v98 <−5%，5.4%）。**主发现一（危险共振 2 旗=真危险区）**：市值 4 季 0 旗 +14.7%/88% → 1 旗 +11.7%/82% → **2 旗 −7.7%/46%**（单调递减）；仅扩张月入衰退概率 9% → 9% → **23%**（+14pp）；11 段 ≥2 旗片段中 1987/2000/2007-08/2021-22 四段对应大熊市（−9.6%/−18.9%/−21.3%/−20.2%）但 1994/1996/1999/2005 七段假信号——过热不必然崩，共振抬概率不保底。**主发现二（买点共振 2+ 旗=强买点，标普腿最干净）**：标普 12 月 0 旗 +11.4%/80% → 1 旗 +14.2%/82% → **2+ 旗 +29.1%/100%**（n=20，后半 +32.6%/100% 一致）；37 年仅 2 段 ≥3 月共振（2008-10→2009-09、2020-02→09）——事件级稀有但全兑现。**主发现三（旗间相关不对称，机制级最优雅）**：危险旗近零相关（ρ−0.11~+0.19——四面旗测四个独立器官：油价/产能/杠杆/储蓄）vs 恐慌旗中高相关（VIX-利差 ρ+0.55、利差-深收缩 ρ+0.57——同一危机的多张脸）——**过热是分散的局部现象，恐慌是同步的全身现象**；这解释了危险共振要数数（独立信息可加）而买点共振数数是冗余（最强单旗 VIX +35.5%/100% ≥ 共振 +30.4%，恐慌冗余）。**大诚实否定**：危险 3+ 旗 n=4 全为 2020-21 反弹窗 +28.3%（V 型里危险旗也亮）；≥1 旗合计 +12.7%/82% 抹平强旗差距——弱旗强旗不能合并计数，只有 ≥2 阈值化有意义；市值腿 2008 段起点 −6.1%（恐慌旗亮时下坠半程未走完）。**当前画像**：危险共振 ${rsDn}/4 亮（油毒 ${rsD1 ? "亮" : "灭"} · IP 过热 ${rsD2 ? "亮" : "灭"} · 信贷热 ${rsD3 ? "亮" : "灭"} · 储蓄透支 ${rsD4 ? "亮" : "灭"}）× 买点共振 ${rsPn}/4 亮（VIX 恐慌 ${rsP1 ? "亮" : "灭"} · 利差危机 ${rsP2 ? "亮" : "灭"} · 油崩 ${rsP3 ? "亮" : "灭"} · 深收缩 ${rsP4 ? "亮" : "灭"}）——仅油毒单旗（WTI 12M ${olW12 !== null ? (olW12 >= 0 ? "+" : "") + olW12.toFixed(1) + "%" : ""}），无共振，温和偏暖态；盯危险第二旗点亮（尤其信贷热或 IP 过热跟进=共振区）与任一恐慌旗（VIX >40 或利差 >2.5pp 即近买点窗）。`}
                      color={rsPn >= 2 ? "#34d399" : rsDn >= 2 ? "#f87171" : rsDn === 1 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-cn"
        title="A 股（中）"
        truth="政策市：实体越好政策退坡越快（大反向），深冻是买点；流动性与杠杆指标是确认器；美股规则一半不移植"
      >
        <GaugeSub title="货币与流动性"
        >
                    <GaugeCard
                      title="中国 M1 同比（资金活化度）"
                      values={m1}
                      current={m1Last}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        m1Last === null
                          ? { label: "加载中", tone: "warn" }
                          : m1Last < 5
                            ? { label: "失速触发", tone: "danger" }
                            : m1Last < 8
                              ? { label: "偏弱", tone: "warn" }
                              : { label: "活化", tone: "ok" }
                      }
                      note="<5% → 此后 6 月工业增加值 5.3% vs 9.1%（−3.8pp）；但股市反而偏多：失速后 12 月上证 +5.6% vs +3.9%——失速是增长危险，不是股市危险。"
                      color={m1Last !== null && m1Last < 5 ? "#f87171" : m1Last !== null && m1Last < 8 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中国 M1−M2 剪刀差"
                      values={scissors}
                      current={scLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}pp`}
                      status={
                        scLast === null
                          ? { label: "加载中", tone: "warn" }
                          : scLast < -5
                            ? { label: "深冻·反向买点", tone: "ok" }
                            : scLast < -3
                              ? { label: "贴近深冻", tone: "warn" }
                              : scLast >= 0
                                ? { label: "正区·过热", tone: "warn" }
                                : { label: "负区过渡", tone: "ok" }
                      }
                      note="v22 反向定律：深冻 <−5 → 此后 12 月上证 +12.1% vs 正区 −7.4%（2008+，中位 +7.9%/−5.2%；剔 2014-16 牛市段仍 +8.4%/−9.6%）——资金冻结最深处=政策底（2024-07 深冻 −13.7 后 9·24 转向暴涨）。顺增长：正区 → 6 月 PMI 51.3 vs 50.3、IP 9.6% vs 7.3%。卖点 2016 后失效（中位 +0.5%），买点两期存活。⚠ v26 样本外首败：2025-09 深冻入场 12 月 −1.0%（历史均值 +12.4%），置信度降档。"
                      color={scLast === null ? "#fbbf24" : scLast < -5 ? "#5eead4" : scLast >= 0 ? "#fbbf24" : scLast < -3 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中国 M2 同比"
                      values={m2}
                      current={m2Last}
                      fmt={(v) => `${v.toFixed(1)}%`}
                      status={
                        m2Last === null
                          ? { label: "加载中", tone: "warn" }
                          : m2Last < 8
                            ? { label: "历史最低区·实体拖累", tone: "danger" }
                            : m2Last < 10
                              ? { label: "低位", tone: "warn" }
                              : { label: "常规区", tone: "ok" }
                      }
                      note={`v27：M2 <8% → 此后 6 月工业增加值 +6.0% vs 其他 +10.3%（实体真拖累 −4.3pp），但股市中位反而 +7.1%（高增 >P80 期中位 −2.4%，均值 +18.6% 全靠 2014-15 牛市）——货币量双通道。当前 ${m2Pct !== null ? m2Pct.toFixed(0) + "% 分位" : ""}（20 年窗口）；超额货币（M2−CPI 高）的载体是房不是股（高超额期房价 +7.8% vs 低 +3.9%）。`}
                      color={m2Last !== null && m2Last < 8 ? "#f87171" : m2Last !== null && m2Last < 10 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中国货币宽松温度计（放水钝化仪）"
                      values={meEase.slice(-60)}
                      current={meLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "σ"}
                      status={
                        meLast === null
                          ? { label: "加载中", tone: "warn" }
                          : meLast <= -1
                            ? { label: "极紧·抗通胀区", tone: "warn" }
                            : meLast > 1 && meTra !== null && mePol !== null && meTra - mePol <= -0.5
                              ? { label: "极松·钱未到位", tone: "warn" }
                              : meLast > 1
                                ? { label: "极松·传导回补", tone: "ok" }
                                : meLast > 0
                                  ? { label: "偏松·政策先行", tone: "ok" }
                                  : { label: "中性区", tone: "ok" }
                      }
                      note={`v67 货币宽松指数（政策腿×传导腿 5 成分滚动 60 月 z，2010+ 191 月，零新数据）：政策利率/RRR/M1/M2/SHIBOR 3M 各自 z 化（利率类取负号统一「越大越松」）后取均值——核心发现是「**中国货币宽松钝化**」：极松 >+1σ 的 12 月前瞻发生 era 翻转，2011–18 放水是买点（极松 +7.4% 正比例 78% vs 其余月份 −2.8%），2018+ 放水失灵（极松 −0.7% 正比例 50% vs 其余 +4.8%）；episode 层面 2015-16/2020 两轮放水兑现（段尾后 12 月 +9.9%/+20.3%）、2022/2023 两轮失败（−3.9%/−7.1%）。机制三分解：① 传导衰减（政策腿→传导腿同期 ρ +0.59→+0.28 减半）；② 估值底座抬升（极松月上证 PE 分位 24%→68%——过去放水总踩在便宜处，如今放水踩在贵处）；③ 条件不可救（极松×低估值 n=9 与极松×高估值 n=12 零重叠各锁一个 era，交叉检验无解）。风险侧两条：极紧 <-1σ → −13.5% 正比例 13%（n=15，但 2011-01→2012-05 单段 era 锁定，不进记分卡）；实体热·货币紧象限 −10.3% 正比例 7%（n=14）= 独立货币度量复验 v66 滞胀象限（M1z 版 −11.2%/0%）。元增益（诚实）：M1 单项 z<-1σ → +6.6% 正比例 65%（n=48）仍优于合成极松——放水买点看 M1（v27）别看合成。当前指数 ${meLast !== null ? (meLast >= 0 ? "+" : "") + meLast.toFixed(2) + "σ" : ""}（${mePct !== null ? Math.round(mePct) + "% 分位" : ""}）：政策腿 ${mePol !== null ? (mePol >= 0 ? "+" : "") + mePol.toFixed(2) : ""}（利率/RRR 宽松极端）vs 传导腿 ${meTra !== null ? (meTra >= 0 ? "+" : "") + meTra.toFixed(2) : ""}——分腿 ${Object.entries(meCompZ).map(([k, v]) => `${k}${(v >= 0 ? "+" : "") + v.toFixed(2)}`).join(" ")}，M2 z 塌方 = **央行已松·钱未到位**活体；2026 路径 ${mePath}。钝化时代读数：别把放水当买点，等传导腿（M1/M2 回暖）跟上、或 v27 M1 极低/v64 消费冰点段出现才是买点信号。`}
                      color={meLast !== null && (meLast <= -1 || (meLast > 1 && meTra !== null && mePol !== null && meTra - mePol <= -0.5)) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国货币乘数（M2 ÷ 储备货币）"
                      values={multSeries}
                      current={multLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        multLast === null
                          ? { label: "加载中", tone: "warn" }
                          : multLast > 8.5
                            ? { label: "历史极值区·扩表近极限", tone: "danger" }
                            : multLast > 7
                              ? { label: "偏高", tone: "warn" }
                              : { label: "常态", tone: "ok" }
                      }
                      note={`v30：乘数 3.82（2008）→ ${multLast !== null ? multLast.toFixed(2) : ""}（98% 分位）——银行体系扩表空间近极限，与 v27「M2 历史最低区」互为表里：央行不扩表则 M2 增长受限。历史对照：乘数 <5 时代 M2 同比中位 15.8% 但上证 12 月 −2.9%；>7 时代上证 +2.6%。`}
                      color={multLast !== null && multLast > 8.5 ? "#f87171" : multLast !== null && multLast > 7 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中国央行主动投放 12 月增量"
                      values={odcLv}
                      current={odc12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}万亿`}
                      status={
                        odc12 === null
                          ? { label: "加载中", tone: "warn" }
                          : odc12 > 2
                            ? { label: "强投放·确认器", tone: "ok" }
                            : odc12 < 0.5
                              ? { label: "投放退潮", tone: "warn" }
                              : { label: "常规力度", tone: "ok" }
                      }
                      note={`v30：对其他存款性公司债权（MLF/PSL/再贷款）12 月增量 >2 万亿后上证 12 月中位 +5.8% vs 其余 −0.1%（2002+，n=36/239）。诚实否定——「央行扩表≠宽松」：总资产同比 >5% 期上证 12 月中位反而 −0.6%（被动外汇流入期常伴紧缩），缩表期 +7.3%（n=21）。投放结构：外汇占款占比 83%（2014 峰）→ 42%，再贷款 6% → 44%，被动→主动体制已完成切换。`}
                      color={odc12 !== null && odc12 > 2 ? "#5eead4" : odc12 !== null && odc12 < 0.5 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国银行间拆借利率 3 个月（Shibor）"
                      values={shibor}
                      current={shiborLast}
                      fmt={(v) => `${v.toFixed(2)}%`}
                      status={
                        shiborLast === null
                          ? { label: "加载中", tone: "warn" }
                          : shiborLast > 3
                            ? { label: "偏紧体制·上证逆风", tone: "danger" }
                            : shiborLast <= 2
                              ? { label: "极松体制·上证顺风", tone: "ok" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v33 体制规则（记分卡第 30 条）：Shibor 3M 水平对上证 12 月前瞻呈单调梯度——>4.5% → −5.9%、[3,4.5] → −5.4%、[2,3] → +4.8%、<2% → +7.2%（2006+，n=44/62/79/45）；但 3 月动量 ρ 仅 +0.05 无信号（与 v23 美债利差相反：此处水平有效动量无效）。当前 ${shiborLast !== null ? shiborLast.toFixed(2) + "%" : ""} = 2006 年以来 2% 分位极松（2009/2020/2024-25 政策对冲期同框），与 M1 低位、乘数 98% 分位并读 =「宽货币未传导宽信用」。`}
                      color={shiborLast !== null && shiborLast > 3 ? "#f87171" : shiborLast !== null && shiborLast <= 2 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国外汇占款温度计（资本流动）"
                      values={fxaArr.slice(-60).map((v) => v / 10000)}
                      current={fxaLast !== null ? fxaLast / 10000 : null}
                      fmt={(v) => v.toFixed(1) + "万亿"}
                      status={
                        fxa12 === null
                          ? { label: "加载中", tone: "warn" }
                          : fxa12 > 0.05
                            ? { label: "流入·印钞机重启", tone: "ok" }
                            : fxa12 > -0.05
                              ? { label: "平台带·后干预时代", tone: "ok" }
                              : { label: "深流出·外逃预警", tone: "warn" }
                      }
                      note={`v63 外汇占款（央行国外资产 1993+ 348 月，零新数据）：价格信号（汇率/溢价）之下的资金量暗河，三段体制完整——双顺差印钞机 2002-13（+1368%、峰 27.3 万亿、外占/基础货币 >100% 的被动投放时代）→ 汇改外逃 2014-16（−18%，2015-11→2017-09 连续 23 月深流出 = 保汇率消耗战）→ 后干预平台 2017+（21-22 万亿横盘，MLF/降准接棒，与 v30 投放体制切换互证）。前瞻（era-dependent 诚实否定）：大流入 >+20% → 上证 +5.2%（n=108）但全部在 1996-2011、后半零样本；深流出 <-5% → +4.3%（n=24，2015-17 外逃后是 2017-18 蓝筹牛）且前半零样本——极端各只存在于一个半样本，无法半样本验证，不进记分卡。机制：外占 12 月变化 vs 基础货币 ρ=+0.81（双胞胎通道——2014 前外占就是基础货币的主泵）；vs 上证同期仅 −0.04（热钱不是 A 股同步器，诚实否定热钱定价叙事）；vs M1 +0.16 弱。当前 ${fxaLast !== null ? (fxaLast / 10000).toFixed(1) + " 万亿" : ""}（12 月 ${fxa12 !== null ? (fxa12 >= 0 ? "+" : "") + (fxa12 * 100).toFixed(1) + "%" : ""}）= 2014 峰的 −20%、2017+ 平台 52% 位置；外占/基础货币 ${fxaShare !== null ? Math.round(fxaShare * 100) + "%" : ""}（旧常态 >100%）；年度动量 2025 −2.7% → 2026 转正 = 2014 年来罕见的回流迹象，与 v50 中间价 3% 深倒挂（升值压力）、v51 沪金溢价构成资本回流三重信号。`}
                      color={fxa12 !== null && fxa12 <= -0.05 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国实际利率温度计（现金真实回报）"
                      values={crrArr.slice(-60)}
                      current={crrLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "pp"}
                      status={
                        crrLast === null
                          ? { label: "加载中", tone: "warn" }
                          : crrLast < -1
                            ? { label: "通胀税·紧缩前夜", tone: "warn" }
                            : crrLast < 0
                              ? { label: "负利率带", tone: "warn" }
                              : crrLast < 1
                                ? { label: "现金回报温和", tone: "ok" }
                                : { label: "现金为王·正利率常态", tone: "ok" }
                      }
                      note={`v58 中国实际利率（10Y 名义 − CPI 同比，2002+ 298 月，零新数据）：体制是中国故事——中位 +1.48、70% 月份为正（高正 >1 占 63%）= 结构性正利率国（储蓄国 + 管制存款利率 + CPI 长期温和），与美国叙事相反。极端段：2008-02 −4.6（CPI 8.7% 通胀税顶）vs 2009-07 +5.3（危机通缩）。前瞻（诚实否定）：深负 <−1 → 上证 12 月 −14.9%（n=16，2007-08/2011 聚集——CPI 过热=紧缩前夜，与 v44 PMI 反向、v54 成本冲击同逻辑）；分位两端半样本完全翻转（前半 <20% −22.4%/后半 +9.4%）不进记分卡。机制（美国教科书在中国的诚实否定）：vs 沪金 12 月 ρ=−0.27（美国版 2022+ 为 −0.81——沪金由汇率与 v51 溢价驱动，与实际利率半断开）、vs M1 −0.12（存款搬家对实际利率弹性低）、vs 70 城房价 −0.09、vs 上证 +0.03。当前 ${crrLast !== null ? (crrLast >= 0 ? "+" : "") + crrLast.toFixed(2) + "pp" : ""}（60 月 ${crrPct !== null ? Math.round(crrPct * 100) + "%" : ""} 分位，12 月 ${crr12 !== null ? (crr12 >= 0 ? "+" : "") + crr12.toFixed(2) + "pp" : ""}）——10Y ${cn10L !== null ? cn10L.toFixed(2) + "%" : ""} − CPI ${cpiL !== null ? (cpiL >= 0 ? "+" : "") + cpiL.toFixed(1) + "%" : ""}：2023 年曾达 +2.5（类通缩现金为王），2026 收敛至 +0.9 = 再通胀正在稀释现金回报（与 v54 剪刀差 +5.0pp 同源的再通胀画像），但尚未进入通胀税区。`}
                      color={crrLast !== null && crrLast < 0 ? "#fbbf24" : "#94a3b8"}
                    />
        </GaugeSub>
        <GaugeSub title="实体与通胀"
        >
                    <GaugeCard
                      title="中国综合领先指标（CLI）"
                      values={cli}
                      current={cliLast}
                      fmt={(v) => v.toFixed(1)}
                      status={
                        cliLast === null
                          ? { label: "加载中", tone: "warn" }
                          : cliLast < 100 && cliMom3 !== null && cliMom3 < 0
                            ? { label: "转空减速带", tone: "danger" }
                            : cliLast < 100
                              ? { label: "低于趋势", tone: "warn" }
                              : { label: "扩张", tone: "ok" }
                      }
                      note="<100 且 3 个月下行 = 全球需求减速带；四国同空时美国 12 月衰退 66%——中国先转空往往是全球链条的第一块多米诺。"
                      color={cliLast !== null && cliLast < 100 && cliMom3 !== null && cliMom3 < 0 ? "#f87171" : cliLast !== null && cliLast < 100 ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中国制造业 PMI 荣枯线（反向温度计）"
                      values={pmiArr.slice(-60)}
                      current={pmiLast}
                      fmt={(v) => v.toFixed(1)}
                      status={
                        pmiLast === null
                          ? { label: "加载中", tone: "warn" }
                          : pmiLast >= 51 || (npmiLast !== null && npmiLast >= 55)
                            ? { label: "荣枯线过热·政策退坡风险", tone: "warn" }
                            : pmiLast < 49
                              ? { label: "深收缩·刺激预期区", tone: "ok" }
                              : { label: "收缩/中性区", tone: "ok" }
                      }
                      note={`v44 中国 PMI（2008+）：荣枯线在 A 股是反向温度计——制造业 ≥51（强扩张=刺激退坡+周期后段）→ 上证 12 月中位 −2.5%（n=82），阈值单调 ≥51.5 → −6.9%、≥52 → −11.2%，半样本 −2.7%/−2.3% 同向 = 记分卡第 35 条；非制造业 ≥55 同构（−6.2%）；水平 ρ=−0.33。诚实否定：PMI 动量零信号（3 月动量 ρ=−0.03，与 v28 PPI 动量相反）；深收缩 <49 → +21.8% 看似买点但半样本翻转（2008-4万亿 +60.5% vs 后半 −3.7%）episode 驱动降格画像；史上 <50 占比 31%——荣枯线以下在中国是常态。当前制造业 ${pmiLast !== null ? pmiLast.toFixed(1) : ""}（3 月动量 ${pmiMom3 !== null ? (pmiMom3 >= 0 ? "+" : "") + pmiMom3.toFixed(1) : ""}）、非制造业 ${npmiLast !== null ? npmiLast.toFixed(1) : ""}——收缩区安静。`}
                      color={pmiLast !== null && (pmiLast >= 51 || (npmiLast !== null && npmiLast >= 55)) ? "#fbbf24" : pmiLast !== null && pmiLast < 49 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="全社会用电量温度计（克强指数成分）"
                      values={eleArr.slice(-60)}
                      current={eleLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%"}
                      status={
                        eleLast === null
                          ? { label: "加载中", tone: "warn" }
                          : elePct !== null && elePct > 0.8
                            ? { label: "过热·实体逆风", tone: "warn" }
                            : elePct !== null && elePct < 0.2
                              ? { label: "失速·政策倒计时", tone: "warn" }
                              : { label: "温和区", tone: "ok" }
                      }
                      note={`v55 全社会用电量同比（2003+ 月度）：克强指数三要素之首——用电不说谎：无库存、无价格、无调查偏差。硬数据互证：vs 工业增加值 ρ=+0.56、二产用电 vs 螺纹 12 月涨幅 ρ=+0.48、vs 能源涨幅 ρ=+0.65（v45/v46 同源）。体制三级台阶：2004-14 中枢 10.3% → 2015-19 5.1% → 2022-26 3.8~8.3%，2015 断崖与疫情 V 型（2020-02 −7.8% → 2021 均值 +15.7%）皆为外生冲击。前瞻（诚实降格）：过热 >80% 分位后上证 12 月 −6.9%（n=42，半样本 −10.0%/−5.9% 似稳健），但段级解剖 5 段中 2018 段 7/11 月为正（+3.0%）、2024-02 反例 +10.6%——两段反例挡在规则门外，降格画像。当前 ${eleLast !== null ? (eleLast >= 0 ? "+" : "") + eleLast.toFixed(1) + "%" : ""}（${elePct !== null ? Math.round(elePct * 100) + "%" : ""} 分位，二产 ${ele2Last !== null ? (ele2Last >= 0 ? "+" : "") + ele2Last.toFixed(1) + "%" : ""}）= 2026 均值 5.1% 精确回到 2015-19 中枢，较 2004-14 腰斩——实体「新常态」而非失速；数据滞后约 2.5 个月（最新 2026-09）。`}
                      color={elePct !== null && (elePct > 0.8 || elePct < 0.2) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国增速悖论温度计（GDP × 上证）"
                      values={gdpArr.slice(-40)}
                      current={gdpLast}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        gdpLast === null
                          ? { label: "加载中", tone: "warn" }
                          : gdp4 !== null && gdp4 > 1
                            ? { label: "加速带·前瞻转弱", tone: "warn" }
                            : gdpLast > 10
                              ? { label: "过热带·双位数", tone: "warn" }
                              : gdpLast > 7
                                ? { label: "高速带", tone: "ok" }
                                : gdpLast > 5
                                  ? { label: "中速带·历史甜区", tone: "ok" }
                                  : { label: "低速带·5 时代", tone: "ok" }
                      }
                      note={`v65 增速悖论（GDP 同比 2006+ 83 季，零新数据）：终极问题——增长为什么不等于回报？同期共动仅 ρ=+0.21（GDP 几乎解释不了上证），而 GDP 自身是社零 +0.87 / 工业增加值 +0.78 / 用电 +0.69 / M2 +0.67 的和——**地产与股市都不在 GDP 的同步轨道上**（vs 一线房价仅 +0.06、vs 股市 +0.21，与 v64 财富效应双向皆无互证）。前瞻是反向的（中国大反向第三证，与 v44 PMI、v62 盈利顶同族）：过热 >10% → 上证 4 季 −5.5%（n=19）、中速 5~7% → +5.6%、低速 <5% → +4.8%（正比例 69%）——但水平带跨体制锁定（>10% 前半 +1.2 后半 −5.5 翻转，与 v64 同病），不进记分卡；动能口径更干净：GDP 4 季动能改善 >+1pp → 上证 4 季 −7.3%（正比例 27%，半样本 −16.4%/−5.5% 同向但 n=8/7 太薄）——加速带全在刺激后峰（2010 四万亿、2020-21 疫情修复），不是通胀-紧缩通道（加速后 CPI 仅 +0.4pp、利率仍降息）。换挡 episode：破 10%/7%/6% 后 4 季上证 +80%/+31%/+25%（n=3 危机 V 反弹，画像级）。体制速写：双位数 11.1% → 破 10 保 7.5 → 保 6 → 5 时代 5.1%。当前 GDP ${gdpLast !== null ? gdpLast.toFixed(1) + "%" : ""}（全史 ${gdpPct !== null ? Math.round(gdpPct * 100) + "% 分位" : ""}，2026 路径 5.0→4.7→4.6 温和放缓），动能 ${gdp4 !== null ? (gdp4 >= 0 ? "+" : "") + gdp4.toFixed(1) + "pp" : ""} 未到加速带；同期上证 4 季回报 −11% = 悖论活体现场（5% 增长 + 负回报）。`}
                      color={gdp4 !== null && gdp4 > 1 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国进口温度计（内需外购腿）"
                      subtitle="记分卡第 40 条"
                      values={impVals.slice(-60)}
                      current={impLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1)}
                      status={
                        impPct === null
                          ? { label: "加载中", tone: "warn" }
                          : impPct > 0.8
                            ? { label: "极高·风险带（触发）", tone: "warn" }
                            : impPct > 0.6
                              ? { label: "偏高", tone: "warn" }
                              : impPct > 0.4
                                ? { label: "中带", tone: "ok" }
                                : impPct > 0.2
                                  ? { label: "偏低·修复带", tone: "ok" }
                                  : { label: "极低·深负带", tone: "warn" }
                      }
                      note={`v73 进口同比（美元计价，月频 1996+ 369 行，零新数据）：进口 = 内需的「外购」腿（大宗原料+资本品+高端消费），比社零少价格补贴扭曲、比 GDP 高频。**主信号（记分卡第 40 条，风险侧）**：expanding 分位 >80% → 上证 12 月 **−6.1%/正比例仅 20%**（n=41），半样本 −6.8%/25% 与 −7.8%/11% 两半同向，4 段 episode 3 段兑现（2003 段尾后 −6.5%、2004 段 **−29.9%**、2021 段 −7.8%，唯 2010 复苏段 +6.2% 反例）——进口极高分位 = 内需外购量价双热顶。机制：进口 vs 能源 12 月动量 ρ=+0.72（大宗通道，名义值含价格成分，分位口径自动扣除）、**vs PPI 领先 3 月 ρ=+0.69 = 量先于价**（进口是 PPI 的领先腿）、vs 工业 +0.57、vs 人民币动量 −0.30（升值伴随进口强）。诚实项：绝对水平深负 <-10% 两半翻转（+7.4% → −2.7%，2008-09 单段）不立买点；进口−出口剪刀差（内外需求差）内需深弱两半翻转（+10.7%/83% → −1.3%/47%）era 锁定归档；出口自身动量中性（v28 复认，出口深负水平带的 +13.2% 全是 2009 反弹单段）。年代中枢 19.1%→5.3% 结构性下移 = 分位口径必需。当前进口 ${impLast !== null ? (impLast >= 0 ? "+" : "") + impLast.toFixed(1) + "%" : ""}（expanding ${impPct !== null ? Math.round(impPct * 100) + "% 分位" : ""}）**触发第 40 条**——2025-10 +0.9% → 2026-01 +26.9% → 2026-10 +41.6% 急加速（关税抢购/补库或真内需），出口 ${expLast !== null ? (expLast >= 0 ? "+" : "") + expLast.toFixed(1) + "%" : ""}、剪刀差 ${impScis !== null ? (impScis >= 0 ? "+" : "") + impScis.toFixed(1) + "pp" : ""}（进口跑赢出口）× PPI ${ppiLast !== null ? (ppiLast >= 0 ? "+" : "") + ppiLast.toFixed(1) + "%" : ""} 上行 × 上证 12 月 ${ncSh12 !== null ? (ncSh12 >= 0 ? "+" : "") + (ncSh12 * 100).toFixed(1) + "%" : ""}——量价双热而股市已跌 = 第 40 条的活体现场，唯 2010 反例提示复苏段可豁免：盯分位跌破 80%（警报解除）与 PPI 见顶顺序（量先于价，价顶后 3 月 = 进口顶）。`}
                      color={impPct !== null && impPct > 0.8 ? "#f87171" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国实体过热温度计（大反向指数）"
                      values={ohHeat.slice(-60)}
                      current={ohLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "σ"}
                      status={
                        ohLast === null
                          ? { label: "加载中", tone: "warn" }
                          : ohLast > 1
                            ? { label: "深热带·前瞻预警", tone: "warn" }
                            : ohLast > 0
                              ? { label: "温热带·前瞻预警", tone: "warn" }
                              : ohLast > -1
                                ? { label: "温冷带·历史甜区", tone: "ok" }
                                : { label: "深冷带·方向不定", tone: "warn" }
                      }
                      note={`v66 实体过热指数（大反向元验证，6 成分滚动 60 月 z 合成，2008+ 197 月，零新数据）：PMI−50/工业/社零/用电/PPI/出口 六项各自 z 化后取均值——滚动 z 消除了单指标体制下移（v63 外占/v64 社零/v65 GDP 水平带锁定的共同病因），是首个跨体制半样本稳健的实体温度计。核心结果（记分卡第 39 条）：合成 >0 温热带 → 上证 12 月 −8.0%（n=56，正比例 25%，半样本 −12.7%/−5.4% 同向 n=20/36）；温冷 −1~0σ 甜区 → +7.4%（n=109，正比例 68%，两半样本 +7.3%/+8.5% 同向）；深冷 <-1σ 半样本翻转（前半 −1.6%/后半 +20.5%）不立买点——反向不对称：温冷是甜区、深冷是危机延长带。元增益（诚实）：极端档单项 PPI z>+1σ −9.6%（n=67）强于合成深热档，但合成在温热带的跨体制一致性是单项没有的；且合成与盈利动量 ρ=−0.03、M1 +0.07 正交 = 独立信息轨。滞胀象限：实体热·货币冻 → −11.2%（n=12，正比例 0% 全灭）。当前指数 ${ohLast !== null ? (ohLast >= 0 ? "+" : "") + ohLast.toFixed(2) + "σ" : ""} = 温热带（第 39 条已触发）：出口 ${ohCompZ["出口"] !== undefined ? "+" + ohCompZ["出口"].toFixed(1) + "σ" : ""} + PPI ${ohCompZ["PPI"] !== undefined ? (ohCompZ["PPI"] >= 0 ? "+" : "") + ohCompZ["PPI"].toFixed(1) + "σ" : ""} 拉动、PMI/工业/社零偏冷 = 外需定价的温热；M1 z ${ohM1Z !== null ? (ohM1Z >= 0 ? "+" : "") + ohM1Z.toFixed(2) : ""} 中性偏活——未到实体热·货币冻的最凶象限。`}
                      color={ohLast !== null && ohLast > 0 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国能源成本冲击（煤油气综合指数）"
                      values={enArr.slice(-60)}
                      current={enArr.length ? enArr[enArr.length - 1] : null}
                      fmt={(v) => v.toFixed(0)}
                      status={
                        enChgLast === null
                          ? { label: "加载中", tone: "warn" }
                          : enPct !== null && enPct > 0.8
                            ? { label: "成本冲击区", tone: "warn" }
                            : enPct !== null && enPct < 0.2
                              ? { label: "能源通缩·宽松预期", tone: "ok" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v45 能源成本冲击（生意社煤油气综合 2011-12+）：急涨 >80% 滚动分位 → 上证 12 月中位 −8.0%（n=14，半样本 −2.3%/−7.0% 同向；2021 煤荒 +105% 后 −18.4% 为极值、2022 俄乌唯一正例外）= 记分卡第 36 条；镜像急跌 <20% 分位 → +13.6%（半样本 +12.7%/+8.2%，正向确认器不进记分卡）；机制：能源 12 月变化 vs PPI 同比同期 ρ=+0.89——煤油气是 PPI 上游源头，与 v28 PPI 动量（+2.2pp → 6 月 −2.9%）独立互证。当前指数 ${enArr.length ? enArr[enArr.length - 1].toFixed(0) : ""}、12 月 ${enChgLast !== null ? (enChgLast >= 0 ? "+" : "") + (enChgLast * 100).toFixed(1) + "%" : ""}、滚动 ${enPct !== null ? Math.round(enPct * 100) + "%" : ""} 分位——正处成本冲击区（距 2021 煤荒峰 −17%）。`}
                      color={enPct !== null && enPct > 0.8 ? "#fbbf24" : enPct !== null && enPct < 0.2 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国 PPI 3 月动量"
                      values={ppi}
                      current={ppiChg3}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}pp`}
                      status={
                        ppiChg3 === null
                          ? { label: "加载中", tone: "warn" }
                          : ppiChg3 > 1.5
                            ? { label: "成本冲击·上证承压", tone: "danger" }
                            : ppiChg3 < -1.5
                              ? { label: "回落·宽松受益", tone: "ok" }
                              : { label: "平稳", tone: "ok" }
                      }
                      note={`v28 反向规则（记分卡第 29 条）：PPI 3 月上行 >1.5pp 后上证 6 月中位 −2.9% vs 下行期 +1.7%（2008+，n=74/79）——成本上行挤压利润并引致紧缩，不是"盈利复苏"买点。当前 PPI ${ppiLast !== null ? ppiLast.toFixed(1) + "%" : ""}，3 月变化 ${ppiChg3 !== null ? ppiChg3.toFixed(1) + "pp" : ""}。`}
                      color={ppiChg3 !== null && ppiChg3 > 1.5 ? "#f87171" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中国 PPI−CPI 剪刀差（上下游利润分配）"
                      values={pscArr.slice(-60)}
                      current={pscLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "pp"}
                      status={
                        pscLast === null
                          ? { label: "加载中", tone: "warn" }
                          : pscLast > 4
                            ? { label: "上游挤压·涨价停在中间", tone: "warn" }
                            : pscLast < -2
                              ? { label: "需求通缩·两端皆弱", tone: "warn" }
                              : { label: "中带", tone: "ok" }
                      }
                      note={`v54 PPI−CPI 剪刀差（1995+ 月度，零新数据）：涨价是否传导到终端 = 上下游利润再分配。体制：中位 −1.6pp（CPI 常年略高），极值 2015-08 通缩底 −7.9 vs 2021-10 煤电危机 +12.0；年代剧变 2012-15 产能过剩 −4~−6.7 → 2017 供改 +4.8 → 2021 +7.2 → 2023-25 需求弱负区 → 2026 急转正。机制（v45/v46/v53 汇合点）：vs 能源 ρ=+0.86、vs 螺纹 +0.68、vs 猪价 −0.68（猪涨压 CPI 缩剪刀差——猪是剪刀差的对手盘）、vs PPI +0.81 而 vs CPI 仅 −0.01 = 剪刀差几乎完全由 PPI 驱动。前瞻（诚实否定）：分位两端皆弱（>80% −2.7% / <20% −3.8% / 中间 +2.7%，ρ=+0.01 无单调），水平 >+4pp 后上证 12 月 −5.3%（n=30）但半样本前半 +1.4%/后半 −5.3% 翻转、事件结局混杂（2005-06 +54.7% vs 2021-04 −11.6%）——降格画像不进记分卡。当前 PPI ${ppiL !== null ? (ppiL >= 0 ? "+" : "") + ppiL.toFixed(1) + "%" : ""} − CPI ${cpiL !== null ? (cpiL >= 0 ? "+" : "") + cpiL.toFixed(1) + "%" : ""} = ${pscLast !== null ? (pscLast >= 0 ? "+" : "") + pscLast.toFixed(1) + "pp" : ""}（${pscPct !== null ? Math.round(pscPct * 100) + "%" : ""} 分位）——90% 分位上游挤压：涨价停在中间环节，下游利润率承压，与能源 92% 分位（v45）、猪 0% 分位（v53）构成完整的「成本推进型非均衡通胀」画像。`}
                      color={pscLast !== null && (pscLast > 4 || pscLast < -2) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="猪周期温度计（生猪现货均价）"
                      values={hogArr.slice(-60)}
                      current={hogLast}
                      fmt={(v) => v.toFixed(1) + " 元/kg"}
                      status={
                        hogLast === null
                          ? { label: "加载中", tone: "warn" }
                          : hogLast < 13
                            ? { label: "深亏磨底·周期燃料", tone: "ok" }
                            : hogPct !== null && hogPct > 0.8
                              ? { label: "高价·CPI 冲击", tone: "warn" }
                              : { label: "中带", tone: "ok" }
                      }
                      note={`v53 猪周期（现货成交均价 2015+ 周频月均）：猪价=CPI 食品之王（vs CPI 同期 ρ=+0.51），能繁母猪 10 个月生物学时滞自成周期。四轮峰逐级降低：2016-05 20.8 → 2020-02 38.7（非瘟超级周期）→ 2022-10 26.6 → 2024-08 20.5（规模场化+产能韧性）。诚实否定：猪价急涨桶上证 12 月 +10.4%/深跌桶 −4.8%（ρ=+0.51）看似信号，但 2025-26 现场反例——猪价深跌至今而上证 12 月 +26.7%，且后半样本猪价→CPI 传导减弱（急涨桶 CPI 前半 +2.7% → 后半 +0.5%，权重调整+核心通胀弱化）——降格画像不进记分卡。机制：猪急涨+PPI 负的结构性两难月（n=21）CPI +2.5% 而上证 12 月后 +12.9%（宽松对冲压过通胀约束）。当前 ${hogLast !== null ? hogLast.toFixed(1) : ""} 元/公斤 = ${hogPct !== null ? Math.round(hogPct * 100) + "%" : "全史"} 分位${hogMin !== null && hogLast !== null && hogLast <= hogMin + 0.05 ? "、全史最低" : ""}——距成本线 13 约 −31%，2024 以来 40% 月份深亏 = 能繁去化燃料（10 个月时滞的 2027 反转与 CPI 上行期权）；与 PPI ${ppiLast !== null ? ppiLast.toFixed(1) : ""}%（v45 能源 92% 分位）构成「工业通胀+食品通缩」的 CPI 结构分裂：政策空间被 PPI 约束而 CPI 无虞。`}
                      color={hogLast !== null && hogLast < 13 ? "#5eead4" : hogPct !== null && hogPct > 0.8 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="猪粮比温度计（养殖利润）"
                      values={pgArr.slice(-60)}
                      current={pgLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        pgLast === null
                          ? { label: "加载中", tone: "warn" }
                          : pgLast < 5
                            ? { label: "红色亏损·去化时钟上弦", tone: "ok" }
                            : pgLast < 6
                              ? { label: "黄色预警", tone: "warn" }
                              : pgLast > 8
                                ? { label: "盈利丰厚·均值回归引力", tone: "warn" }
                                : { label: "正常带", tone: "ok" }
                      }
                      note={`v57 猪粮比（猪价 ÷ 玉米价，发改委官方口径，2015+ 143 月）：v53 立了猪周期但缺成本分母——亏损深度才决定能繁去化速度。体制：中位 7.20，年代逐级下移 2016:12.1 → 2020:15.4（非瘟超级利润）→ 2023:5.7 → 2026:4.5（史上最差年）；分布红色 <5 占 10%、丰厚 >8 占 44%（利润市是常态、亏损是脉冲）。去化兑现时钟（单调梯度）：红色 <5 → 猪价 12 月后 +34.2%（5/6，半样本 +53.0%/+24.8%）、黄色 5-6 +11.6%（16/24）、正常 6-8 +0.4%、丰厚 >8 → −20.8%（n=63 亏损大头）——每轮深亏（2015/2021/2022/2023 四段）之后都兑现大反弹，生物学时滞约 10-12 月。但 CPI 传导为零（红色段 12 月后 CPI +1.6% vs 其余 +1.5%）——与 v53 后半传导减弱互证，降格画像不进记分卡。机制：猪粮比 vs 猪价 ρ=+0.83（分子主导）vs 玉米 −0.50（分母次之）；豆粕 vs 猪价 ρ=−0.18（供给推远强于成本推）。当前 ${pgLast !== null ? pgLast.toFixed(2) : ""}${pgMin !== null && pgLast !== null && pgLast <= pgMin + 0.05 ? "（全史最低）" : ""}（60 月 ${pgPct !== null ? Math.round(pgPct * 100) + "%" : ""} 分位）——2025-10 起连续 13 月深亏 = 2015+ 史上最长最深亏损段（均值 4.62 vs 前四段 4.8~5.3），= v53 能繁去化燃料判断的利润端定量确认：2027 反转期权的上弦状态；豆粕/玉米 ${mcrLast !== null ? mcrLast.toFixed(2) : ""}（${mcrPct !== null ? Math.round(mcrPct * 100) + "%" : ""} 分位）蛋白偏贵进一步压利润。`}
                      color={pgLast !== null && (pgLast < 6 || pgLast > 8) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国出口同比（美元计）"
                      values={ex}
                      current={exLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        exLast === null
                          ? { label: "加载中", tone: "warn" }
                          : exLast > 20
                            ? { label: "高位热·中性", tone: "warn" }
                            : exLast < 0
                              ? { label: "收缩区", tone: "warn" }
                              : { label: "常规区", tone: "ok" }
                      }
                      note={`v28 诚实否定：出口 >20% 月上证 3 月中位 −0.3%，反而 <0 月 +1.4%（n=158/91）——出口热不传导股市（已定价/汇率对冲），冷月份常有政策对冲买点。当前 ${exLast !== null ? exLast.toFixed(1) + "%" : ""}${exPct !== null ? "（" + exPct.toFixed(0) + "% 分位，2008+）" : ""}。`}
                      color={exLast !== null && (exLast > 20 || exLast < 0) ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="全球航运温度计（波罗的海干散货指数）"
                      values={bdiArr.slice(-60)}
                      current={bdiArr.length ? bdiArr[bdiArr.length - 1] : null}
                      fmt={(v) => v.toFixed(0)}
                      status={
                        bdiChgLast === null
                          ? { label: "加载中", tone: "warn" }
                          : bdiPct !== null && bdiPct > 0.8
                            ? { label: "运价急涨·贸易过热", tone: "warn" }
                            : bdiPct !== null && bdiPct < 0.2
                              ? { label: "航运崩塌·贸易收缩", tone: "warn" }
                              : { label: "中带·贸易正常", tone: "ok" }
                      }
                      note={`v49 全球航运（BDI 2006-10+，金十）：实体贸易温度计——BDI 水平 vs 出口同比同期 ρ=+0.49、BCI vs 螺纹 ρ=+0.44（铁矿海运=建筑倒影）、BDI vs 能源 ρ=+0.58（煤海运）。诚实否定：分位对上证前瞻全谱平坦（崩塌 +1.2%/中间 +5.1%/急涨 +2.1%，ρ=−0.07，半样本翻转），对标普更是全桶 ~+14% 无信息——航运动量不是股市信号，是实体确认器。体制：2008 峰 11440 → 2016 谷 317（36 倍区间）；当前 BDI ${bdiArr.length ? bdiArr[bdiArr.length - 1].toFixed(0) : ""}、12 月 ${bdiChgLast !== null ? (bdiChgLast >= 0 ? "+" : "") + (bdiChgLast * 100).toFixed(1) + "%" : ""}、${bdiPct !== null ? Math.round(bdiPct * 100) + "%" : ""} 分位中带；2026 均值 2667 为 2021 后最高年；BCI/BDI ${bdiRatio !== null ? bdiRatio.toFixed(2) : ""}（>1.5 = 铁矿/煤主导的 Capesize 强势——运力供给偏紧而非需求过热的信号）。`}
                      color={bdiPct !== null && (bdiPct > 0.8 || bdiPct < 0.2) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="螺纹钢建筑周期温度计"
                      values={rbArr.slice(-60)}
                      current={rbArr.length ? rbArr[rbArr.length - 1] : null}
                      fmt={(v) => v.toFixed(0)}
                      status={
                        rbChgLast === null
                          ? { label: "加载中", tone: "warn" }
                          : spPct !== null && spPct < 0.2
                            ? { label: "成本挤压·需求缺席", tone: "warn" }
                            : rbPct !== null && rbPct > 0.8
                              ? { label: "建筑过热区", tone: "warn" }
                              : { label: "中带·寒暑正常", tone: "ok" }
                      }
                      note={`v46 螺纹钢主连（2010+，元/吨）：地产/基建需求的商品寒暑表——与国房景气 12 月变化同期 ρ=+0.47、与上证同期仅 +0.09（罕见不跟股市走的实体温度计）。诚实否定：急涨 >80% 分位前瞻 6 月 +3.6% → 12 月 −1.3% 衰减、急跌 <20% → +1.2%（跌不动=已定价），均不够记分卡；但「螺纹跑输能源」spread <20% 分位 → 上证 12 月 −2.9%（半样本 −1.7%/−2.9% 同向，n=20）= 成本挤压无需求共振。当前 ${rbArr.length ? rbArr[rbArr.length - 1].toFixed(0) : ""} 元/吨、12 月 ${rbChgLast !== null ? (rbChgLast >= 0 ? "+" : "") + (rbChgLast * 100).toFixed(1) + "%" : ""}、${rbPct !== null ? Math.round(rbPct * 100) + "%" : ""} 分位中带；距 2021 顶 ${rbPeak !== null ? rbPeak.toFixed(0) : ""} 为 ${rbPeak && rbArr.length ? ((rbArr[rbArr.length - 1] / rbPeak - 1) * 100).toFixed(1) + "%" : ""}；spread vs 能源 ${spLast !== null ? (spLast >= 0 ? "+" : "") + (spLast * 100).toFixed(0) + "pp" : ""} = ${spPct !== null ? Math.round(spPct * 100) + "%" : ""} 分位——纯成本冲击无需求共振，与 v45 互证。`}
                      color={spPct !== null && spPct < 0.2 ? "#fbbf24" : rbPct !== null && rbPct > 0.8 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国居民杠杆 4 季变化"
                      values={hhLev}
                      current={hhChg4}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}pp`}
                      status={
                        hhChg4 === null
                          ? { label: "加载中", tone: "warn" }
                          : hhChg4 < 0
                            ? { label: "去杠杆·倒逼政策区", tone: "ok" }
                            : hhChg4 > 2
                              ? { label: "快加杠杆", tone: "warn" }
                              : { label: "平稳", tone: "ok" }
                      }
                      note={`v29 Mian-Sufi 中国版：快加杠杆（>2pp）期房价当季同比中位 +3.9%（同涨共线）但对此后 4 季房价无领先性（Spearman −0.14）；反直觉的是居民去杠杆（2005+ 仅 4 段：2006/2008/2021/2024）后 12 月上证中位 +16.4% vs 快加杠杆期 +3.2%——去杠杆倒逼政策转向（2008 四万亿、2024-09 一揽子）。n=11 季且前瞻窗重叠，当定性而非定律。数据滞后至 2024-Q4（CNBS）。`}
                      color={hhChg4 !== null && hhChg4 < 0 ? "#5eead4" : hhChg4 !== null && hhChg4 > 2 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国政府杠杆 4 季变化（财政脉冲）"
                      values={govLev}
                      current={govChg4}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}pp`}
                      status={
                        govChg4 === null
                          ? { label: "加载中", tone: "warn" }
                          : govChg4 > 2
                            ? { label: "强扩张·确认器", tone: "ok" }
                            : { label: "常规力度", tone: "warn" }
                      }
                      note={`v29 财政确认器：政府杠杆 4Q >+2pp 后上证 12 月中位 +8.2% vs 其余 −2.5%（2005+，n=37/39）；2024 全年 +6.1pp 为历史第 91 分位脉冲。配套发现：实体总杠杆 4Q 增幅对 4 季后 GDP 同比 Spearman +0.48（信用脉冲在中国有效）。数据滞后至 2024-Q4，故不设记分卡规则（同 us_ism 新鲜度纪律）。`}
                      color={govChg4 !== null && govChg4 > 2 ? "#5eead4" : "#fbbf24"}
                    />
                    <GaugeCard
                      title="中国消费温度计（社会消费品零售）"
                      values={csrArr.slice(-60)}
                      current={csrLast}
                      fmt={(v) => v.toFixed(1) + "%"}
                      status={
                        csrLast === null
                          ? { label: "加载中", tone: "warn" }
                          : csrLast < 0
                            ? { label: "冰点带·名义负增长", tone: "warn" }
                            : csrLast < 4
                              ? { label: "冰点带·政策倒逼区", tone: "warn" }
                              : csrLast < 8
                                ? { label: "温带", tone: "ok" }
                                : csrLast < 12
                                  ? { label: "热带", tone: "ok" }
                                  : { label: "过热带·前瞻转弱", tone: "warn" }
                      }
                      note={`v64 消费（社零同比 2008+ 196 月，零新数据）：体制单调下台阶——四万亿消费潮 2008-11 均值 18.2% → 电商降温 13.1% → L 型 9.7% → 消费降级 2022-26 均值 2.9%；2026 均值 0.6% = 全史最低正常年份。水平前瞻是反向的（实体热股市冷，与 v44 PMI 同构）：过热 >12% → 上证 12 月 −4.6%（n=76，半样本 −2.9%/−6.0% 同向）但 >12% 全部集中在 2008-15、后半仅 6 月——体制锁定，不进记分卡；4~8% 温带 +10.0%（n=20）却全在后半，同样锁定——水平带无法跨体制检验（诚实否定，与 v63 同结论）。真正的发现是机制：社零 vs M1 ρ=+0.61（消费是货币/收入现象）、vs 工业增加值 +0.85、vs 服务业 PMI +0.75（实体一致指标核心）；而中国版财富效应双向皆无——vs 房价仅 +0.12 且领先 12 月内衰减到零、vs 股市同期 −0.14（对照美国 v5：房价↔PCE r=+0.49 同步共动；中国的房价涨跌不驱动消费，收入与活钱才驱动）。冰点段（连续 <4%）= 政策倒逼买点：全史 5 段，段后 12 月上证 4/5 为正（2020-03 段 +25.1%、2024-03 段 +9.7%）。当前社零 ${csrLast !== null ? csrLast.toFixed(1) + "%" : ""}（实际 ≈${csrReal !== null ? csrReal.toFixed(1) + "%" : ""}，全史 ${csrPct !== null ? Math.round(csrPct * 100) + "% 分位" : ""}），已连续 ${csrIce} 个月 <4% = 全史最长冰点段（超过 2020 疫情段的 7 个月），12 月动能 ${csr12 !== null ? (csr12 >= 0 ? "+" : "") + csr12.toFixed(1) + "pp" : ""} 仍在恶化——消费冰点倒逼与 v62 盈利双杀带、v63 资本回流三重信号同处 2026 底部叙事带。`}
                      color={csrLast !== null && csrLast < 4 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国 70 城房价同比"
                      values={hp}
                      current={hpLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`}
                      status={
                        hpLast === null
                          ? { label: "加载中", tone: "warn" }
                          : hpLast < 0
                            ? { label: "房价通缩·股市空头", tone: "danger" }
                            : hpLast < 1
                              ? { label: "零线边缘", tone: "warn" }
                              : { label: "正增长", tone: "ok" }
                      }
                      note="v27 本族最强中国信号：房价同比 <0 → 此后 12 月上证中位 −5.2%（均值 −1.9%）vs ≥0 中位 +3.6%（n=31，2011+）——抵押品收缩+财富效应（居民七成财富在房产）。当前贴零线，2025-10 峰 +1.85% 后连续 12 月回落。"
                      color={hpLast !== null && hpLast < 0 ? "#f87171" : hpLast !== null && hpLast < 1 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="股市微观"
        >
                    <GaugeCard
                      title="中国股债性价比（ERP）"
                      values={erpSeries}
                      current={erpLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}pp`}
                      status={
                        erpPct === null
                          ? { label: "加载中", tone: "warn" }
                          : erpPct < 0.2
                            ? { label: "股贵·上证逆风", tone: "danger" }
                            : erpPct > 0.8
                              ? { label: "股极便宜·顺风", tone: "ok" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v34 格雷厄姆法则中国版（记分卡第 31 条）：ERP=E/P−10Y 滚动 60 月分位 <20% 后上证 12 月中位 −6.6%（n=26）vs >80% 分位 +3.8%、24 月 +17.6%（n=68，ρ=+0.28，2005+ 无前视）。当前 ERP ${erpLast !== null ? erpLast.toFixed(2) + "pp" : ""}、滚动分位 ${erpPct !== null ? Math.round(erpPct * 100) + "%" : ""}——注意低利率时代 ERP 结构性抬高（全样本 75% 分位会高估便宜度，滚动口径才可比）；历史峰值 +8.4pp（2014-05，大牛市前夕）。股债跷跷板无信号（股便宜期 10Y 变化 ≈0bp）。`}
                      color={erpPct !== null && erpPct < 0.2 ? "#f87171" : erpPct !== null && erpPct > 0.8 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="上证 20 日已实现波动率"
                      values={rvArr.slice(-36)}
                      current={rvLast}
                      fmt={(v) => `${v.toFixed(1)}%`}
                      status={
                        rvLast === null
                          ? { label: "加载中", tone: "warn" }
                          : rvPct !== null && rvPct < 0.4 && rvRising
                            ? { label: "低波平静被打破·逆风", tone: "danger" }
                            : rvRising
                              ? { label: "波动上行·谨慎", tone: "warn" }
                              : { label: "波动收敛·中性", tone: "ok" }
                      }
                      note={`v35 波动率体制规则（记分卡第 32 条）：波动率水平本身零方向（滚动分位 vs 上证 12 月前瞻 ρ=−0.03），但动量有效——低波区（滚动 60 月分位 <40%）RV 上穿 6 月均线 = 平静被打破，上证 12 月中位 −9.0%（n=28）vs 低波+收敛 +2.1%（阈值 30%/50% 口径 −11.6%/−3.9% 同向稳健，前后半样本 −13.2%/−6.3%；2018-01 事件后 12 月 −25.7%）。高波极值本身非买点（12 月 +0.6%）；但高波×ERP 便宜 12 月 +10.7% vs 高波×股贵 −8.3%——波动率是估值的放大器。当前 RV20 ${rvLast !== null ? rvLast.toFixed(1) + "%" : ""}、滚动分位 ${rvPct !== null ? Math.round(rvPct * 100) + "%" : ""}、${rvRising ? "上行" : "收敛"}（6 月均线 ${rvMa6 !== null ? rvMa6.toFixed(1) + "%" : ""}）。`}
                      color={rvPct !== null && rvPct < 0.4 && rvRising ? "#f87171" : rvRising ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="A 股季节性时钟（月度均值涨跌）"
                      values={[-0.2, 2.5, 1.4, 2.3, 0.5, -0.4, 0.1, -1.1, -0.1, -0.4, 1.0, 1.8]}
                      current={[-0.2, 2.5, 1.4, 2.3, 0.5, -0.4, 0.1, -1.1, -0.1, -0.4, 1.0, 1.8][new Date().getMonth()]}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%/月`}
                      status={
                        [10, 11, 0, 1, 2, 3].includes(new Date().getMonth())
                          ? { label: `强势段（${new Date().getMonth() + 1} 月）`, tone: "ok" }
                          : { label: `弱势段（${new Date().getMonth() + 1} 月）`, tone: "warn" }
                      }
                      note={`v37 A 股版 Sell in May 稳健成立（1997+）：11-4 月 +1.46%/月（胜率 58%）vs 5-10 月 −0.22%/月（胜率 49%），差 1.68pp/月；前后半子样本同号（+1.90/+1.02 vs −0.32/−0.17），SPX 同口径差仅 0.27pp——A 股结构性现象（年初信贷投放+两会政策预期+分红节奏），美股已被套利掉。春季躁动（2-4 月）衰减中：前半 +3.10%/月 → 后半 +1.00%/月（3 月已翻负），2 月仍是全年最强月（+2.5%、胜率 73%）。可操作性：仅持 11-4 月年化几何 +7.45% vs 全年持有 +4.42%（扣 0.6%/年换手仍显著）。当前 ${new Date().getMonth() + 1} 月历史均值 ${[-0.2, 2.5, 1.4, 2.3, 0.5, -0.4, 0.1, -1.1, -0.1, -0.4, 1.0, 1.8][new Date().getMonth()] >= 0 ? "+" : ""}${[-0.2, 2.5, 1.4, 2.3, 0.5, -0.4, 0.1, -1.1, -0.1, -0.4, 1.0, 1.8][new Date().getMonth()].toFixed(1)}%、胜率 ${[52, 73, 53, 57, 50, 53, 47, 50, 47, 47, 60, 52][new Date().getMonth()]}%。`}
                      color={[10, 11, 0, 1, 2, 3].includes(new Date().getMonth()) ? "#5eead4" : "#fbbf24"}
                    />
                    <GaugeCard
                      title="A 股量价体制（量价四象限）"
                      values={vrArr.slice(-60)}
                      current={vrLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        vrLast === null || prc12 === null
                          ? { label: "加载中", tone: "warn" }
                          : prc12 > 10 && vrLast < 0.9
                            ? { label: "价升量缩背离", tone: "warn" }
                            : prc12 < -10 && vrLast < 0.9
                              ? { label: "条件地量·卖压衰竭", tone: "ok" }
                              : prc12 > 10 && vrLast > 1.1
                                ? { label: "价升量增·健康", tone: "ok" }
                                : { label: "中性", tone: "ok" }
                      }
                      note={`v42 量能体制（1990-12+）：成交量是确认器不是择时器——「天量见顶/地量见底」单列分位双双被否（天量 >80% 分位后 12 月 +6.7%、地量 <20% −4.8%，ρ=+0.14 动量向；半样本翻转）。成立的是量价四象限：价升量缩（背离）→ 上证 12 月 −4.8%（n=45，胜率 42%）vs 价升量增 +3.8%，半样本 −7.2%/−1.1% 同向 = 记分卡第 33 条（风险侧）；镜像「价跌量缩」= 条件版地量见底 +3.2%（胜率 64%）。当前量比 ${vrLast !== null ? vrLast.toFixed(2) : ""}（滚动 ${vrPct !== null ? Math.round(vrPct * 100) + "%" : ""} 分位）、价 12 月 ${prc12 !== null ? (prc12 >= 0 ? "+" : "") + prc12.toFixed(1) + "%" : ""}——量能地量区、价贴 −10% 跌幅线未入象限（若跌破即进卖压衰竭象限，弱确认与 v36 买恐慌/VIX 93% 分位同向）。`}
                      color={prc12 !== null && prc12 > 10 && vrLast !== null && vrLast < 0.9 ? "#fbbf24" : vrLast !== null && vrLast < 0.9 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="A 股两融杠杆（安逸区 / 强平疼过）"
                      values={mtArr.slice(-60)}
                      current={mtLast}
                      fmt={(v) => `${v.toFixed(0)}%`}
                      status={
                        mtLast === null
                          ? { label: "加载中", tone: "warn" }
                          : mtPct !== null && mtPct > 0.8
                            ? { label: "杠杆安逸区", tone: "warn" }
                            : mtPct !== null && mtPct < 0.2
                              ? { label: "强平疼过·反向支撑", tone: "ok" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v43 两融杠杆（2012-09+）：融资余额动量零前瞻（12 月变化 vs 随后 12 月 ρ=+0.04、同期追价 +0.74——杠杆只确认不领先，诚实否定）；有效的是维持担保比例反向：>80% 滚动分位（安全垫厚=安逸满仓）→ 上证 12 月 −5.6%（n=22 散布 2017-2025，半样本 −4.8%/−7.4% 同向）= 记分卡第 34 条；镜像 <20% 分位（强平疼过）→ +10.0%（4 个 episode 聚集、2018 后 16/16 期 12 月为正，正向确认器不进记分卡）。当前担保比例 ${mtLast !== null ? mtLast.toFixed(0) + "%" : ""}（滚动 ${mtPct !== null ? Math.round(mtPct * 100) + "%" : ""} 分位 = 疼过区间）；融资余额 ${mgLast !== null ? (mgLast / 10000).toFixed(2) + " 万亿" : ""}、12 月 ${mg12 !== null ? (mg12 >= 0 ? "+" : "") + mg12.toFixed(1) + "%" : ""}（距 2026-06 峰 ${mgPeak !== null && mgLast !== null ? ((mgLast / mgPeak - 1) * 100).toFixed(0) + "%" : ""}）——去杠杆已过半程。`}
                      color={mtPct !== null && mtPct > 0.8 ? "#fbbf24" : mtPct !== null && mtPct < 0.2 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="股指期货基差（沪深300 股指期货）"
                      values={bMonthMeans.slice(-60)}
                      current={bLast}
                      fmt={(v) => (v * 100).toFixed(2) + "%"}
                      status={
                        bLast === null
                          ? { label: "加载中", tone: "warn" }
                          : bPct !== null && bPct > 0.8
                            ? { label: "升水·多头拥挤", tone: "warn" }
                            : bPct !== null && bPct < 0.2
                              ? { label: "深贴水·对冲拥挤", tone: "ok" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v47 股指期货基差（IF 主连 vs 沪深300，2017-01+）：机构端情绪温度计（与 v42 量能/v43 两融的散户端互补）——升水 >80% 滚动分位 = 多头拥挤 → 沪深300 12 月 −5.0%（n=26，半样本 −3.7%/−8.5% 同向；2018-01 −25.1%、2021-12 −21.6% 极值，2024-09 政策脉冲 +15.5% 唯一大例外）= 记分卡第 37 条；镜像深贴水 <20% = 对冲拥挤/恐慌 → +14.1%（半样本 +7.7%/+16.1%，2025-04 谷 4% 分位后 +27.5%，正向确认器不进记分卡）。分红 5-7 月结构贴水与主连换月跳价（月均基差抹平）已由滚动分位消化。当前基差 ${bLast !== null ? (bLast * 100).toFixed(2) + "%" : ""}、250 日 ${bPct !== null ? Math.round(bPct * 100) + "%" : ""} 分位、当月日均基差 ${bMonthMeans.length ? (bMonthMeans[bMonthMeans.length - 1] * 100).toFixed(2) + "%" : ""}（2025-26 中性策略套保让贴水中枢系统性加深）——深贴水区，反向买点形态。`}
                      color={bPct !== null && bPct > 0.8 ? "#fbbf24" : bPct !== null && bPct < 0.2 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国信用利差（AAA 中票 3 年 − 国债 3 年）"
                      values={csArr.slice(-60)}
                      current={csLast}
                      fmt={(v) => v.toFixed(2) + "pp"}
                      status={
                        csLast === null
                          ? { label: "加载中", tone: "warn" }
                          : csPct !== null && csPct < 0.2
                            ? { label: "极窄·资产荒", tone: "ok" }
                            : csPct !== null && csPct > 0.8
                              ? { label: "急扩·信用恐慌", tone: "warn" }
                              : { label: "中带偏窄", tone: "ok" }
                      }
                      note={`v48 信用利差（中债 AAA 中票 3Y − 国债 3Y，2008+）：风险偏好的信用端温度计。「信用泡沫顶」假说被否定——极窄 <20% 分位 → 上证 12 月 +7.3%（n=66，半样本 +8.9%/+7.2% 同向）：中国式资产荒 = 宽货币+信用债被疯抢 = 资金外溢股市，是正向确认器（2019-21、2024 均如此）。急扩 >80% 分位 → 6 月 −11.0% 但 n=9 仅前半样本、且 2014 年初最宽利差（1.96pp、95% 分位）后是 12 月 +58%~+84% 大牛市——急扩信号 regime 依赖（紧缩期扩=疼 2013 钱荒、宽松期扩=政策底 2014），诚实降格画像。机制：利差水平 vs 中债 10Y 同期 ρ=+0.86——利差大半是利率水平的影子，分位才有独立信息。当前 ${csLast !== null ? csLast.toFixed(2) + "pp" : ""}、60 月 ${csPct !== null ? Math.round(csPct * 100) + "%" : ""} 分位中带偏窄（距史上最窄 0.29pp 仅 +0.10pp）——流动性充裕的资产荒语境内。`}
                      color={csPct !== null && csPct > 0.8 ? "#fbbf24" : csPct !== null && csPct < 0.2 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="沪铜温度计（铜博士）"
                      values={cdtArr.slice(-60)}
                      current={cdtLast}
                      fmt={(v) => Math.round(v).toLocaleString()}
                      status={
                        cdt12 === null
                          ? { label: "加载中", tone: "warn" }
                          : cdt12 > 0.2
                            ? { label: "过热·反向预警", tone: "warn" }
                            : cdt12 > 0
                              ? { label: "偏热带", tone: "ok" }
                              : cdt12 > -0.2
                                ? { label: "降温带", tone: "ok" }
                                : { label: "需求崩·宽松预期", tone: "warn" }
                      }
                      note={`v60 铜博士双圈（沪铜主连 CU0 收盘+持仓，2010-01+ 203 月）：铜 = 全球需求 + 中国信贷 + 金融属性三合一风向标。体制：中位 55580 元/吨，年代台阶清晰 2011:65872 → 2015-16 熊底 38400 → 2021:68798 → 2026:103359 史上最高年（2026-09 峰 109680），当前 92400 = 全史 94% 分位。前瞻（铜博士在中国是反向指标）：强动量 >+20% 后上证 12 月 −10.8%（n=33，正比例仅 21%、PPI 下行 85% 概率 −3.3pp），半样本一致（前半 −12.8%/后半 −5.5%）；episode 4/7 段负但 2020-11、2024-04 两个新鲜正反例——与 v56 同款瑕疵降格画像不进记分卡；分位口径翻转（前半 >80% −20.4%/后半 +3.8%）再次验证 v23 定律：动量有效水平无效。持仓四象限移植失败（诚实否定）：前半全负/后半全正——铜的绝对收益被 2011-17 熊市 vs 2018+ 牛市时代 beta 淹没，与 v56 债券 20/20 全正的微观结构不可比。机制：vs LME ρ=+0.94（内外盘定价一体，沪铜无独立信息）、vs 能源 +0.63、vs 螺纹 +0.70 = 商品 beta 的表达器。当前 12 月动量 +5.7% 未过热（2026-09 峰后已回落 −16%），60 月 81% 分位偏热；持仓 12 月 ${cdtOi12 !== null ? (cdtOi12 >= 0 ? "+" : "") + (cdtOi12 * 100).toFixed(1) + "%" : ""}，象限 ${(cdt12 !== null && cdtOi12 !== null) ? (cdt12 > -0.017 ? (cdtOi12 > 0.036 ? "增仓牛市" : "减仓逼空") : cdtOi12 > 0.036 ? "增仓投机" : "减仓出清") : ""}（四象限仅画像）。`}
                      color={cdt12 !== null && (cdt12 > 0.2 || cdt12 <= -0.2) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="沪银温度计（贵金属高弹性腿）"
                      values={agtArr.slice(-60)}
                      current={agtLast}
                      fmt={(v) => Math.round(v).toLocaleString()}
                      status={
                        agt12 === null
                          ? { label: "加载中", tone: "warn" }
                          : agt12 > 0.3
                            ? { label: "暴涨·投机顶预警", tone: "warn" }
                            : agt12 > 0.1
                              ? { label: "温和上行·风险偏好开", tone: "ok" }
                              : agt12 > -0.3
                                ? { label: "回落带", tone: "ok" }
                                : { label: "崩塌·出清", tone: "warn" }
                      }
                      note={`v61 沪银双圈（AG0 收盘+持仓，2012-05+ 175 月）：贵金属高 beta 腿 + 逼空崩塌现场显微镜。体制：中位 4527 元/千克，2015-11 熊底 3202 → 2026-01 泡沫峰 27941（史上最高年 2026 均值 17060）→ 当前 10038（−64%）。当前微观：价 12 月动量 −21%、持仓 12 月动量 −36% = 减仓出清象限（多头认赔离场中）。四象限第三代移植失败（诚实否定）：铜败于时代 beta、银败于 episode 碎片化（减仓出清段 15 段 12 个单月，正负混杂）——v56 的 20/20 全正是国债特有（存量博弈市）。正向确认器（画像）：银温和涨带 +10~30% → 上证 12 月 +10.0%（n=46，半样本 +8.9/+10.5 同向）= risk-on 的贵金属表达；暴涨 >+30% 反而仅 +2.6%（过热衰减）。金银比预警（单一 era 活体复检）：沪版金银比 <60（银贵）后沪金 12 月 −20.5%（15/16 月全负）——但样本全在 2012-13 后泡沫 era；2025-12 起第二次进入 <60 区，正在活体复检中。机制：vs 沪金 ρ=+0.81（货币属性主导）、vs 铜 +0.58（半工业）。当前 ${agtLast !== null ? Math.round(agtLast).toLocaleString() : ""} 元/千克（60 月 ${agtPct !== null ? Math.round(agtPct * 100) + "%" : ""} 分位、全史 ${agtFullPct !== null ? Math.round(agtFullPct * 100) + "%" : ""}），沪金银银比 ${agtGsrLast !== null ? agtGsrLast.toFixed(1) : ""}（中位 72.2，走阔中）——与 v52 国际金银比急走阔互证：银崩后金的下一站是金银比给的。`}
                      color={agt12 !== null && (agt12 > 0.3 || agt12 <= -0.3) ? "#fbbf24" : "#94a3b8"}
                    />
        </GaugeSub>
        <GaugeSub title="盈利与风格"
        >
                    <GaugeCard
                      title="A 股盈利分解温度计（盈利 × 估值）"
                      values={edcEArr.slice(-60)}
                      current={edcELast}
                      fmt={(v) => Math.round(v).toString()}
                      status={
                        edcE12 === null || edcV12 === null
                          ? { label: "加载中", tone: "warn" }
                          : edcE12 > 0.2
                            ? { label: "盈利顶·前瞻预警", tone: "warn" }
                            : edcE12 > 0.041 && edcV12 > -0.012
                              ? { label: "双击·峰值定价风险", tone: "warn" }
                              : edcE12 <= 0.041 && edcV12 <= -0.012
                                ? { label: "双杀带·历史买点", tone: "ok" }
                                : { label: "单因子驱动带", tone: "ok" }
                      }
                      note={`v62 盈利分解（E = 上价 ÷ PE，2005-04+ 260 月，零新数据）：价格动量 = 盈利动量 + 估值动量的恒等式解剖。盈利顶信号（记分卡第 38 条）：盈利 12 月动量 >+20% = 峰值盈利已定价 → 上证 12 月 −17.1%（n=37 正比例仅 19%，半样本 −17.8/−11.6 同向；episode 3 大段全负：2007-08 双击顶 −53.1%、2010-11 盈利牛顶 −16.8%、2021-08 盈利顶 −11.6%，35/37 月在负段，唯一大正例外 2008-12 危机底 +80%）。双击/双杀矩阵（年度尺度均值回归极强）：双击 −9.1% < 盈利牛 −2.3% < 估值牛 +3.5% < 双杀 +6.7%（正比例 75%，10/13 episode 为正）——涨上去的会跌、跌下来的会涨，A 股没有趋势延续只有均值回归。年代速写：2006/09/14/20 估值牛（盈利负贡献）、2007 双击、2008/18 估值杀、2021 盈利牛顶、2025 双击修复、2026 双杀。机制：盈利 vs PPI +0.32 / 工业增加值 +0.33 / 用电 +0.29（v55）= 量价各半函数，vs M1 +0.01（存款搬家不进盈利）。当前盈利 12 月动量 ${edcE12 !== null ? (edcE12 >= 0 ? "+" : "") + (edcE12 * 100).toFixed(1) + "%" : ""} × 估值动量 ${edcV12 !== null ? (edcV12 >= 0 ? "+" : "") + (edcV12 * 100).toFixed(1) + "%" : ""} = 双杀象限（PE ${edcPeLast !== null ? edcPeLast.toFixed(1) : ""}）——历史上双杀后 12 月 +6.7%（正比例 75%），与 v42 条件地量、v47 深贴水同族的反向买点带；盈利未到 +20% 预警线（第 38 条安静）。`}
                      color={edcE12 !== null && edcE12 > 0.2 ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="A 股大小盘轮动钟（风格切换）"
                      values={mxrArr.slice(-60)}
                      current={mxrLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        mxrPct === null
                          ? { label: "加载中", tone: "warn" }
                          : mxrPct < 0.2
                            ? { label: "小盘极致·风格反转预警", tone: "warn" }
                            : mxrPct < 0.5
                              ? { label: "小盘/成长占优", tone: "ok" }
                              : mxrPct < 0.8
                                ? { label: "大盘/价值占优", tone: "ok" }
                                : { label: "大盘极致·成长修复预警", tone: "warn" }
                      }
                      note={`v59 大小盘轮动（沪深300 ÷ 创业板指，2010-06+ 198 月）：A股风格钟——比值↑=大盘/价值占优。体制四段完整叙事：2012 峰 3.50 → 2013-15 小盘疯牛 −51%（并购潮+杠杆牛）→ 2016-17 价值回归 +61%（供改+外资）→ 2019-21 核心资产 −30% → 2023-24 +28%（微盘量化）→ 2026 均值 1.40 = 全史最低年度、2026-06 触全史低 1.15。前瞻（相对有效、绝对降格）：极端区相对差单调回归——小盘极致 <20% 分位时未来 12 月大盘跑赢中位 +5.4pp、76% 月份跑赢（半样本 +22.7/+6.9 同向）；大盘极致 >80% 时创业板跑赢 −7.7pp（后半仅 n=6 脆弱）；但绝对收益端半样本翻转（前半 +9.6%/后半 −13.7%）= 极端后是普跌中大盘跌得少、非方向信号，不进记分卡。机制：Δ比值 vs 两融 12 月增速 ρ=−0.56（杠杆追小弹性——风格由保证金杠杆驱动）；vs M1 −0.09 / 量能 −0.12 / 信用利差 +0.15 皆弱（货币量不选边）。当前 ${mxrLast !== null ? mxrLast.toFixed(2) : ""}（60 月 ${mxrPct !== null ? Math.round(mxrPct * 100) + "%" : ""} 分位，12 月 ${mxr12 !== null ? (mxr12 >= 0 ? "+" : "") + mxr12.toFixed(2) : ""}）——近 12 月 CSI300 −12.6% vs 创业板 −27.5%（相对 +14.9pp）= 2026-06 全史低 1.15 后的暴力价值修复段，风格钟从成长极致摆回中上带。`}
                      color={mxrPct !== null && (mxrPct < 0.2 || mxrPct >= 0.8) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中证500 温度计（三档风格谱系）"
                      values={csi5Vals.slice(-60)}
                      current={csiLast}
                      fmt={(v) => v.toFixed(0)}
                      status={
                        csiZ === null
                          ? { label: "加载中", tone: "warn" }
                          : csiZ > 1
                            ? { label: "深热带·前瞻预警", tone: "warn" }
                            : csiZ > 0
                              ? { label: "温热带·前瞻转弱", tone: "warn" }
                              : csiZ > -1
                                ? { label: "温冷带·历史甜区", tone: "ok" }
                                : { label: "深冷带·危机V带", tone: "warn" }
                      }
                      note={`v68 中证500（新源族：新浪 sh000905 日线 2005-01 起 5314 日，263 月）：把 v59 大/小两档补成大/中/小三档谱系。**周期含量假说证伪（诚实否定）**——中盘剔除大盘蓝筹后市值前 500 理论上周期股含量最高，但中/大钟（500/300）vs PPI 同期 ρ=−0.18、vs 螺纹 12 月动量 ρ=−0.11、中证500 自身动量 vs PPI +0.00：中盘跑赢的大波段（2013-15 +27%/+24%、2021 +26%）全是通缩或流动性宽松期——**中盘是题材/流动性动物，不是周期放大器**。真正半样本一致的是中盘自身温度（大反向第四证，与 v44/v62/v66 同族）：价格对自身 5 年均值 z——深热 >+1σ → 中证500 12 月 −13.9%（前半 −16.2/后半 −11.8 同向）、温热 −3.8%（两半同向）、**温冷 −1~0σ → +11.7%（两半 +14.3/+10.9 同向）**、深冷 +26.9%（n=12 危机 V 带）——四档×两半全同向单调，且深热时三档普跌（300 −14.2/创业板 −19.5）= 捕捉的是普涨顶部。相对钟极端弱反转（高分位 → −1.8%/45%、低分位 → +4.2%/70%）各锁一个 era 归档（v59 同病）。当前中证500 ${csiLast !== null ? csiLast.toFixed(0) : ""}（全史 ${csiPct !== null ? Math.round(csiPct) + "% 分位" : ""}），12 月动量 ${csi12 !== null ? (csi12 >= 0 ? "+" : "") + (csi12 * 100).toFixed(1) + "%" : ""}、3 月动量 ${csi3m !== null ? (csi3m >= 0 ? "+" : "") + (csi3m * 100).toFixed(1) + "%" : ""}，z ${csiZ !== null ? (csiZ >= 0 ? "+" : "") + csiZ.toFixed(2) + "σ" : ""} = **温冷带（历史甜区）**；中/大钟 ${csiRelLast !== null ? csiRelLast.toFixed(3) : ""}（10 年分位 ${csiRelPct !== null ? Math.round(csiRelPct) + "%" : ""}，6 月 1.814 → 连续 5 月回落）——2026 三档普跌：中证500 ${csiYtd(csi5Map) !== null ? ((csiYtd(csi5Map) as number) >= 0 ? "+" : "") + ((csiYtd(csi5Map) as number) * 100).toFixed(1) + "%" : ""} / 沪深300 ${csiYtd(csi3Map) !== null ? ((csiYtd(csi3Map) as number) >= 0 ? "+" : "") + ((csiYtd(csi3Map) as number) * 100).toFixed(1) + "%" : ""} / 创业板 ${csiYtd(csiCxMap) !== null ? ((csiYtd(csiCxMap) as number) >= 0 ? "+" : "") + ((csiYtd(csiCxMap) as number) * 100).toFixed(1) + "%" : ""}，小盘最惨（v59 6 月全史低后未修复反而 −31%）。`}
                      color={csiZ !== null && csiZ > 0 ? "#fbbf24" : "#94a3b8"}
                    />
        </GaugeSub>
        <div className="mt-3">
          <p className="mt-2 text-[11px] text-muted leading-relaxed">
            中美资产负债表对照仪：中国看「活化」（M1/剪刀差=资金是否愿意花），美国看「缩水」
            （净资产是否转负）。两侧当前一弱一稳——中国 M1 失速、剪刀差按月对齐后 −2.7pp
            负区过渡、M2 7.1% 历史最低区、70 城房价同比 +0.05% 贴零线（v27 最需盯的单一
            信号：转负则上证历史中位 −5.2%），美国净资产 +11.9% 安全区。剪刀差深冻历史上
            是上证反向买点（12 月 +12.1%，但 2025-09 后样本外首败 −1.0%）、正区是过热卖点
            （2016 后半衰）。社融脉冲 v27 检验为诚实否定（2021 后无信号）。v28 数据修复后
            新增：PPI 3 月动量 +2.2pp 处成本冲击区（上证 6 月中位 −2.9% vs +1.7%，记分卡
            第 29 条已触发）、出口 +35.2% 高热但对股市无领先性（诚实否定）、央行连续增持
            黄金（三大购金潮后金价 12 月 +16.7%~+46.5%，3/3 命中）。v29 杠杆周期：居民
            62.3→61.4% 处 2005 年以来第 4 段去杠杆（倒逼政策，前 3 段后上证 12 月中位
            +16.4%）、政府 2024 +6.1pp 历史第 91 分位强扩张（4Q&gt;+2pp 后上证 12 月中位
            +8.2% vs 其余 −2.5%）、总杠杆脉冲对 GDP 4 季前瞻 Spearman +0.48——信用脉冲
            在中国有效，但 CNBS 上游滞后约一年，只做画像不进记分卡。v30 央行资产负债
            表：货币乘数 8.88 处 2008 年以来 98% 分位（银行扩表近极限，央行总资产同比
            +9.2% 重新扩表中）、主动投放（MLF/PSL/再贷款）12 月 +2.9 万亿为强投放确认
            器（&gt;2 万亿后上证 12 月中位 +5.8% vs 其余 −0.1%）；诚实否定——「央行扩表
            ≠宽松」：扩表 &gt;5% 期上证 12 月中位反而 −0.6%，缩表期 +7.3%；外汇占款占比
            83%（2014 峰）→ 42%、再贷款 44%，被动投放体制已完成切换。v31 中美利差：
            US10Y−CN10Y +3.46pp = 2002 年以来 99% 分位极值正利差（美债远高于中债）；
            诚实否定——利差动量对人民币几乎无传导（Spearman +0.16，利率平价失效，
            结汇与中间价管理主导）；但极值体制本身值得盯：&gt;2pp 体制下人民币 12 月
            中位 −3.2% vs 中间区间 −0.0%（n=24 聚集于 2024-25，体制样本定性）。v33 银行
            间流动性：Shibor 3M 水平对上证 12 月前瞻完美单调（&gt;4.5% → −5.9%、&lt;2% →
            +7.2%，跨 13pp），记分卡第 30 条；当前 1.40% = 2% 分位极松体制——与 M1 低
            位、乘数 98% 分位并读即「宽货币未传导宽信用」，宽货币不再是增量利好，
            等的是宽信用（财政/主动投放已在接棒）。v34 股债性价比：ERP=E/P−10Y=
            +6.27pp（滚动 60 月分位 46% 中性——低利率时代 ERP 结构性抬高，别被全
            样本 75% 分位骗到），滚动分位 &lt;20%（股贵）后上证 12 月中位 −6.6%、
            &gt;80%（股极便宜）后 +3.8%/24 月 +17.6%，记分卡第 31 条。v35 已实现
            波动率：RV20 水平零方向（ρ=−0.03，与 Shibor 相反），但低波区平静被打
            破（分位 &lt;40% 且上穿 6 月均线）后上证 12 月中位 −9.0%，记分卡第
            32 条；波动率×估值交互才是真信号——高波×ERP 便宜 +10.7% vs 高波×
            股贵 −8.3%，波动率是估值的放大器不是方向器。v36 美股镜像：VIX
            滚动分位 &gt;90%「买恐慌」成立（SPX 12 月 +22.9% vs 其余 +12.0%，
            与 A 股 +0.6% 镜像——两市场用相反的波动率规则）、当前 VIX 28.4
            = 93% 分位正处买恐慌区；低波打破与 VRP 在美股均不复制。v37
            季节性：A 股版 Sell in May 稳健成立（11-4 月 +1.46%/月 vs 5-10
            月 −0.22%，SPX 差仅 0.27 已被套利）、春季躁动衰减中（3 月翻负）。
            v38 铜金比：比值恐慌底（滚动分位 &lt;20%）→ SPX 12 月 +16.1%
            vs 增长顶 +6.4%（ρ=−0.53，两半+趋势免疫三重稳健，与 v36 买恐
            慌互证）；对上证翻转不稳定不落地；2026-03 曾创历史最低 2.58
            后修复（当前 39% 分位中低区）。v42 量能体制：「天量见顶/地量
            见底」单列分位双双被否（天量后 12 月 +6.7%、地量 −4.8% 且半
            样本翻转——量是确认器非择时器）；成立的是四象限：价升量缩
            背离 −4.8%（胜率 42%）= 记分卡第 33 条，镜像「价跌量缩」卖压
            衰竭 +3.2%（胜率 64%）；当前量比 0.81 地量区 × 价 12 月 −9.1%
            贴线未入象限（跌破 −10% 即入卖压衰竭象限）。v43 两融杠杆：融资
            余额动量零前瞻（追价确认器 ρ=+0.04）；维持担保比例反向——安逸
            区 &gt;80% 分位 −5.6% = 记分卡第 34 条，镜像「强平疼过」&lt;20%
            分位 +10.0%（episode 聚集画像级）；当前 8% 分位疼过区间 + 融资
            余额距 2026-06 峰 −27% = 去杠杆过半程。v44 中国 PMI：荣枯线
            反向——制造业 ≥51 过热 −2.5%（阈值单调至 −11.2%，记分卡第
            35 条）、非制造业 ≥55 同构；动量零信号（与 v28 PPI 相反）、
            深收缩买点半样本翻转（4万亿 episode）降格画像；当前 49.3
            收缩区安静、荣枯线以下占史上 31% 是常态。v45 能源成本冲击：
            煤油气综合 12 月急涨 &gt;80% 分位 → 上证 12 月 −8.0%（半样本
            同向、2021 煤荒极值 −18.4%、与 v28 PPI 动量互证 ρ=+0.89）
            = 记分卡第 36 条；镜像能源急跌 → +13.6% 不进记分卡；当前
            12 月 +37.7% = 93% 分位正处成本冲击区（已触发）。v46 螺纹钢
            建筑温度计：与国房景气同期 ρ=+0.47、与上证仅 +0.09 的实体
            温度计；急涨/急跌前瞻均衰减不够记分卡，但「螺纹跑输能源」
            spread &lt;20% 分位 → 上证 12 月 −2.9%（半样本同向）= 成本
            挤压无需求共振；当前 2999 元/吨（距 2021 顶 −47.7%）、
            spread 7% 分位——纯成本冲击无需求共振，与 v45 互证。v47 股指
            期货基差：机构端情绪——升水 &gt;80% 分位 → 沪深300 12 月 −5.0%
            （半样本同向）= 记分卡第 37 条；镜像深贴水 &lt;20% → +14.1%
            （2025-04 谷后 +27.5%，正向确认器）；当前 250 日 6% 分位深贴水
            ——对冲拥挤，反向买点形态。v48 信用利差：「信用泡沫顶」
            假说被否定——极窄 &lt;20% 分位 → 上证 12 月 +7.3%（n=66 半样本
            同向）= 资产荒资金外溢的正向确认器；急扩信号 regime 依赖
            （2013 钱荒疼、2014 宽松期最宽利差后是大牛市）降格画像；
            当前 0.39pp = 24% 分位中带偏窄。v49 全球航运 BDI：实体确认器
            （vs 出口 +0.49、BCI vs 螺纹 +0.44、vs 能源 +0.58）——分位对
            上证前瞻全谱平坦（ρ=−0.07 半样本翻转）诚实归档不进记分卡；
            当前 2901 = 54% 分位中带、2026 均值为 2021 后最高、BCI/BDI
            1.56 铁矿煤主导（运力紧而非需求过热）。v50 中间价压力：
            前瞻时代翻转（2015 宽裂口后 −18.8% vs 2024 后 +16.1%）不进
            记分卡；当前月均 −0.62pp = 3% 分位深倒挂——2013 以来最强
            升值压力，央行压中间价护出口，与 IF 深贴水的内资悲观构成
            内外分歧画像。v51 沪金溢价：上海金对 COMEX×汇率折算的裂口
            = 资本管制/避险需求的影子价格——高溢价分位后 COMEX 金
            12 月 +37.9%（半样本一致但窗口全在金牛市内）降格画像；
            溢价 vs 中间价裂口 ρ=+0.54 双影子互证、vs 金价动量 ρ=−0.35
            （逆势抢金非追涨）；当前月均 +0.14pp = 36% 分位中带，从
            2026 深折价区急升 +2.0pp——恰逢本周金价 −9% 暴跌，折价年
            与金价崩塌互为反向印证。v52 金银比：最强工业反向同步器
            （vs 铜 ρ=−0.66、vs 标普 −0.51）——2026-01 银逼空 GSR 崩至
            52.5 后，银 −64%、金 −35%，GSR 急走阔 +17.5%/3 月至 85 =
            投机通缩+工业走弱合成信号，与铜金比（v38）互证；高分位
            前瞻被 2025-04 单一事件污染诚实归档。v53 猪周期：猪价 vs CPI
            ρ=+0.51 食品之王，四轮峰逐级降低（规模场化）；当前 8.9 元/公斤
            = 全史最低、距成本线 −31%，深亏即能繁去化燃料 = 2027 猪价
            反转与 CPI 上行期权；猪急涨/深跌桶的股市前瞻被 2025-26 现场
            反例否定（猪崩而上证 +26.7%）降格画像；与 PPI 高通胀构成
            「工业通胀+食品通缩」CPI 结构分裂。v54 PPI−CPI 剪刀差：
            v45/v46/v53 的汇合点（vs 能源 +0.86、vs 螺纹 +0.68、vs 猪
            −0.68，几乎完全由 PPI 驱动）；前瞻两端皆弱且半样本翻转
            诚实归档；当前 +5.0pp = 90% 分位 = 涨价停在中间环节的
            上游挤压，下游利润率承压——成本推进型非均衡通胀的完整画像。
            v55 全社会用电量：克强指数成分的实体硬温度计（vs 工业增加值
            ρ=+0.56、vs 能源 +0.65）；过热 &gt;80% 分位前瞻 −6.9% 但 2018
            与 2024 两段反例诚实降格；当前 +3.9%（24% 分位）= 精确回到
            2015-19 中枢 5.1%，实体「新常态」而非失速（滞后约 2.5 月）。
            v56 国债期货 T0：债市微观结构（vs 现券镜像 ρ=−0.88）；债牛前瞻
            +12.6% 半样本一致但 2025-09/10 新鲜反例降格；持仓四象限：减仓
            逼空 +17.5%（20/20 月全正）vs 增仓资产荒 +0.6%——债券涨的原因
            比涨本身重要；当前 T 全史新高 × 持仓 0% 分位大撤离 = 减仓逼空边界。
            v57 猪粮比：养殖利润链（猪价 ÷ 玉米价）；去化兑现时钟单调
            （红 &lt;5 → 12 月 +34.2% / 丰厚 &gt;8 → −20.8% n=63）但 CPI 传导
            为零降格画像；当前 3.97 全史最低、连续 13 月深亏 = 史上最长
            亏损段，2027 反转期权的利润端定量确认。
            v58 实际利率：中国是结构性正利率国（中位 +1.48、70% 月为正）
            与美国叙事相反；美国教科书传导全断（vs 沪金仅 −0.27 vs 美
            −0.81）；深负通胀税区 = 紧缩前夜（上证 −14.9%）；当前 +0.95
            = 2023 年 +2.5 现金为王被再通胀稀释中。
            v59 大小盘轮动：沪深300 ÷ 创业板指风格钟，四段体制完整（小盘疯牛
            −51%/价值回归 +61%/核心资产 −30%/微盘 +28%）；极端区相对差单调
            回归（小盘极致 &lt;20% 分位后 76% 月大盘跑赢）但绝对端半样本翻转
            不进记分卡；风格由两融杠杆驱动（ρ=−0.56）非货币量；2026-06 全史
            低 1.15 后暴力修复，当前 1.79（61% 分位）。
            v60 铜博士：沪铜收盘+持仓双圈；铜博士在中国是反向指标（强动量
            &gt;+20% 后上证 12 月 −10.8%、PPI 85% 概率下行，半样本一致但两个
            新鲜反例降格）；四象限被时代 beta 淹没（前半全负/后半全正）诚实
            否定；vs LME ρ=+0.94 无独立信息；当前 92400 = 全史 94% 分位、
            动量 +5.7% 未过热（2026-09 峰后回落 −16%）。
            v61 沪银：2026-01 泡沫峰 27941 崩至 10038（−64%）、持仓 −36%
            = 减仓出清现场；四象限三代移植皆败（v56 的 20/20 是国债特有）；
            温和涨带 → 上证 +10% 半样本同向（risk-on 确认器）；金银比 &lt;60
            银贵 → 沪金 12 月 −20.5%（15/16 负但 2012-13 单一 era，2025-12
            起活体复检中）。
            v62 盈利分解（第 38 条上线）：盈利顶 = 隐含盈利 12 月动量 &gt;+20%
            → 上证 −17.1%（正比例仅 19%、episode 3 大段全负）；双杀象限
            （盈↓估↓）→ +6.7% 正比例 75% = 反向买点带；当前恰处双杀带
            （盈利 −7.0% × 估值 −2.3%，PE 12.7 中位附近）。
            v63 外汇占款：三段体制（双顺差印钞机 +1368% → 汇改外逃
            −18% 连续 23 月深流出 → 后干预平台）；前瞻 era-dependent
            诚实否定（极端各只存于一个半样本）；vs 基础货币 +0.81 双胞胎
            通道、vs 上证 −0.04 热钱非同步器；2026 动量转正 = 资本回流
            三重信号（中间价深倒挂/溢价/外占）之一。
          </p>
        </div>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-bond"
        title="债与曲线"
        truth="通胀体制是股债对冲的开关：CPI<2% 债接飞刀，>4% 双杀；曲线形状不择时、修复方式才择时；中国曲线只是实体同步器"
      >
        <GaugeSub title="美国曲线"
        >
                    <GaugeCard
                      title="美债收益率曲线温度计（倒挂回正计时器）"
                      subtitle="2s10s 倒挂计时 · 陡峭化警报"
                      values={cvSp.vals.slice(-240)}
                      current={cvSpLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "pp"}
                      status={
                        cvSpLast === null
                          ? { label: "加载中", tone: "warn" }
                          : cvD12 !== null && cvD12 > 1
                            ? { label: "急陡·警报带", tone: "danger" }
                            : cvSpLast < 0
                              ? { label: "倒挂带·计时中", tone: "warn" }
                              : cvWasInv && cvSpLast < 1
                                ? { label: "回正观察带", tone: "warn" }
                                : { label: "正常带", tone: "ok" }
                      }
                      note={`v85 曲线倒挂族（US_2Y10S_SPREAD 1976+ 12614 日 0 null 月均化 + DGS2/10/30 + FEDFUNDS，零新数据）：史上最著名衰退领先器的 2022-26 悬案解剖。**主发现一（倒挂悖论大诚实否定）**：倒挂月标普后 6 月 **+7.9%/95%** vs 正挂月 +5.1%/72%——倒挂期股市反而更强；浅倒挂带 12 月 +14.3%/90% 全带最好——「倒挂=卖股」证伪（与 v78 放水叙事否定同款），倒挂是债市事件不是股市卖信号。**主发现二（un-inversion 计时器 + 首个失败案例）**：真倒挂（≥10 月）回正后衰退 lag 中位 6–9 月（1989-90 组 12/9/3、2000 组 1、2006-07 组 20/8/6；双谷型 1980/81 衰退先到）；**2022-07→2024-08 倒挂 26 月史上最长**（超 1978 的 20 月）最深 −0.93pp，回正后至今 26 月无衰退 = 真倒挂组**首个失败案例**，且同期标普 12 月 +16.1% 市场也未定价——解释腿与 v82/v84 对话：贝弗里奇软着陆（空缺 −39% 失业不升）+ V 回补囤积解除 + 缺口仅 +1.7% 未过热 = 「无衰退倒挂」，倒挂指标从必然领先器降级为概率抬升器。**主发现三（bear steepener = 2008 一役记忆，判读级）**：12 月陡峭化 >+1pp 全样本 −5.4%/38%（n=21）但 **19/21 集中 2007-12 段**（GFC），2013/2021 复现时 +6~+20% 反转——急陡警报是 2008 的记忆不是稳态规律；FF>GS10 政策倒挂 +20.3%/100%（n=13 买恐慌同构：激进救市=底部区）；两条倒挂计 ρ−0.89 共线留一条即可。**诚实否定**：slope 水平 vs 标普前瞻 ρ−0.07；butterfly 曲率带区分度弱（高曲率 +10.3%/100% n=18 era 锁定）。**当前画像**：2s10s ${cvSpLast !== null ? (cvSpLast >= 0 ? "+" : "") + cvSpLast.toFixed(2) + "pp" : ""}（2024-08 回正后缓陡，12 月 Δ ${cvD12 !== null ? (cvD12 >= 0 ? "+" : "") + cvD12.toFixed(2) + "pp" : ""} 无急陡警报）× 2s ${cvG2 !== null ? cvG2.toFixed(2) + "%" : ""}/10s ${cvG10 !== null ? cvG10.toFixed(2) + "%" : ""}/30s ${cvG30 !== null ? cvG30.toFixed(2) + "%" : ""} × butterfly ${cvBf !== null ? (cvBf >= 0 ? "+" : "") + cvBf.toFixed(2) : ""} 中性 × FF ${cvFfLast !== null ? cvFfLast.toFixed(2) + "%" : ""} 政策正常化——回正已 26 月、无急陡，曲线侧衰退警报解除（与 v80 萨姆安静、v82 慢降温一致）；盯 12 月急陡 >+1pp（2008 型 bear steepener 复现）与再倒挂。`}
                      color={cvD12 !== null && cvD12 > 1 ? "#f87171" : cvSpLast !== null && cvSpLast < 0 ? "#fbbf24" : "#34d399"}
                    />
        </GaugeSub>
        <GaugeSub title="股债对冲体制"
        >
                    <GaugeCard
                      title="股债对冲健康计（滚动相关性）"
                      values={sbRho}
                      current={sbCur}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}`}
                      status={
                        sbCur === null
                          ? { label: "加载中", tone: "warn" }
                          : sbCur > 0.2
                            ? { label: "对冲失效带（通胀体制）", tone: "danger" }
                            : sbCur < -0.2
                              ? { label: "对冲黄金带", tone: "ok" }
                              : { label: "中性相关带", tone: "warn" }
                      }
                      note={`v110 股债相关体制族（资产配置轴最后一块拼图：股债相关性本身；零新数据，DGS10 1962+ × CORP_EQUITY_MV 1945+ 长史代理 × ^GSPC/US_SPX 现代腿；债券月收益 = 常数久期近似 y/12 − 8·Δy；卡面 = 滚动 36 月 ρ(股, 10Y 债)）：**体制史（MV 代理长史）**：1975-84 沃尔克 ρ **+0.27**（仅 2% 月负——通胀时代股债齐跌）→ 1985-96 +0.03 → 1997-2007 **−0.14**（负月 67%）→ 2008-21 对冲黄金时代；现代腿（GSPC）2007+ 全窗 −0.24 → **2022 后 +0.52——相关大翻转已是既成事实**。**主发现（通胀是股债对冲的开关）**：CPI<2% 条件 ρ −0.06 × 双杀月 2.6% × 股灾月债券 **+0.30%**；高通胀 >4% 条件 ρ **+0.19** × 双杀月 **8.3%**（低通胀的 3 倍）× 股灾月债券 **−0.85%**——通胀体制里债券接不住飞刀。**股灾月债券断代**：1965-81 −0.38%/38% → 1982-2007 −0.03%/48% → 2008-21 QE 时代 **+1.46%/70%**（对冲最甜）→ 2022-26 **−0.63%/33%**；现代腿 GSPC<-4% 月 2004+ 债券 +0.16%/55%，但 **2022 后 −2.31%**——2022 股灾月债券月均亏 2.3%，对冲死了。**60/40 解剖**：对冲黄金期 60/40 月波动 9.3% × 双杀月 4.8% vs 失效期 **12.2% × 8.5%**（波动 +30%）；但失效期年化 +13.5% vs 黄金期 +6.4%——失效常伴高增长高通胀，股票腿自己涨。**体制极持续**：滚动 ρ 季度 AR1 **+0.92**；高通胀带当前 ρ +0.08 → 36 月后 +0.18（通胀把相关推向正），低通胀带 → −0.04——**通胀带预测未来相关**。**与 v108 闭环**：2022 通胀体制把「股灾对冲」从债券手里转到金手里（金新体制利率脱敏 ρ−0.18 × 股ρ+0.06 vs 债股 +0.52）；股债双杀月 → 金 12 月后 +3.7%/62% vs 其余月 +6.5%/66%（双杀月买金无效——v108 的危机对冲是「标普熊市带」n=15 +28.1%/100%，不是双杀月）。**大诚实否定**：ρ 对股票前瞻 Spearman +0.15，三带全正（ρ>+0.3 股 12 月后 +15.0%/77%）——**相关体制不是股市信号，是组合构造信号**：失效期不预示低回报，只预示高波动 + 双杀风险；长史腿为 Z.1 市值季度平滑代理，断代符号可信、水平偏保守。**当前画像**：滚动 36 月 ρ ${sbCur !== null ? (sbCur >= 0 ? "+" : "") + sbCur.toFixed(2) : ""}（${sbPct !== null ? sbPct.toFixed(0) + " 分位" : ""}）× 10Y ${sbY10 !== null ? sbY10.toFixed(2) + "%" : ""} × CPI 3.7%（中通胀偏上，把相关推向正的体制带）× 近 36 月双杀月 22%——对冲失效体制持续中（AR1 +0.92）：60/40 的债券腿现在只是低波动配重不是对冲，股灾对冲的活儿归金（v108 新体制）——盯 CPI 回 <2% 作为分散化复活的第一信号。`}
                      color={sbCur !== null && sbCur > 0.2 ? "#f87171" : sbCur !== null && sbCur < -0.2 ? "#5eead4" : "#fbbf24"}
                    />
        </GaugeSub>
        <GaugeSub title="中国债市"
        >
                    <GaugeCard
                      title="中国 10Y−2Y 曲线温度计（实体同步器）"
                      subtitle="美债定律的中国版"
                      values={ncVals.slice(-60)}
                      current={ncLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        ncPct === null
                          ? { label: "加载中", tone: "warn" }
                          : ncPct <= 0.2
                            ? { label: "极平·紧缩段", tone: "warn" }
                            : ncPct <= 0.4
                              ? { label: "偏平", tone: "warn" }
                              : ncPct <= 0.6
                                ? { label: "中带", tone: "ok" }
                                : ncPct <= 0.8
                                  ? { label: "偏陡·宽松段", tone: "ok" }
                                  : { label: "极陡·刺激段", tone: "ok" }
                      }
                      note={`v72 中国 10Y−2Y 曲线（日频 2002+ 6215 行→299 月，零新数据）：美债曲线定律（v2/v20 倒挂=衰退 9/10）的中国版检验，三连否定一肯定。**① 从未倒挂（结构性发现）**：299 个月零倒挂，全史最平仅 2017-05 的 0.05pp——央行直接管理短端，美式倒挂信号在中国体制上不存在；年代中枢 1.07→0.43 结构性走平（2012 后利率市场化+增长下台阶）。极平段（<0.3pp）年表：2013 钱荒 0.18、2017-18 去杠杆 0.05、2025 0.17——极平=流动性紧缩段而非衰退前瞻。**② 股市不定价曲线（诚实否定）**：水平分档非单调（极平 +5.4%/59% vs 偏平 −4.2%/44% vs 极陡 −4.2%/40%），且极平两半翻转（前半 −7.0%/34% → 后半 +5.1%/59%）、极陡两半翻转（−1.5% → +13.9%）——两端皆 era 锁定，美债曲线→美股的映射移植失败；四象限动量（牛陡/熊平/熊陡/走平）前瞻全在 ±2% 内无分辨。**③ 实体同步器（肯定项）**：曲线 vs 工业增加值同期 ρ=+0.51、领先 6 月 +0.64、领先 12 月 +0.65——中国曲线携带的真实信息在实体不在股市（注意水平趋势主导：曲线与工业增速同下台阶，是同步器不是择时器）；vs PPI 领先 12 月仅 +0.32 弱。**④ 独立国产轴**：vs 美国曲线 ρ+0.20、vs 中美利差（v31）−0.23、vs 信用利差（v48）+0.21 皆近正交。当前 ${ncLast !== null ? ncLast.toFixed(2) + "pp" : ""}（expanding ${ncPct !== null ? Math.round(ncPct * 100) + "% 分位" : ""}，3 月动量 ${ncMom3 !== null ? (ncMom3 >= 0 ? "+" : "") + ncMom3.toFixed(2) + "pp" : ""}）——2025-02 谷 0.17 修复至 2026-04 0.49 后再度走平；对照美曲线 ${ncUsY10 !== null && ncUsY2 !== null ? (ncUsY10 - ncUsY2 >= 0 ? "+" : "") + (ncUsY10 - ncUsY2).toFixed(2) + "pp" : ""}（刚出倒挂）、中美 10Y ${ncCnY10 !== null && ncUsY10 !== null ? (ncCnY10 - ncUsY10 >= 0 ? "+" : "") + (ncCnY10 - ncUsY10).toFixed(2) + "pp" : ""} 深倒挂（v31/v50 轴）、上证 12 月 ${ncSh12 !== null ? (ncSh12 >= 0 ? "+" : "") + (ncSh12 * 100).toFixed(1) + "%" : ""}——曲线极平而股市已跌 9% = 紧缩段后期的中国图景，盯 0.30pp 极平线（跌破=2025 式流动性挤压重演）与陡峭化启动（实体回暖确认，配合 v71 被动去库）。`}
                      color={ncPct !== null && ncPct <= 0.4 ? "#f87171" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国国债期货温度计（债市微观结构）"
                      values={tfArr.slice(-60)}
                      current={tfLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        tfLast === null || tf12 === null
                          ? { label: "加载中", tone: "warn" }
                          : tf12 < -0.02
                            ? { label: "债熊·流动性逆风", tone: "warn" }
                            : tf12 > 0.02 && oi12 !== null && oi12 < 0
                              ? { label: "减仓逼空·宽松先行", tone: "ok" }
                              : tf12 > 0.02
                                ? { label: "增仓债牛·资产荒", tone: "warn" }
                                : { label: "中带", tone: "ok" }
                      }
                      note={`v56 国债期货 T0（2017-01 起日频，新浪主连）：55 族债市维度只有现券收益率，期货补上价格动量（久期需求）× 持仓量（配置盘仓位）的微观结构。镜像验证：T 月涨幅 vs 10Y 月变化 ρ=−0.88。前瞻（诚实降格）：债牛（12 月 >+2%）后上证 12 月 +12.6%（n=48，半样本 +12.7%/+11.4% 一致）、债熊 −9.8%（n=7 太薄）——同期跷跷板 ρ=−0.34 而前瞻正号 = 债先涨的宽松 6-12 个月后才传导到股；但 2025-09/10 新鲜反例（债牛而上证 12 月 −5.0%）且可评窗口 2018+ 全在结构性债牛内，降格画像不进记分卡。持仓四象限才是真信号：减仓上行（逼空式新高）n=20 上证 12 月 +17.5% 且 20/20 月全正（但 19/20 集中在 2023-11→2025-07 同一宽松段）vs 增仓上行（资产荒配置盘追债）仅 +0.6%——债券涨的原因比涨本身重要。当前 T ${tfLast !== null ? tfLast.toFixed(2) : ""}（${tfPct !== null ? Math.round(tfPct * 100) + "%" : ""} 分位，全史新高）× 12 月 ${tf12 !== null ? (tf12 >= 0 ? "+" : "") + (tf12 * 100).toFixed(1) + "%" : ""} × 持仓 12 月 ${oi12 !== null ? (oi12 >= 0 ? "+" : "") + (oi12 * 100).toFixed(1) + "%" : ""}（0% 分位大撤离）= 贴着减仓逼空边界（12 月动量恰在 +2% 门槛上，未满门槛故状态判中带）：空头回补驱动的新高而非新增配置，历史上该象限上证 12 月 +17.5%；现券 10Y ${cn10L !== null ? cn10L.toFixed(2) + "%" : ""}，与 v31 中美利差、v33 银行间流动性、v41 股债相关同源互证。`}
                      color={tf12 !== null && (tf12 < -0.02 || (tf12 > 0.02 && oi12 !== null && oi12 >= 0)) ? "#fbbf24" : tf12 !== null && tf12 > 0.02 ? "#5eead4" : "#94a3b8"}
                    />
        </GaugeSub>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-fx"
        title="汇率与美元"
        truth="利率平价只在没有资本管制处成立；美元无动量、利差锚近零；弱美元是商品牛的伴生不是原因；人民币急升才是逆风"
      >
        <GaugeSub title="日元与套息"
        >
                    <GaugeCard
                      title="日元温度计（套息交易平仓计）"
                      subtitle="套息甜点带 · 急升日元 = 平仓买点"
                      values={jpFx.vals.slice(-60)}
                      current={jpLast}
                      fmt={(v) => v.toFixed(1)}
                      status={
                        jpLast === null
                          ? { label: "加载中", tone: "warn" }
                          : jp3 !== null && jp3 < -7
                            ? { label: "急升·平仓买点带", tone: "ok" }
                            : jp3 !== null && jp3 > 7
                              ? { label: "大贬·顺风带", tone: "warn" }
                              : jpSpread !== null && jpSpread > 1.5 && jpSpread <= 3
                                ? { label: "套息甜点带", tone: "ok" }
                                : { label: "漂移·平庸带", tone: "ok" }
                      }
                      note={`v79 日元（DEXJPUS 日频 1971+ 14575 行→671 月末 + JP_10Y 组美日 10Y 利差，零新数据）：全球最大套息货币 × 传统避险标签的双核检验。**主发现一（急升日元 = 平仓买点，两半同向）**：3 月急升 <−7%（套息平仓恐慌）→ 标普 12 月 **+16.1%/89%**（n=18，前半 +12.1%/80%、后半 +17.5%/100%）——买恐慌家族第 5 个成员（v36 VIX/v39 FX/v69 EPU/v77 通缩带），V 形两端强中间弱（漂移 ±3 仅 +11.2%）；⚠ 2008-01/03 两段是恐慌中继（后 12 月 −40%），10/12 段为底，2024-08 套息大平仓后 12 月 +16.1% 是最近正例。**主发现二（carry 甜点带非线性）**：美日利差 1.5–3pp 时 carry 实得中位 **+5.01%**（日元反而升值 −2.9%/63% 双赚）vs 利差 >3pp 仅 +0.80%（+2.5% 贬但幅度远小于利差）vs <1.5pp −3.23%——利差越宽 carry 越瘦（贬值已定价），UIP 非线性；两半 >3pp 方向一致（+3.9/57% → +1.1/64%）。**主发现三（era 断点）**：日元极强 <20% 分位 2013 前 −2.2%/45% 延续强 vs **2013+ +10.9%/100% 贬**（安倍体制把极强锁成回归贬，体制内均值回归 n=30 但一次性浪潮，叙事级）。**诚实否定（避险标签月频证伪）**：日元 3 月动量 vs VIX 同期 ρ−0.12/领先 −0.03（不是恐慌计）、vs 金价 **ρ−0.38 反号**（避险双簧否定，金涨日元贬）、vs 标普同期 +0.09 同号（避险镜像否定）——「避险货币」只在事件采样成立，月频上日元与风险资产同向漂移；利差 vs FEDFUNDS ρ+0.60（carry 全由联储侧驱动，BOJ 1998 后钉零）。当前 ${jpLast !== null ? jpLast.toFixed(1) : ""}（expanding ${jpPct !== null ? Math.round(jpPct * 100) + "% 分位" : ""}，3 月 ${jp3 !== null ? (jp3 >= 0 ? "+" : "") + jp3.toFixed(1) + "%" : ""}）× 利差 ${jpSpread !== null ? (jpSpread >= 0 ? "+" : "") + jpSpread.toFixed(2) + "pp" : ""} **甜点带内**（历史 carry 实得 +5.01%）——套息仍在营业、无平仓警报（|3 月|<7%）：盯 3 月急升破 −7%（平仓买点触发器，2024-08 前例）与利差走阔破 3pp（carry 转瘦、贬值定价加深）。`}
                      color={jp3 !== null && jp3 < -7 ? "#34d399" : jpSpread !== null && jpSpread > 1.5 && jpSpread <= 3 ? "#60a5fa" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="日元套息风暴计"
                      subtitle="日元 56 年 3 月动量 × 美元篮子"
                      values={fxJ3Series.slice(-120)}
                      current={fxJ3}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(1) + "%"}
                      status={
                        fxJ3 === null
                          ? { label: "加载中", tone: "warn" }
                          : fxJ3 <= -7
                            ? { label: "套息风暴窗（恐慌买点）", tone: "ok" }
                            : fxJ3 < 0
                              ? { label: "日元温和升", tone: "ok" }
                              : fxJ3 <= 7
                                ? { label: "日元温和贬", tone: "ok" }
                                : { label: "日元急贬带", tone: "warn" }
                      }
                      note={`v96 美元汇率族（DEXJPUS×GBPUSD 1971-01+ 56 年 671 月 × DEXUSEU 1999+ × BROAD_DOLLAR 2006+ 校验，零新数据）：美元本体美侧首次直检（v91 只做中美联动 A 股侧）——美元荒-美元潮汐通道 vs 日元套息开关两假说对撞。**主发现一（套息平仓风暴=买点，引擎级）**：日元 3 月急升（¥/$ 跌 ≤−7% 套息平仓风暴，n=18）→ 此后标普 12 月 **+16.1%/89%** vs 基线 +11.9%/85%——风暴是恐慌已发生的信号不是前瞻毒（1998 LTCM、2008、2024-08 三场风暴后全修复），半样本前后一致（前半 +12.1%/80%、后半 +17.5%/100%）；2024-07 现场验证（此后 12 月标普 +14.8%）；12 月窗日元大升 ≤−15%（n=7）+15.5%/86% 同向。**主发现二（大诚实否定：美元动量不择时股市）**：美元急弱带（三腿篮子 12 月 ≤−4%）标普 +6.4%/71% vs 中间带 +14.3%/89% 表面差 8pp，但半样本翻号（急弱前半 +5.0%/66% vs 后半 +18.2%/82%）——2008 弱美元=衰退镜像、2019 弱美元=宽松顺风，体制混杂判读级不稳定；美元动量前瞻通胀同样近零（急弱带此后 CPI +3.9% vs 急强带 +3.1%，仅 +0.8pp，同期 ρ+0.01——「弱美元输入通胀」56 年只剩微弱痕迹）。**主发现三（世纪画像）**：日元 ¥358（1971 固定 360 尾巴）→ 五大时代——美元危机 358→199、沃尔克美元牛 202→248、Plaza 超升 255→102（振幅 209%）、危机避险顶 ¥76（2012-01 史低）、安倍贬值时代 76→160（+113%）；年代中枢 289→217→119→112→105→**143（2020s 跳回贬值平台）**；英镑 $2.25→$1.31 单边世纪斜坡（−42%，无一代回升前代中枢）。**机制**：日元避险体制 2015 后死亡（日元升 vs 次月标普 ρ+0.19→−0.01，套息交易主导定价）；等权三腿篮子 vs 官方宽美元指数 ρ+0.86（代理有效）；美元篮子 vs 10Y 名义同期 ρ+0.07（「强美元=高美债利率」月度层面证伪）。**当前画像**：日元 ¥${fxJpy.length ? fxJpy[fxJpy.length - 1].toFixed(1) : ""} × 3 月 ${fxJ3 !== null ? (fxJ3 >= 0 ? "+" : "") + fxJ3.toFixed(1) + "%" : ""} × 12 月 ${fxJ12 !== null ? (fxJ12 >= 0 ? "+" : "") + fxJ12.toFixed(1) + "%" : ""}——安倍时代高位区、无风暴；英镑 $${fxG.vals.length ? fxG.vals[fxG.vals.length - 1].toFixed(2) : ""} × 12 月 ${fxG12 !== null ? (fxG12 >= 0 ? "+" : "") + fxG12.toFixed(1) + "%" : ""} 世纪斜坡延伸——盯 3 月 ¥/$ 跌破 −7%（套息风暴窗=恐慌买点 +16.1%/89% 区）与避险体制复活（日元升与美股滚动相关转负为正）。`}
                      color={fxJ3 !== null && fxJ3 <= -7 ? "#34d399" : fxJ3 !== null && fxJ3 > 7 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="美元周期"
        >
                    <GaugeCard
                      title="美元周期计（56 年）"
                      values={dlDxy}
                      current={dlDxy12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        dlDxy12 === null
                          ? { label: "加载中", tone: "warn" }
                          : dlDxy12 < -8
                            ? { label: "美元急跌带", tone: "danger" }
                            : dlDxy12 > 8
                              ? { label: "美元急涨带", tone: "warn" }
                              : { label: "稳态带", tone: "ok" }
                      }
                      note={`v106 美元周期族（H.10 双边 56 年：DEXJPUS 1971+ / DEXUSUK 1971+ / DEXCHUS 1981+ 45 年 + 广义贸易加权美元 DTWEXBGS 2006+——零新数据纯库内深矿，v105 十四商品全是美元计价，美元是缺的那根轴）：**时代结构（双边压力指数 = 日元 + 英镑逆 等权）**：Volcker 超级美元 1979-85 **+67%** → 广场协议崩 1985-87 **−39%** → 90 年代平台 → 强势美元 1995-2002 +18% → 弱美元时代 2002-11 −19% → QE 修复 2011-16 +35% → 现代 1.00-1.29 大箱体；广义美元四周期：2008 危机 +21%、2014-15 +15%、2022 +11%、当前 122.7 距峰 −5.1%。**主发现一（金美元镜像神话死亡）**：ρ(美元 12 月, 金 12 月后) 长史 406 月仅 **+0.05**——强美元带金反而 **+9.5%/86%**（现代广义口径 +13.8%/84%），两端急动带金都涨（弱带 +9.8%/83%）、稳带最弱 +2.7%——美元急动=危机尾部=金涨，与方向无关；2022+ 更是纪录美元与纪录金共存（>80 分位带金 +28.6%/100%，但 39/43 月落在 2022-25 单一 regime，非独立证据——恰是 v103 央行购金转向的镜像）。**主发现二（商品负传导真实）**：压力指数 vs 十四商品等权前瞻 ρ **−0.12**：美元弱 <-8% → 商品 **+14.0%/76%** vs 强带 +1.7%/54%——弱美元带=商品超级周期伴生（2003、2009-10）。**主发现三（A 股 0/17 死刑带）**：广义美元弱 <-8%（n=17，五段：2008-10→2008-05 / 2009-11→2010-03 / 2011-05→08 / 2018-01 / 2021-04→05）→ 上证 12 月后 **−20.2%/0%**（五段 −42.5%/−6.2%/−19.8%/−25.7%/−11.7% 全负）——美元急跌不是「宽松牛市」而是危机下半场，A 股从不缺席；美元强带上证仅 −2.1%/44% 但 2008-10 段 +38.8%（危机顶后均值回升）。ρ(美元 12 月, 中国外储 12 月) **−0.22**——美元强=中国外储承压（v103 资本回流美国第三证）。**主发现四（标普与美元同向悖论）**：强带 **+13.6%/87%** ≥ 稳带 +13.0%/82% > 弱带 +4.7%/73%——「弱美元利好美股」folk 死亡：强美元=美国相对跑赢（资本回流推股）。**大诚实否定**：(1) 利差锚死亡——美德利差 12 月增量 → 美元 ρ 同步仅 +0.08、领先 6 月 +0.01（n=657），carry 教科书 56 年近乎零；(2) 美元无动量——强带后自身 12 月 +0.7%/53% 无延续，弱带后 +7.4%/82% 是极端均值回归（2008/2011/2018/2022 全是危机反转）；(3) 水平分位高分位金信号是单一 regime 伪独立。**当前画像（2026-11）**：广义美元 ${dlDxy.length ? dlDxy[dlDxy.length - 1].toFixed(1) : ""} × 12 月 ${dlDxy12 !== null ? (dlDxy12 >= 0 ? "+" : "") + dlDxy12.toFixed(1) + "%" : ""} × 日元 ${dlJpy.length ? dlJpy[dlJpy.length - 1].toFixed(0) : ""}（12 月 ${dlJpy12 !== null ? (dlJpy12 >= 0 ? "+" : "") + dlJpy12.toFixed(1) + "%" : ""}）× 金 12 月 ${dlGold12 !== null ? (dlGold12 >= 0 ? "+" : "") + dlGold12.toFixed(0) + "%" : ""}——强美元平顶 × 金同涨 × 人民币 H10 6.67（12 月 −5.7% 逆美元升值）：镜像神话死亡后的新体制。`}
                      color={dlDxy12 !== null && dlDxy12 < -8 ? "#f87171" : dlDxy12 !== null && dlDxy12 > 8 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="人民币与外储"
        >
                    <GaugeCard
                      title="人民币汇率传导（弱币买点 / 急升逆风）"
                      values={fxArr.slice(-60)}
                      current={fxLast}
                      fmt={(v) => v.toFixed(2)}
                      status={
                        fxLast === null
                          ? { label: "加载中", tone: "warn" }
                          : fxPct !== null && fxPct > 0.8
                            ? { label: "极弱分位·弱币买点", tone: "ok" }
                            : (fx12 !== null && fx12 < -2) || (fx3 !== null && fx3 < -2)
                              ? { label: "急升逆风", tone: "warn" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v39 人民币→A 股传导（1994+）：民间「贬值=坏」不成立——3 月急贬后上证 12 月中位 +3.0%（贬值利好出口+政策松）；反向才是风险：3 月急升 → −3.5%、特有升值（剔除美元解释）<20% 分位 → −5.5%（主动升值=紧缩，两半 −31.5%/−5.4% 同号但 2008 主导前半）；弱币极弱分位（>80%）是买点 +9.6%（n=68，全在 2012+ episode 聚集、体制前无样本）。当前 USDCNY ${fxLast !== null ? fxLast.toFixed(2) : ""}、12 月 ${fx12 !== null ? (fx12 >= 0 ? "+" : "") + fx12.toFixed(1) + "%" : ""}（正=贬值）、3 月 ${fx3 !== null ? (fx3 >= 0 ? "+" : "") + fx3.toFixed(1) + "%" : ""}、水平 ${fxPct !== null ? Math.round(fxPct * 100) + "%" : ""} 分位、特有成分 ${fxIdio !== null ? (fxIdio >= 0 ? "+" : "") + fxIdio.toFixed(1) + "pp" : ""}——正处急升逆风形态（与 v37 强势段/VIX 买恐慌区多空并存）。`}
                      color={fxPct !== null && fxPct > 0.8 ? "#5eead4" : (fx12 !== null && fx12 < -2) || (fx3 !== null && fx3 < -2) ? "#fbbf24" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="人民币中间价压力（市场价 − 中间价）"
                      values={fxpArr.slice(-60)}
                      current={fxpLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "pp"}
                      status={
                        fxpLast === null
                          ? { label: "加载中", tone: "warn" }
                          : fxpPct !== null && fxpPct > 0.8
                            ? { label: "裂口极宽·贬值压力", tone: "warn" }
                            : fxpPct !== null && fxpPct < 0.2
                              ? { label: "倒挂·升值压力", tone: "ok" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v50 中间价压力（市场价=中行牌价买卖中间，2010+）：正裂口=市场弱于中间价（贬值压力、逆周期因子托着）；倒挂=市场强于中间价（升值压力、央行压中间价护出口）。体制：2013 深倒挂 −0.78（升值压力时代）→ 2015 汇改 +0.95 → 2023-24 最宽 +1.15（逆周期因子强托）→ 2026 深倒挂。诚实否定：前瞻信号时代翻转——宽裂口 2015-01/02 后 12 月 −14.7%/−18.8%（资本外流螺旋）vs 2023-24 最宽裂口后 +8.6%~+21.6%（政策底反转），半样本前半 −14.7%/后半 +9.7% 翻转，不进记分卡。机制：裂口 vs USDCNY 12 月变化 ρ=+0.44（贬得越快托得越紧）。当前月均 ${fxpLast !== null ? (fxpLast >= 0 ? "+" : "") + fxpLast.toFixed(2) + "pp" : ""} = ${fxpPct !== null ? Math.round(fxpPct * 100) + "%" : ""} 分位——深倒挂，2013 以来最强升值压力：市场推着人民币走强而央行压着中间价，与 v47 IF 深贴水（内资对冲悲观）形成内外分歧画像。`}
                      color={fxpPct !== null && fxpPct > 0.8 ? "#fbbf24" : fxpPct !== null && fxpPct < 0.2 ? "#5eead4" : "#94a3b8"}
                    />
                    <GaugeCard
                      title="中国外汇储备长波计"
                      values={rxFx}
                      current={rxFx12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        rxFx12 === null
                          ? { label: "加载中", tone: "warn" }
                          : rxFx12 < -10
                            ? { label: "失血警戒带", tone: "danger" }
                            : rxFx12 > 30
                              ? { label: "景气热流带", tone: "warn" }
                              : rxFx12 > 5
                                ? { label: "温和流入带", tone: "warn" }
                                : { label: "稳态带", tone: "ok" }
                      }
                      note={`v103 外储长波族（CN_FX_RESERVES 1978-12+ 48 年 421 月亿美元——库内最深中国序列 × CN_GOLD_RESERVES 同跨度 × IMF_GOLD 1992+ × USDCNY 中间价 1994+ × 基础货币，零新数据）：外储是新兴市场资产负债表的命门（1997 亚洲危机死亡机制：外储耗尽→货币崩），48 年中国活体。**体制四时代**：稀缺 1978-94（2→319 亿，1980 年甚至 **−13 亿**转负）→ 大积累 1994-2013（351→39932 亿，+26.8%/y × 20 年）→ 保卫战 2014-16（−25% 万亿防御）→ 稳态+购金 2017-（+1.3%/y）。**金储世纪转向**：1978 1280 万盎司 → 2000 **1267（22 年纹丝不动）** → 2015 5666 → 当前 7830（**6 倍世纪线**，三波：2015-16 +75% / 2018-19 +6% / 2022-26 +25%）；金价计份额 2000 年 2.1% → 当前 **9.4%**——从美债到黄金的储备哲学切换。**主发现一（外储→汇率传导律，活着的 IMF 机制）**：外储 12 月变化带 → 人民币 12 月：暴增 >+30% → **92% 升值** / 温和流入 22% 贬值概率 / 稳态 52% / 流出 <-10% → **+4.7% 贬值、77% 概率**——外储失血是贬值前兆（2015-16 三杀实验：外储 −25% × 上证 −27% × 人民币 +13.5%）。**主发现二（失血带是 A 股反向买点）**：流出 <-10% → 上证 12 月 **+7.3%/79%**（n=14，中国版恐慌底：2016 初/2008 末/2020）；暴增带也偏正 +6.1%/56%——**V 型非单调**：温和流入反而最弱（−1.2%）——热钱不是牛市燃料，2005-07 展示柜（外储 +52% × 上证 +451%）是时代孤本。**大诚实否定**：(1) IMF 覆盖度（外储/基础货币）死亡——高覆盖 >73% → 人民币反而 −1.8% 升值（管制汇率下 adequacy 无前瞻力）；(2) 外储增速 vs 贸易顺差 ρ **−0.56**（不是镜子！顺差高企的 2015-16 恰逢外储大降——资本账户主导制，外储变化反映的是资本流动不是贸易）；(3) 外储水平分位带 +3.8% vs +0.6% 近零差（水平零信号第七例，弱单调性存疑）。**当前画像**：外储 ${rxFx.length ? (rxFx[rxFx.length - 1] / 1e4).toFixed(2) + " 万亿" : ""} × 12 月 ${rxFx12 !== null ? (rxFx12 >= 0 ? "+" : "") + rxFx12.toFixed(1) + "%" : ""}（稳态带）× 金储份额 ${rxGoldShare !== null ? rxGoldShare.toFixed(1) + "%" : ""} × 覆盖度 ${rxCover !== null ? rxCover.toFixed(0) + "%" : ""} × 中间价 ${rxCny.length ? rxCny[rxCny.length - 1].toFixed(2) : ""}（12 月 ${rxCny12 !== null ? (rxCny12 >= 0 ? "+" : "") + rxCny12.toFixed(1) + "%" : ""} ${rxCny12 !== null && rxCny12 > 0 ? "贬值中" : "升值中"}）——盯外储 12 月增速破 −10%（贬值前兆 + A 股反向买点双触发器）。`}
                      color={rxFx12 !== null && rxFx12 < -10 ? "#f87171" : rxFx12 !== null && (rxFx12 > 5 || rxFx12 < -5) ? "#fbbf24" : "#5eead4"}
                    />
                    <GaugeCard
                      title="中美 10 年期国债利差"
                      values={spreadSeries}
                      current={spreadLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}pp`}
                      status={
                        spreadLast === null
                          ? { label: "加载中", tone: "warn" }
                          : spreadLast > 2
                            ? { label: "极值正利差·人民币承压体制", tone: "warn" }
                            : spreadLast > 0
                              ? { label: "正利差", tone: "ok" }
                              : { label: "倒挂（中债高于美债）", tone: "warn" }
                      }
                      note={`v31：当前 ${spreadLast !== null ? spreadLast.toFixed(2) + "pp" : ""} = 2002 年以来 99% 分位极值。诚实否定——利差动量对人民币几乎无传导（3 月变化 vs USDCNY 3 月变化 Spearman 仅 +0.16，利率平价在中国失效：结汇盘/中间价管理主导）。但极值正利差（>2pp）体制本身值得盯：该体制下人民币 12 月中位 −3.2% vs 中间区间 −0.0%（n=24，高度聚集 2024-25 属体制样本非独立观测）；同期上证 +12.4%（宽松伴生牛市）。`}
                      color={spreadLast !== null && spreadLast > 2 ? "#fbbf24" : spreadLast !== null && spreadLast < 0 ? "#f87171" : "#94a3b8"}
                    />
        </GaugeSub>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-cmd"
        title="商品"
        truth="同步放大的温度计 + 极端状态反向信号器；商品是均值回归机器、金是唯一例外；风险调整后不配做核心仓位，只配做信号源"
      >
        <GaugeSub title="世纪与超级周期"
        >
                    <GaugeCard
                      title="商品世纪计（14 商品 35 年）"
                      values={cmCu}
                      current={cmCu12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        cmCu12 === null
                          ? { label: "加载中", tone: "warn" }
                          : cmCu12 < -30
                            ? { label: "商品崩带", tone: "danger" }
                            : cmCu12 > 30
                              ? { label: "商品过热带", tone: "warn" }
                              : { label: "中性带", tone: "ok" }
                      }
                      note={`v105 大宗商品世纪族（IMF PCPS 全球价月度镜像 14 商品 **统一 1992-2026 同窗 35 年**：金/铜/铝/镍/锌/铁矿石 + 油/欧气/煤 + 小麦/玉米/大豆/糖/棉花，12 新腿 + 库内金铜；中国腿螺纹钢/沪铜）：商品是「不生息的实体赌注」。**世纪实际回报榜（CPI 平减）**：金 **+4.6%/y** > 欧气 +4.4% > 铁矿 +3.1% > 铜 +3.0% > 油 +2.6% > 煤 +1.4% > 锌 +1.0% > 铝 +0.4% ≈ 0（豆/镍/玉/糖）> 棉 −1.2% > 麦 **−1.5%/y**——世纪累计金 +1057% vs 小麦 +45%；等权名义 +4.5%/y、实际仅 **+1.9%/y** vs 同窗标普 +8.7%/y——商品篮子跑输股指一半，农产品实际归零。超级周期：2002-07 **+22.8%/y**（赢家镍）→ 2012-17 −8.6%/y → 2017-22 +13.2%（欧气）→ 2022-26 +1.1% 平。**中美镜像传导**：等权 12 月 vs 中国 PPI 同步 ρ **+0.78**（lag6 +0.68）vs 美核心 CPI lag0 仅 +0.10（lag12 +0.40）——中国是商品国（同步强传导）、美国是服务国（钝感）→ **商品带→股指前瞻中美符号相反**：商品崩 <-30% → 标普 **+25.3%/100%**（n=11，需求恐慌买点）vs 上证 **−3.8%/27%**（通缩需求崩）；商品热 >+40% → 标普 +4.3%/58%、上证 −3.4%/42%（成本毒）。**中国需求腿（螺纹钢毒带）**：螺纹热 >+25% → 上证 **−9.6%/22%**（超额 −11.7pp）；钢厂利润热 >+25% → **−12.1%/24%**（n=29 最强空）；利润崩反而 +5.1%/67%——钢价/利润过热=政策紧缩前兆。**联动结构**：金 vs 工业品全样本 ρ +0.16，2008 危机 +0.72（QE 同涨）、2020 **−0.55**（真避险切换）；平均两两相关 0.27→0.38→0.45 逐代抬升——金融化让商品越来越一篮子。**大诚实否定**：商品 12 月热 >+40% → 自身前瞻 **−1.7%/49%**、崩 <-30% → +8.9%/60%——**商品是均值回归不是动量**（与股票恐慌律同构）；金实际 +4.57%/y vs 等权实际 +1.86%/y——35 年真对冲只有金。**当前画像（2026-09）**：等权 12 月 **+34.0%**（过热带边缘）：铜 ${cmCu12 !== null ? (cmCu12 >= 0 ? "+" : "") + cmCu12.toFixed(0) + "%" : ""}（距峰 +0% 创新高）× 油 ${cmOil12 !== null ? (cmOil12 >= 0 ? "+" : "") + cmOil12.toFixed(0) + "%" : ""} × 金 ${cmGold12 !== null ? (cmGold12 >= 0 ? "+" : "") + cmGold12.toFixed(0) + "%" : ""}（距 2026 峰 −18%）× 麦 ${cmWheat12 !== null ? (cmWheat12 >= 0 ? "+" : "") + cmWheat12.toFixed(0) + "%" : ""} × 铁矿 ${cmIron12 !== null ? (cmIron12 >= 0 ? "+" : "") + cmIron12.toFixed(0) + "%" : ""}（−54% 深坑）× 中国 PPI +5.7%（已传导）× 美核心 CPI +2.6%（仍钝感）——商品热+中国 PPI 起但螺纹未过热：成本毒未到上证毒带阈值。`}
                      color={cmCu12 !== null && (cmCu12 < -30 || cmCu12 > 40) ? (cmCu12 < -30 ? "#f87171" : "#fbbf24") : "#5eead4"}
                    />
                    <GaugeCard
                      title="商品超级周期计（相位钟）"
                      values={scMini}
                      current={scDev}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        scDev === null
                          ? { label: "加载中", tone: "warn" }
                          : scDev < -25
                            ? { label: "深坑带", tone: "danger" }
                            : scDev < -8
                              ? { label: "冷带（价值区）", tone: "ok" }
                              : scDev <= 8
                                ? { label: "中性带（下跌中继）", tone: "warn" }
                                : scDev <= 25
                                  ? { label: "热带（持有区）", tone: "ok" }
                                  : { label: "过热带", tone: "warn" }
                      }
                      note={`v107 商品超级周期解剖族（v105 十四商品面板当单一资产类别拆解，零新数据；卡面相位 = 铜/油/金/麦/铁矿五腿迷你等权偏离 60 月均线）：**周期编年（名义等权 1992=1.00 → 今 4.61）**：2001-10→2008-07 **81 个月 +293%**（真超级周期，含 2008-11 V 型与 2011 双顶）→ 2011-04→2016-01 **57 个月 −58%** 大熊 → 2020-04→2022-08 压缩版 28 个月 +200% → 2024-02 起当前上弦 27 个月 +34%——形态：超级周期约 7 年上涨 + 5 年下跌，疫情周期压缩到 2 年。**相位钟（偏离 60 月均线分带 → 等权前瞻，非单调）**：深坑 <-25% 12 月后 +8.5%/68%、**36 月后 +20.0%/96%**（n=25——超级周期的肉在 3 年窗）；冷带 36 月后 +5.8%/79%；热带 +8~25% 12 月后 **+21.0%/57%**（相位有动量）；过热带 12 月后 +13.9%/64%；**最差是中性带 ±8%：12 月后 −5.3%/35%**——价格贴均线不是安全区是下跌中继。相位≠冲量：偏离度（相位）12 月窗有延续性、12 月涨幅（冲量）均值回归（v105 热 >+40% → −1.7%）——两者合成：深坑冷带买（3 年窗）、热带可持有、警惕「中性」。**板块轮动钟**：2002-07 金属领涨 +6.0%/y（农产品 −5.9%）→ 2011-16 熊市农产品防御 +5.9% → 2020-22 能源 **+32.2%** → 2023-26 金属再领涨 +19.7%；**当前 12 月能源 +27.2% 反超金属 −17.5%**——周期晚期能源接力形态。**个体解剖（实际价 30 年分位）**：铜 **99**（30 年最贵）> 金 97 > 欧气 96 > 煤 81 > 油 75 ≈ 铝 75 > 铁矿 59 … 深价值端棉花 21、糖 34、镍 37；**金是唯一有 12 月动量持续性的商品（AR1 +0.38）**，其余 13 个全部 ≈0 或负（均值回归机器）；欧气是赌场（年波动 94.8%、65 个暴涨月 vs 69 个崩月）。**油铜识别器（Hamilton 反转）**：油涨铜跌（教科书供给冲击）→ 标普 **+12.0%/92% 不毒**；四态全正，最弱是油铜双涨（过热晚期）+6.8%/76%——**对美股而言商品过热比供给冲击更毒**（与 v105 商品热毒带一致）；油/铜比高低分位无分辨力（+10.3% vs +18.6%）。**铜博士重定性**：铜 12 月 vs 美国 CLI 同步 ρ **+0.59**、领先 6 月 +0.30，但 vs 工业生产无领先（lag+6 −0.09）、对中国 CLI 领先 6 月 +0.36——铜不是先行指标，是「与先行指标同步的温度计」。**当前深读（2026-09 面板）**：相位 ${scDev !== null ? (scDev >= 0 ? "+" : "") + scDev.toFixed(1) + "%" : ""}（${scPct !== null ? "历史第 " + scPct.toFixed(0) + " 分位" : ""}）× 距 2019 谷 77 个月（谷后等权 +136%）× 油/铜比 12 分位（铜极贵）× 油铜双涨：油 ${cmOil12 !== null ? (cmOil12 >= 0 ? "+" : "") + cmOil12.toFixed(0) + "%" : ""} × 铜 ${cmCu12 !== null ? (cmCu12 >= 0 ? "+" : "") + cmCu12.toFixed(0) + "%" : ""}（四态中最弱前瞻 +6.8%/76%）× 实际等权 35 年仅 +1.9%/y——**形态像 2006-07：超级周期晚期（铜实际价新高、能源开始接力、油铜双涨过热态）**。`}
                      color={scDev !== null ? (scDev < -25 ? "#f87171" : scDev <= 8 && scDev >= -8 ? "#fbbf24" : scDev > 25 ? "#fbbf24" : "#5eead4") : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="波动结构与比值"
        >
                    <GaugeCard
                      title="商品波动率结构计"
                      values={vlWhVol}
                      current={vlWhV}
                      fmt={(v) => `${v.toFixed(0)}%`}
                      status={
                        vlWhV === null
                          ? { label: "加载中", tone: "warn" }
                          : vlWhP !== null && vlWhP > 80
                            ? { label: "农产品波动毒带", tone: "danger" }
                            : (vlCuP !== null && vlCuP > 80) || (vlOilP !== null && vlOilP > 80)
                              ? { label: "工业品波动买点带", tone: "ok" }
                              : { label: "常态波动带", tone: "ok" }
                      }
                      note={`v109 商品波动率结构族（v105-v108 拆完商品价格结构，本族拆第二维波动率；零新数据；卡面 = 小麦 12 月滚动年化波动）：**波动世纪榜（分年代中位年化波动）**：欧气 15%→22%→22%→**68%**（2020s 爆炸）、煤 12→21→19→30%、铁矿 5→23→32→27%、等权 7→12→9→**14%**；**等权波动聚集 AR1(12) +0.55 vs 标普 +0.32——商品的波动比股市更可预测**（高波动月后面还是高波动月，能源贡献主导）。**波动冲击前瞻的分裂人格（>80 分位高波动带 → 自身 12 月后）**：**小麦 −19.3%/11% vs 低波动带 +12.4%/73%**（农产品波动冲击 = 毒——供给冲击进行时，价格冲顶后崩）；同带里油 +5.6%/56%、铜 +4.1%/61%、金 +5.9%/68%、等权 +5.9%/57% vs 低波动 −4.6%/43%——**工业品/油高波动 = 需求恐慌 V 型买点**。同指标反着用：农产品恐慌要跑、工业品恐慌要接。**波动传染 ≠ 价格传染**：平均两两波动相关 1993-02 +0.00 → 2003-12 +0.34 → 2013-26 +0.23（没持续），而价格相关单调升 0.27→0.38→0.45——金融化让价格一篮子化、波动各吵各的；油波动 → 铜波动 ρ+0.24 弱传染。**欧气赌场解剖**：季节性全场最强（8 月 +4.8%/月、2 月 −2.6%；波动 1 月 59% 冬春高）；**暴涨 >+80% → 12 月后 −17.6%/43%（n=37）、崩 <-40% → +23.4%/79%（n=43）——赌场里唯一稳的规则是强均值回归**：暴涨做空、崩了买。**风险调整世纪榜（实际回报/波动，夏普式）**：金 **0.36**（第二名铜 0.15 的 2.4 倍）、铁矿 0.11、欧气 0.10、油 0.09、6 个商品 ≤0；等权 ≈0.0x vs 标普 0.54——**商品整体风险调整后不配做核心仓位：只配做信号源 + 金的单独配置**。**诚实否定**：等权波动五分位前瞻驼形非单调（Q1 低 −4.6%/43% 最差、Q3 +11.1%/70% 最高、Q5 高 +5.9%/57%），ρ+0.05——「低波动 = 自满顶」只有 Q1 端弱支持，波动水平本身不是择时器，**分板块看才有信号**（B 节分裂人格）。**当前画像（2026-10 面板）**：铜 12 月波动 ${vlCuV !== null ? vlCuV.toFixed(0) + "%" : ""}（${vlCuP !== null ? vlCuP.toFixed(0) + " 分位" : ""}）× 麦 ${vlWhV !== null ? vlWhV.toFixed(0) + "%" : ""}（${vlWhP !== null ? vlWhP.toFixed(0) + " 分位" : ""}）× 油 ${vlOilV !== null ? vlOilV.toFixed(0) + "%" : ""}（${vlOilP !== null ? vlOilP.toFixed(0) + " 分位" : ""}）——农产品波动常态（毒带未触发）；油/欧气波动若进 80 分位上方即触发「工业品买点带」（v107 能源板块 92 分位互证，与油高波动前瞻 +5.6%/56% 一致）。`}
                      color={vlWhP !== null && vlWhP > 80 ? "#f87171" : "#5eead4"}
                    />
                    <GaugeCard
                      title="金银比（避险 vs 工业的相对定价）"
                      values={gsrArr.slice(-60)}
                      current={gsrLast}
                      fmt={(v) => v.toFixed(1)}
                      status={
                        gsrLast === null
                          ? { label: "加载中", tone: "warn" }
                          : gsrPct !== null && gsrPct > 0.8
                            ? { label: "高分位·避险主导", tone: "warn" }
                            : gsrPct !== null && gsrPct < 0.2
                              ? { label: "低分位·银强（工业/投机热）", tone: "warn" }
                              : { label: "中带", tone: "ok" }
                      }
                      note={`v52 金银比（COMEX 金/银，2016-11+）：金=纯避险+货币，银=半避险半工业——比值走阔=避险主导、工业弱；收窄=工业过热或投机逼仓。机制（最强工业反向同步器）：GSR 12 月变化 vs 铜 ρ=−0.66、vs 标普 −0.51、vs BDI −0.44（工业熄火时金相对银跑赢）。诚实否定：高分位后银 12 月 +62.5% 看似强劲，但 n=13 集中 2025-04/05 单一事件（GSR 100 峰=银逼空前夜），可评窗口全在贵金属牛内——降格画像不进记分卡。体制：2017 低 74 → 2020-04 COVID 峰 112 → 2021 重开 72 → 2026-01 银逼空 GSR 崩至 52.5（银 116.55）→ 银崩 −64% 至 41.6、金距峰 5446 也 −35%，GSR 重新走阔至 ${gsrLast !== null ? gsrLast.toFixed(1) : ""}（${gsrPct !== null ? Math.round(gsrPct * 100) + "%" : ""} 分位、近 3 月 +17.5% 急走阔）——投机泡沫通缩 + 工业读数走弱的合成信号，与铜金比（v38）互证。`}
                      color={gsrPct !== null && (gsrPct > 0.8 || gsrPct < 0.2) ? "#fbbf24" : "#94a3b8"}
                    />
        </GaugeSub>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-gold"
        title="黄金"
        truth="三重锚切换：2022 后央行买盘主导趋势、短期仍随实际利率；金对冲的是股灾不是股；负实际利率不是 boom 的条件"
      >
        <GaugeSub title="三重锚"
        >
                    <GaugeCard
                      title="黄金三重锚计（动量 × 实际利率 × 体制）"
                      values={gmGold}
                      current={gmGold12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        gmGold12 === null
                          ? { label: "加载中", tone: "warn" }
                          : gmGold12 < -20
                            ? { label: "弱动量死亡带", tone: "danger" }
                            : gmGold12 > 20
                              ? { label: "强动量带", tone: "ok" }
                              : { label: "盘整带", tone: "warn" }
                      }
                      note={`v108 金的三重锚族（v106 杀了美元锚 ρ+0.05、v107 发现金是 14 商品唯一动量商品 AR1+0.38——本族验剩下两根锚 + 体制切换；零新数据）：**动量锚（带层 vs 规则层）**：金强动量 >+20% → 12 月后 **+11.6%/77%**、36 月后 +20.8%/76%（延续）；弱动量 <-20% → 12 月后 **−5.7%/29%**、36 月后 −4.2%/0%（n=7 死亡带——金的熊是长阴跌不是 V 型）；但 **10 月均线择时规则在金上无效（−0.1pp）**而在油 +3.1pp、铜 +3.1pp、十四商品等权 **+3.6pp**（在场仅 54%）——规则超额来自崩盘规避，油/铜/等权崩得深所以躲得起，金回撤浅恢复快不吃这套：**商品用均线、金用年度动量带**。**实际利率锚断代史（滚动 60 月 ρ(金 12 月, 实际利率 12 月增量)）**：1992-2002 −0.12（70% 月负）→ 2003-11 −0.00（52%）→ **2012-21 −0.67（97% 月负，教科书时代）** → **2022+ +0.15（0% 月负——锚彻底翻转）**；市场实际利率口径（10Y−盈亏平衡 2003+）全窗 ρ−0.40；水平带非单调：**正 0~2% 温和区金最强 +15.1%/75%** vs 高 >2% +3.1%/60%、负 <0% +2.3%/58%——「负实际利率=金 boom」folk 死亡（1970s 是例外不是规律）。**危机对冲铁证**：标普熊市带 12 月 <-15%（n=15）→ 金 12 月后 **+28.1%/100%**；牛市带 +7.9%/65%；股 ρ 中位 −0.05——金不是股的对冲是**股灾的对冲**。**金银比（沪金/沪银 2012+）**：比值高位 >80 分位 → 沪银 12 月后 **+34.0%/100%**（n=35）；低位 <20 分位 → −20.2%/0%——白银是高贝塔金 + 比值强均值回归。**体制切换（2022 分界）**：旧体制 波动 12% × AR1 +0.28 × 利率敏感 −0.27 × 股ρ −0.08 × **+5.5%/y** → 新体制 波动 14% × **AR1 +0.59** × 利率敏感 −0.18（减半）× 股ρ +0.06 × **+18.4%/y**——v103 央行购金 6× 的市场投影。**大诚实否定**：金 10 年滚动实际年化中位 +4.3%、最差 −4.7%、**负十年占 23%**（最差窗 1992-2002）——金不是保证的通胀对冲，四分之一个十年亏实际购买力；高通胀 >4% → +6.1%/72% vs 低通胀 +4.2%/59%——短期通胀对冲只有弱版本。**当前画像（2026-10）**：金 ${gmGold.length ? gmGold[gmGold.length - 1].toFixed(0) : ""} × 12 月 ${gmGold12 !== null ? (gmGold12 >= 0 ? "+" : "") + gmGold12.toFixed(1) + "%" : ""} × 10 月均线${gmMa10 === null ? "" : gmMa10 ? "上方" : "下方（盘整）"} × 事后实际利率 ${gmReal !== null ? (gmReal >= 0 ? "+" : "") + gmReal.toFixed(2) + "%" : ""}（正 0~2% 温和区=历史最强带边缘）× 金银比 ${gmRatio !== null ? gmRatio.toFixed(0) : ""}（60 分位中性）× 新体制年化 +18%/y——盘整在最强实际利率带里：带层动量归零、体制层顺风未变。`}
                      color={gmGold12 !== null && gmGold12 < -20 ? "#f87171" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="实际利率 × 金价"
        >
                    <GaugeCard
                      title="美国实际利率 × 金价（压制修复）"
                      values={rrArr.slice(-60)}
                      current={rrLast}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`}
                      status={
                        rrLast === null
                          ? { label: "加载中", tone: "warn" }
                          : rrPct !== null && rrPct > 0.8
                            ? { label: "利率极高位·金价买点形态", tone: "ok" }
                            : rrPct !== null && rrPct < 0.2
                              ? { label: "利率极低位·金价已兑现", tone: "warn" }
                              : { label: "中性", tone: "ok" }
                      }
                      note={`v40 反教科书（2003+）：同期负相关真实且强（ρ=−0.45；2022+ 反而更紧 −0.81 vs −0.52——「实际利率-金价失效」是日线观感、月频 12 月变化口径不成立，只是 beta 从 −0.19 减半至 −0.08，官方买盘垫底，中国储备 2023-24 +14.7%/+13.4%）；但前瞻正号——实际利率 12 月急升后金价 12 月 +12.3%、水平 >80% 分位 → +21.5%（n=54；剔除 2022+ 仍 +14.0%）：金价是「被利率压制的修复」不是「利率的朋友」，利率急降时涨幅已同期兑现（+26.9%）前瞻只剩 +1.6%。当前 10Y 实际利率 ${rrLast !== null ? (rrLast >= 0 ? "+" : "") + rrLast.toFixed(2) + "%" : ""}、12 月 ${rr12 !== null ? (rr12 >= 0 ? "+" : "") + rr12.toFixed(2) + "pp" : ""}、滚动 ${rrPct !== null ? Math.round(rrPct * 100) + "%" : ""} 分位 = 极高位买点形态；金价 12 月 ${au12v !== null ? (au12v >= 0 ? "+" : "") + au12v.toFixed(1) + "%" : ""} 同期被压（与 v38 恐慌期不兑现、v26 购金潮三重印证）。`}
                      color={rrPct !== null && rrPct > 0.8 ? "#5eead4" : rrPct !== null && rrPct < 0.2 ? "#fbbf24" : "#94a3b8"}
                    />
        </GaugeSub>
        <GaugeSub title="央行购金与管制溢价"
        >
                    <GaugeCard
                      title="中国央行黄金储备 12 月增量"
                      values={gold}
                      current={gold12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(0)}万盎司`}
                      status={
                        gold12 === null
                          ? { label: "加载中", tone: "warn" }
                          : gold12 > 0
                            ? { label: "增持中·金价确认器", tone: "ok" }
                            : { label: "减持（罕见）", tone: "warn" }
                      }
                      note={`v28 翻案（v26 曾判"央行购金无免费源"）：三大购金潮（2019-05/2023-04/2025-04）后 12 月金价 +33.7% / +16.7% / +46.5%，3/3 命中；买入月中位 +29.2% vs 非买入 +4.7%（2017+，n=40/66）。注意金价同期处 secular bull，动量与购金共线。当前总储备 ${goldLast !== null ? goldLast.toFixed(0) + " 万盎司" : ""}。`}
                      color={gold12 !== null && gold12 > 0 ? "#5eead4" : "#fbbf24"}
                    />
                    <GaugeCard
                      title="沪金溢价（上海金 − 纽约金 × 汇率）"
                      values={gpArr.slice(-60)}
                      current={gpLast}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2) + "pp"}
                      status={
                        gpLast === null
                          ? { label: "加载中", tone: "warn" }
                          : gpPct !== null && gpPct > 0.8
                            ? { label: "高溢价·抢金焦虑", tone: "warn" }
                            : gpPct !== null && gpPct < 0.2
                              ? { label: "深折价·国内需求弱", tone: "ok" }
                              : { label: "中带", tone: "ok" }
                      }
                      note={`v51 沪金溢价（AU0 主连 vs COMEX GC 主连×USDCNY/31.1035，2016-11+）：上海金贵过折算价 = 进口配额/资本管制的影子价格——贬值焦虑、避险抢购、资产荒都会推高它。体制：2017-19 管制时代 +1.2~+1.6pp → 2020 疫后折价 −1.2（COMEX 暴涨国内平静）→ 2023-09 记录级 +4.4pp（购房需求崩塌+央行购金+资产荒）→ 2026 折价年 −0.4。机制：溢价 vs 中间价裂口（v50）ρ=+0.54 双影子互证；vs 金价同期涨幅 ρ=−0.35——是逆势抢金而非追涨动量。前瞻：高溢价 >80% 分位后 COMEX 金 12 月 +37.9%（半样本 +28.9%/+39.7% 一致）、沪金 +33.6%、上证 +9.2%；但可评窗口 2021-10 起全落在金牛市内，n=14 集中 2023-24，无法与「金一直涨」干净分离——按纪律降格画像不进记分卡；2026 折价年与本周金价 −9% 互为反向印证。当前月均 ${gpLast !== null ? (gpLast >= 0 ? "+" : "") + gpLast.toFixed(2) + "pp" : ""} = ${gpPct !== null ? Math.round(gpPct * 100) + "%" : ""} 分位。`}
                      color={gpPct !== null && gpPct > 0.8 ? "#fbbf24" : gpPct !== null && gpPct < 0.2 ? "#5eead4" : "#94a3b8"}
                    />
        </GaugeSub>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-intl"
        title="跨境与国际"
        truth="定律地理学：买恐慌美欧活、日本死——反向恐慌是制度产物不是市场通律；美股→A 股月度传导为零"
      >
        <GaugeSub title="中美联动"
        >
                    <GaugeCard
                      title="中美股市联动温度计（脱钩计）"
                      subtitle="滚动 12 月相关 × 上证/标普比值"
                      values={lnSh.vals.slice(-120)}
                      current={lnCorr}
                      fmt={(v) => (v >= 0 ? "+" : "") + v.toFixed(2)}
                      status={
                        lnRatioPct === null
                          ? { label: "加载中", tone: "warn" }
                          : lnRatioPct > 80
                            ? { label: "相对泡沫带", tone: "danger" }
                            : lnRatioPct < 20
                              ? { label: "史低棘轮带", tone: "warn" }
                              : { label: "脱钩常态带", tone: "ok" }
                      }
                      note={`v91 中美联动族（CN_SHCOMP 1990+ 36 年 × US_SPX，可评重叠 2004+ 274 月，零新数据）：全球因子 vs 本地因子的 A 股定价分野首次直检。**主发现一（美股→A 股月度传导三年代全零，大诚实否定）**：SPX 3 月回报 vs A 股次 3 月 ρ 2005-14 **−0.00**、2015-19 **−0.10**、2020-26 **−0.05**——月度尺度上美股对 A 股零领先信息（「美股涨 A 股跟涨」叙事定量证伪；隔夜情绪或有、月度没有）；美股上月跌 >5% 时 A 股次月反而 **+1.4%**（独立超跌反弹）。**主发现二（单向棘轮：极贵崩、极便宜不涨）**：上证/标普比值 >80 分位（>2.06）→ A 股 12 月 **−16.5%/23%**（2007/2015 双顶确认，与 v34 ERP/v59 大小盘钟同构相对贵=卖）；**<20 分位（<0.84）→ 仅 +1.2%/55% 均值回归失败**——A 股相对便宜不是买点（价值陷阱 20 年），比值是单向棘轮不是钟摆。**主发现三（当前史低活体）**：比值 ${lnRatio !== null ? lnRatio.toFixed(2) : ""} = **${lnRatioPct !== null ? Math.round(lnRatioPct) + "" : ""}% 分位**（2007 峰 3.84 → 2026-10 史低 0.47，**−87%**；近 10 年 −65%）——A 股 vs 美股超长期跑输幅度史无前例。**相关体制诚实项**：滚动 12 月相关年代稳定 +0.28~+0.39；体制带前半/后半完全翻转（高相关前半 −16.2%/19% 2008 危机体 vs 后半 +8.0%/83% 共振体）判读级；机制腿：相关 vs VIX ρ+0.26 弱（恐慌略趋同）、vs 美元 ρ+0.02 零；高相关体制下美股上月跌 >3% → A 股当月 −0.6% vs 低相关体制 +1.5%（体制放大存在但 n=13 小）。**当前画像**：滚动相关 ${lnCorr !== null ? (lnCorr >= 0 ? "+" : "") + lnCorr.toFixed(2) : ""}（偏高·再挂钩中）× 比值 ${lnRatio !== null ? lnRatio.toFixed(2) : ""} 史低棘轮带 × 上证 12 月 ${lnSh12 !== null ? (lnSh12 * 100 >= 0 ? "+" : "") + (lnSh12 * 100).toFixed(1) + "%" : ""} vs 标普 ${lnSpx12 !== null ? (lnSpx12 * 100 >= 0 ? "+" : "") + (lnSpx12 * 100).toFixed(1) + "%" : ""} × VIX 28.4——史低比值 + 再挂钩 = 美股若回撤 A 股难独善；盯比值 >0.84（脱离棘轮带=修复开始）与相关破 0.6（全球一体=美股回调放大器）。`}
                      color={lnRatioPct !== null && lnRatioPct > 80 ? "#f87171" : lnRatioPct !== null && lnRatioPct < 20 ? "#fbbf24" : "#34d399"}
                    />
        </GaugeSub>
        <GaugeSub title="日本"
        >
                    <GaugeCard
                      title="定律出境计（日经）"
                      values={ivN225}
                      current={ivChg12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(0)}%`}
                      status={
                        ivChg12 === null
                          ? { label: "加载中", tone: "warn" }
                          : ivChg12 < -20
                            ? { label: "世纪陷阱带", tone: "danger" }
                            : ivVol63 !== null && ivVol63 > 23
                              ? { label: "高波动常态带", tone: "warn" }
                              : { label: "水平零分辨带", tone: "ok" }
                      }
                      note={`v102 国际验证族（JP_N225 日经 1949+ 78 年 FRED 镜像——库中最深股指 × JP_RATE 1953 × JP_CPI 1955 × EA_HICP × DE_10Y 70 年）：101 族美国定律首次出国受审。**主发现一（反向恐慌族被日经处决）**：日经 12 月深跌 <-20% → 此后 12 月仅 **+2.7%/54%**、超额 **−6.4pp**（美股同带 +20.4%/92%）——-20% 带不是买点是飞刀；更深 <-30% 才 +19.0%/74%（只有世纪极值弹得动）；半样本前半 +25.6% vs 后半 −4.0%——规律随时段漂移，非结构不变量。零利率时代内深跌 → **−4.9%**（美国定律在失去的三十年里死亡）。**主发现二（波动恐慌同样失效）**：63 日已实现波动 >80 分位（恐慌带）→ +6.2%/61%，反而 <20 分位死水带 +11.7%/83%——高波动在日经标记的不是底是续跌。**主发现三（水平不择时完美复制）**：200DMA 热 +9.6% / 常态 +9.2% / 冷 +8.8% 三带全无差（水平零信号第六例，v92/94/97/99/101 同款——这条美国定律是真普适）。**日本实验室**：零利率 25 年（n=276 月）12 月前瞻 +9.2%/70% vs 高利率时代 +9.6%/70%（利率水平对股市零影响）；实际回报 1970-2022 名义 +15176% vs CPI 平减后 +2478%（通胀吃掉 6/7）；1990-2012 年化 **−5.4%/y** → 2013-2026 **+12.4%/y**（安倍体制一切两段）；世纪顶 1989-12（38916 点）→ 2024-02 才收复——**34 年来回**，谷底 −81%。**机制**：美股恐慌底有联储+财政兜底（v99/v101 实验场的 V 型），日经世纪熊无此结构——反向恐慌是制度产物不是市场通律。**当前画像**：日经 12 月 ${ivChg12 !== null ? (ivChg12 >= 0 ? "+" : "") + ivChg12.toFixed(0) + "%" : ""} × 波动 ${ivVol63 !== null ? ivVol63.toFixed(0) + "%" : ""}（90 分位恐慌带——在日无买点含义）× 200DMA ${ivMa200 !== null ? (ivMa200 >= 0 ? "+" : "") + ivMa200.toFixed(0) + "%" : ""}（冷带——无信号）× 日 10Y ${ivJp10Last !== null ? ivJp10Last.toFixed(2) + "%" : ""} × 德 10Y ${ivDe10Last !== null ? ivDe10Last.toFixed(2) + "%" : ""} × 欧元区 HICP ${ivEaCpi12 !== null ? (ivEaCpi12 >= 0 ? "+" : "") + ivEaCpi12.toFixed(1) + "%" : ""}——高波动+冷 200DMA 在美国读作买点组合、在日读作噪声（置信度按国别分账）。`}
                      color={ivChg12 !== null && ivChg12 < -20 ? "#f87171" : ivVol63 !== null && ivVol63 > 23 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
        <GaugeSub title="欧洲"
        >
                    <GaugeCard
                      title="欧洲世纪计（四国股指）"
                      values={epFr}
                      current={epFr12}
                      fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
                      status={
                        epFr12 === null
                          ? { label: "加载中", tone: "warn" }
                          : epFr12 < -20
                            ? { label: "深跌买点带", tone: "danger" }
                            : epFr12 > 30
                              ? { label: "热潮退潮带", tone: "warn" }
                              : { label: "常态无信号带", tone: "ok" }
                      }
                      note={`v104 欧洲世纪面板族（OECD 股指月度镜像：FR_SP 法国 1955+ **72 年 862 月（面板最深）** × GB_SP 英国 1957+ 69 年 × DE_SP 德国 1960+ 67 年 × EZ_SP 欧元区 1986+ 39 年——yahoo 日线被 429 挡，月度镜像是欧洲腿现实最优解）：v102 只审了日本一国，欧洲四国是第二现场。**主发现一（反向恐慌族在欧洲复活）**：四国合并 12 月深跌 <-20%（n=231）→ 此后 12 月 **+16.6%/73%**（基准 +8.1%，超额 +8.5pp）；更深 <-30% n=87 → **+26.2%/91%**；逐国：英 +20.3%/79%、德 +16.0%/72%、法 +15.1%/76%、欧元区 +11.9%/64%——对比 v102 日经同带仅 **+2.7%/54%（死刑）**：定律地理学成形——美欧活、日本死（世纪熊无兜底结构）。分世纪：1990 前 +25.9%/85% vs 1990 后 **+12.0%/66%**——现代化衰减但未死。**主发现二（波动恐慌带四国全活）**：12 月滚动波动 >80 分位恐慌带：英 +14.6%/85%、德 +11.3%/71%、法 +17.0%/73%、欧元区 +19.0%/85%——全面跑赢死水带（+4.8~13.4%）；日经是全球唯一反例。**主发现三（10 月均线冷带跑赢热带——欧洲特色）**：冷 <-10%：英 +17.9% vs 热 +10.2%；德 +14.2% vs +9.2%；法 +13.6% vs +11.2%；深冷 <-25% 四国胜率全部 100%（n=4-8 小样本）——与美股 200DMA 零信号（v92 六例）不同，但与深跌带高度重叠、非独立水平信号。**实验场**：德国最深熊不是 2008（−54%）而是 **2003 科技熊 −68%**；英国战后最深 1974-12 **−70%**（石油危机）；2008 四国同步 V 型：谷底 12 月后 +46~49%；月度粒度漏掉 2020 闪崩（诚实）。**大诚实否定**：深跌带 3 月前瞻英国 **−2.8%/44%**（飞刀还在落，12 月窗才有肉）；EZ_SP 止 2026-01（陈旧 9 月，当前画像不采信）。**当前画像**：法国 12 月 ${epFr12 !== null ? (epFr12 >= 0 ? "+" : "") + epFr12.toFixed(0) + "%" : ""} × 英国 ${epGb12 !== null ? (epGb12 >= 0 ? "+" : "") + epGb12.toFixed(0) + "%" : ""} × 德国 ${epDe12 !== null ? (epDe12 >= 0 ? "+" : "") + epDe12.toFixed(0) + "%" : ""}（${epFr.length ? "1955 年以来第 " + Math.round((epFr.filter((x) => x < epFr[epFr.length - 1]).length / epFr.length) * 100) + " 分位" : ""}）——无深跌、无热潮：欧洲在两律的盲区里。`}
                      color={epFr12 !== null && epFr12 < -20 ? "#f87171" : epFr12 !== null && epFr12 > 30 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
      </GaugeGroup>
      <GaugeGroup
        id="gauge-synth"
        title="合成仪表"
        truth="40 条规则 → 复合风险分 R：胜率杀伤不是收益杀伤；R 是仪表不是方向盘，等恐慌旗第二盏亮"
      >
        <GaugeSub title="总闸"
          slots={
            <>
              <div className="rounded-lg border border-border bg-bg/40 p-3">
                <SurveyVsModelCard history={modelHistory} />
              </div>
            </>
          }
        >
                    <GaugeCard
                      title="总记分卡计（复合风险分 R）"
                      values={bfBf.vals}
                      current={tmDn}
                      fmt={(v) => `${v}/6`}
                      status={
                        tmDn + tmPn === 0
                          ? { label: "加载中", tone: "warn" }
                          : tmPn >= 2
                            ? { label: "买点共振区（恐慌旗 ≥2）", tone: "ok" }
                            : tmDn >= 4
                              ? { label: "旗海危险区", tone: "danger" }
                              : tmDn >= 2
                                ? { label: "多旗警戒区", tone: "warn" }
                                : { label: "风平浪静区", tone: "ok" }
                      }
                      note={`v111 总记分卡族（收官族：v4-v110 的 40 条记分卡规则收敛成一个复合风险分 R = 危险旗比例 − 恐慌旗比例；14 旗全版跑在电池（油毒/IP 过热/信贷热/储蓄透支/估值棘轮/资本份额/核心剪刀差/曲线倒挂/对冲失效 + VIX 恐慌/股深跌/利差危机/商品崩/深收缩，1990-2026 436 月），卡面 = 前端 8 旗快版实时面板 × 巴菲特指标曲线（最强危险腿）；零新数据）：**胜率杀伤不是收益杀伤（主发现）**：R 五分位对股 12 月后中位收益**不单调**（Spearman −0.10，第 4 档 +18.4% 反而高——2021 类过热后仍有大年），但**胜率单调递减 85% → 84% → 73% → 68%**——风险分高不杀中位数、杀确定性；危险旗 0 面 +14.5%/87% → 2 面 74% → **≥4 面 57%**（n=7）。**恐慌旗共振独立复证**：≥2 面 → 股 12 月后 **+23.9%/92%**（n=12，与 v100 的 8 旗版 +29.1%/100% 不同旗集同结论——买点共振是全库最稳的结构）。**历史三峰同高 0.44**：1996-10、2000-07、2021-04（前两峰 12-18 月内见大顶，第三峰后 2022 熊）——R 见 0.4+ 是「进入顶部时区」不是「立即崩」。**动态仓位回测（大诚实）**：weight = 1 − 0.5·max(0, R) 月度去风险——年化 9.4% = 全持 9.4%，波动 16.0 vs 16.7，回撤 −44 vs −46.7%，夏普式 0.59 vs 0.57：**月度去风险几乎无用（均仓位 0.95）——R 是仪表不是方向盘**，与 v92「估值 12 月窗零分辨」一致。**旗间独立性好**：14 旗两两相关均值 +0.06（四面旗测四个器官在扩展版仍成立），最大 P3↔P4 利差危机×商品崩 +0.71（同一次衰退的两张脸）；危险/恐慌同时点亮仅 9.4%。**拟合警告**：阈值取自各族原检验（样本内）未重优化——样本外衰减一半仍是可用仪表，当收益预测器是过度拟合。**当前读数（前端 8 旗快版实时）**：危险旗 ${tmDn}/6${tmOn.length ? "（" + tmOn.filter((x) => x !== "VIX 恐慌" && x !== "股深跌").join("、") + "）" : ""} × 恐慌旗 ${tmPn}/2${tmOn.some((x) => x === "VIX 恐慌" || x === "股深跌") ? "（" + tmOn.filter((x) => x === "VIX 恐慌" || x === "股深跌").join("、") + "）" : ""}；电池 14 旗全版（2026-04 数据月）R **+0.33 处 90 分位线上方**（三峰 0.44 同区）——高位徘徊：不杀收益、杀胜率，等恐慌旗第二盏亮（买点共振触发器）。`}
                      color={tmDn >= 4 ? "#f87171" : tmDn >= 2 ? "#fbbf24" : "#5eead4"}
                    />
        </GaugeSub>
      </GaugeGroup>
    </div>
  );
}


/** v19 研究成果：美国劳动动量（Sahm/初请/非农/失业率）——滞胀 Lite 剖面的劳动端对照。 */
function LaborMomentumCard() {
  const un = obsToNums(useIndicatorSeries("UNRATE", { limit: 240 }).data?.observations);
  const icsa = obsToNums(useIndicatorSeries("ICSA", { limit: 240 }).data?.observations);
  const pay = obsToNums(useIndicatorSeries("PAYEMS", { limit: 240 }).data?.observations);

  // Sahm：3m 均值 − 过去 12 个 3m 均值的最小值
  const sahmSeries = (): number[] => {
    if (un.length < 14) return [];
    const u3: number[] = [];
    for (let i = 2; i < un.length; i++) u3.push((un[i - 2] + un[i - 1] + un[i]) / 3);
    return u3.map((v, i) => (i >= 11 ? v - Math.min(...u3.slice(i - 11, i + 1)) : NaN)).filter((v) => !Number.isNaN(v));
  };
  // 初请较 12 月低点涨幅（%）
  const icRise = (): number[] =>
    icsa.length >= 13
      ? icsa.slice(12).map((v, i) => (v / Math.min(...icsa.slice(i, i + 12)) - 1) * 100)
      : [];
  const pay3 = pay.length >= 4 ? pay.slice(3).map((v, i) => v - pay[i]) : [];
  const un12 = un.length >= 13 ? un.slice(12).map((v, i) => v - un[i]) : [];

  const sahm = sahmSeries();
  const ic = icRise();
  const sahmLast = sahm.length ? sahm[sahm.length - 1] : null;
  const icLast = ic.length ? ic[ic.length - 1] : null;
  const p3Last = pay3.length ? pay3[pay3.length - 1] : null;
  const u12Last = un12.length ? un12[un12.length - 1] : null;

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">美国劳动动量仪表</h3>
        <span className="text-[11px] text-muted">
          Sahm 规则（1948+）· 初请较 12m 低点（1967+）· 非农 3 月变化（1939+）· 失业率 12m 变化
        </span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-2">
        <GaugeCard
          title="萨姆规则读数（Sahm）"
          values={sahm}
          current={sahmLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}pp`}
          status={
            sahmLast === null
              ? { label: "加载中", tone: "warn" }
              : sahmLast >= 0.5
                ? { label: "触发", tone: "danger" }
                : sahmLast >= 0.3
                  ? { label: "抬升", tone: "warn" }
                  : { label: "安静", tone: "ok" }
          }
          note="≥0.5pp 首触事件 6 月内衰退 79%（11/14）；2024-08 假信号后已回落——同步确认器非预测器。"
          color={sahmLast !== null && sahmLast >= 0.5 ? "#f87171" : sahmLast !== null && sahmLast >= 0.3 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="初请失业金较 12 个月低点"
          values={ic}
          current={icLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(1)}%`}
          status={
            icLast === null
              ? { label: "加载中", tone: "warn" }
              : icLast > 8
                ? { label: "劳动失速", tone: "danger" }
                : icLast > 5
                  ? { label: "抬升", tone: "warn" }
                  : { label: "安静", tone: "ok" }
          }
          note="+8% 是最锐的单一劳动规则：6 月内衰退 42% vs 4%（10.5×）——比 Sahm 更早 1-2 个月。"
          color={icLast !== null && icLast > 8 ? "#f87171" : icLast !== null && icLast > 5 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="非农就业 3 个月变化"
          values={pay3}
          current={p3Last}
          fmt={(v) => `${v >= 0 ? "+" : ""}${Math.round(v)}k`}
          status={
            p3Last === null
              ? { label: "加载中", tone: "warn" }
              : p3Last < 0
                ? { label: "净减少", tone: "danger" }
                : p3Last < 100
                  ? { label: "疲弱", tone: "warn" }
                  : { label: "稳健", tone: "ok" }
          }
          note="3 月净减少 → 6 月内衰退 53% vs 11%（1939+）；就业是衰退的最后确认。"
          color={p3Last !== null && p3Last < 0 ? "#f87171" : p3Last !== null && p3Last < 100 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="失业率 12 个月变化"
          values={un12}
          current={u12Last}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}pp`}
          status={
            u12Last === null
              ? { label: "加载中", tone: "warn" }
              : u12Last >= 0.5
                ? { label: "恶化", tone: "danger" }
                : u12Last >= 0.3
                  ? { label: "抬升", tone: "warn" }
                  : { label: "改善", tone: "ok" }
          }
          note="无平滑版 Sahm：+0.5pp → 6 月内衰退 42% vs 13%；负值=失业率在降（劳动收紧）。"
          color={u12Last !== null && u12Last >= 0.5 ? "#f87171" : u12Last !== null && u12Last >= 0.3 ? "#fbbf24" : "#5eead4"}
        />
      </div>
      <p className="mt-2 text-[11px] text-muted leading-relaxed">
        滞胀 Lite 剖面仪：劳动端安静（四表全绿/中性）而价格端报警（上方成本仪表红标）时，
        是"滞胀 Lite"——成本在涨、就业未崩；若本卡 Sahm 与初请同月转红，滞胀叙事将切换为衰退叙事。
      </p>
    </div>
  );
}


/** v23 研究成果：信用与恐慌仪表——动量有效、水平无效（1953+/1990+）。 */
function CreditPanicCard() {
  // BAA_SPREAD 月度（1953+，单位 pp）；12m 走扩按同频序列 12 步回看
  const baa = obsToNums(useIndicatorSeries("BAA_SPREAD", { limit: 720 }).data?.observations);
  // v36：VIX 改月末 + 滚动 60 月分位口径（1990+ 全史，limit 1500 日 ≈ 71 月）
  const vixObs = useIndicatorSeries("VIX", { limit: 1500 }).data?.observations;
  const vixMonthMap = new Map<string, number>();
  (vixObs ?? []).forEach((o) => {
    if (o.value !== null) vixMonthMap.set(o.timestamp.slice(0, 7), Number(o.value));
  });
  const vixKeys = Array.from(vixMonthMap.keys()).sort();
  const vix = vixKeys.map((k) => vixMonthMap.get(k) as number);
  const vixLast = vix.length ? vix[vix.length - 1] : null;
  const vixPct =
    vix.length >= 61
      ? (() => {
          const past = vix.slice(-61, -1);
          return past.filter((x) => x < (vixLast as number)).length / past.length;
        })()
      : null;
  const vixMa6 = vix.length >= 6 ? vix.slice(-6).reduce((a, b) => a + b, 0) / 6 : null;
  const hy = obsToNums(useIndicatorSeries("HY_OAS", { limit: 720 }).data?.observations);

  const baaChg = baa.length >= 13 ? baa.slice(12).map((x, i) => (x - baa[i]) * 100) : [];
  const baaLast = baa.length ? baa[baa.length - 1] : null;
  const chgLast = baaChg.length ? baaChg[baaChg.length - 1] : null;
  const pctile =
    baa.length && baaLast !== null
      ? (baa.filter((v) => v < baaLast).length / baa.length) * 100
      : null;
  const hyLast = hy.length ? hy[hy.length - 1] : null;

  return (
    <div>
      <div className="flex items-baseline gap-3 flex-wrap">
        <h3 className="text-sm font-medium text-text">美国信用与恐慌仪表</h3>
        <span className="text-[11px] text-muted">
          BAA 12m 走扩（1953+）· BAA 水平分位 · VIX 滚动分位体制（1990+，v36 升级）· 高收益利差（2023-11 起，FRED 付费墙后仅近 3 年）
        </span>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3 mt-2">
        <GaugeCard
          title="美国公司债利差（Baa−10Y）12 个月走扩"
          values={baaChg}
          current={chgLast}
          fmt={(v) => `${v >= 0 ? "+" : ""}${v.toFixed(0)}bp`}
          status={
            chgLast === null
              ? { label: "加载中", tone: "warn" }
              : chgLast > 75
                ? { label: "急扩", tone: "danger" }
                : chgLast > 25
                  ? { label: "走扩", tone: "warn" }
                  : { label: "收窄/平", tone: "ok" }
          }
          note="v23 动量单调料王：>75bp → 12 月衰退 54%、50~75 → 44%、25~50 → 37%、收窄 → 13%（基准 26%，1953+）。利差的变化方向包含信息，水平不包含。"
          color={chgLast !== null && chgLast > 75 ? "#f87171" : chgLast !== null && chgLast > 25 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="美国公司债利差水平历史分位"
          values={baa}
          current={baaLast}
          fmt={(v) => `${v.toFixed(2)}pp / ${pctile === null ? "-" : pctile.toFixed(0)}%分位`}
          status={
            baaLast === null
              ? { label: "加载中", tone: "warn" }
              : baaLast > 2.9
                ? { label: "极宽（滞后指标）", tone: "warn" }
                : { label: "水平无领先信息", tone: "ok" }
          }
          note="教科书级阴性：>1.8pp 衰退率 22% 反而低于其他 30%——高利差聚集在复苏早期与高利率年代（滞后不领先）；唯 >1.8pp 且曲线倒挂 = 晚期确认 63% vs 24%。"
          color={baaLast !== null && baaLast > 2.9 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="VIX 恐慌体制（滚动分位）"
          values={vix.slice(-36)}
          current={vixLast}
          fmt={(v) => `${v.toFixed(1)}${vixPct !== null ? ` · ${Math.round(vixPct * 100)}%分位` : ""}`}
          status={
            vixLast === null
              ? { label: "加载中", tone: "warn" }
              : vixPct !== null && vixPct >= 0.9
                ? { label: "90%+ 分位 · 买恐慌区", tone: "ok" }
                : vixLast > 30
                  ? { label: "恐慌阈值", tone: "danger" }
                  : vixLast > 20
                    ? { label: "偏高", tone: "warn" }
                    : { label: "正常", tone: "ok" }
          }
          note={`v36 跨市场复现（v35 中国镜像）：VIX 滚动 60 月分位 >90% 后 SPX 12 月中位 +22.9%（n=26，2008/2020 等 V 型底）vs 其余 +12.0%——「买恐慌」在美股成立、在中国不成立（上证 +0.6%：A 股高波是阴跌体制、美股高波是事件冲击后均值回归）；v35「低波平静被打破」在美股不复制（+14.3% vs +11.9%）为 A 股特有；VRP=VIX−RV20 月频 12 月口径无信号（ρ=−0.05）。当前 VIX ${vixLast !== null ? vixLast.toFixed(1) : ""} = 滚动 ${vixPct !== null ? Math.round(vixPct * 100) + "%" : ""} 分位、${vixMa6 !== null && vixLast !== null && vixLast > vixMa6 ? "上行" : "收敛"}（6 月均线 ${vixMa6 !== null ? vixMa6.toFixed(1) : ""}）${vixPct !== null && vixPct >= 0.9 ? "——正处买恐慌区（正向确认器，非风险规则）" : ""}。`}
          color={vixPct !== null && vixPct >= 0.9 ? "#5eead4" : vixLast !== null && vixLast > 30 ? "#f87171" : vixLast !== null && vixLast > 20 ? "#fbbf24" : "#5eead4"}
        />
        <GaugeCard
          title="高收益债利差（OAS）"
          values={hy}
          current={hyLast}
          fmt={(v) => `${v.toFixed(2)}%`}
          status={
            hyLast === null
              ? { label: "加载中", tone: "warn" }
              : hyLast > 6
                ? { label: "高收益承压", tone: "warn" }
                : { label: "参考（短史）", tone: "ok" }
          }
          note="FRED 已将 ICE BofA 利差全史转为付费（免费 key 仅 2023-11+），3 年短史仅供水平参考；长史结论看左两张 BAA 表（Moody's 口径不受限）。"
          color={hyLast !== null && hyLast > 6 ? "#fbbf24" : "#5eead4"}
        />
      </div>
      <p className="mt-2 text-[11px] text-muted leading-relaxed">
        信用端剖面仪：BAA 动量收窄 + 水平低分位 = 信用市场未定价衰退——与
        价格端记分卡红字构成"滞胀 Lite"拼图（价格端报警、劳动端安静、
        信用端无所谓）。v36 升级：VIX 口径从绝对阈值（&gt;30）改为滚动
        60 月分位——美股「买恐慌」在分位口径下成立（&gt;90% 后 12 月
        +22.9% vs 其余 +12.0%），且与中国 v35 构成镜像（A 股高波非买点、
        低波打破才是信号；美股相反）——两个市场用相反的波动率规则。
      </p>
    </div>
  );
}


/** v4–v6 研究成果可视化区：插在 ML 面板之后。 */
function ResearchGaugesSection({ modelHistory }: { modelHistory: ProbPoint[] }) {
  return (
    <section>
      <h2 className="text-xs uppercase tracking-[0.2em] text-muted mb-2 px-1">
        研究仪表盘 · v4–v111 因子检验成果（111 族 · 40 条记分卡规则）· 按资产轴分组
      </h2>
      <GaugeGroupsProvider defaultId="gauge-us">
        <GaugeNav />
        <div className="mt-3 space-y-4">
          <CNActivationCard modelHistory={modelHistory} />
        </div>
      </GaugeGroupsProvider>
    </section>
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
  const sc = data.scorecard;
  const levelChip = sc
    ? sc.level === "高"
      ? "bg-danger/10 text-danger"
      : sc.level === "中"
        ? "bg-warning/10 text-warning"
        : "bg-accent/10 text-accent"
    : "";

  return (
    <>
      <PageHeader
        title="智库"
        subtitle={`基于 ${data.as_of.slice(0, 10)} 收盘数据的自动研判 · 曲线/相关性/记分卡/预警 一站式工作台`}
        actions={
          <div className="flex gap-2 text-xs">
            {sc && (
              <span className={cn("badge", levelChip)}>
                衰退风险 {sc.level}（{sc.red}/{sc.total}）
              </span>
            )}
            <span className="badge bg-danger/10 text-danger">危险 {nCritical}</span>
            <span className="badge bg-warning/10 text-warning">预警 {nWarn}</span>
            <span className="badge bg-bg text-muted">
              关注 {data.signals.length - nCritical - nWarn}
            </span>
          </div>
        }
      />
      <div className="px-8 py-6 space-y-6">
        {/* 宏观状态模型（规则分类 + 无前视回测） */}
        {data.regime && <RegimeBanner r={data.regime} />}
        {data.ml && <MLPanel ml={data.ml} />}
        {data.ml?.recession && data.ml.recession.prob_history.length > 1 && (
          <ResearchGaugesSection modelHistory={data.ml.recession.prob_history} />
        )}

        {/* 宏观简报 + 记分卡 */}
        <section className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          <div className="card p-5 xl:col-span-2">
            <h2 className="text-xs uppercase tracking-[0.2em] text-muted mb-3">
              宏观简报
            </h2>
            <div className="space-y-2.5">
              {data.narrative.map((p, i) => (
                <p
                  key={i}
                  className={cn(
                    "text-sm leading-relaxed",
                    i === 0 ? "text-text" : "text-muted"
                  )}
                >
                  {p}
                </p>
              ))}
            </div>
            {data.data_notes.length > 0 && (
              <div className="mt-3 pt-3 border-t border-border text-xs text-warning">
                数据备注：{data.data_notes.join("；")}
              </div>
            )}
          </div>
          {sc ? (
            <ScorecardPanel sc={sc} />
          ) : (
            <div className="card px-4 py-10 text-center text-muted text-sm">
              记分卡数据不足
            </div>
          )}
        </section>

        {/* 关键图表（原看板） */}
        {data.charts.length > 0 && (
          <section>
            <h2 className="text-xs uppercase tracking-[0.2em] text-muted mb-3 px-1">
              关键图表
            </h2>
            <div
              className="grid gap-4"
              style={{ gridTemplateColumns: "repeat(auto-fit, minmax(430px, 1fr))" }}
            >
              {data.charts.map((c) => (
                <ChartCard key={c.id} spec={c} />
              ))}
            </div>
          </section>
        )}

        {/* 相关性矩阵 + 宏观比率（原相关性页） */}
        {(data.correlation || data.ratios.length > 0) && (
          <section className="grid grid-cols-1 xl:grid-cols-5 gap-4">
            {data.correlation && (
              <div className="xl:col-span-3">
                <CorrHeatmap m={data.correlation} />
              </div>
            )}
            {data.ratios.length > 0 && (
              <div className="xl:col-span-2 grid gap-3 content-start"
                style={{ gridTemplateColumns: data.correlation ? "1fr" : "repeat(auto-fit, minmax(240px, 1fr))" }}
              >
                <h2 className="text-xs uppercase tracking-[0.2em] text-muted px-1">
                  宏观比率（近5年分位）
                </h2>
                {data.ratios.map((r) => (
                  <RatioCard key={r.id} r={r} />
                ))}
              </div>
            )}
          </section>
        )}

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
            style={{ gridTemplateColumns: "repeat(auto-fill, minmax(360px, 1fr))" }}
          >
            {groups.map((g) => (
              <div key={g} className="card overflow-hidden">
                <h3 className="px-4 py-2.5 text-sm font-medium text-text border-b border-border bg-bg/40">
                  {g}
                </h3>
                {data.thermometer
                  .filter((r) => r.group === g)
                  .map((r) => (
                    <ThermoRowView key={r.code} row={r} />
                  ))}
              </div>
            ))}
          </div>
        </section>

        {/* 预警中心（原预警页摘要） */}
        <section>
          <AlertsPanel />
        </section>
      </div>
    </>
  );
}
