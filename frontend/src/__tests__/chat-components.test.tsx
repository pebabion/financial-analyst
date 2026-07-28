import type { Thread } from "@langchain/langgraph-sdk"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import {
  ChartBlock,
  formatAxisLabel,
  formatTickNumber,
  formatTooltipNumber,
  legendText,
  parseChartSpec,
  pieSlices,
} from "@/components/chat/ChartBlock"
import { toolActivityLabel, toolStepLabel } from "@/components/chat/StepsTimeline"
import { isNumericText, TableCard } from "@/components/chat/TableCard"
import { groupThreads } from "@/components/chat/ThreadList"

describe("finance agent tool labels", () => {
  it("presents both exposed tools with user-facing labels", () => {
    expect(toolActivityLabel("execute_postgres_sql_query")).toBe("Querying your financial data…")
    expect(toolStepLabel("execute_postgres_sql_query")).toBe("Querying your financial data")
    expect(toolActivityLabel("search_web")).toBe("Searching the web…")
    expect(toolStepLabel("search_web")).toBe("Searching the web")
  })
})

describe("isNumericText", () => {
  it("accepts money, counts, deltas, and percentages", () => {
    for (const value of ["$2,318.96", "34", "-$5.00", "+12", "(1.2%)", "0.5"]) {
      expect(isNumericText(value), value).toBe(true)
    }
  })

  it("rejects labels, dates, and masked account numbers", () => {
    for (const value of ["Essential Savings", "2026-06-01", "••7415", "", "Total: $5"]) {
      expect(isNumericText(value), value).toBe(false)
    }
  })
})

describe("TableCard", () => {
  function renderCard() {
    return render(
      <TableCard>
        <thead>
          <tr>
            <th>Account</th>
            <th>Spent</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>Checking</td>
            <td>$2,183.97</td>
          </tr>
          <tr>
            <td>Savings</td>
            <td>$382.33</td>
          </tr>
        </tbody>
      </TableCard>,
    )
  }

  it("right-aligns numeric columns including their header", () => {
    renderCard()
    expect(screen.getByRole("cell", { name: "$2,183.97" })).toHaveClass("text-right", "numeric")
    expect(screen.getByRole("columnheader", { name: "Spent" })).toHaveClass("text-right")
    // Text columns stay left-aligned.
    expect(screen.getByRole("cell", { name: "Checking" })).not.toHaveClass("text-right")
  })

  it("copies the table as TSV", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    vi.stubGlobal("navigator", { ...navigator, clipboard: { writeText } })
    renderCard()

    await userEvent.click(screen.getByRole("button", { name: "Copy table" }))
    expect(writeText).toHaveBeenCalledWith("Account\tSpent\nChecking\t$2,183.97\nSavings\t$382.33")
    vi.unstubAllGlobals()
  })
})

describe("groupThreads", () => {
  const thread = (id: string, updatedAt: string): Thread =>
    ({ thread_id: id, updated_at: updatedAt, values: null, metadata: {} }) as unknown as Thread

  it("buckets threads by recency", () => {
    const now = new Date("2026-07-11T18:00:00")
    const groups = groupThreads(
      [
        thread("today", "2026-07-11T09:00:00"),
        thread("yesterday", "2026-07-10T23:00:00"),
        thread("thisWeek", "2026-07-06T12:00:00"),
        thread("old", "2026-06-01T12:00:00"),
      ],
      now,
    )
    expect(groups.map((g) => g.label)).toEqual(["Today", "Yesterday", "Previous 7 days", "Earlier"])
    expect(groups.map((g) => g.threads.map((t) => t.thread_id))).toEqual([
      ["today"],
      ["yesterday"],
      ["thisWeek"],
      ["old"],
    ])
  })

  it("omits empty groups", () => {
    const now = new Date("2026-07-11T18:00:00")
    expect(groupThreads([thread("a", "2026-07-11T09:00:00")], now).map((g) => g.label)).toEqual([
      "Today",
    ])
    expect(groupThreads([], now)).toEqual([])
  })
})

const SPEC = JSON.stringify({
  type: "line",
  title: "Monthly spending",
  xKey: "month",
  series: [{ key: "total", label: "Spent" }],
  data: [
    { month: "2026-04", total: 8421.5 },
    { month: "2026-05", total: 9032.11 },
  ],
})

