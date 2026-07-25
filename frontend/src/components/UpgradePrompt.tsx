import { CheckoutButton } from "@clerk/clerk-react/experimental"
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
    <div className="flex flex-col items-center rounded-xl border border-dashed px-6 py-12 text-center">
      <h3 className="type-title">{title}</h3>
      <p className="mt-2 max-w-sm type-body text-muted-foreground">{description}</p>
      <div className="mt-5">{action}</div>
    </div>
  )
}
