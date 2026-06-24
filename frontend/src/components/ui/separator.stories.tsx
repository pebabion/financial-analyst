import type { Meta, StoryObj } from "@storybook/react-vite"
import { Separator } from "./separator"

const meta = {
  title: "UI/Separator",
  component: Separator,
} satisfies Meta<typeof Separator>

export default meta
type Story = StoryObj<typeof meta>

export const Horizontal: Story = {
  render: () => (
    <div className="w-64">
      <p className="type-body">Linked accounts</p>
      <Separator className="my-3" />
      <p className="type-caption">Last synced 2 minutes ago</p>
    </div>
  ),
}
