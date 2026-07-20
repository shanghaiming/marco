import ReactECharts from "echarts-for-react";
import { ObservationPoint } from "../lib/types";

export interface Series {
  name: string;
  color: string;
  observations: ObservationPoint[];
  yAxis?: number; // 0 = left, 1 = right
  type?: "line" | "bar";
}

interface Props {
  series: Series[];
  height?: number;
  y2Axis?: boolean; // show right axis
  yMin?: number | ((min: number) => number);
  yMax?: number | ((max: number) => number);
}

function toPoints(obs: ObservationPoint[]): [number, number][] {
  return obs
    .filter((o) => o.value !== null && o.value !== "")
    .map((o) => [new Date(o.timestamp).getTime(), Number(o.value)]);
}

export default function TimeSeriesChart({
  series,
  height = 280,
  y2Axis = false,
}: Props) {
  const valid = series.filter((s) => s.observations.length > 0);
  if (valid.length === 0) {
    return <div className="text-muted text-sm py-12 text-center">No data yet.</div>;
  }

  const yAxes: any[] = [
    {
      type: "value",
      scale: true,
      axisLine: { show: false },
      splitLine: { lineStyle: { color: "rgba(255,255,255,0.05)" } },
      axisLabel: { color: "#94a3b8", fontSize: 10 },
    },
  ];
  if (y2Axis) {
    yAxes.push({
      type: "value",
      scale: true,
      axisLine: { show: false },
      splitLine: { show: false },
      axisLabel: { color: "#94a3b8", fontSize: 10 },
    });
  }

  return (
    <ReactECharts
      style={{ height, width: "100%" }}
      option={{
        grid: { top: 24, right: y2Axis ? 40 : 16, bottom: 28, left: 50 },
        xAxis: {
          type: "time",
          axisLine: { lineStyle: { color: "rgba(255,255,255,0.1)" } },
          axisLabel: { color: "#94a3b8", fontSize: 10 },
        },
        yAxis: yAxes,
        tooltip: {
          trigger: "axis",
          backgroundColor: "rgba(15,23,42,0.95)",
          borderColor: "rgba(255,255,255,0.1)",
          textStyle: { color: "#e2e8f0", fontSize: 11 },
        },
        legend: {
          top: 0,
          textStyle: { color: "#cbd5e1", fontSize: 11 },
          itemWidth: 12,
          itemHeight: 8,
        },
        series: valid.map((s) => ({
          name: s.name,
          type: s.type ?? "line",
          data: toPoints(s.observations),
          showSymbol: false,
          smooth: false,
          yAxisIndex: s.yAxis ?? 0,
          lineStyle: { color: s.color, width: 1.8 },
          itemStyle: { color: s.color },
          areaStyle:
            s.type === "bar"
              ? { color: s.color, opacity: 0.6 }
              : undefined,
        })),
      }}
      opts={{ renderer: "svg" }}
    />
  );
}
