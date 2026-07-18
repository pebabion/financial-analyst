import { useAuth } from "@clerk/clerk-react"
import { useCallback, useEffect, useState } from "react"
import { useSettings } from "@/contexts/SettingsContext"
import { apiFetch } from "@/lib/api"

export function useApi<T>(path: string | null) {
  const { getToken } = useAuth()
  const { environment } = useSettings()
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fetchData = useCallback(async () => {
    if (!path) return
    setLoading(true)
    setError(null)
    try {
      const token = await getToken()
      if (!token) throw new Error("Not authenticated")
      // Include the active environment so data refetches when the user switches
      // Demo<->Live. The backend derives the env from the user and ignores this
      // param; it exists purely to key the request on the environment.
      const sep = path.includes("?") ? "&" : "?"
      const result = await apiFetch<T>(`${path}${sep}_env=${environment}`, token)
      setData(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error")
    } finally {
      setLoading(false)
    }
  }, [path, getToken, environment])

  useEffect(() => {
    fetchData()
  }, [fetchData])

  return { data, loading, error, refetch: fetchData }
}
