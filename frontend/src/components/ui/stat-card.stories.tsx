import type { Meta, StoryObj } from "@storybook/react-vite"
import { StatCard } from "./stat-card"

const meta = {
  title: "UI/StatCard",
  component: StatCard,
  args: { label: "Total balance", value: "$12,345.67" },
} satisfies Meta<typeof StatCard>

export default meta
type Story = StoryObj<typeof meta>

export const Default: Story = {}
export const Change: Story = { args: { label: "Month change", value: "-$420.00" } }

export const Grid: Story = {
  render: () => (
    <div className="grid grid-cols-2 gap-4">
      <StatCard label="Total balance" value="$12,345.67" />
      <StatCard label="Available" value="$11,900.00" />
      <StatCard label="Accounts" value="3" />
      <StatCard label="Month change" value="+$1,204.10" />
    </div>
  ),
}
