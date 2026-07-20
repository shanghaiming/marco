import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { useIndicators, useSources } from "../lib/hooks";
import { fmtDate } from "../lib/format";
import { cn } from "../lib/cn";

export default function IndicatorsPage() {
  const [q, setQ] = useState("");
  const [category, setCategory] = useState<string>("");
  const [country, setCountry] = useState<string>("");
  const [sourceId, setSourceId] = useState<string>("");

  const { data: indicators, isLoading } = useIndicators({
    q: q || undefined,
    category: category || undefined,
    country: country || undefined,
    source_id: sourceId ? Number(sourceId) : undefined,
  });
  const { data: sources } = useSources();

  const categories = useMemo(() => {
    const s = new Set<string>();
    (indicators ?? []).forEach((i) => i.category && s.add(i.category));
    return [...s].sort();
  }, [indicators]);
  const countries = useMemo(() => {
    const s = new Set<string>();
    (indicators ?? []).forEach((i) => i.country && s.add(i.country));
    return [...s].sort();
  }, [indicators]);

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
            onChange={(e) => setQ(e.target.value)}
          />
          <select className="input" value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">All categories</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select className="input" value={country} onChange={(e) => setCountry(e.target.value)}>
            <option value="">All countries</option>
            {countries.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <select className="input" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
            <option value="">All sources</option>
            {(sources ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.code}
              </option>
            ))}
          </select>
        </div>

        <div className="card overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-bg/60 text-xs uppercase tracking-wider text-muted">
              <tr>
                <th className="text-left px-4 py-3 font-medium">Code</th>
                <th className="text-left px-4 py-3 font-medium">Name</th>
                <th className="text-left px-4 py-3 font-medium">Country</th>
                <th className="text-left px-4 py-3 font-medium">Category</th>
                <th className="text-left px-4 py-3 font-medium">Freq</th>
                <th className="text-left px-4 py-3 font-medium">Last observed</th>
              </tr>
            </thead>
            <tbody>
              {isLoading && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-muted">
                    Loading…
                  </td>
                </tr>
              )}
              {!isLoading && (indicators ?? []).length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-muted">
                    No indicators yet. Trigger a sync from{" "}
                    <Link to="/sources" className="text-accent hover:underline">
                      Sources
                    </Link>
                    .
                  </td>
                </tr>
              )}
              {(indicators ?? []).map((i) => (
                <tr
                  key={i.code}
                  className={cn(
                    "border-t border-border hover:bg-bg/40 transition-colors cursor-pointer"
                  )}
                  onClick={() => (window.location.href = `/indicators/${i.code}`)}
                >
                  <td className="px-4 py-3">
                    <Link
                      to={`/indicators/${i.code}`}
                      className="font-mono text-accent hover:underline"
                    >
                      {i.code}
                    </Link>
                  </td>
                  <td className="px-4 py-3 text-text">{i.name}</td>
                  <td className="px-4 py-3">
                    <span className="badge bg-bg text-muted">
                      {i.country ?? "—"}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-muted">{i.category ?? "—"}</td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">{i.frequency}</td>
                  <td className="px-4 py-3 font-mono text-xs text-muted">
                    {fmtDate(i.last_observed)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
