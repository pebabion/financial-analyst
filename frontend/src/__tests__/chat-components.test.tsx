import type { Thread } from "@langchain/langgraph-sdk"
import { render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import { isNumericText, TableCard } from "@/components/chat/TableCard"
import { groupThreads } from "@/components/chat/ThreadRail"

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
