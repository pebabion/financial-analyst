import { useMemo } from "react"
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

/** Spec the agent emits in ```chart fenced blocks (documented in its prompt). */
export interface ChartSpec {
  type: "line" | "bar" | "area"
  xKey: string
  series: { key: string; label?: string }[]
  data: Record<string, unknown>[]
  title?: string
}

/** Parse + validate a chart block's JSON. Exported for unit tests. */
export function parseChartSpec(source: string): ChartSpec | null {
  try {
    const spec = JSON.parse(source)
    const validType = ["line", "bar", "area"].includes(spec?.type)
    const validShape =
      typeof spec?.xKey === "string" &&
      Array.isArray(spec?.series) &&
      spec.series.length > 0 &&
      spec.series.every((s: { key?: unknown }) => typeof s?.key === "string") &&
      Array.isArray(spec?.data) &&
      spec.data.length > 0
    return validType && validShape ? (spec as ChartSpec) : null
  } catch {
    return null
  }
}

const SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
]

const AXIS_STYLE = { fontSize: 11, fill: "var(--muted-foreground)" }

/**
 * Renders the agent's ```chart blocks as themed recharts figures. While a
 * block is still streaming its JSON won't parse — show a quiet placeholder
 * that resolves once the block completes.
 */
export function ChartBlock({ source }: { source: string }) {
  const spec = useMemo(() => parseChartSpec(source), [source])

  if (!spec) {
    return (
      <div
        data-slot="chart-placeholder"
        className="my-3 flex h-40 items-center justify-center rounded-xl border border-border bg-card type-caption motion-safe:animate-pulse"
      >
        Preparing chart…
      </div>
    )
  }

  const ChartComponent =
    spec.type === "bar" ? BarChart : spec.type === "area" ? AreaChart : LineChart

  return (
    <figure
      data-slot="chart-block"
      className="my-3 overflow-hidden rounded-xl border border-border bg-card shadow-card"
    >
      {spec.title && (
        <figcaption className="border-border/60 border-b bg-muted/40 px-3.5 py-2 font-medium type-caption">
          {spec.title}
        </figcaption>
      )}
      <div className="h-56 w-full px-2 pt-3 pb-1">
        <ResponsiveContainer width="100%" height="100%">
          <ChartComponent data={spec.data} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
            <XAxis dataKey={spec.xKey} tick={AXIS_STYLE} tickLine={false} axisLine={false} />
            <YAxis tick={AXIS_STYLE} tickLine={false} axisLine={false} width={56} />
            <Tooltip
              contentStyle={{
                borderRadius: "0.5rem",
                border: "1px solid var(--border)",
                background: "var(--popover)",
                fontSize: 12,
              }}
            />
            {spec.series.map((s, i) => {
              const color = SERIES_COLORS[i % SERIES_COLORS.length]
              if (spec.type === "bar") {
                return (
                  <Bar
                    key={s.key}
                    dataKey={s.key}
                    name={s.label ?? s.key}
                    fill={color}
                    radius={[4, 4, 0, 0]}
                  />
                )
              }
              if (spec.type === "area") {
                return (
                  <Area
                    key={s.key}
                    dataKey={s.key}
                    name={s.label ?? s.key}
                    stroke={color}
                    fill={color}
                    fillOpacity={0.15}
                    strokeWidth={2}
                  />
                )
              }
              return (
                <Line
                  key={s.key}
                  dataKey={s.key}
                  name={s.label ?? s.key}
                  stroke={color}
                  strokeWidth={2}
                  dot={false}
                />
              )
            })}
          </ChartComponent>
        </ResponsiveContainer>
      </div>
    </figure>
  )
}
