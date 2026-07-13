import { useMemo } from "react"
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

/** Spec the agent emits in ```chart fenced blocks (documented in its prompt). */
export interface ChartSpec {
  type: "line" | "bar" | "area" | "pie"
  xKey: string
  series: { key: string; label?: string }[]
  data: Record<string, unknown>[]
  title?: string
}

/** Parse + validate a chart block's JSON. Exported for unit tests. */
export function parseChartSpec(source: string): ChartSpec | null {
  try {
    const spec = JSON.parse(source)
    const validType = ["line", "bar", "area", "pie"].includes(spec?.type)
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

/**
 * Axis labels for ISO dates at their aggregation grain (per the agent's
 * prompt contract): "2026-04" -> "Apr 2026", "2026-04-15" -> "Apr 15".
 * Anything else passes through. Exported for unit tests.
 */
export function formatAxisLabel(value: unknown): string {
  const text = String(value ?? "")
  const month = /^(\d{4})-(\d{2})$/.exec(text)
  if (month) {
    const date = new Date(Number(month[1]), Number(month[2]) - 1, 1)
    return date.toLocaleDateString("en-US", { month: "short", year: "numeric" })
  }
  const day = /^(\d{4})-(\d{2})-(\d{2})/.exec(text)
  if (day) {
    const date = new Date(Number(day[1]), Number(day[2]) - 1, Number(day[3]))
    return date.toLocaleDateString("en-US", { month: "short", day: "numeric" })
  }
  return text
}

/** Compact tick values: 8421.5 -> "8.4K"; small values keep their digits. */
export function formatTickNumber(value: unknown): string {
  const n = Number(value)
  if (!Number.isFinite(n)) return String(value ?? "")
  if (Math.abs(n) >= 1000) {
    return new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(
      n,
    )
  }
  return n.toLocaleString("en-US")
}

/** Exact values for tooltips. Exported for unit tests. */
export function formatTooltipNumber(value: unknown): string {
  const n = Number(value)
  return Number.isFinite(n)
    ? n.toLocaleString("en-US", { maximumFractionDigits: 2 })
    : String(value ?? "")
}

/** Legend entries share the axis-label formatting (dates pass through). */
export function legendText(value: unknown) {
  return <span style={{ fontSize: 12 }}>{formatAxisLabel(value)}</span>
}

const SERIES_COLORS = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
]

const AXIS_STYLE = { fontSize: 11, fill: "var(--muted-foreground)" }

const TOOLTIP_STYLE = {
  borderRadius: "0.5rem",
  border: "1px solid var(--border)",
  background: "var(--popover)",
  fontSize: 12,
}

function PieBlock({ spec }: { spec: ChartSpec }) {
  const valueKey = spec.series[0].key
  return (
    <PieChart>
      <Tooltip contentStyle={TOOLTIP_STYLE} formatter={formatTooltipNumber} />
      <Legend verticalAlign="bottom" formatter={legendText} />
      <Pie
        data={spec.data}
        dataKey={valueKey}
        nameKey={spec.xKey}
        innerRadius="45%"
        outerRadius="75%"
        paddingAngle={2}
        strokeWidth={0}
      >
        {spec.data.map((row, i) => (
          <Cell key={String(row[spec.xKey] ?? i)} fill={SERIES_COLORS[i % SERIES_COLORS.length]} />
        ))}
      </Pie>
    </PieChart>
  )
}

function CartesianBlock({ spec }: { spec: ChartSpec }) {
  const ChartComponent =
    spec.type === "bar" ? BarChart : spec.type === "area" ? AreaChart : LineChart
  return (
    <ChartComponent data={spec.data} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
      <XAxis
        dataKey={spec.xKey}
        tick={AXIS_STYLE}
        tickLine={false}
        axisLine={false}
        tickFormatter={formatAxisLabel}
      />
      <YAxis
        tick={AXIS_STYLE}
        tickLine={false}
        axisLine={false}
        width={56}
        tickFormatter={formatTickNumber}
      />
      <Tooltip
        contentStyle={TOOLTIP_STYLE}
        labelFormatter={formatAxisLabel}
        formatter={formatTooltipNumber}
      />
      {spec.series.length > 1 && <Legend verticalAlign="bottom" formatter={legendText} />}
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
  )
}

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
          {spec.type === "pie" ? <PieBlock spec={spec} /> : <CartesianBlock spec={spec} />}
        </ResponsiveContainer>
      </div>
    </figure>
  )
}
