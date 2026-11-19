interface Props {
  values: number[];
  width?: number;
  height?: number;
  color?: string;
  fill?: boolean;
}

/**
 * Pure-SVG sparkline for inline card use — no chart library, one <svg> per
 * card. Renders nothing meaningful below 2 points.
 */
export default function MiniSpark({
  values,
  width = 120,
  height = 36,
  color = "#5eead4",
  fill = true,
}: Props) {
  const pts = values.filter((v) => v !== null && isFinite(v));
  if (pts.length < 2) {
    return (
      <svg width={width} height={height} aria-hidden>
        <line
          x1={0}
          y1={height / 2}
          x2={width}
          y2={height / 2}
          stroke="#3f4a5a"
          strokeWidth={1}
          strokeDasharray="3 3"
        />
      </svg>
    );
  }
  const lo = Math.min(...pts);
  const hi = Math.max(...pts);
  const span = hi - lo || 1;
  const pad = 2;
  const h = height - pad * 2;
  const step = width / (pts.length - 1);
  const xy = pts.map((v, i) => {
    const x = i * step;
    const y = pad + h - ((v - lo) / span) * h;
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });
  const line = `M${xy.join(" L")}`;
  const area = `${line} L${width},${height} L0,${height} Z`;
  const lastY = pad + h - ((pts[pts.length - 1] - lo) / span) * h;
  return (
    <svg width={width} height={height} aria-hidden>
      {fill && <path d={area} fill={color} opacity={0.12} />}
      <path d={line} fill="none" stroke={color} strokeWidth={1.4} />
      <circle cx={width} cy={lastY} r={1.8} fill={color} />
    </svg>
  );
}
