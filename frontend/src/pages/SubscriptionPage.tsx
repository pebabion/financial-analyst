import { useAuth } from "@clerk/clerk-react"
import {
  CheckoutButton,
  SubscriptionDetailsButton,
  useSubscription,
} from "@clerk/clerk-react/experimental"
import { SectionHeading } from "@/components/SectionHeading"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import { cn } from "@/lib/utils"

const PRO_PLAN_ID = import.meta.env.VITE_CLERK_PRO_PLAN_ID ?? ""

function SubLabel({ children }: { children: string }) {
  return <h3 className="type-caption font-semibold uppercase tracking-wider">{children}</h3>
}

export function SubscriptionPage() {
  usePageTitle("Subscription")
  const { has, isLoaded } = useAuth()
  const { data: subscription, isLoading, error, revalidate } = useSubscription()
  const { isTrialing, trialDaysRemaining, trialEndsAt, canStartTrial } = useEntitlements()

  const hasPro = isLoaded && has?.({ plan: "pro" })

  if (!isLoaded || isLoading) {
    return (
      <div className="flex flex-col gap-6">
        <SectionHeading title="Subscription" description="Manage your plan and billing." />
        <div className="flex flex-col gap-3">
          <Skeleton className="h-3 w-24" />
          <div className="space-y-3 rounded-xl border border-border bg-card p-5 shadow-card">
            <Skeleton className="h-5 w-16" />
            <Skeleton className="h-4 w-full max-w-sm" />
          </div>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-col gap-6">
        <SectionHeading title="Subscription" description="Manage your plan and billing." />
        <div className="rounded-xl border border-destructive/50 bg-destructive/5 p-5">
          <p className="type-label text-destructive">Failed to load subscription</p>
          <p className="mt-1 type-body text-muted-foreground">{error.message}</p>
          <Button variant="outline" size="sm" className="mt-3" onClick={() => revalidate()}>
            Try again
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionHeading title="Subscription" description="Manage your plan and billing." />

      {hasPro && subscription ? (
        <div className="flex flex-col gap-6">
          {/* Trial banner. A trial started without a payment method does not
              auto-convert — Clerk requires the user to subscribe themselves —
              so this has to be a call to action, not just a countdown. */}
          {isTrialing && (
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="type-label">
                    {trialDaysRemaining === 0
                      ? "Your free trial ends today"
                      : `${trialDaysRemaining} ${trialDaysRemaining === 1 ? "day" : "days"} left in your free trial`}
                  </p>
                  <p className="mt-1 type-body text-muted-foreground">
                    Subscribe to keep your bank syncing and your assistant available
                    {trialEndsAt ? ` after ${trialEndsAt.toLocaleDateString()}` : ""}.
                  </p>
                </div>
                <CheckoutButton
                  planId={PRO_PLAN_ID}
                  planPeriod="month"
                  onSubscriptionComplete={() => revalidate()}
                >
                  <Button size="sm">Subscribe now</Button>
                </CheckoutButton>
              </div>
            </div>
          )}

          {/* Current plan */}
          <div className="flex flex-col gap-3">
            <SubLabel>Current plan</SubLabel>
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <div className="flex items-center gap-3">
                <Badge variant="warning" className="px-2.5 py-0.5 text-sm">
                  Pro
                </Badge>
                <span
                  className={cn(
                    "type-body",
                    subscription.status === "active" ? "text-positive" : "text-muted-foreground",
                  )}
                >
                  {isTrialing
                    ? "Free trial"
                    : subscription.status === "active"
                      ? "Active"
                      : subscription.status}
                </span>
              </div>
              <p className="mt-3 type-body text-muted-foreground">
                Member since {subscription.activeAt.toLocaleDateString()}
              </p>
            </div>
          </div>

          {/* Next payment */}
          {subscription.nextPayment && (
            <div className="flex flex-col gap-3">
              <SubLabel>Next payment</SubLabel>
              <div className="rounded-xl border border-border bg-card p-5 shadow-card">
                <div className="flex items-center justify-between">
                  <span className="type-title numeric">
                    {subscription.nextPayment.amount.amountFormatted}
                  </span>
                  <span className="type-body text-muted-foreground">
                    {subscription.nextPayment.date.toLocaleDateString()}
                  </span>
                </div>
              </div>
            </div>
          )}

          {subscription.pastDueAt && (
            <div className="rounded-xl border border-destructive/50 bg-destructive/5 p-4">
              <p className="type-body text-destructive">
                Your subscription is past due since {subscription.pastDueAt.toLocaleDateString()}.
                Please update your payment method.
              </p>
            </div>
          )}

          {/* Manage / Cancel */}
          <div className="flex flex-col gap-3">
            <SubLabel>Manage</SubLabel>
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <p className="type-body text-muted-foreground">
                View billing details or cancel your subscription.
              </p>
              <SubscriptionDetailsButton onSubscriptionCancel={() => revalidate()}>
                <Button variant="outline" size="sm" className="mt-3">
                  Manage subscription
                </Button>
              </SubscriptionDetailsButton>
            </div>
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="flex flex-col gap-3">
            <SubLabel>Current plan</SubLabel>
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <Badge variant="secondary" className="px-2.5 py-0.5 text-sm">
                Free
              </Badge>
              <p className="mt-3 type-body text-muted-foreground">
                Your linked accounts and their history stay readable, but they've stopped syncing
                and the finance assistant is unavailable.
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <SubLabel>{canStartTrial ? "Free trial" : "Upgrade"}</SubLabel>
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <Badge variant="warning" className="px-2.5 py-0.5 text-sm">
                Pro
              </Badge>
              <p className="mt-3 type-body text-muted-foreground">
                Connect your banks, keep balances and transactions in sync, and ask the assistant
                anything about your money.
              </p>
              <ul className="mt-3 flex flex-col gap-1 type-body text-muted-foreground">
                <li>• Unlimited bank connections</li>
                <li>• Daily balance and transaction syncing</li>
                <li>• The finance assistant, with charts and web research</li>
              </ul>
              <CheckoutButton
                planId={PRO_PLAN_ID}
                planPeriod="month"
                onSubscriptionComplete={() => revalidate()}
              >
                <Button className="mt-4">
                  {canStartTrial ? "Start free trial" : "Upgrade to Pro"}
                </Button>
              </CheckoutButton>
              {canStartTrial && (
                <p className="mt-2 type-caption text-muted-foreground">
                  No charge today. Cancel any time during the trial.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
