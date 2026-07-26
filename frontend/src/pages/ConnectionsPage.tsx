import { useAuth } from "@clerk/clerk-react"
import { useCallback, useState } from "react"
import { ErrorState } from "@/components/ErrorState"
import { InstitutionLogo } from "@/components/InstitutionLogo"
import { SectionHeading } from "@/components/SectionHeading"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useApi } from "@/hooks/useApi"
import { useEntitlements } from "@/hooks/useEntitlements"
import { usePageTitle } from "@/hooks/usePageTitle"
import { useStripeLink } from "@/hooks/useStripeLink"
import { apiFetch } from "@/lib/api"
import { formatDate } from "@/lib/formatters"
import { cn } from "@/lib/utils"
import type { Enrollment } from "@/types/banking"

export function ConnectionsPage() {
  usePageTitle("Connections")
  const { getToken } = useAuth()
  const [refreshKey, setRefreshKey] = useState(0)
  const {
    data: enrollments,
    loading,
    error,
  } = useApi<Enrollment[]>(`/connections?_r=${refreshKey}`)

  const refresh = useCallback(() => setRefreshKey((k) => k + 1), [])

  const { isPro, isLoaded: entitlementsLoaded } = useEntitlements()
  const { open, linking } = useStripeLink(refresh)

  const disconnect = useCallback(
    async (enrollmentId: string) => {
      try {
        const token = await getToken()
        if (!token) throw new Error("Not authenticated")
        await apiFetch(`/connections/${enrollmentId}`, token, {
          method: "DELETE",
        })
        refresh()
      } catch (e) {
        console.error("Failed to disconnect:", e)
      }
    },
    [getToken, refresh],
  )

  const active = enrollments?.filter((e) => !e.disconnected_at) ?? []
  const disconnected = enrollments?.filter((e) => e.disconnected_at) ?? []
  const isEmpty = active.length === 0 && disconnected.length === 0

  return (
    <div className="flex flex-col gap-6">
      <SectionHeading
        title="Connections"
        description={
          isPro
            ? "Securely linked bank accounts. Balances and transactions stay in sync automatically."
            : "Your existing connections stay readable. Syncing resumes when you upgrade."
        }
        // Nothing until the plan is known: rendering the default (not-Pro)
        // branch first would flash "Upgrade to Pro" at a paying customer on
        // every visit.
        action={
          !entitlementsLoaded ? null : isPro ? (
            <Button onClick={() => void open()} disabled={linking}>
              {linking ? "Connecting…" : "Connect a bank"}
            </Button>
          ) : (
            <UpgradePrompt compact title="" description="" onComplete={refresh} />
          )
        }
      />

      {loading ? (
        <div className="overflow-hidden rounded-xl border bg-card shadow-card">
          {["c1", "c2"].map((c, i) => (
            <div key={c} className={cn("flex items-center gap-3 px-4 py-3", i > 0 && "border-t")}>
              <Skeleton className="size-9 rounded-lg" />
              <div className="flex-1 space-y-1.5">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-3 w-28" />
              </div>
            </div>
          ))}
        </div>
      ) : error ? (
        <ErrorState title="Couldn't load connections" message={error} onRetry={refresh} />
      ) : isEmpty ? (
        isPro || !entitlementsLoaded ? (
          <div className="flex flex-col items-center rounded-xl border border-dashed py-12 text-center">
            <p className="max-w-sm type-body text-muted-foreground">
              No bank connections yet. Connect a bank to start syncing your accounts.
            </p>
          </div>
        ) : (
          <UpgradePrompt
            title="Connect your first bank"
            description="Link an account to see your balances, transactions and net worth in one place, and ask the assistant anything about them."
            onComplete={refresh}
          />
        )
      ) : (
        <div className="enter-fade flex flex-col gap-6">
          {active.length > 0 && (
            <div className="overflow-hidden rounded-xl border bg-card shadow-card">
              {active.map((enrollment, i) => (
                <div
                  key={enrollment.id}
                  className={cn("flex items-center gap-3 px-4 py-3", i > 0 && "border-t")}
                >
                  <InstitutionLogo name={enrollment.institution_name} />
                  <div className="min-w-0 flex-1">
                    <div className="type-label">{enrollment.institution_name}</div>
                    <div className="type-caption">
                      Connected {formatDate(enrollment.created_at)}
                    </div>
                  </div>
                  <Badge variant="positive">
                    <span className="size-1.5 rounded-full bg-positive" />
                    Active
                  </Badge>
                  <Button variant="ghost" size="sm" onClick={() => disconnect(enrollment.id)}>
                    Disconnect
                  </Button>
                </div>
              ))}
            </div>
          )}

          {disconnected.length > 0 && (
            <div className="flex flex-col gap-3">
              <h3 className="type-caption font-semibold uppercase tracking-wider">Disconnected</h3>
              <div className="overflow-hidden rounded-xl border bg-card shadow-card">
                {disconnected.map((enrollment, i) => (
                  <div
                    key={enrollment.id}
                    className={cn(
                      "flex items-center gap-3 px-4 py-3 opacity-70",
                      i > 0 && "border-t",
                    )}
                  >
                    <InstitutionLogo
                      name={enrollment.institution_name}
                      className="text-muted-foreground"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="type-label text-muted-foreground">
                        {enrollment.institution_name}
                      </div>
                      <div className="type-caption">
                        Disconnected {formatDate(enrollment.disconnected_at!)}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
