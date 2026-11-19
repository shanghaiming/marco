import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../components/PageHeader";
import MiniSpark from "../components/MiniSpark";
import { useIndicatorCards, useIndicatorFacets, useSources } from "../lib/hooks";
import { fmtDate } from "../lib/format";
import { cn } from "../lib/cn";

// Cards endpoint caps at 200 per page — enough for the full catalog today.
// If the catalog outgrows it, the footer note surfaces the truncation.
const FETCH_LIMIT = 200;

const COUNTRY_LABELS: Record<string, string> = {
  US: "美国",
  CN: "中国",
  EU: "欧元区",
  JP: "日本",
  GB: "英国",
  DE: "德国",
  FR: "法国",
  CA: "加拿大",
  EM: "新兴市场",
  KR: "韩国",
  IN: "印度",
  ZA: "南非",
};

const CATEGORY_LABELS: Record<string, string> = {
  inflation: "通胀",
  rates: "利率",
  yields: "国债收益率",
  yield_curve: "收益率曲线",
  real_rates: "实际利率",
  policy_rate: "政策利率",
  policy: "政策工具",
  policy_diff: "政策利率差",
  gdp: "经济增长",
  activity: "经济活动",
  industry: "工业",
  labor: "就业",
  monetary: "货币供应",
  credit: "信用",
  fx: "汇率",
  equity_index: "股指",
  commodities: "大宗商品",
  volatility: "波动率",
  survey: "景气调查",
  trade: "贸易",
  balance_of_payments: "国际收支",
  balance_sheet: "央行资产负债表",
  demographics: "人口",
};

// Sections render in this order; unknown categories fall to the tail.
const CATEGORY_ORDER = [
  "gdp",
  "activity",
  "industry",
  "labor",
  "inflation",
  "survey",
  "trade",
  "balance_of_payments",
  "monetary",
  "credit",
  "policy_rate",
  "policy",
  "policy_diff",
  "rates",
  "yields",
  "yield_curve",
  "real_rates",
  "equity_index",
  "commodities",
  "fx",
  "volatility",
  "balance_sheet",
  "demographics",
];

function countryLabel(code: string): string {
  return COUNTRY_LABELS[code] ?? code;
}

function categoryLabel(cat: string): string {
  return CATEGORY_LABELS[cat] ?? cat;
}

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

function CardItem({
  code,
  name,
  country,
  category,
  unit,
  latestValue,
  chg20d,
  spark,
  lastObserved,
}: {
  code: string;
  name: string;
  country: string | null;
  category: string | null;
  unit: string | null;
  latestValue: number | null;
  chg20d: number | null;
  spark: number[];
  lastObserved: string | null;
}) {
  const up = (chg20d ?? 0) >= 0;
  const color = chg20d === null ? "#3f4a5a" : up ? "#f87171" : "#5eead4";
  return (
    <Link
      to={`/indicators/${code}`}
      className="card p-4 flex flex-col gap-2 hover:border-accent/40 transition-colors"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-medium text-text truncate" title={name}>
            {name}
          </div>
          <div className="font-mono text-[10px] text-muted mt-0.5 truncate">{code}</div>
        </div>
        <div className="text-right shrink-0">
          <div className="font-mono text-sm text-text">{fmtVal(latestValue)}</div>
          {chg20d !== null && (
            <div className="font-mono text-[10px]" style={{ color }} title="近20个观测变动">
              {fmtDelta(chg20d)}
            </div>
          )}
        </div>
      </div>
      <MiniSpark values={spark} color={color} height={40} />
      <div className="flex items-center justify-between text-[10px] text-muted">
        <span className="truncate">{[country, unit].filter(Boolean).join(" · ")}</span>
        <span className="font-mono shrink-0">{fmtDate(lastObserved)}</span>
      </div>
    </Link>
  );
}

