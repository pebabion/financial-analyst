import { Outlet } from "react-router-dom"
import { UserMenu } from "@/components/UserMenu"

export function AppLayout() {
  return (
    <div className="relative flex h-svh flex-col">
      <div className="absolute top-4 right-4 z-10">
        <UserMenu />
      </div>
      <main className="flex-1 overflow-y-auto px-4">
        <Outlet />
      </main>
    </div>
  )
}
