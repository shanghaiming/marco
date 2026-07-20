import PageHeader from "../components/PageHeader";
import TimeSeriesChart, { Series } from "../components/TimeSeriesChart";
import { useIndicatorSeries } from "../lib/hooks";

const PALETTE = {
  accent: "#5eead4",
  accent2: "#fbbf24",
  rose: "#fb7185",
  sky: "#7dd3fc",
  violet: "#c4b5fd",
  emerald: "#86efac",
  orange: "#fdba74",
  pink: "#f9a8d4",
};

function Panel({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="card p-5">
      <div>
        <h2 className="text-sm font-semibold uppercase tracking-wider text-text">
          {title}
        </h2>
        {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
      </div>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function SeriesPanel({
  title,
  subtitle,
  series,
  height = 280,
}: {
  title: string;
  subtitle?: string;
  series: Series[];
  height?: number;
}) {
  return (
    <Panel title={title} subtitle={subtitle}>
      <TimeSeriesChart series={series} height={height} />
    </Panel>
  );
}

/** Single-hook multi-fetch: returns all observations for a list of codes. */
function useManySeries(codes: string[]) {
  const queries = codes.map((code) => useIndicatorSeries(code, { limit: 500 }));
  return queries;
}

export default function MarketsDashboardPage() {
  // Policy rates across major central banks
  const policyCodes = ["FEDFUNDS", "ECB_MRO", "BOJ_CALL_RATE", "CN_LPR_1Y"];
  const policyColors = [PALETTE.accent, PALETTE.sky, PALETTE.rose, PALETTE.orange];
  const policyQ = useManySeries(policyCodes);
  const policySeries: Series[] = policyCodes.map((code, i) => ({
    name: code === "FEDFUNDS" ? "Fed Funds" : code === "ECB_MRO" ? "ECB MRO" : code === "BOJ_CALL_RATE" ? "BoJ Call" : "PBoC LPR 1Y",
    color: policyColors[i],
    observations: policyQ[i].data?.observations ?? [],
  }));

  // US yield curve
  const yieldCodes = ["DGS2", "DGS10", "DGS30"];
  const yieldColors = [PALETTE.sky, PALETTE.accent, PALETTE.violet];
  const yieldQ = useManySeries(yieldCodes);
  const yieldSeries: Series[] = yieldCodes.map((code, i) => ({
    name: code,
    color: yieldColors[i],
    observations: yieldQ[i].data?.observations ?? [],
  }));

  // 2Y10Y spread (computed)
  const spreadQ = useIndicatorSeries("US_2Y10Y_SPREAD", { limit: 500 });
  const spreadSeries: Series[] = [
    {
      name: "2Y-10Y Spread",
      color: PALETTE.rose,
      observations: spreadQ.data?.observations ?? [],
    },
  ];

  // Commodities
  const commodityCodes = ["IMF_GOLD", "IMF_BRENT", "IMF_WTI", "IMF_COPPER", "IMF_SILVER"];
  const commodityColors = [PALETTE.accent2, PALETTE.orange, PALETTE.rose, PALETTE.violet, PALETTE.sky];
  const commodityQ = useManySeries(commodityCodes);
  const commoditySeries: Series[] = commodityCodes.map((code, i) => ({
    name: code.replace("IMF_", ""),
    color: commodityColors[i],
    observations: commodityQ[i].data?.observations ?? [],
  }));

  // FX rates
  const fxCodes = ["USDJPY", "EURUSD", "USDCNY"];
  const fxColors = [PALETTE.rose, PALETTE.sky, PALETTE.accent2];
  const fxQ = useManySeries(fxCodes);
  const fxSeries: Series[] = fxCodes.map((code, i) => ({
    name: code,
    color: fxColors[i],
    observations: fxQ[i].data?.observations ?? [],
  }));

  // Inflation comparison
  const inflationCodes = ["EA_HICP_YOY", "UK_CPI_YOY", "CN_CPI_YOY", "BOJ_M2_YOY"];
  const inflationColors = [PALETTE.sky, PALETTE.rose, PALETTE.accent2, PALETTE.violet];
  const inflationQ = useManySeries(inflationCodes);
  const inflationSeries: Series[] = inflationCodes.map((code, i) => ({
    name:
      code === "EA_HICP_YOY"
        ? "Euro Area HICP"
        : code === "UK_CPI_YOY"
        ? "UK CPI"
        : code === "CN_CPI_YOY"
        ? "China CPI"
        : "Japan M2",
    color: inflationColors[i],
    observations: inflationQ[i].data?.observations ?? [],
  }));

  // Policy differentials (derived)
  const diffCodes = ["FED_ECB_DIFF", "FED_BOJ_DIFF"];
  const diffColors = [PALETTE.accent, PALETTE.rose];
  const diffQ = useManySeries(diffCodes);
  const diffSeries: Series[] = diffCodes.map((code, i) => ({
    name: code.replace("_", " ").replace(" DIFF", " −"),
    color: diffColors[i],
    observations: diffQ[i].data?.observations ?? [],
  }));

  return (
    <>
      <PageHeader
        title="Markets Dashboard"
        subtitle="Cross-source macro: central bank rates, yield curve, commodities, FX, inflation, and carry-trade differentials."
      />
      <div className="px-8 py-6 space-y-6">
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <SeriesPanel
            title="Policy Rates"
            subtitle="Major central bank policy rates (%)"
            series={policySeries}
          />
          <SeriesPanel
            title="US Yield Curve"
            subtitle="Daily Treasury yields (%) — 2Y, 10Y, 30Y"
            series={yieldSeries}
          />
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
          <Panel
            title="2Y-10Y Spread"
            subtitle="Recession signal — inverted yield curve"
          >
            <TimeSeriesChart series={spreadSeries} height={220} />
          </Panel>
          <Panel
            title="Policy Rate Differentials"
            subtitle="Carry-trade drivers (monthly)"
          >
            <TimeSeriesChart series={diffSeries} height={220} />
          </Panel>
          <Panel
            title="Inflation Comparison"
            subtitle="CPI / HICP YoY across regions"
          >
            <TimeSeriesChart series={inflationSeries} height={220} />
          </Panel>
        </div>

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
          <SeriesPanel
            title="Commodities"
            subtitle="IMF Primary Commodity Price System (USD, monthly)"
            series={commoditySeries}
            height={300}
          />
          <SeriesPanel
            title="FX Rates"
            subtitle="Major pairs — ECB / AKShare reference rates"
            series={fxSeries}
            height={300}
          />
        </div>
      </div>
    </>
  );
}
