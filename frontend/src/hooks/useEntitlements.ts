import { useAuth } from "@clerk/clerk-react"
import { useSubscription } from "@clerk/clerk-react/experimental"
import { useMemo } from "react"

/** Clerk plan slug for the paid tier. Mirrors PRO_PLAN in the backend's entitlements.py. */
export const PRO_PLAN_SLUG = "pro"

const MS_PER_DAY = 24 * 60 * 60 * 1000

export interface Entitlements {
  isLoaded: boolean
  /** Pro access, trial included — matches what the backend's `has_pro` sees. */
  isPro: boolean
  /** On Pro, but via a free trial rather than a paid subscription. */
  isTrialing: boolean
  trialEndsAt: Date | null
  /** Whole days left in the trial, floored at 0. Null when not trialing. */
  trialDaysRemaining: number | null
  /** Never trialed and never paid, so the CTA is "start trial", not "upgrade". */
  canStartTrial: boolean
}

/**
 * The single place plan state is interpreted for the UI.
 *
 * The backend and the agent both gate on Clerk's `pla` claim, which is
 * identical for a trialing and a paying user — deliberately, since neither
 * needs to tell them apart. The UI does: a trial has a deadline, and a trial
 * started without a payment method does *not* auto-convert, so the user has to
 * be told to subscribe before it lapses.
 */
export function useEntitlements(): Entitlements {
  const { has, isLoaded: authLoaded } = useAuth()
  const { data: subscription, isLoading } = useSubscription()

  const isLoaded = authLoaded && !isLoading
  const isPro = Boolean(authLoaded && has?.({ plan: PRO_PLAN_SLUG }))

  return useMemo(() => {
    const proItem = subscription?.subscriptionItems?.find(
      (item) => item.plan.slug === PRO_PLAN_SLUG && item.status === "active",
    )
    const isTrialing = Boolean(proItem?.isFreeTrial)
    const trialEndsAt = isTrialing ? (proItem?.periodEnd ?? null) : null

    return {
      isLoaded,
      isPro,
      isTrialing,
      trialEndsAt,
      trialDaysRemaining: trialEndsAt
        ? Math.max(0, Math.ceil((trialEndsAt.getTime() - Date.now()) / MS_PER_DAY))
        : null,
      // Clerk only offers a trial to someone who has never trialed or paid.
      canStartTrial: !isPro && Boolean(subscription?.eligibleForFreeTrial),
    }
  }, [isLoaded, isPro, subscription])
}
