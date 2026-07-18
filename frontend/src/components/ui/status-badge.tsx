import { Badge } from "@/components/ui/badge"

type Status = "success" | "failed" | "queued" | "pending" | "posted"

const statusConfig: Record<
  Status,
  { label: string; variant: "positive" | "secondary" | "destructive" | "outline" }
> = {
  success: { label: "Success", variant: "positive" },
  posted: { label: "Posted", variant: "positive" },
  failed: { label: "Failed", variant: "destructive" },
  queued: { label: "Queued", variant: "secondary" },
  pending: { label: "Pending", variant: "outline" },
}

export function StatusBadge({ status }: { status: Status | string }) {
  const config = statusConfig[status as Status] ?? { label: status, variant: "outline" as const }
  return (
    <Badge variant={config.variant} className="capitalize">
      {config.label}
    </Badge>
  )
}
