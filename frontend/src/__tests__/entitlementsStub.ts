import type { Entitlements } from "@/hooks/useEntitlements"

const PRO: Entitlements = {
  isLoaded: true,
  isPro: true,
  isTrialing: false,
  trialEndsAt: null,
  trialDaysRemaining: null,
  canStartTrial: false,
}

/**
 * Mutable entitlements for page tests.
 *
 * Plan state now decides what most pages render at all, so it is a seam every
 * page test needs — the same way `useStripeLink` already is. Defaults to Pro
 * so existing tests describe the paid experience; call `setFree()` to assert
 * the paywall.
 */
export const mockEntitlements: Entitlements = { ...PRO }

export function resetEntitlements() {
  Object.assign(mockEntitlements, PRO)
}

export function setFree(overrides: Partial<Entitlements> = {}) {
  Object.assign(mockEntitlements, PRO, { isPro: false }, overrides)
}
