import { CheckoutButton } from "@clerk/clerk-react/experimental"
import { Sparkles } from "lucide-react"
import { EmptyState } from "@/components/EmptyState"
import { Button } from "@/components/ui/button"
import { useEntitlements } from "@/hooks/useEntitlements"

const PRO_PLAN_ID = import.meta.env.VITE_CLERK_PRO_PLAN_ID ?? ""

interface UpgradePromptProps {
  title: string
  description: string
  /** Rendered inline (in a toolbar) rather than as a standalone panel. */
  compact?: boolean
  onComplete?: () => void
}

/**
 * The one paywall surface. Picks its own call to action from plan state: a
 * user who has never trialed is offered the trial, everyone else is offered
 * the subscription. Getting that backwards is the difference between "free for
 * 14 days" and "give us money", so it is decided here rather than at each site.
 */
export function UpgradePrompt({
  title,
  description,
  compact = false,
  onComplete,
}: UpgradePromptProps) {
  const { canStartTrial } = useEntitlements()
  const label = canStartTrial ? "Start free trial" : "Upgrade to Pro"

  const action = (
    <CheckoutButton planId={PRO_PLAN_ID} planPeriod="month" onSubscriptionComplete={onComplete}>
      <Button size={compact ? "sm" : "default"}>{label}</Button>
    </CheckoutButton>
  )

  if (compact) return action

  return (
    <EmptyState
      icon={Sparkles}
      title={title}
      description={description}
      action={action}
      className="rounded-2xl border bg-card shadow-card"
    />
  )
}
