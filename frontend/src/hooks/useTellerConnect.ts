import { useAuth } from "@clerk/clerk-react"
import { useCallback, useRef } from "react"
import { useSettings } from "@/contexts/SettingsContext"
import { apiFetch } from "@/lib/api"

const applicationId = import.meta.env.VITE_TELLER_APPLICATION_ID

// Teller environment that the app's "Live" tier connects in. Defaults to
// development (free, real banks, <=100 connections); set to "production" to use
// the paid tier. Sandbox always maps to Teller's sandbox.
const liveEnvironment = (import.meta.env.VITE_TELLER_LIVE_ENVIRONMENT || "development") as
  | "development"
  | "production"

export function useTellerConnect(onSuccess?: () => void) {
  const { getToken } = useAuth()
  const { environment } = useSettings()
  const instanceRef = useRef<TellerConnectInstance | null>(null)

  const open = useCallback(() => {
    if (!applicationId) {
      console.error("Missing VITE_TELLER_APPLICATION_ID")
      return
    }

    const tellerEnvironment = environment === "sandbox" ? "sandbox" : liveEnvironment

    const instance = TellerConnect.setup({
      applicationId,
      environment: tellerEnvironment,
      onSuccess: async (payload) => {
        try {
          const token = await getToken()
          if (!token) throw new Error("Not authenticated")
          await apiFetch("/connections", token, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              enrollment_id: payload.enrollment.id,
              access_token: payload.accessToken,
              institution_id: payload.enrollment.institution.id,
              institution_name: payload.enrollment.institution.name,
            }),
          })
          onSuccess?.()
        } catch (e) {
          console.error("Failed to save enrollment:", e)
        }
      },
    })

    instanceRef.current = instance
    instance.open()
  }, [getToken, onSuccess, environment])

  return { open }
}
