import { useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { Page, PageHeader, PageScroll } from "@/components/Page"
import { Button } from "@/components/ui/button"
import { storedLinkToken, useBankLink } from "@/hooks/useBankLink"
import { usePageTitle } from "@/hooks/usePageTitle"

const CONNECTIONS = "/settings/connections"

/**
 * Where banks that sign in on their own site (OAuth) send the browser back.
 * This path is registered with Plaid as PLAID_REDIRECT_URI. Link resumes here
 * with the Link token saved before the redirect, then the user goes back to
 * Connections either way.
 */
export function PlaidOAuthPage() {
  usePageTitle("Connecting your bank")
  const navigate = useNavigate()
  // Read once: the hook clears the stored token when Link finishes.
  const [resumeToken] = useState(storedLinkToken)
  const [receivedRedirectUri] = useState(() => window.location.href)

  const { status, error } = useBankLink({
    resumeToken,
    receivedRedirectUri,
    onLinked: () => navigate(CONNECTIONS, { replace: true }),
    onExited: () => navigate(CONNECTIONS, { replace: true }),
  })

  const message = !resumeToken
    ? "This bank connection can't be resumed here. Start again from Connections."
    : (error ?? (status === "saving" ? "Saving your bank…" : "Finishing your bank connection…"))

  return (
    <Page>
      <PageHeader title="Connecting your bank" width="prose" />
      <PageScroll width="prose">
        <div className="flex flex-col items-start gap-4">
          <p className="type-body text-muted-foreground" role={error ? "alert" : "status"}>
            {message}
          </p>
          {(!resumeToken || error) && (
            <Button
              variant="outline"
              size="sm"
              nativeButton={false}
              render={<Link to={CONNECTIONS} />}
            >
              Back to Connections
            </Button>
          )}
        </div>
      </PageScroll>
    </Page>
  )
}
