import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import ReactECharts from "echarts-for-react";
import PageHeader from "../components/PageHeader";
import { useIndicatorDetail, useIndicatorSeries } from "../lib/hooks";
import { fmtDate, fmtDateTime, fmtNumber } from "../lib/format";

export default function IndicatorDetailPage() {
  const { code = "" } = useParams();
  const [range, setRange] = useState<"1y" | "5y" | "10y" | "all">("5y");
  const { data: detail, isLoading: detailLoading } = useIndicatorDetail(code);

  const start = (() => {
    if (range === "all") return undefined;
    const d = new Date();
    if (range === "1y") d.setFullYear(d.getFullYear() - 1);
    if (range === "5y") d.setFullYear(d.getFullYear() - 5);
    if (range === "10y") d.setFullYear(d.getFullYear() - 10);
    return d.toISOString().slice(0, 10);
  })();

  const { data: series, isLoading: seriesLoading } = useIndicatorSeries(code, {
    start,
    limit: 10000,
  });

  const obs = (series?.observations ?? []).filter((o) => o.value !== null);
  const latest = obs.at(-1);
  const prev = obs.at(-2);
  const first = obs.at(0);
  const minV = obs.reduce((m, o) => Math.min(m, Number(o.value)), Infinity);
  const maxV = obs.reduce((m, o) => Math.max(m, Number(o.value)), -Infinity);

  const latestValue = latest ? Number(latest.value) : null;
  const prevValue = prev ? Number(prev.value) : null;
  const delta = latestValue !== null && prevValue !== null ? latestValue - prevValue : null;
  const deltaPct =
    delta !== null && prevValue !== null && prevValue !== 0
      ? (delta / Math.abs(prevValue)) * 100
      : null;
  const unitSuffix = detail?.unit ? ` ${detail.unit}` : "";

  return (
    <>
      <PageHeader
        title={detail?.name ?? code}
        subtitle={
          detail ? (
            <span className="font-mono text-xs">
              {detail.code} · {detail.frequency} · {detail.country ?? "—"} ·{" "}
              {detail.category ?? "—"}
            </span>
          ) : undefined
        }
        actions={
          <Link to="/indicators" className="btn-ghost">
            ← Back
          </Link>
        }
      />
      <div className="px-8 py-6 space-y-6">
        {detail && (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div className="card p-4">
              <div className="text-xs uppercase tracking-wider text-muted">Latest</div>
              <div className="mt-1 text-2xl font-semibold text-accent">
                {latest ? fmtNumber(latest.value) : "—"}
                {latest && <span className="text-xs text-muted ml-1">{unitSuffix}</span>}
              </div>
              <div className="text-xs text-muted">{fmtDate(latest?.timestamp)}</div>
              {delta !== null && deltaPct !== null && (
                <div
                  className={`mt-2 text-xs font-mono ${
                    delta > 0 ? "text-accent" : delta < 0 ? "text-danger" : "text-muted"
                  }`}
                  title="Change vs previous observation"
                >
                  {delta > 0 ? "▲" : delta < 0 ? "▼" : "■"} {fmtNumber(Math.abs(delta))} (
                  {deltaPct > 0 ? "+" : ""}
                  {deltaPct.toFixed(2)}%)
                </div>
              )}
            </div>
            <div className="card p-4">
              <div className="text-xs uppercase tracking-wider text-muted">First</div>
              <div className="mt-1 text-2xl font-semibold text-text">
                {first ? fmtNumber(first.value) : "—"}
              </div>
              <div className="text-xs text-muted">{fmtDate(first?.timestamp)}</div>
            </div>
            <div className="card p-4">
              <div className="text-xs uppercase tracking-wider text-muted">Min</div>
              <div className="mt-1 text-2xl font-semibold text-muted">
                {obs.length ? fmtNumber(minV) : "—"}
              </div>
            </div>
            <div className="card p-4">
              <div className="text-xs uppercase tracking-wider text-muted">Max</div>
              <div className="mt-1 text-2xl font-semibold text-muted">
                {obs.length ? fmtNumber(maxV) : "—"}
              </div>
            </div>
            <div className="card p-4">
              <div className="text-xs uppercase tracking-wider text-muted">Last sync</div>
              <div className="mt-1 text-sm font-mono text-text">
                {fmtDateTime(detail.last_synced_at)}
              </div>
            </div>
          </div>
        )}

        <div className="card p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm uppercase tracking-wider text-muted">Time series</h2>
            <div className="flex gap-1">
              {(["1y", "5y", "10y", "all"] as const).map((r) => (
                <button
                  key={r}
                  onClick={() => setRange(r)}
                  className={`px-3 py-1 text-xs font-mono uppercase rounded-md ${
                    range === r
                      ? "bg-accent text-bg"
                      : "bg-bg text-muted hover:text-text"
                  }`}
                >
                  {r}
                </button>
              ))}
            </div>
          </div>
          {(detailLoading || seriesLoading) && (
            <div className="text-muted text-sm">Loading…</div>
          )}
          {obs.length === 0 && !seriesLoading && (
            <div className="text-muted text-sm">No observations in range.</div>
          )}
          {obs.length >= 2 && (
            <ReactECharts
              style={{ height: 400 }}
              option={{
                grid: { top: 20, right: 30, bottom: 30, left: 60 },
                xAxis: { type: "time", axisLine: { lineStyle: { color: "#262d3f" } } },
                yAxis: {
                  type: "value",
                  scale: true,
                  axisLine: { lineStyle: { color: "#262d3f" } },
                  splitLine: { lineStyle: { color: "#1a2030" } },
                },
                tooltip: {
                  trigger: "axis",
                  backgroundColor: "#131826",
                  borderColor: "#262d3f",
                  textStyle: { color: "#e6e8ed" },
                },
                series: [
                  {
                    type: "line",
                    data: obs.map((o) => [new Date(o.timestamp).getTime(), Number(o.value)]),
                    showSymbol: false,
                    smooth: true,
                    lineStyle: { color: "#5eead4", width: 2 },
                    areaStyle: { opacity: 0.2, color: "#5eead4" },
                  },
                ],
              }}
            />
          )}
        </div>

        {detail?.description && (
          <div className="card p-6">
            <h2 className="text-sm uppercase tracking-wider text-muted">About</h2>
            <p className="mt-3 text-sm text-text leading-relaxed">{detail.description}</p>
          </div>
        )}
      </div>
    </>
  );
}
