import { Outlet, useLocation } from "react-router-dom"
import { UserMenu } from "@/components/UserMenu"

export function AppLayout() {
  // On the chat page the account control lives at the bottom of the thread
  // rail; the floating avatar is only for pages without a sidebar (Settings).
  const onChat = useLocation().pathname === "/"

  return (
    <div className="relative flex h-svh flex-col">
      {!onChat && (
        <div className="absolute top-4 right-4 z-10">
          <UserMenu />
        </div>
      )}
      <main className="flex-1 overflow-y-auto px-4 sm:px-6">
        <Outlet />
      </main>
    </div>
  )
}
