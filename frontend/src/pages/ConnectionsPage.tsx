import { useAuth } from "@clerk/clerk-react"
import { useCallback, useState } from "react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { useApi } from "@/hooks/useApi"
import { useTellerConnect } from "@/hooks/useTellerConnect"
import { apiFetch } from "@/lib/api"
import { formatDate } from "@/lib/formatters"

interface Enrollment {
  id: string
  institution_name: string
  created_at: string
  disconnected_at: string | null
}

export function ConnectionsPage() {
  const { getToken } = useAuth()
  const [refreshKey, setRefreshKey] = useState(0)
  const { data: enrollments, loading } = useApi<Enrollment[]>(
    `/connections?_r=${refreshKey}`,
  )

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

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Connections</h1>
        <Button onClick={open}>Connect a Bank</Button>
      </div>

      {loading ? (
        <p className="text-muted-foreground">Loading...</p>
      ) : active.length === 0 && disconnected.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center">
            <p className="text-muted-foreground">
              No bank connections yet. Click "Connect a Bank" to get started.
            </p>
          </CardContent>
        </Card>
      ) : (
        <>
          {active.length > 0 && (
            <div className="flex flex-col gap-3">
              {active.map((enrollment) => (
                <Card key={enrollment.id}>
                  <CardHeader>
                    <div className="flex items-center justify-between">
                      <CardTitle className="text-base">
                        {enrollment.institution_name}
                      </CardTitle>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => disconnect(enrollment.id)}
                      >
                        Disconnect
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground">
                      Connected {formatDate(enrollment.created_at)}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}

          {disconnected.length > 0 && (
            <div className="flex flex-col gap-3">
              <h2 className="text-sm font-medium text-muted-foreground">
                Disconnected
              </h2>
              {disconnected.map((enrollment) => (
                <Card key={enrollment.id} className="opacity-60">
                  <CardHeader>
                    <CardTitle className="text-base">
                      {enrollment.institution_name}
                    </CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm text-muted-foreground">
                      Connected {formatDate(enrollment.created_at)} &middot;
                      Disconnected {formatDate(enrollment.disconnected_at!)}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}
