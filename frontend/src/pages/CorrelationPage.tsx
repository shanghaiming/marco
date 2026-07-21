import { useMemo, useState } from "react";
import ReactECharts from "echarts-for-react";
import PageHeader from "../components/PageHeader";
import { useCorrelation, useIndicators } from "../lib/hooks";
import { fmtDate } from "../lib/format";

function ScatterChart({
  scatter,
  nameA,
  nameB,
}: {
  scatter: { x: number | null; y: number | null }[];
  nameA: string;
  nameB: string;
}) {
  const points = scatter
    .filter((p) => p.x !== null && p.y !== null)
    .map((p) => [p.x as number, p.y as number]);
  if (points.length === 0) {
    return <div className="text-muted text-sm py-12 text-center">No overlap.</div>;
  }
  const xs = points.map((p) => p[0]);
  const ys = points.map((p) => p[1]);
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  const yMin = Math.min(...ys);
  const yMax = Math.max(...ys);
  const option = {
    grid: { left: 50, right: 24, top: 20, bottom: 50 },
    xAxis: {
      type: "value",
      name: nameA,
      nameLocation: "middle" as const,
      nameGap: 30,
      min: xMin,
      max: xMax,
      scale: true,
    },
    yAxis: {
      type: "value",
      name: nameB,
      nameLocation: "middle" as const,
      nameGap: 40,
      min: yMin,
      max: yMax,
      scale: true,
    },
    series: [
      {
        type: "scatter",
        symbolSize: 4,
        data: points,
        itemStyle: { color: "#5eead4", opacity: 0.55 },
      },
    ],
  };
  return <ReactECharts option={option} style={{ height: 320 }} />;
}

function RollingChart({
  rolling,
}: {
  rolling: { timestamp: string; y: number | null }[];
}) {
  const points = rolling
    .filter((p) => p.y !== null)
    .map((p) => [new Date(p.timestamp).getTime(), p.y as number]);
  if (points.length === 0) {
    return <div className="text-muted text-sm py-12 text-center">No rolling window.</div>;
  }
  const option = {
    grid: { left: 50, right: 24, top: 20, bottom: 40 },
    xAxis: { type: "time" },
    yAxis: {
      type: "value",
      min: -1,
      max: 1,
      interval: 0.5,
    },
    series: [
      {
        type: "line",
        data: points,
        smooth: false,
        symbol: "none",
        lineStyle: { color: "#fbbf24", width: 2 },
        areaStyle: { opacity: 0.15 },
      },
    ],
    tooltip: { trigger: "axis" },
  };
  return <ReactECharts option={option} style={{ height: 220 }} />;
}

