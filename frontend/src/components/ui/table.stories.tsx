import type { Meta, StoryObj } from "@storybook/react-vite"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "./table"

const meta = {
  title: "UI/Table",
  component: Table,
} satisfies Meta<typeof Table>

export default meta
type Story = StoryObj<typeof meta>

const rows = [
  { date: "2026-03-01", desc: "Coffee Shop", amount: "-$4.50" },
  { date: "2026-03-02", desc: "Payroll", amount: "+$2,400.00" },
  { date: "2026-03-03", desc: "Grocery", amount: "-$86.20" },
]

export const Transactions: Story = {
  render: () => (
    <Table className="w-[28rem]">
      <TableHeader>
        <TableRow>
          <TableHead>Date</TableHead>
          <TableHead>Description</TableHead>
          <TableHead className="text-right">Amount</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={r.date}>
            <TableCell className="numeric">{r.date}</TableCell>
            <TableCell>{r.desc}</TableCell>
            <TableCell className="numeric text-right">{r.amount}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  ),
}
