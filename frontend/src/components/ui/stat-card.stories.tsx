import type { Meta, StoryObj } from "@storybook/react-vite"
import { StatCard } from "./stat-card"

const meta = {
  title: "UI/StatCard",
  component: StatCard,
  args: { label: "Cash", value: "$117,955.78" },
} satisfies Meta<typeof StatCard>

export default meta
type Story = StoryObj<typeof meta>

export const Default: Story = {}

export const WithHint: Story = { args: { hint: "5 accounts" } }

/**
 * Tone is for values whose *sign* is the point. A balance is not a delta —
 * colouring every figure is what makes green stop meaning anything.
 */
export const Tones: Story = {
  render: () => (
    <div className="grid gap-4 sm:grid-cols-3">
      <StatCard label="Cash" value="$117,955.78" hint="5 accounts" />
      <StatCard label="Owed on cards" value="$10,818.55" hint="3 cards" />
      <StatCard label="Net" value="-$1,215.50" hint="Cash minus cards" tone="negative" />
    </div>
  ),
}

export const MonthChange: Story = {
  args: { label: "Month change", value: "+$1,204.10", tone: "positive" },
}
