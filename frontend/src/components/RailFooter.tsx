import { MessagesSquare, Wallet } from "lucide-react"
import type { ComponentType } from "react"
import { NavLink } from "react-router-dom"
import { UserMenu } from "@/components/UserMenu"
import { cn } from "@/lib/utils"

interface ModuleLink {
  to: string
  label: string
  icon: ComponentType<{ className?: string }>
  /** Exact matching, for "/" — otherwise it stays active on every route. */
  end?: boolean
}

const MODULES: ModuleLink[] = [
  { to: "/", label: "Chat", icon: MessagesSquare, end: true },
  { to: "/accounts", label: "Accounts", icon: Wallet },
]

/**
 * The bottom of every module rail: switch modules, then the account menu.
 * Chat and Accounts are peers, so the switcher lives in the chrome the two
 * already share rather than in a second, always-on nav layer — and it comes
 * along for free wherever a rail is rendered, including the mobile drawer.
 */
export function RailFooter() {
  return (
    <div className="mt-2 flex flex-col gap-1 border-border/60 border-t pt-2">
      <nav aria-label="Modules" className="flex flex-col gap-0.5">
        {MODULES.map((module) => (
          <NavLink
            key={module.to}
            to={module.to}
            end={module.end}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-lg px-2.5 py-2 type-label outline-none transition-colors motion-fast focus-visible:ring-2 focus-visible:ring-ring max-md:py-2.5",
                isActive
                  ? "bg-muted font-medium text-foreground"
                  : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
              )
            }
          >
            <module.icon className="size-4 shrink-0" />
            {module.label}
          </NavLink>
        ))}
      </nav>
      <UserMenu variant="rail" />
    </div>
  )
}