describe("parseChartSpec", () => {
  it("accepts a valid spec", () => {
    expect(parseChartSpec(SPEC)?.type).toBe("line")
  })

  it("rejects partial JSON (still streaming), wrong types, and empty data", () => {
    expect(parseChartSpec(SPEC.slice(0, 40))).toBeNull()
    expect(
      parseChartSpec(
        JSON.stringify({ type: "scatter", xKey: "m", series: [{ key: "t" }], data: [{}] }),
      ),
    ).toBeNull()
    expect(
      parseChartSpec(JSON.stringify({ type: "bar", xKey: "m", series: [], data: [{}] })),
    ).toBeNull()
    expect(
      parseChartSpec(JSON.stringify({ type: "bar", xKey: "m", series: [{ key: "t" }], data: [] })),
    ).toBeNull()
  })
})

describe("ChartBlock", () => {
  it("renders a themed figure with the title for a valid spec", () => {
    render(<ChartBlock source={SPEC} />)
    const figure = screen.getByRole("figure")
    expect(figure).toHaveAttribute("data-slot", "chart-block")
    expect(screen.getByText("Monthly spending")).toBeInTheDocument()
  })

  it("renders area and multi-series specs", () => {
    const spec = JSON.stringify({
      type: "area",
      xKey: "month",
      series: [{ key: "in" }, { key: "out" }],
      data: [{ month: "2026-04", in: 5000, out: 4200 }],
    })
    render(<ChartBlock source={spec} />)
    expect(screen.getByRole("figure")).toHaveAttribute("data-slot", "chart-block")
  })

  it("shows a quiet placeholder while the block is still streaming", () => {
    render(<ChartBlock source={SPEC.slice(0, 40)} />)
    expect(screen.getByText("Preparing chart…")).toBeInTheDocument()
  })
})

describe("formatAxisLabel", () => {
  it("formats ISO months and days per the prompt contract", () => {
    expect(formatAxisLabel("2026-04")).toBe("Apr 2026")
    expect(formatAxisLabel("2026-04-15")).toBe("Apr 15")
  })

  it("passes non-date labels through", () => {
    expect(formatAxisLabel("housing")).toBe("housing")
    expect(formatAxisLabel(2026)).toBe("2026")
    expect(formatAxisLabel(null)).toBe("")
  })
})

describe("formatTickNumber", () => {
  it("compacts thousands and keeps small values readable", () => {
    expect(formatTickNumber(8421.5)).toBe("8.4K")
    expect(formatTickNumber(-125000)).toBe("-125K")
    expect(formatTickNumber(42)).toBe("42")
    expect(formatTickNumber("n/a")).toBe("n/a")
  })
})

describe("ChartBlock pie", () => {
  it("accepts and renders composition specs", () => {
    const spec = JSON.stringify({
      type: "pie",
      title: "Where the money goes",
      xKey: "category",
      series: [{ key: "total" }],
      data: [
        { category: "housing", total: 1500 },
        { category: "food_and_drink", total: 640 },
      ],
    })
    expect(parseChartSpec(spec)?.type).toBe("pie")
    render(<ChartBlock source={spec} />)
    expect(screen.getByRole("figure")).toHaveAttribute("data-slot", "chart-block")
    expect(screen.getByText("Where the money goes")).toBeInTheDocument()
  })
})

describe("formatTooltipNumber and legendText", () => {
  it("formats exact tooltip values", () => {
    expect(formatTooltipNumber(8421.5)).toBe("8,421.5")
    expect(formatTooltipNumber("n/a")).toBe("n/a")
  })

  it("legend entries reuse axis-label formatting", () => {
    render(legendText("2026-04"))
    expect(screen.getByText("Apr 2026")).toBeInTheDocument()
  })
})

describe("pieSlices", () => {
  const spec = (n: number) => ({
    type: "pie" as const,
    xKey: "category",
    series: [{ key: "total" }],
    data: Array.from({ length: n }, (_, i) => ({ category: `c${i}`, total: (i + 1) * 10 })),
  })

  it("passes small specs through untouched", () => {
    expect(pieSlices(spec(5))).toHaveLength(5)
  })

  it("folds the surplus into one Other slice rather than dropping rows", () => {
    // A pie's categories ARE its rows, so truncating would silently lose data
    // and stop the slices adding up. Only five colour slots are validated, so
    // the tail collapses into a single labelled slice.
    const slices = pieSlices(spec(8))
    expect(slices).toHaveLength(5)
    expect(slices.at(-1)).toEqual({ category: "Other (4)", total: 10 + 20 + 30 + 40 })
    // Total is preserved.
    const total = slices.reduce((sum, r) => sum + Number(r.total), 0)
    expect(total).toBe(360)
  })

  it("keeps the largest slices, ranked", () => {
    const slices = pieSlices(spec(8))
    expect(slices.slice(0, 4).map((r) => r.category)).toEqual(["c7", "c6", "c5", "c4"])
  })
})
