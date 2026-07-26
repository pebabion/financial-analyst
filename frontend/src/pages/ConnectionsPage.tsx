import { useAuth } from "@clerk/clerk-react"
import { useCallback, useState } from "react"
import { ErrorState } from "@/components/ErrorState"
import { InstitutionLogo } from "@/components/InstitutionLogo"
import { SectionHeading } from "@/components/SectionHeading"
import { UpgradePrompt } from "@/components/UpgradePrompt"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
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
  const [pendingDisconnect, setPendingDisconnect] = useState<Enrollment | null>(null)
  const [disconnecting, setDisconnecting] = useState(false)
  const [disconnectError, setDisconnectError] = useState<string | null>(null)
  const {
    data: enrollments,
    loading,
    error,
  } = useApi<Enrollment[]>(`/connections?_r=${refreshKey}`)

  const refresh = useCallback(() => setRefreshKey((k) => k + 1), [])

  const { isPro, isLoaded: entitlementsLoaded } = useEntitlements()
  const { open, linking, linkError } = useStripeLink(refresh)

  const disconnect = useCallback(
    async (enrollmentId: string) => {
      setDisconnecting(true)
      setDisconnectError(null)
      try {
        const token = await getToken()
        if (!token) throw new Error("Not authenticated")
        await apiFetch(`/connections/${enrollmentId}`, token, {
          method: "DELETE",
        })
        setPendingDisconnect(null)
        refresh()
      } catch (e) {
        console.error("Failed to disconnect:", e)
        setDisconnectError("We couldn't disconnect this bank. Please try again.")
      } finally {
        setDisconnecting(false)
      }
    },
    [getToken, refresh],
  )

  const resolvedState = (enrollment: Enrollment) =>
    enrollment.state ?? (enrollment.disconnected_at ? "disconnected" : "active")
  const active = enrollments?.filter((e) => resolvedState(e) === "active") ?? []
  const needsAttention = enrollments?.filter((e) => resolvedState(e) === "needs_attention") ?? []
  const disconnected = enrollments?.filter((e) => resolvedState(e) === "disconnected") ?? []
  const isEmpty = active.length === 0 && needsAttention.length === 0 && disconnected.length === 0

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
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setDisconnectError(null)
                      setPendingDisconnect(enrollment)
                    }}
                  >
                    Disconnect
                  </Button>
                </div>
              ))}
            </div>
          )}

          {needsAttention.length > 0 && (
            <div className="flex flex-col gap-3">
              <h3 className="type-caption font-semibold uppercase tracking-wider">
                Needs attention
              </h3>
              <div className="overflow-hidden rounded-xl border bg-card shadow-card">
                {needsAttention.map((enrollment, i) => (
                  <div
                    key={enrollment.id}
                    className={cn("flex items-center gap-3 px-4 py-3", i > 0 && "border-t")}
                  >
                    <InstitutionLogo name={enrollment.institution_name} />
                    <div className="min-w-0 flex-1">
                      <div className="type-label">{enrollment.institution_name}</div>
                      <div className="type-caption">Authentication needs to be renewed</div>
                    </div>
                    <Badge variant="warning">
                      <span className="size-1.5 rounded-full bg-warning" />
                      Needs attention
                    </Badge>
                    {isPro && (
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={linking}
                        onClick={() => void open(enrollment.id)}
                      >
                        {linking ? "Reconnecting…" : "Reconnect"}
                      </Button>
                    )}
                  </div>
                ))}
              </div>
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
                    {isPro && (
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={linking}
                        onClick={() => void open(enrollment.id)}
                      >
                        {linking ? "Reconnecting…" : "Connect again"}
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {linkError && (
        <p className="text-sm text-destructive" role="alert">
          {linkError}
        </p>
      )}

      <AlertDialog
        open={pendingDisconnect !== null}
        onOpenChange={(open) => {
          if (!open && !disconnecting) {
            setPendingDisconnect(null)
            setDisconnectError(null)
          }
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Disconnect {pendingDisconnect?.institution_name ?? "this bank"}?
            </AlertDialogTitle>
            <AlertDialogDescription>
              This stops future balance and transaction updates. Existing financial history stays
              stored, but will no longer appear in your accounts or assistant.
            </AlertDialogDescription>
          </AlertDialogHeader>
          {disconnectError && (
            <p className="mt-3 text-sm text-destructive" role="alert">
              {disconnectError}
            </p>
          )}
          <AlertDialogFooter>
            <AlertDialogCancel disabled={disconnecting}>Cancel</AlertDialogCancel>
            <Button
              variant="destructive"
              disabled={!pendingDisconnect || disconnecting}
              onClick={() => {
                if (pendingDisconnect) void disconnect(pendingDisconnect.id)
              }}
            >
              {disconnecting ? "Disconnecting…" : "Disconnect bank"}
            </Button>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}
