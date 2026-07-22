import { Link } from "react-router-dom"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { useSettings } from "@/contexts/SettingsContext"
import { cn } from "@/lib/utils"

/** Persistent indicator of the active environment (Demo vs Live). */
export function EnvironmentBadge({ className }: { className?: string }) {
  const { environment, loading } = useSettings()
  if (loading) {
    return (
      <Skeleton
        aria-label="Loading environment"
        className={cn("h-5 w-12 rounded-full", className)}
      />
    )
  }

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

/** Environment context that links to the existing management screen. */
export function EnvironmentBadgeLink({ className }: { className?: string }) {
  const { environment, loading } = useSettings()
  const label = loading
    ? "Manage environment settings"
    : `${environment === "sandbox" ? "Demo" : "Live"} environment — manage environment`

  return (
    <Link
      to="/settings/environment"
      aria-label={label}
      data-slot="environment-badge-link"
      className={cn(
        "inline-flex rounded-full outline-none transition-opacity motion-fast hover:opacity-80 focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
        className,
      )}
    >
      <EnvironmentBadge />
    </Link>
  )
}
