import { useClerk, useUser } from "@clerk/clerk-react"
import { ChevronsUpDown, Crown, LogOut, Settings, SunMoon } from "lucide-react"
import { useNavigate } from "react-router-dom"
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

/**
 * Account control: identity row plus a dropdown with Settings, Subscription,
 * Theme, and Log out. It lives at the bottom of the shell's rail — the one
 * place it appears — so there is no floating corner avatar variant to keep in
 * sync with it.
 */
export function UserMenu() {
  const navigate = useNavigate()
  const { user } = useUser()
  const { signOut } = useClerk()
  const { theme, setTheme } = useTheme()
  const name = user?.fullName ?? "User"
  const email = user?.primaryEmailAddress?.emailAddress ?? ""

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label="Account menu"
        className="flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left outline-none transition-colors motion-fast hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring"
      >
        <img
          src={user?.imageUrl}
          alt={name}
          className="size-7 shrink-0 rounded-full border border-sidebar-border"
        />
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate type-label">{name}</span>
          {email && <span className="truncate type-caption">{email}</span>}
        </span>
        <ChevronsUpDown className="size-4 shrink-0 text-muted-foreground" />
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="start"
        side="top"
        sideOffset={8}
        className="w-(--anchor-width) min-w-56"
      >
        <div className="flex flex-col gap-1 px-1.5 py-1">
          <span className="truncate type-label">{name}</span>
          <span className="truncate type-caption">{email}</span>
        </div>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={() => navigate("/settings")}>
            <Settings />
            Settings
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => navigate("/settings/subscription")}>
            <Crown />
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
