import { useEffect } from "react"

export const BASE_TITLE = "Financier"

/**
 * Keeps the browser tab title in sync with what the user is looking at, e.g.
 * "Accounts · Financier" or a chat thread's title. Pass `null`/`undefined` for
 * the bare app name (used on the empty chat screen).
 */
export function usePageTitle(title?: string | null) {
  useEffect(() => {
    document.title = title ? `${title} · ${BASE_TITLE}` : BASE_TITLE
  }, [title])
}
