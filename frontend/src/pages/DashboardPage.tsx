import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import { useIndicators, useSources } from "../lib/hooks";
import { fmtNumber } from "../lib/format";

function StatCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string;
  hint?: string;
  accent?: string;
}) {
  return (
    <div className="card p-5">
      <div className="text-xs uppercase tracking-wider text-muted">{label}</div>
      <div className={`mt-2 text-3xl font-semibold ${accent ?? "text-text"}`}>{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </div>
  );
}

export default function DashboardPage() {
  const { data } = useIndicators({});
  const indicators = data?.items ?? [];
  const { data: sources } = useSources();

  const totalIndicators = data?.total ?? indicators.length;
  const byCountry = new Map<string, number>();
  const byCategory = new Map<string, number>();
  for (const i of indicators) {
    if (i.country) byCountry.set(i.country, (byCountry.get(i.country) ?? 0) + 1);
    if (i.category) byCategory.set(i.category, (byCategory.get(i.category) ?? 0) + 1);
  }

  const topCountries = [...byCountry.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8);
  const topCategories = [...byCategory.entries()].sort((a, b) => b[1] - a[1]).slice(0, 8);

  return (
    <>
      <PageHeader
        title="Overview"
        subtitle="Macro coverage at a glance — across sources, countries, and categories."
      />
      <div className="px-8 py-6 space-y-8">
        <section className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard label="Indicators" value={fmtNumber(totalIndicators, 0)} accent="text-accent" />
          <StatCard label="Sources" value={fmtNumber(sources?.length ?? 0, 0)} accent="text-accent" />
          <StatCard label="Countries" value={fmtNumber(byCountry.size, 0)} />
          <StatCard label="Categories" value={fmtNumber(byCategory.size, 0)} />
        </section>

        <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="card p-6">
            <h2 className="text-sm uppercase tracking-wider text-muted">By country</h2>
            <ul className="mt-4 space-y-2">
              {topCountries.length === 0 && (
                <li className="text-sm text-muted">No indicators ingested yet.</li>
              )}
              {topCountries.map(([code, n]) => (
                <li key={code} className="flex items-center justify-between text-sm">
                  <span className="font-mono uppercase text-text">{code}</span>
                  <div className="flex-1 mx-3 h-1 bg-bg rounded overflow-hidden">
                    <div
                      className="h-full bg-accent"
                      style={{ width: `${(n / Math.max(...byCountry.values())) * 100}%` }}
                    />
                  </div>
                  <span className="text-muted tabular-nums">{n}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="card p-6">
            <h2 className="text-sm uppercase tracking-wider text-muted">By category</h2>
            <ul className="mt-4 space-y-2">
              {topCategories.length === 0 && (
                <li className="text-sm text-muted">No indicators ingested yet.</li>
              )}
              {topCategories.map(([cat, n]) => (
                <li key={cat} className="flex items-center justify-between text-sm">
                  <span className="text-text">{cat}</span>
                  <div className="flex-1 mx-3 h-1 bg-bg rounded overflow-hidden">
                    <div
                      className="h-full bg-accent2"
                      style={{ width: `${(n / Math.max(...byCategory.values())) * 100}%` }}
                    />
                  </div>
                  <span className="text-muted tabular-nums">{n}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="card p-6">
          <div className="flex items-center justify-between">
            <h2 className="text-sm uppercase tracking-wider text-muted">Data sources</h2>
            <Link
              to="/sources"
              className="text-xs text-accent hover:underline font-mono uppercase tracking-wider"
            >
              View all →
            </Link>
          </div>
          <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3">
            {(sources ?? []).map((s) => (
              <div
                key={s.code}
                className="border border-border rounded-lg p-4 hover:border-accent/50 transition-colors"
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono uppercase text-text">{s.code}</span>
                  <span
                    className={`badge ${
                      s.enabled
                        ? "bg-accent/15 text-accent"
                        : "bg-bg text-muted"
                    }`}
                  >
                    {s.enabled ? "Active" : "Off"}
                  </span>
                </div>
                <div className="mt-2 text-sm text-muted truncate">{s.name}</div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
