import { Badge } from "@/components/ui/badge"
import { useSettings } from "@/contexts/SettingsContext"
import { cn } from "@/lib/utils"

/** Persistent indicator of the active environment (Demo vs Live). */
export function EnvironmentBadge({ className }: { className?: string }) {
  const { environment } = useSettings()
  const isLive = environment !== "sandbox"
  return (
    <Badge
      variant={isLive ? "default" : "secondary"}
      className={cn("w-fit", className)}
      data-environment={isLive ? "live" : "demo"}
    >
      {isLive ? "Live" : "Demo"}
    </Badge>
  )
}