export default function IndicatorsPage() {
  const [q, setQ] = useState("");
  const [country, setCountry] = useState<string>("");
  const [sourceId, setSourceId] = useState<string>("");

  const params = {
    q: q || undefined,
    country: country || undefined,
    source_id: sourceId ? Number(sourceId) : undefined,
    limit: FETCH_LIMIT,
    offset: 0,
  };

  const { data, isLoading } = useIndicatorCards(params);
  const cards = data?.items ?? [];
  const total = data?.total ?? 0;
  const { data: facets } = useIndicatorFacets();
  const { data: sources } = useSources();

  // Group cards into category sections, ordered by CATEGORY_ORDER then label.
  const sections = useMemo(() => {
    const byCat = new Map<string, typeof cards>();
    cards.forEach((c) => {
      const cat = c.category || "other";
      const list = byCat.get(cat);
      if (list) list.push(c);
      else byCat.set(cat, [c]);
    });
    return [...byCat.entries()].sort((a, b) => {
      const ia = CATEGORY_ORDER.indexOf(a[0]);
      const ib = CATEGORY_ORDER.indexOf(b[0]);
      if (ia === -1 && ib === -1) return categoryLabel(a[0]).localeCompare(categoryLabel(b[0]), "zh");
      if (ia === -1) return 1;
      if (ib === -1) return -1;
      return ia - ib;
    });
  }, [cards]);

  const totalLabel = country
    ? `${countryLabel(country)} · ${total}`
    : `全部 ${total}`;

  return (
    <>
      <PageHeader
        title="指标"
        subtitle="按国家与类别浏览全部指标，图表直接可见，点击卡片查看完整历史。"
      />
      <div className="px-8 py-6 space-y-4">
        <div className="card p-4 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input
              className="input md:col-span-2"
              placeholder="搜索名称或代码…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
            <select
              className="input"
              value={sourceId}
              onChange={(e) => setSourceId(e.target.value)}
            >
              <option value="">全部数据源</option>
              {(sources ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.code}
                </option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              className={cn(
                "px-3 py-1 rounded-full text-xs border transition-colors",
                !country
                  ? "border-accent/60 bg-accent/10 text-accent"
                  : "border-line text-muted hover:text-text hover:border-muted"
              )}
              onClick={() => setCountry("")}
            >
              全部 {facets ? facets.countries.reduce((s, c) => s + c.count, 0) : ""}
            </button>
            {(facets?.countries ?? []).map((c) => (
              <button
                key={c.value}
                className={cn(
                  "px-3 py-1 rounded-full text-xs border transition-colors",
                  country === c.value
                    ? "border-accent/60 bg-accent/10 text-accent"
                    : "border-line text-muted hover:text-text hover:border-muted"
                )}
                onClick={() => setCountry(country === c.value ? "" : c.value)}
              >
                {countryLabel(c.value)}
                <span className="ml-1.5 font-mono opacity-70">{c.count}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center justify-between text-xs text-muted px-1">
          <div>
            当前范围：<span className="text-text">{totalLabel}</span> 个指标
          </div>
          {(q || country || sourceId) && (
            <button
              className="text-muted hover:text-accent"
              onClick={() => {
                setQ("");
                setCountry("");
                setSourceId("");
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
            </Link>{" "}
            页面触发同步。
          </div>
        )}

        {sections.map(([cat, list]) => (
          <section key={cat} className="space-y-2">
            <div className="flex items-center gap-2 px-1">
              <h2 className="text-sm font-medium text-text">{categoryLabel(cat)}</h2>
              <span className="text-[10px] text-muted font-mono">{list.length}</span>
              <div className="flex-1 h-px bg-line" />
            </div>
            <div
              className="grid gap-3"
              style={{ gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))" }}
            >
              {list.map((c) => (
                <CardItem
                  key={c.code}
                  code={c.code}
                  name={c.name}
                  country={c.country}
                  category={c.category}
                  unit={c.unit}
                  latestValue={c.latest_value}
                  chg20d={c.chg_20d}
                  spark={c.spark}
                  lastObserved={c.last_observed}
                />
              ))}
            </div>
          </section>
        ))}

        {!isLoading && cards.length < total && (
          <div className="card px-4 py-3 text-center text-xs text-muted">
            仅显示前 {cards.length} / {total} 个指标，请用筛选缩小范围。
          </div>
        )}
      </div>
    </>
  );
}
