import { useAuth } from "@clerk/clerk-react"
import { useCallback, useEffect, useRef, useState } from "react"
import { type PlaidLinkError, usePlaidLink } from "react-plaid-link"
import { apiFetch } from "@/lib/api"
import type { Enrollment } from "@/types/banking"

/**
 * Banks that sign in on their own site (OAuth) send the browser away and back
 * to /plaid/oauth. Link must then resume with the *same* Link token, and the
 * backend needs it again for the exchange, so it rides out the trip here.
 * sessionStorage: scoped to the tab, gone when the tab closes.
 */
const STORAGE_KEY = "financier.plaid.linkToken"

function rememberLinkToken(token: string | null) {
  try {
    if (token) sessionStorage.setItem(STORAGE_KEY, token)
    else sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // Storage blocked: Link still works; only the OAuth return trip can't resume.
  }
}

export function storedLinkToken(): string | null {
  try {
    return sessionStorage.getItem(STORAGE_KEY)
  } catch {
    return null
  }
}

interface LinkTokenResponse {
  link_token: string
  expiration: string
}

export type BankLinkStatus = "idle" | "preparing" | "open" | "saving"

interface UseBankLinkOptions {
  /** Called with the new connection once the backend has stored it. */
  onLinked?: (enrollment: Enrollment) => void
  /** Called when Link closes without linking (user quit, or an error). */
  onExited?: () => void
  /** OAuth return trip only: the Link token saved before the redirect. */
  resumeToken?: string | null
  /** OAuth return trip only: the full URL the bank sent the browser back to. */
  receivedRedirectUri?: string
}

/**
 * Link a bank with Plaid Link: get a Link token from the backend, open Link,
 * then hand the public token back to the backend to store the connection.
 */
export function useBankLink({
  onLinked,
  onExited,
  resumeToken = null,
  receivedRedirectUri,
}: UseBankLinkOptions = {}) {
  const { getToken } = useAuth()
  const [linkToken, setLinkToken] = useState<string | null>(resumeToken)
  const [status, setStatus] = useState<BankLinkStatus>(resumeToken ? "preparing" : "idle")
  const [error, setError] = useState<string | null>(null)

  // react-plaid-link builds its handler once per token and keeps the callbacks
  // it was first given, so read everything that changes through refs.
  const linkTokenRef = useRef(linkToken)
  linkTokenRef.current = linkToken
  const onLinkedRef = useRef(onLinked)
  onLinkedRef.current = onLinked
  const onExitedRef = useRef(onExited)
  onExitedRef.current = onExited

  const finish = useCallback(() => {
    rememberLinkToken(null)
    setLinkToken(null)
    setStatus("idle")
  }, [])

  const handleSuccess = useCallback(
    async (publicToken: string | null) => {
      const usedLinkToken = linkTokenRef.current
      if (!publicToken || !usedLinkToken) return
      setStatus("saving")
      try {
        const token = await getToken()
        if (!token) throw new Error("Not authenticated")
        const enrollment = await apiFetch<Enrollment>("/plaid/exchange", token, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ link_token: usedLinkToken, public_token: publicToken }),
        })
        finish()
        onLinkedRef.current?.(enrollment)
      } catch (e) {
        console.error("Failed to save the linked bank:", e)
        finish()
        setError("We couldn't save this bank. Please try again.")
      }
    },
    [getToken, finish],
  )

  const handleExit = useCallback(
    (linkError: PlaidLinkError | null) => {
      finish()
      if (linkError) {
        setError(
          linkError.display_message ?? "The bank connection didn't finish. Please try again.",
        )
      }
      onExitedRef.current?.()
    },
    [finish],
  )

  const onSuccessRef = useRef(handleSuccess)
  onSuccessRef.current = handleSuccess
  const onExitRef = useRef(handleExit)
  onExitRef.current = handleExit

  const {
    open,
    ready,
    error: scriptError,
  } = usePlaidLink({
    token: linkToken,
    receivedRedirectUri,
    onSuccess: (publicToken) => void onSuccessRef.current(publicToken),
    onExit: (linkError) => onExitRef.current(linkError),
  })

  // Open as soon as Link is ready for the token we just fetched (or resumed).
  useEffect(() => {
    if (status === "preparing" && linkToken && ready) {
      setStatus("open")
      open()
    }
  }, [status, linkToken, ready, open])

  useEffect(() => {
    if (scriptError) {
      finish()
      setError("Plaid couldn't load. Check your connection, or turn off any content blocker.")
    }
  }, [scriptError, finish])

  const start = useCallback(async () => {
    setError(null)
    setStatus("preparing")
    try {
      const token = await getToken()
      if (!token) throw new Error("Not authenticated")
      const response = await apiFetch<LinkTokenResponse>("/plaid/link-token", token, {
        method: "POST",
      })
      rememberLinkToken(response.link_token)
      setLinkToken(response.link_token)
    } catch (e) {
      console.error("Failed to start bank linking:", e)
      setStatus("idle")
      setError("We couldn't start linking a bank. Please try again.")
    }
  }, [getToken])

  return { start, status, error, busy: status !== "idle" }
}
