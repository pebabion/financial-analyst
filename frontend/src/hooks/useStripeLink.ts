import { useAuth } from "@clerk/clerk-react"
import { loadStripe, type Stripe } from "@stripe/stripe-js"
import { useCallback, useRef, useState } from "react"
import { apiFetch } from "@/lib/api"

interface LinkSession {
  id: string
  client_secret: string
}

/**
 * Bank linking via Stripe Financial Connections (replaces Teller Connect).
 * Flow: backend mints a session → Stripe.js modal collects accounts →
 * backend persists them and subscribes to transaction refreshes.
 */
export function useStripeLink(onSuccess?: () => void) {
  const { getToken } = useAuth()
  const stripeRef = useRef<Promise<Stripe | null> | null>(null)
  const [linking, setLinking] = useState(false)

  const open = useCallback(async () => {
    // Read lazily (not module scope) so tests can stub the env per-run.
    const publishableKey = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY as string | undefined
    if (!publishableKey) {
      console.error("Missing VITE_STRIPE_PUBLISHABLE_KEY")
      return
    }
    if (linking) return
    setLinking(true)
    try {
      const token = await getToken()
      if (!token) throw new Error("Not authenticated")

      stripeRef.current ??= loadStripe(publishableKey)
      const stripe = await stripeRef.current
      if (!stripe) throw new Error("Stripe.js failed to load")

      const session = await apiFetch<LinkSession>("/stripe/link-session", token, {
        method: "POST",
      })
      const result = await stripe.collectFinancialConnectionsAccounts({
        clientSecret: session.client_secret,
      })
      if (result.error) throw new Error(result.error.message)
      // User closed the modal without linking — not an error, just done.
      if (!result.financialConnectionsSession?.accounts?.length) return

      const fresh = await getToken()
      if (!fresh) throw new Error("Not authenticated")
      await apiFetch("/stripe/link-session/complete", fresh, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: session.id }),
      })
      onSuccess?.()
    } catch (e) {
      console.error("Failed to link bank account:", e)
    } finally {
      setLinking(false)
    }
  }, [getToken, linking, onSuccess])

  return { open, linking }
}
