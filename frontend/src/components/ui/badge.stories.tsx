import type { Meta, StoryObj } from "@storybook/react-vite"
import { Badge } from "./badge"

const variants = [
  "default",
  "secondary",
  "destructive",
  "positive",
  "warning",
  "outline",
  "ghost",
  "link",
] as const

const meta = {
  title: "UI/Badge",
  component: Badge,
  args: { children: "Badge" },
  argTypes: { variant: { control: "select", options: variants } },
} satisfies Meta<typeof Badge>

export default meta
type Story = StoryObj<typeof meta>

export const Default: Story = {}
export const Secondary: Story = { args: { variant: "secondary" } }
export const Destructive: Story = { args: { variant: "destructive" } }
export const Positive: Story = { args: { variant: "positive" } }
export const Warning: Story = { args: { variant: "warning" } }
export const Outline: Story = { args: { variant: "outline" } }

export const AllVariants: Story = {
  render: () => (
    <div className="flex flex-wrap gap-2">
      {variants.map((v) => (
        <Badge key={v} variant={v}>
          {v}
        </Badge>
      ))}
    </div>
  ),
}
