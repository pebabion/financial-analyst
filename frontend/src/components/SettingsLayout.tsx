import { ArrowLeft } from "lucide-react"
import { Link, NavLink, Outlet } from "react-router-dom"
import { cn } from "@/lib/utils"

const tabs = [
  { to: "/settings/accounts", label: "Accounts" },
  { to: "/settings/connections", label: "Connections" },
  { to: "/settings/environment", label: "Environment" },
  { to: "/settings/worker", label: "Worker" },
]

export function SettingsLayout() {
  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 py-6">
      <Link
        to="/"
        className="flex w-fit items-center gap-1.5 type-label text-muted-foreground transition-colors hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Back to chat
      </Link>
      <h1 className="type-title">Settings</h1>
      <nav className="flex gap-1 border-b">
        {tabs.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            className={({ isActive }) =>
              cn(
                "border-b-2 px-3 py-2 type-label transition-colors",
                isActive
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:text-foreground",
              )
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      <div>
        <Outlet />
      </div>
    </div>
  )
}
