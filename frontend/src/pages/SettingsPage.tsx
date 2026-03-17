import { useAuth } from "@clerk/clerk-react"
import { CheckoutButton } from "@clerk/clerk-react/experimental"
import { FlaskConical, ShieldCheck } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { useSettings } from "@/contexts/SettingsContext"
import { cn } from "@/lib/utils"

const PRO_PLAN_ID = import.meta.env.VITE_CLERK_PRO_PLAN_ID ?? ""

export function SettingsPage() {
  const { environment, setEnvironment, loading } = useSettings()
  const { has, isLoaded } = useAuth()

  const hasPro = isLoaded && has?.({ plan: "pro" })

  if (loading || !isLoaded) {
    return (
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="text-muted-foreground">Loading...</p>
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="mt-1 text-muted-foreground">Manage your account preferences</p>
      </div>

      <div>
        <h2 className="mb-3 text-sm font-medium">Environment</h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <button type="button" onClick={() => setEnvironment("sandbox")}>
            <Card
              className={cn(
                "cursor-pointer transition-colors hover:border-primary/50",
                environment === "sandbox" && "border-primary bg-primary/5",
              )}
            >
              <CardHeader className="pb-3">
                <div className="flex items-center gap-2">
                  <FlaskConical
                    className={cn(
                      "size-5",
                      environment === "sandbox" ? "text-primary" : "text-muted-foreground",
                    )}
                  />
                  <CardTitle className="text-base">Demo</CardTitle>
                </div>
                <CardDescription>
                  Explore the platform with simulated bank data. No real accounts needed.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <p className="text-xs text-muted-foreground">
                  Connect test banks and view sample transactions to try out all features.
                </p>
              </CardContent>
            </Card>
          </button>

          {hasPro ? (
            <button type="button" onClick={() => setEnvironment("production")}>
              <Card
                className={cn(
                  "cursor-pointer transition-colors hover:border-primary/50",
                  environment === "production" && "border-primary bg-primary/5",
                )}
              >
                <CardHeader className="pb-3">
                  <div className="flex items-center gap-2">
                    <ShieldCheck
                      className={cn(
                        "size-5",
                        environment === "production" ? "text-primary" : "text-muted-foreground",
                      )}
                    />
                    <CardTitle className="text-base">Live</CardTitle>
                  </div>
                  <CardDescription>
                    Connect your real bank accounts and view actual financial data.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <p className="text-xs text-muted-foreground">
                    Your data is encrypted and securely synced from your bank.
                  </p>
                </CardContent>
              </Card>
            </button>
          ) : (
            <Card className="relative overflow-hidden">
              <CardHeader className="pb-3">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="size-5 text-muted-foreground" />
                  <CardTitle className="text-base">Live</CardTitle>
                  <Badge variant="secondary" className="text-[10px]">
                    Pro
                  </Badge>
                </div>
                <CardDescription>
                  Connect your real bank accounts and view actual financial data.
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                <p className="text-xs text-muted-foreground">
                  Upgrade to Pro to connect real bank accounts and access your live financial data.
                </p>
                <CheckoutButton
                  planId={PRO_PLAN_ID}
                  planPeriod="month"
                  onSubscriptionComplete={() => setEnvironment("production")}
                >
                  <span className="inline-flex h-9 items-center justify-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90">
                    Upgrade to Pro
                  </span>
                </CheckoutButton>
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
