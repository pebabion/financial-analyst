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
import { useSettings } from "@/contexts/SettingsContext"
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
  const { setEnvironment } = useSettings()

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
                  {subscription.status === "active" ? "Active" : subscription.status}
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
              <SubscriptionDetailsButton onSubscriptionCancel={() => setEnvironment("sandbox")}>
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
                You're on the free plan. Upgrade to Pro to connect your real bank accounts.
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <SubLabel>Upgrade</SubLabel>
            <div className="rounded-xl border border-border bg-card p-5 shadow-card">
              <Badge variant="warning" className="px-2.5 py-0.5 text-sm">
                Pro
              </Badge>
              <p className="mt-3 type-body text-muted-foreground">
                Connect your real bank accounts, sync live financial data, and access all features.
              </p>
              <CheckoutButton
                planId={PRO_PLAN_ID}
                planPeriod="month"
                onSubscriptionComplete={() => setEnvironment("production")}
              >
                <Button className="mt-4">Upgrade to Pro</Button>
              </CheckoutButton>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
