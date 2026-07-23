import { useAuth } from "@clerk/clerk-react"
import { createContext, useCallback, useContext, useEffect, useState } from "react"
import { apiFetch } from "@/lib/api"

// Mirrors backend SettingsResponse.environment (backend/app/schemas/user.py);
// locked to the wire fixtures in src/types/contract.test.ts.
export type TellerEnvironment = "sandbox" | "production"

interface SettingsContextType {
  environment: TellerEnvironment
  setEnvironment: (env: TellerEnvironment) => Promise<void>
  loading: boolean
}

const SettingsContext = createContext<SettingsContextType>({
  environment: "sandbox",
  setEnvironment: async () => {},
  loading: true,
})

export function SettingsProvider({ children }: { children: React.ReactNode }) {
  const { getToken, isSignedIn } = useAuth()
  const [environment, setEnvironmentState] = useState<TellerEnvironment>("sandbox")
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!isSignedIn) return
    let cancelled = false
    async function load() {
      try {
        const token = await getToken()
        if (!token || cancelled) return
        const res = await apiFetch<{ environment: TellerEnvironment }>("/settings", token)
        if (!cancelled) setEnvironmentState(res.environment)
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [getToken, isSignedIn])

  const setEnvironment = useCallback(
    async (env: TellerEnvironment) => {
      const token = await getToken()
      if (!token) return
      await apiFetch("/settings", token, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ environment: env }),
      })
      setEnvironmentState(env)
    },
    [getToken],
  )

  return (
    <SettingsContext.Provider value={{ environment, setEnvironment, loading }}>
      {children}
    </SettingsContext.Provider>
  )
}

export function useSettings() {
  return useContext(SettingsContext)
}
