import { useAuth } from "@clerk/clerk-react"
import { Check, FlaskConical, ShieldCheck } from "lucide-react"
import { useNavigate } from "react-router-dom"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { useSettings } from "@/contexts/SettingsContext"
import { cn } from "@/lib/utils"

export function SettingsPage() {
  const { environment, setEnvironment, loading } = useSettings()
  const { has, isLoaded } = useAuth()
  const navigate = useNavigate()

  const hasPro = isLoaded && has?.({ plan: "pro" })

  if (loading || !isLoaded) {
    return (
      <div className="mx-auto flex w-full max-w-xl flex-col gap-6 py-8">
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="text-muted-foreground">Loading...</p>
      </div>
    )
  }

  return (
    <div className="mx-auto flex w-full max-w-xl flex-col gap-8 py-8">
      <div>
        <h1 className="text-2xl font-bold">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">Manage your account preferences</p>
      </div>

      <div className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Environment</h2>

        {/* Demo */}
        <button
          type="button"
          onClick={() => setEnvironment("sandbox")}
          className={cn(
            "flex items-start gap-4 rounded-lg border p-4 text-left transition-colors",
            environment === "sandbox"
              ? "border-primary bg-primary/5"
              : "border-border hover:border-muted-foreground/30",
          )}
        >
          <FlaskConical
            className={cn(
              "mt-0.5 size-5 shrink-0",
              environment === "sandbox" ? "text-primary" : "text-muted-foreground",
            )}
          />
          <div className="flex-1">
            <div className="font-medium">Demo</div>
            <p className="mt-0.5 text-sm text-muted-foreground">
              Explore the platform with simulated bank data. No real accounts needed.
            </p>
          </div>
          {environment === "sandbox" && <Check className="mt-0.5 size-5 shrink-0 text-primary" />}
        </button>

        {/* Live */}
        {hasPro ? (
          <button
            type="button"
            onClick={() => setEnvironment("production")}
            className={cn(
              "flex items-start gap-4 rounded-lg border p-4 text-left transition-colors",
              environment === "production"
                ? "border-primary bg-primary/5"
                : "border-border hover:border-muted-foreground/30",
            )}
          >
            <ShieldCheck
              className={cn(
                "mt-0.5 size-5 shrink-0",
                environment === "production" ? "text-primary" : "text-muted-foreground",
              )}
            />
            <div className="flex-1">
              <div className="font-medium">Live</div>
              <p className="mt-0.5 text-sm text-muted-foreground">
                Connect your real bank accounts and view actual financial data.
              </p>
            </div>
            {environment === "production" && (
              <Check className="mt-0.5 size-5 shrink-0 text-primary" />
            )}
          </button>
        ) : (
          <div className={cn("flex items-start gap-4 rounded-lg border border-border p-4")}>
            <ShieldCheck className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <span className="font-medium">Live</span>
                <Badge className="bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400 border-0 text-[10px]">
                  Pro
                </Badge>
              </div>
              <p className="mt-0.5 text-sm text-muted-foreground">
                Connect your real bank accounts and view actual financial data.
              </p>
              <Button size="sm" className="mt-3" onClick={() => navigate("/subscription")}>
                Upgrade to Pro
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
