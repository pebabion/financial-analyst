import { useAuth } from "@clerk/clerk-react"
import { useCallback, useState } from "react"
import { SectionHeading } from "@/components/SectionHeading"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import { useApi } from "@/hooks/useApi"
import { useTellerConnect } from "@/hooks/useTellerConnect"
import { apiFetch } from "@/lib/api"
import { formatDate } from "@/lib/formatters"
import { cn } from "@/lib/utils"

interface Enrollment {
  id: string
  institution_name: string
  created_at: string
  disconnected_at: string | null
}

/** First letters of the first two words, e.g. "Bank of America" -> "BA". */
function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase() ?? "")
    .join("")
}

export function ConnectionsPage() {
  const { getToken } = useAuth()
  const [refreshKey, setRefreshKey] = useState(0)
  const { data: enrollments, loading } = useApi<Enrollment[]>(`/connections?_r=${refreshKey}`)

  const refresh = useCallback(() => setRefreshKey((k) => k + 1), [])

  const { open } = useTellerConnect(refresh)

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
        description="Banks linked through Teller. We sync balances and transactions on a schedule."
        action={<Button onClick={open}>Connect a bank</Button>}
      />

      {loading ? (
        <div className="overflow-hidden rounded-xl border">
          {["c1", "c2"].map((c, i) => (
            <div key={c} className={cn("flex items-center gap-3.5 px-4 py-3", i > 0 && "border-t")}>
              <Skeleton className="size-9 rounded-lg" />
              <div className="flex-1 space-y-1.5">
                <Skeleton className="h-4 w-40" />
                <Skeleton className="h-3 w-28" />
              </div>
            </div>
          ))}
        </div>
      ) : isEmpty ? (
        <div className="rounded-xl border border-dashed py-12 text-center">
          <p className="type-body text-muted-foreground">
            No bank connections yet. Connect a bank to start syncing your accounts.
          </p>
        </div>
      ) : (
        <div className="flex flex-col gap-6">
          {active.length > 0 && (
            <div className="overflow-hidden rounded-xl border">
              {active.map((enrollment, i) => (
                <div
                  key={enrollment.id}
                  className={cn("flex items-center gap-3.5 px-4 py-3", i > 0 && "border-t")}
                >
                  <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border bg-muted type-label">
                    {initials(enrollment.institution_name)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="type-label">{enrollment.institution_name}</div>
                    <div className="type-caption">
                      Connected {formatDate(enrollment.created_at)}
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-positive/10 px-2 py-0.5 type-caption font-medium text-positive">
                    <span className="size-1.5 rounded-full bg-positive" />
                    Active
                  </span>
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
              <div className="overflow-hidden rounded-xl border">
                {disconnected.map((enrollment, i) => (
                  <div
                    key={enrollment.id}
                    className={cn(
                      "flex items-center gap-3.5 px-4 py-3 opacity-70",
                      i > 0 && "border-t",
                    )}
                  >
                    <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border bg-muted type-label grayscale">
                      {initials(enrollment.institution_name)}
                    </div>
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
