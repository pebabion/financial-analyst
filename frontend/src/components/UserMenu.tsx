import { useClerk, useUser } from "@clerk/clerk-react"
import { ChevronsUpDown, Gem, LogOut, Settings, SunMoon } from "lucide-react"
import { useNavigate } from "react-router-dom"
import { EnvironmentBadge } from "@/components/EnvironmentBadge"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { type Theme, useTheme } from "@/contexts/ThemeContext"
import { cn } from "@/lib/utils"

interface UserMenuProps {
  /** "floating": corner avatar (non-chat pages). "rail": full-width row
   * pinned to the sidebar bottom, dropdown opens upward. */
  variant?: "floating" | "rail"
}

/**
 * Account control: the avatar/identity plus a dropdown with Settings,
 * Subscription, and Log out. Rendered at the bottom of the chat sidebar
 * (rail) and as a corner avatar on pages without a sidebar (floating).
 */
export function UserMenu({ variant = "floating" }: UserMenuProps) {
  const navigate = useNavigate()
  const { user } = useUser()
  const { signOut } = useClerk()
  const { theme, setTheme } = useTheme()
  const name = user?.fullName ?? "User"
  const email = user?.primaryEmailAddress?.emailAddress ?? ""

  const trigger =
    variant === "rail" ? (
      <DropdownMenuTrigger
        aria-label="Account menu"
        className="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left outline-none transition-colors motion-fast hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring"
      >
        <img src={user?.imageUrl} alt={name} className="size-8 shrink-0 rounded-full border" />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate type-label">{name}</span>
          {email && <span className="truncate type-caption">{email}</span>}
        </span>
        <ChevronsUpDown className="size-4 shrink-0 text-muted-foreground" />
      </DropdownMenuTrigger>
    ) : (
      <DropdownMenuTrigger
        aria-label="Account menu"
        className="rounded-full outline-none ring-offset-background focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
      >
        <img src={user?.imageUrl} alt={name} className="size-9 rounded-full border" />
      </DropdownMenuTrigger>
    )

  return (
    <DropdownMenu>
      {trigger}
      <DropdownMenuContent
        align={variant === "rail" ? "start" : "end"}
        side={variant === "rail" ? "top" : "bottom"}
        sideOffset={8}
        className={cn("min-w-56", variant === "rail" && "w-(--anchor-width)")}
      >
        <div className="flex flex-col gap-1 px-1.5 py-1">
          <span className="truncate type-label">{name}</span>
          <span className="truncate type-caption">{email}</span>
          <EnvironmentBadge className="mt-1" />
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={() => navigate("/settings")}>
            <Settings />
            Settings
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => navigate("/settings/subscription")}>
            <Gem />
            Subscription
          </DropdownMenuItem>
          <DropdownMenuSub>
            <DropdownMenuSubTrigger>
              <SunMoon />
              Theme
            </DropdownMenuSubTrigger>
            <DropdownMenuSubContent>
              <DropdownMenuRadioGroup
                value={theme}
                onValueChange={(value) => setTheme(value as Theme)}
              >
                <DropdownMenuRadioItem value="light">Light</DropdownMenuRadioItem>
                <DropdownMenuRadioItem value="dark">Dark</DropdownMenuRadioItem>
                <DropdownMenuRadioItem value="system">System</DropdownMenuRadioItem>
              </DropdownMenuRadioGroup>
            </DropdownMenuSubContent>
          </DropdownMenuSub>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => signOut()}>
          <LogOut />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
