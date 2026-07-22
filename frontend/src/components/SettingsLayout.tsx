import { useClerk } from "@clerk/clerk-react"
import {
  Activity,
  ArrowLeft,
  CreditCard,
  FlaskConical,
  Gem,
  Link2,
  LogOut,
  SunMoon,
} from "lucide-react"
import type { ComponentType } from "react"
import { Link, NavLink, Outlet } from "react-router-dom"
import { EnvironmentBadgeLink } from "@/components/EnvironmentBadge"
import { cn } from "@/lib/utils"

interface NavItem {
  to: string
  label: string
  icon: ComponentType<{ className?: string }>
}

const navGroups: { label: string; items: NavItem[] }[] = [
  {
    label: "Workspace",
    items: [
      { to: "/settings/accounts", label: "Accounts", icon: CreditCard },
      { to: "/settings/connections", label: "Connections", icon: Link2 },
    ],
  },
  {
    label: "Preferences",
    items: [
      { to: "/settings/environment", label: "Environment", icon: FlaskConical },
      { to: "/settings/appearance", label: "Appearance", icon: SunMoon },
    ],
  },
  {
    label: "Billing",
    items: [{ to: "/settings/subscription", label: "Subscription", icon: Gem }],
  },
  {
    label: "Advanced",
    items: [{ to: "/settings/worker", label: "Sync & worker", icon: Activity }],
  },
]

export function SettingsLayout() {
  const { signOut } = useClerk()

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6 py-6">
      <Link
        to="/"
        className="flex w-fit items-center gap-1.5 rounded-md type-label text-muted-foreground outline-none transition-colors motion-fast hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        <ArrowLeft className="size-4" />
        Back to chat
      </Link>

      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0">
          <h1 className="type-title">Settings</h1>
          <p className="mt-1 type-body text-muted-foreground">
            Manage your data sources, workspace, and sync.
          </p>
        </div>
        <EnvironmentBadgeLink className="mt-1 shrink-0" />
      </div>

      <div className="grid grid-cols-1 gap-8 sm:grid-cols-[180px_1fr]">
        <nav className="flex flex-row flex-wrap gap-x-6 gap-y-4 sm:flex-col sm:gap-5">
          {navGroups.map((group) => (
            <div key={group.label} className="flex flex-col gap-1">
              <span className="px-2.5 pb-1 type-caption font-semibold uppercase tracking-wider">
                {group.label}
              </span>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  className={({ isActive }) =>
                    cn(
                      "flex items-center gap-2.5 rounded-md px-2.5 py-1.5 type-label outline-none transition-colors motion-fast focus-visible:ring-2 focus-visible:ring-ring",
                      isActive
                        ? "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:bg-muted hover:text-foreground",
                    )
                  }
                >
                  <item.icon className="size-4" />
                  {item.label}
                </NavLink>
              ))}
            </div>
          ))}

          <button
            type="button"
            onClick={() => signOut()}
            className="flex items-center gap-2.5 rounded-md px-2.5 py-1.5 type-label text-muted-foreground outline-none transition-colors motion-fast hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring sm:mt-1"
          >
            <LogOut className="size-4" />
            Sign out
          </button>
        </nav>

        <div className="min-w-0">
          <Outlet />
        </div>
      </div>
    </div>
  )
}
