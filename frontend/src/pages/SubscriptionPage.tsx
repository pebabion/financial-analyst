import { useAuth } from "@clerk/clerk-react"
import {
  CheckoutButton,
  SubscriptionDetailsButton,
  useSubscription,
} from "@clerk/clerk-react/experimental"
import { Check } from "lucide-react"
import { SectionHeading } from "@/components/SectionHeading"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import { formatDate } from "@/lib/formatters"

const PRO_PLAN_ID = import.meta.env.VITE_CLERK_PRO_PLAN_ID ?? ""

const PRO_FEATURES = [
  "Unlimited bank connections",
  "Daily balance and transaction syncing",
  "The finance assistant, with charts and web research",
]

function SubLabel({ children }: { children: string }) {
  return <h3 className="type-eyebrow">{children}</h3>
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
          <Card className="gap-3 p-5">
            <Skeleton className="h-5 w-16" />
            <Skeleton className="h-4 w-full max-w-sm" />
          </Card>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex flex-col gap-6">
        <SectionHeading title="Subscription" description="Manage your plan and billing." />
        <Card className="gap-0 border-destructive/50 bg-destructive/5 p-5 shadow-none">
          <p className="type-label text-destructive">Failed to load subscription</p>
          <p className="mt-1 type-body text-muted-foreground">{error.message}</p>
          <Button variant="outline" size="sm" className="mt-3" onClick={() => revalidate()}>
            Try again
          </Button>
        </Card>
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
            <Card className="p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="type-label">
                    {trialDaysRemaining === 0
                      ? "Your free trial ends today"
                      : `${trialDaysRemaining} ${trialDaysRemaining === 1 ? "day" : "days"} left in your free trial`}
                  </p>
                  <p className="mt-1 type-body text-muted-foreground">
                    Subscribe to keep your bank syncing and your assistant available
                    {trialEndsAt ? ` after ${formatDate(trialEndsAt.toISOString())}` : ""}.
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
            </Card>
          )}

          {/* One panel, one row per fact. This used to be three cards under
              three eyebrows — plan, payment, manage — each holding a line of
              text, with the manage button stretched the full width of its card. */}
          <div className="flex flex-col gap-3">
            <SubLabel>Current plan</SubLabel>
            <Card className="gap-0 py-0">
              <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 p-5">
                <div>
                  <div className="flex items-center gap-2.5">
                    <span className="type-heading">Pro</span>
                    <Badge variant={subscription.status === "active" ? "positive" : "secondary"}>
                      {isTrialing
                        ? "Free trial"
                        : subscription.status === "active"
                          ? "Active"
                          : subscription.status}
                    </Badge>
                  </div>
                  <p className="mt-1 type-body text-muted-foreground">
                    Member since {formatDate(subscription.activeAt.toISOString())}
                  </p>
                </div>
                <SubscriptionDetailsButton onSubscriptionCancel={() => revalidate()}>
                  <Button variant="outline" size="sm">
                    Manage subscription
                  </Button>
                </SubscriptionDetailsButton>
              </div>
              {subscription.nextPayment && (
                <div className="flex items-baseline justify-between gap-6 border-t px-5 py-4">
                  <span className="type-body text-muted-foreground">Next payment</span>
                  <span className="type-body">
                    <span className="numeric type-label">
                      {subscription.nextPayment.amount.amountFormatted}
                    </span>{" "}
                    <span className="text-muted-foreground">
                      on {formatDate(subscription.nextPayment.date.toISOString())}
                    </span>
                  </span>
                </div>
              )}
            </Card>
            <p className="type-caption">
              Manage subscription opens billing details, where you can also cancel.
            </p>
          </div>

          {subscription.pastDueAt && (
            <Card className="gap-0 border-destructive/50 bg-destructive/5 p-4 shadow-none">
              <p className="type-body text-destructive">
                Your subscription is past due since{" "}
                {formatDate(subscription.pastDueAt.toISOString())}. Please update your payment
                method.
              </p>
            </Card>
          )}
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          <div className="flex flex-col gap-3">
            <SubLabel>Current plan</SubLabel>
            <Card className="gap-0 p-5">
              <span className="type-heading">Free</span>
              <p className="mt-3 type-body text-muted-foreground">
                Your linked accounts and their history stay readable, but they've stopped syncing
                and the finance assistant is unavailable.
              </p>
            </Card>
          </div>

          <div className="flex flex-col gap-3">
            <SubLabel>{canStartTrial ? "Free trial" : "Upgrade"}</SubLabel>
            <Card className="gap-0 p-5">
              <span className="type-heading">Pro</span>
              <p className="mt-3 type-body text-muted-foreground">
                Connect your banks, keep balances and transactions in sync, and ask the assistant
                anything about your money.
              </p>
              <ul className="mt-4 flex flex-col gap-2 type-body">
                {PRO_FEATURES.map((feature) => (
                  <li key={feature} className="flex items-start gap-2.5">
                    <Check aria-hidden className="mt-0.5 size-4 shrink-0 text-primary" />
                    {feature}
                  </li>
                ))}
              </ul>
              <CheckoutButton
                planId={PRO_PLAN_ID}
                planPeriod="month"
                onSubscriptionComplete={() => revalidate()}
              >
                <Button className="mt-5 self-start">
                  {canStartTrial ? "Start free trial" : "Upgrade to Pro"}
                </Button>
              </CheckoutButton>
              {canStartTrial && (
                <p className="mt-2 type-caption text-muted-foreground">
                  No charge today. Cancel any time during the trial.
                </p>
              )}
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}
