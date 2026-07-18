import { Outlet } from "react-router-dom"

export function AppLayout() {
  // Account controls live where each surface already has a nav: the bottom of
  // the chat rail, and the Settings sidebar. No floating corner avatar.
  return (
    <div className="flex h-svh flex-col">
      <main className="flex-1 overflow-y-auto px-4 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
