import { useAuth } from "@clerk/clerk-react"
import { Check, FlaskConical, ShieldCheck } from "lucide-react"
import { useNavigate } from "react-router-dom"
import { SectionHeading } from "@/components/SectionHeading"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useSettings } from "@/contexts/SettingsContext"
import { usePageTitle } from "@/hooks/usePageTitle"
import { cn } from "@/lib/utils"

export function SettingsPage() {
  usePageTitle("Environment")
  const { environment, setEnvironment, loading } = useSettings()
  const { has, isLoaded } = useAuth()
  const navigate = useNavigate()

  const hasPro = isLoaded && has?.({ plan: "pro" })

  if (loading || !isLoaded) {
    return (
      <div className="flex flex-col gap-6">
        <SectionHeading title="Environment" description="Choose which data this workspace uses." />
        <div className="flex flex-col gap-3">
          {["e1", "e2"].map((e) => (
            <div
              key={e}
              className="flex items-start gap-4 rounded-xl border bg-card p-4 shadow-card"
            >
              <Skeleton className="size-5 rounded" />
              <div className="flex-1 space-y-2">
                <Skeleton className="h-4 w-24" />
                <Skeleton className="h-3 w-full max-w-sm" />
              </div>
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionHeading title="Environment" description="Choose which data this workspace uses." />

      <div className="flex flex-col gap-3">
        {/* Demo */}
        <button
          type="button"
          onClick={() => setEnvironment("sandbox")}
          className={cn(
            "flex items-start gap-4 rounded-xl border bg-card p-4 text-left shadow-card outline-none transition-colors motion-fast focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50",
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
            <div className="type-label">Demo</div>
            <p className="mt-0.5 type-body text-muted-foreground">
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
              "flex items-start gap-4 rounded-xl border bg-card p-4 text-left shadow-card outline-none transition-colors motion-fast focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50",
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
              <div className="type-label">Live</div>
              <p className="mt-0.5 type-body text-muted-foreground">
                Connect your real bank accounts and view actual financial data.
              </p>
            </div>
            {environment === "production" && (
              <Check className="mt-0.5 size-5 shrink-0 text-primary" />
            )}
          </button>
        ) : (
          <div className="flex items-start gap-4 rounded-xl border border-border bg-card p-4 shadow-card">
            <ShieldCheck className="mt-0.5 size-5 shrink-0 text-muted-foreground" />
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <span className="type-label">Live</span>
                <Badge variant="warning">Pro</Badge>
              </div>
              <p className="mt-0.5 type-body text-muted-foreground">
                Connect your real bank accounts and view actual financial data.
              </p>
              <Button size="sm" className="mt-3" onClick={() => navigate("/settings/subscription")}>
                Upgrade to Pro
              </Button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
