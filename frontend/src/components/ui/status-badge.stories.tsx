import type { Meta, StoryObj } from "@storybook/react-vite"
import { StatusBadge } from "./status-badge"

const statuses = ["success", "posted", "failed", "queued", "pending"] as const

const meta = {
  title: "UI/StatusBadge",
  component: StatusBadge,
  args: { status: "success" },
  argTypes: { status: { control: "select", options: statuses } },
} satisfies Meta<typeof StatusBadge>

export default meta
type Story = StoryObj<typeof meta>

export const Default: Story = {}

export const AllStatuses: Story = {
  render: () => (
    <div className="flex flex-wrap gap-2">
      {statuses.map((s) => (
        <StatusBadge key={s} status={s} />
      ))}
    </div>
  ),
}
