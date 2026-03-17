import { useAuth } from "@clerk/clerk-react"
import { createContext, useCallback, useContext, useEffect, useState } from "react"
import { apiFetch } from "@/lib/api"

type TellerEnvironment = "sandbox" | "production"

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
        const res = await apiFetch<{ teller_environment: TellerEnvironment }>("/settings", token)
        if (!cancelled) setEnvironmentState(res.teller_environment)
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
        body: JSON.stringify({ teller_environment: env }),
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
