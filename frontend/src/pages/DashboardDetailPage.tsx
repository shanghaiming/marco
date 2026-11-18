import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import TimeSeriesChart, { type Series } from "../components/TimeSeriesChart";
import { fmtDate } from "../lib/format";
import {
  useAddPanel,
  useDashboard,
  useDeletePanel,
  useIndicators,
  useIndicatorSeries,
  useUpdateDashboard,
  useUpdatePanel,
} from "../lib/hooks";
import type { DashboardChartType, DashboardPanelOut } from "../lib/types";

const PALETTE = [
  "#5eead4",
  "#fbbf24",
  "#fb7185",
  "#7dd3fc",
  "#c4b5fd",
  "#86efac",
  "#fdba74",
  "#f9a8d4",
];

const CHART_TYPES: DashboardChartType[] = ["line", "area", "bar", "stat"];

const CHART_TYPE_LABELS: Record<DashboardChartType, string> = {
  line: "折线",
  area: "面积",
  bar: "柱状",
  stat: "数值",
};

/** Fetches series for one panel and renders it according to type. */
function PanelView({ panel, index }: { panel: DashboardPanelOut; index: number }) {
  const { data } = useIndicatorSeries(panel.indicator_code, { limit: 500 });
  const observations = data?.observations ?? [];
  const color = PALETTE[index % PALETTE.length];
  const series: Series[] = [
    {
      name: panel.title ?? panel.indicator_code,
      color,
      observations,
      type: panel.chart_type === "bar" ? "bar" : "line",
    },
  ];

  return (
    <section className="card p-5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-text truncate">
            {panel.title ?? panel.indicator_code}
          </h3>
          <div className="text-xs text-muted mt-0.5 font-mono">
            {panel.indicator_code}
            <span className="ml-2 px-1.5 py-0.5 rounded bg-bg/60 uppercase">
              {panel.chart_type}
            </span>
          </div>
        </div>
        <PanelControls panel={panel} />
      </div>
      <div className="mt-3">
        {panel.chart_type === "stat" ? (
          <StatView observations={observations} color={color} />
        ) : (
          <TimeSeriesChart series={series} height={240} />
        )}
      </div>
    </section>
  );
}

function StatView({
  observations,
  color,
}: {
  observations: { timestamp: string; value: string | null }[];
  color: string;
}) {
  if (observations.length === 0) {
    return <div className="text-muted text-sm py-12 text-center">暂无数据。</div>;
  }
  const last = observations[observations.length - 1];
  const first = observations.find((o) => o.value !== null);
  const prev = observations.length > 1 ? observations[observations.length - 2] : null;
  const value = last.value === null ? "—" : Number(last.value).toFixed(2);
  const delta =
    last.value !== null && prev && prev.value !== null && prev.value
      ? Number(last.value) - Number(prev.value)
      : null;
  return (
    <div className="flex flex-col items-start py-6">
      <div className="text-5xl font-mono font-semibold" style={{ color }}>
        {value}
      </div>
      {delta !== null && (
        <div
          className={`mt-2 text-sm font-mono ${
            delta >= 0 ? "text-emerald-400" : "text-rose-400"
          }`}
        >
          {delta >= 0 ? "▲" : "▼"} {Math.abs(delta).toFixed(3)}
          <span className="text-muted ml-2">较上一期</span>
        </div>
      )}
      {first && (
        <div className="mt-3 text-xs text-muted">
          起：{fmtDate(first.timestamp)} · 止：{fmtDate(last.timestamp)}
        </div>
      )}
    </div>
  );
}

function PanelControls({ panel }: { panel: DashboardPanelOut }) {
  const dashboardId = panel.dashboard_id;
  const update = useUpdatePanel(dashboardId, panel.id);
  const remove = useDeletePanel(dashboardId);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(panel.title ?? "");

  function applyChart(t: DashboardChartType) {
    update.mutate({ chart_type: t });
  }

  return (
    <div className="flex items-center gap-1 text-xs">
      {editing ? (
        <input
          className="input py-0.5 text-xs w-48"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          onBlur={() => {
            update.mutate({ title: title || null });
            setEditing(false);
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              update.mutate({ title: title || null });
              setEditing(false);
            }
          }}
          autoFocus
        />
      ) : (
        <button
          onClick={() => {
            setTitle(panel.title ?? "");
            setEditing(true);
          }}
          className="text-muted hover:text-text"
        >
          重命名
        </button>
      )}
      <select
        className="input py-0.5 text-xs w-20"
        value={panel.chart_type}
        onChange={(e) => applyChart(e.target.value as DashboardChartType)}
      >
        {CHART_TYPES.map((t) => (
          <option key={t} value={t}>
            {CHART_TYPE_LABELS[t]}
          </option>
        ))}
      </select>
      <button
        onClick={() => remove.mutate(panel.id)}
        className="text-danger hover:underline"
      >
        移除
      </button>
    </div>
  );
}

