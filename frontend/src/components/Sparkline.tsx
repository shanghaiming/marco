import ReactECharts from "echarts-for-react";
import type { ObservationPoint } from "../lib/types";

interface Props {
  observations: ObservationPoint[];
  height?: number;
  color?: string;
}

export default function Sparkline({ observations, height = 60, color = "#5eead4" }: Props) {
  const pts = observations
    .filter((o) => o.value !== null)
    .map((o) => [new Date(o.timestamp).getTime(), Number(o.value)]);
  if (pts.length < 2) {
    return <div className="text-muted text-xs">no data</div>;
  }
  return (
    <ReactECharts
      style={{ height, width: "100%" }}
      option={{
        grid: { top: 2, right: 0, bottom: 2, left: 0 },
        xAxis: { type: "time", show: false },
        yAxis: { type: "value", show: false, scale: true },
        series: [
          {
            type: "line",
            data: pts,
            showSymbol: false,
            smooth: true,
            lineStyle: { color, width: 1.5 },
            areaStyle: { opacity: 0.15, color },
          },
        ],
        tooltip: { show: false },
      }}
      opts={{ renderer: "svg" }}
    />
  );
}
