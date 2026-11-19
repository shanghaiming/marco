import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import MiniSpark from "../components/MiniSpark";
import { useIndicatorCards, useSources } from "../lib/hooks";
import { fmtDate } from "../lib/format";
import { cn } from "../lib/cn";

const PAGE_SIZE = 48;

function fmtVal(v: number | null): string {
  if (v === null || v === undefined || !isFinite(v)) return "—";
  return v.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function fmtDelta(v: number | null): string {
  if (v === null || v === undefined || !isFinite(v)) return "";
  return `${v >= 0 ? "+" : ""}${v.toFixed(2)}`;
}

export default function IndicatorsPage() {
  const [q, setQ] = useState("");
  const [category, setCategory] = useState<string>("");
  const [country, setCountry] = useState<string>("");
  const [sourceId, setSourceId] = useState<string>("");
  const [visibleCount, setVisibleCount] = useState<number>(PAGE_SIZE);

  const params = {
    q: q || undefined,
    category: category || undefined,
    country: country || undefined,
    source_id: sourceId ? Number(sourceId) : undefined,
    limit: visibleCount,
    offset: 0,
  };

  const { data, isLoading } = useIndicatorCards(params);
  const cards = data?.items ?? [];
  const total = data?.total ?? 0;
  const { data: sources } = useSources();

  const sourceCodeById = useMemo(() => {
    const m: Record<number, string> = {};
    (sources ?? []).forEach((s) => {
      m[s.id] = s.code;
    });
    return m;
  }, [sources]);

  const categories = useMemo(() => {
    const s = new Set<string>();
    cards.forEach((c) => c.category && s.add(c.category));
    return [...s].sort();
  }, [cards]);
  const countries = useMemo(() => {
    const s = new Set<string>();
    cards.forEach((c) => c.country && s.add(c.country));
    return [...s].sort();
  }, [cards]);

  function resetPaging() {
    setVisibleCount(PAGE_SIZE);
  }

  return (
    <>
      <PageHeader title="指标" subtitle="全部指标一览，图表直接可见，点击卡片查看完整历史。" />
      <div className="px-8 py-6 space-y-4">
        <div className="card p-4 grid grid-cols-1 md:grid-cols-5 gap-3">
          <input
            className="input md:col-span-2"
            placeholder="搜索名称或代码…"
            value={q}
            onChange={(e) => {
              setQ(e.target.value);
              resetPaging();
            }}
          />
          <select
            className="input"
            value={category}
            onChange={(e) => {
              setCategory(e.target.value);
              resetPaging();
            }}
          >
            <option value="">全部类别</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            className="input"
            value={country}
            onChange={(e) => {
              setCountry(e.target.value);
              resetPaging();
            }}
          >
            <option value="">全部国家/地区</option>
            {countries.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select
            className="input"
            value={sourceId}
            onChange={(e) => {
              setSourceId(e.target.value);
              resetPaging();
            }}
          >
            <option value="">全部数据源</option>
            {(sources ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.code}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center justify-between text-xs text-muted px-1">
          <div>
            显示 <span className="text-text font-mono">{cards.length}</span> /{" "}
            <span className="text-text font-mono">{total}</span> 个指标
          </div>
          {(q || category || country || sourceId) && (
            <button
              className="text-muted hover:text-accent"
              onClick={() => {
                setQ("");
                setCategory("");
                setCountry("");
                setSourceId("");
                resetPaging();
              }}
            >
              清除筛选
            </button>
          )}
        </div>

        {isLoading && (
          <div className="card px-4 py-16 text-center text-muted">加载中…</div>
        )}

        {!isLoading && cards.length === 0 && (
          <div className="card px-4 py-16 text-center text-muted">
            没有匹配的指标。可前往{" "}
            <Link to="/sources" className="text-accent hover:underline">
              数据源
            </Link>
            页面触发同步。
          </div>
        )}

        <div
          className="grid gap-3"
          style={{ gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))" }}
        >
          {cards.map((c) => {
            const up = (c.chg_20d ?? 0) >= 0;
            const color = c.chg_20d === null ? "#3f4a5a" : up ? "#f87171" : "#5eead4";
            return (
              <Link
                key={c.code}
                to={`/indicators/${c.code}`}
                className="card p-4 flex flex-col gap-2 hover:border-accent/40 transition-colors"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-text truncate" title={c.name}>
                      {c.name}
                    </div>
                    <div className="font-mono text-[10px] text-muted mt-0.5 truncate">
                      {c.code}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="font-mono text-sm text-text">
                      {fmtVal(c.latest_value)}
                    </div>
                    {c.chg_20d !== null && (
                      <div
                        className="font-mono text-[10px]"
                        style={{ color }}
                        title="近20个观测变动"
                      >
                        {fmtDelta(c.chg_20d)}
                      </div>
                    )}
                  </div>
                </div>
                <MiniSpark values={c.spark} color={color} height={40} />
                <div className="flex items-center justify-between text-[10px] text-muted">
                  <span className="truncate">
                    {[c.country, c.category, c.unit].filter(Boolean).join(" · ")}
                  </span>
                  <span className="font-mono shrink-0">
                    {fmtDate(c.last_observed)}
                  </span>
                </div>
              </Link>
            );
          })}
        </div>

        {cards.length < total && (
          <div className="card px-4 py-3 text-center">
            <button
              className="btn-ghost text-xs"
              onClick={() => setVisibleCount((v) => v + PAGE_SIZE)}
            >
              加载更多（还剩 {total - cards.length} 个）
            </button>
          </div>
        )}
      </div>
    </>
  );
}