function AddPanelForm({ dashboardId }: { dashboardId: number }) {
  const indicators = useIndicators({ limit: 1000 });
  const addPanel = useAddPanel(dashboardId);
  const [code, setCode] = useState("");
  const [chartType, setChartType] = useState<DashboardChartType>("line");
  const [err, setErr] = useState<string | null>(null);

  const indicatorOptions = useMemo(() => {
    const items = indicators.data?.items ?? [];
    return [...items].sort((a, b) => a.code.localeCompare(b.code));
  }, [indicators.data]);

  async function handleAdd() {
    if (!code) return;
    setErr(null);
    try {
      await addPanel.mutateAsync({
        indicator_code: code,
        chart_type: chartType,
      });
      setCode("");
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErr(detail ?? "添加面板失败");
    }
  }

  return (
    <div className="card p-5 space-y-3">
      <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
        添加面板
      </h2>
      <div className="flex flex-wrap gap-2">
        <select
          className="input flex-1 min-w-[240px]"
          value={code}
          onChange={(e) => setCode(e.target.value)}
        >
          <option value="">选择指标…</option>
          {indicatorOptions.map((i) => (
            <option key={i.code} value={i.code}>
              {i.code} — {i.name}
            </option>
          ))}
        </select>
        <select
          className="input w-28"
          value={chartType}
          onChange={(e) => setChartType(e.target.value as DashboardChartType)}
        >
          {CHART_TYPES.map((t) => (
            <option key={t} value={t}>
              {CHART_TYPE_LABELS[t]}
            </option>
          ))}
        </select>
        <button
          onClick={handleAdd}
          disabled={!code || addPanel.isPending}
          className="btn-primary"
        >
          {addPanel.isPending ? "添加中…" : "添加"}
        </button>
      </div>
      {err && <div className="text-xs text-danger">{err}</div>}
      {indicators.isLoading && (
        <div className="text-xs text-muted">正在加载指标列表…</div>
      )}
    </div>
  );
}

export default function DashboardDetailPage() {
  const { id } = useParams<{ id: string }>();
  const dashboardId = id ? Number(id) : undefined;
  const { data, isLoading } = useDashboard(dashboardId);
  const updateDash = useUpdateDashboard(dashboardId ?? 0);
  const [editingName, setEditingName] = useState(false);
  const [nameDraft, setNameDraft] = useState("");

  if (isLoading) {
    return (
      <>
        <PageHeader title="看板" />
        <div className="px-8 py-12 text-center text-muted">加载中…</div>
      </>
    );
  }

  if (!data) {
    return (
      <>
        <PageHeader title="未找到看板" />
        <div className="px-8 py-12 text-center text-muted">
          <Link to="/dashboards" className="text-accent hover:underline">
            ← 返回看板列表
          </Link>
        </div>
      </>
    );
  }

  const sortedPanels = [...data.panels].sort(
    (a, b) => a.position - b.position || a.id - b.id
  );

  async function saveName() {
    if (!nameDraft.trim() || nameDraft === data?.name) {
      setEditingName(false);
      return;
    }
    try {
      await updateDash.mutateAsync({ name: nameDraft.trim() });
      setEditingName(false);
    } catch {
      // leave editor open on error
    }
  }

  return (
    <>
      <PageHeader
        title={
          editingName ? (
            <input
              className="input text-3xl py-1"
              value={nameDraft}
              onChange={(e) => setNameDraft(e.target.value)}
              onBlur={saveName}
              onKeyDown={(e) => {
                if (e.key === "Enter") saveName();
                if (e.key === "Escape") setEditingName(false);
              }}
              autoFocus
            />
          ) : (
            <button
              onClick={() => {
                setNameDraft(data.name);
                setEditingName(true);
              }}
              className="text-left hover:text-accent"
              title="点击重命名"
            >
              {data.name}
            </button>
          )
        }
        subtitle={
          <Link to="/dashboards" className="hover:underline">
            ← 全部看板
          </Link>
        }
      />
      <div className="px-8 py-6 space-y-6">
        {data.description && (
          <p className="text-sm text-muted">{data.description}</p>
        )}

        <AddPanelForm dashboardId={data.id} />

        {sortedPanels.length === 0 ? (
          <div className="card p-12 text-center text-muted">
            还没有面板，在上方添加。
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {sortedPanels.map((p, i) => (
              <PanelView key={p.id} panel={p} index={i} />
            ))}
          </div>
        )}
      </div>
    </>
  );
}