export default function CorrelationPage() {
  const [codeA, setCodeA] = useState("");
  const [codeB, setCodeB] = useState("");
  const [rolling, setRolling] = useState(30);
  const [submitted, setSubmitted] = useState<{
    a: string;
    b: string;
    rolling: number;
  } | null>(null);

  const indicatorsQ = useIndicators({ limit: 1000 });
  const indicators = useMemo(() => {
    const items = indicatorsQ.data?.items ?? [];
    return [...items].sort((a, b) => a.code.localeCompare(b.code));
  }, [indicatorsQ.data]);

  const corrQ = useCorrelation(
    submitted
      ? {
          a: submitted.a,
          b: submitted.b,
          rolling: submitted.rolling || undefined,
        }
      : null
  );

  const r = corrQ.data?.pearson_r;
  const rColor =
    r === null || r === undefined
      ? "text-muted"
      : r > 0.7
      ? "text-emerald-400"
      : r > 0.3
      ? "text-emerald-300"
      : r > -0.3
      ? "text-muted"
      : r > -0.7
      ? "text-rose-300"
      : "text-rose-400";

  function run(e: React.FormEvent) {
    e.preventDefault();
    if (!codeA || !codeB || codeA === codeB) return;
    setSubmitted({ a: codeA, b: codeB, rolling });
  }

  return (
    <>
      <PageHeader
        title="Correlation"
        subtitle="Pearson r between any two indicators + rolling stability."
      />
      <div className="px-8 py-6 space-y-6">
        <form onSubmit={run} className="card p-5 flex flex-wrap gap-3 items-end">
          <div className="flex-1 min-w-[240px]">
            <label className="text-xs text-muted">Indicator A</label>
            <select
              className="input mt-1 w-full"
              value={codeA}
              onChange={(e) => setCodeA(e.target.value)}
            >
              <option value="">Select…</option>
              {indicators.map((i) => (
                <option key={i.code} value={i.code}>
                  {i.code} — {i.name}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[240px]">
            <label className="text-xs text-muted">Indicator B</label>
            <select
              className="input mt-1 w-full"
              value={codeB}
              onChange={(e) => setCodeB(e.target.value)}
            >
              <option value="">Select…</option>
              {indicators.map((i) => (
                <option key={i.code} value={i.code}>
                  {i.code} — {i.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-xs text-muted">Rolling window</label>
            <input
              type="number"
              className="input mt-1 w-24"
              min={0}
              max={500}
              value={rolling}
              onChange={(e) => setRolling(Number(e.target.value) || 0)}
            />
          </div>
          <button
            type="submit"
            className="btn-primary"
            disabled={!codeA || !codeB || codeA === codeB}
          >
            Compute
          </button>
        </form>

        {submitted && (
          <>
            {corrQ.isLoading && (
              <div className="card p-12 text-center text-muted">Computing…</div>
            )}
            {corrQ.isError && (
              <div className="card p-8 text-center text-danger">
                Failed to compute correlation.
              </div>
            )}
            {corrQ.data && (
              <>
                <div className="card p-6 grid grid-cols-1 md:grid-cols-3 gap-6 items-center">
                  <div>
                    <div className="text-xs uppercase tracking-wider text-muted">
                      Pearson r
                    </div>
                    <div className={`text-5xl font-mono font-semibold mt-1 ${rColor}`}>
                      {r === null || r === undefined
                        ? "—"
                        : r.toFixed(3)}
                    </div>
                    <div className="text-xs text-muted mt-1">
                      {r === null || r === undefined
                        ? "insufficient data"
                        : r > 0.7
                        ? "strong positive"
                        : r > 0.3
                        ? "positive"
                        : r > -0.3
                        ? "near zero"
                        : r > -0.7
                        ? "negative"
                        : "strong negative"}
                    </div>
                  </div>
                  <div>
                    <div className="text-xs uppercase tracking-wider text-muted">
                      Observations
                    </div>
                    <div className="text-3xl font-mono mt-1 text-text">
                      {corrQ.data.n}
                    </div>
                    <div className="text-xs text-muted mt-1">aligned pairs</div>
                  </div>
                  <div>
                    <div className="text-xs uppercase tracking-wider text-muted">
                      Window
                    </div>
                    <div className="text-sm font-mono mt-1 text-text">
                      {fmtDate(corrQ.data.window_start)} →{" "}
                      {fmtDate(corrQ.data.window_end)}
                    </div>
                    {corrQ.data.rolling_window && (
                      <div className="text-xs text-muted mt-1">
                        rolling: {corrQ.data.rolling_window} obs
                      </div>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <section className="card p-5">
                    <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
                      Scatter — {submitted.a} vs {submitted.b}
                    </h2>
                    <div className="mt-3">
                      <ScatterChart
                        scatter={corrQ.data.scatter}
                        nameA={submitted.a}
                        nameB={submitted.b}
                      />
                    </div>
                  </section>
                  <section className="card p-5">
                    <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
                      Rolling r ({corrQ.data.rolling_window ?? 0}-obs window)
                    </h2>
                    <div className="mt-3">
                      <RollingChart rolling={corrQ.data.rolling} />
                    </div>
                  </section>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </>
  );
}
