import * as Sentry from "@sentry/react"

/**
 * Browser error reporting — off unless `VITE_SENTRY_DSN` is set at build time.
 *
 * Vite inlines env vars at build, not at runtime, so the DSN has to be present
 * when the bundle is produced (see the frontend build step in
 * `.github/workflows/deploy.yml`). A Sentry DSN is public by design — it is
 * shipped in every client bundle and only permits writing events — so it is a
 * build input, not a secret.
 *
 * The options mirror the backend's for the same reason: this application shows
 * people their bank balances, and an error reporter is a pipe to a third party.
 * `sendDefaultPii: false` keeps IPs and cookies out; no Session Replay, which
 * would otherwise record the DOM of a page displaying real account numbers.
 */
export function initSentry(env: ImportMetaEnv = import.meta.env): boolean {
  const dsn = env.VITE_SENTRY_DSN
  if (!dsn) return false

  Sentry.init({
    dsn,
    environment: env.MODE,
    sendDefaultPii: false,
    // Errors only. Traces draw on a separate free-tier quota and would tell us
    // little about an app this size.
    tracesSampleRate: 0,
    integrations: [],
  })
  return true
}
