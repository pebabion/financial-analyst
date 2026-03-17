import { useAuth } from "@clerk/clerk-react"
import {
  CheckoutButton,
  SubscriptionDetailsButton,
  useSubscription,
} from "@clerk/clerk-react/experimental"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { useSettings } from "@/contexts/SettingsContext"

const PRO_PLAN_ID = import.meta.env.VITE_CLERK_PRO_PLAN_ID ?? ""

export function SubscriptionPage() {
  const { has, isLoaded } = useAuth()
  const { data: subscription, isLoading, error, revalidate } = useSubscription()
  const { setEnvironment } = useSettings()

  const hasPro = isLoaded && has?.({ plan: "pro" })

  if (!isLoaded || isLoading) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 py-8">
        <h1 className="text-2xl font-bold">Subscription</h1>
        <p className="text-muted-foreground">Loading...</p>
      </div>
    )
  }

  if (error) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-col gap-6 py-8">
        <h1 className="text-2xl font-bold">Subscription</h1>
        <div className="rounded-lg border border-destructive/50 bg-destructive/5 p-5">
          <p className="text-sm font-medium text-destructive">Failed to load subscription</p>
          <p className="mt-1 text-sm text-muted-foreground">{error.message}</p>
          <Button variant="outline" size="sm" className="mt-3" onClick={() => revalidate()}>
            Try again
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-8 py-8">
      <div>
        <h1 className="text-2xl font-bold">Subscription</h1>
        <p className="mt-1 text-sm text-muted-foreground">Manage your plan and billing</p>
      </div>

      {hasPro && subscription ? (
        <div className="flex flex-col gap-6">
          {/* Current plan */}
          <div className="flex flex-col gap-3">
            <h2 className="text-sm font-medium">Current plan</h2>
            <div className="rounded-lg border border-border p-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <Badge className="bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400 border-0 text-sm px-2.5 py-0.5">
                    Pro
                  </Badge>
                  <span
                    className={
                      subscription.status === "active"
                        ? "text-sm text-green-600 dark:text-green-400"
                        : "text-sm text-muted-foreground"
                    }
                  >
                    {subscription.status === "active" ? "Active" : subscription.status}
                  </span>
                </div>
              </div>
              <p className="mt-3 text-sm text-muted-foreground">
                Member since {subscription.activeAt.toLocaleDateString()}
              </p>
            </div>
          </div>

          {/* Next payment */}
          {subscription.nextPayment && (
            <div className="flex flex-col gap-3">
              <h2 className="text-sm font-medium">Next payment</h2>
              <div className="rounded-lg border border-border p-5">
                <div className="flex items-center justify-between">
                  <span className="text-2xl font-semibold">
                    {subscription.nextPayment.amount.amountFormatted}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {subscription.nextPayment.date.toLocaleDateString()}
                  </span>
                </div>
              </div>
            </div>
          )}

          {subscription.pastDueAt && (
            <div className="rounded-lg border border-destructive/50 bg-destructive/5 p-4">
              <p className="text-sm text-destructive">
                Your subscription is past due since {subscription.pastDueAt.toLocaleDateString()}.
                Please update your payment method.
              </p>
            </div>
          )}

          {/* Manage / Cancel */}
          <div className="flex flex-col gap-3">
            <h2 className="text-sm font-medium">Manage</h2>
            <div className="rounded-lg border border-border p-5">
              <p className="text-sm text-muted-foreground">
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
            <h2 className="text-sm font-medium">Current plan</h2>
            <div className="rounded-lg border border-border p-5">
              <div className="flex items-center gap-3">
                <Badge variant="secondary" className="text-sm px-2.5 py-0.5">
                  Free
                </Badge>
              </div>
              <p className="mt-3 text-sm text-muted-foreground">
                You're on the free plan. Upgrade to Pro to connect your real bank accounts.
              </p>
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <h2 className="text-sm font-medium">Upgrade</h2>
            <div className="rounded-lg border border-border p-5">
              <div className="flex items-center gap-2">
                <Badge className="bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400 border-0 text-sm px-2.5 py-0.5">
                  Pro
                </Badge>
              </div>
              <p className="mt-3 text-sm text-muted-foreground">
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
