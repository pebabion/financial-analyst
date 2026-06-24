import type { Meta, StoryObj } from "@storybook/react-vite"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./card"

const meta = {
  title: "UI/Card",
  component: Card,
} satisfies Meta<typeof Card>

export default meta
type Story = StoryObj<typeof meta>

export const Default: Story = {
  render: () => (
    <Card className="w-80">
      <CardHeader>
        <CardTitle>Total balance</CardTitle>
        <CardDescription>Across all linked accounts</CardDescription>
      </CardHeader>
      <CardContent className="numeric type-title">$12,345.67</CardContent>
    </Card>
  ),
}
