import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { useIndicators, useSources } from "../lib/hooks";
import { fmtDate } from "../lib/format";
import { cn } from "../lib/cn";

const PAGE_SIZE = 50;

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

  const { data, isLoading } = useIndicators(params);
  const indicators = data?.items ?? [];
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
    indicators.forEach((i) => i.category && s.add(i.category));
    return [...s].sort();
  }, [indicators]);
  const countries = useMemo(() => {
    const s = new Set<string>();
    indicators.forEach((i) => i.country && s.add(i.country));
    return [...s].sort();
  }, [indicators]);

  function resetPaging() {
    setVisibleCount(PAGE_SIZE);
  }

  return (
    <>
      <PageHeader
        title="Indicators"
        subtitle="Browse the full catalog of ingested macro series."
      />
      <div className="px-8 py-6 space-y-4">
        <div className="card p-4 grid grid-cols-1 md:grid-cols-5 gap-3">
          <input
            className="input md:col-span-2"
            placeholder="Search name or code…"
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
            <option value="">All categories</option>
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
            <option value="">All countries</option>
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
            <option value="">All sources</option>
            {(sources ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.code}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center justify-between text-xs text-muted px-1">
          <div>
            Showing <span className="text-text font-mono">{indicators.length}</span> of{" "}
            <span className="text-text font-mono">{total}</span> indicator
            {total === 1 ? "" : "s"}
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
              Clear filters
            </button>
          )}
        </div>

        <div className="card overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-bg/60 text-xs uppercase tracking-wider text-muted">
              <tr>
                <th className="text-left px-4 py-3 font-medium">Code</th>
                <th className="text-left px-4 py-3 font-medium">Name</th>
                <th className="text-left px-4 py-3 font-medium">Country</th>
                <th className="text-left px-4 py-3 font-medium">Category</th>
                <th className="text-left px-4 py-3 font-medium">Source</th>
                <th className="text-left px-4 py-3 font-medium">Freq</th>
                <th className="text-left px-4 py-3 font-medium">Last observed</th>
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-muted">
                    Loading…
                  </td>
                </tr>
              )}
              {!isLoading && indicators.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-muted">
                    No indicators match. Trigger a sync from{" "}
                    <Link to="/sources" className="text-accent hover:underline">
                      Sources
                    </Link>
                    .
                  </td>
                </tr>
              )}
              {indicators.map((i) => (
                <tr
                  key={i.code}
                  className={cn(
                    "border-t border-border hover:bg-bg/40 transition-colors"
                  )}
                >
                  <td className="px-4 py-3">
                    <Link
                      to={`/indicators/${i.code}`}
                      className="font-mono text-accent hover:underline"
                    >
                      {i.code}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <Link to={`/indicators/${i.code}`} className="text-text hover:text-accent">
                      {i.name}
                    </Link>
                  </td>
                  <td className="px-4 py-3">
                    <span className="badge bg-bg text-muted">
                      {i.country ?? "—"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted">{i.category ?? "—"}</td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">
                    {i.source_id ? (sourceCodeById[i.source_id] ?? `#${i.source_id}`) : "—"}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">{i.frequency}</td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">
                    {fmtDate(i.last_observed)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {indicators.length < total && (
            <div className="border-t border-border px-4 py-3 text-center">
              <button
                className="btn-ghost text-xs"
                onClick={() => setVisibleCount((v) => v + PAGE_SIZE)}
              >
                Load more ({total - indicators.length} remaining)
              </button>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
