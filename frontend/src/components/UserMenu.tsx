import { useClerk, useUser } from "@clerk/clerk-react"
import { LogOut, Settings, Sparkles } from "lucide-react"
import { useNavigate } from "react-router-dom"
import { EnvironmentBadge } from "@/components/EnvironmentBadge"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

/**
 * Minimal account control for the chat shell: a corner avatar that opens a
 * dropdown with Settings, Subscription, and Log out. Replaces the old sidebar.
 */
export function UserMenu() {
  const navigate = useNavigate()
  const { user } = useUser()
  const { signOut } = useClerk()

  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        render={
          <button
            type="button"
            aria-label="Account menu"
            className="rounded-full outline-none ring-offset-background focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          />
        }
      >
        <img
          src={user?.imageUrl}
          alt={user?.fullName ?? "User"}
          className="size-9 rounded-full border"
        />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" sideOffset={8} className="min-w-56">
        <DropdownMenuLabel>
          <div className="flex flex-col gap-1">
            <span className="truncate font-medium text-sm">{user?.fullName ?? "User"}</span>
            <span className="truncate text-muted-foreground text-xs">
              {user?.primaryEmailAddress?.emailAddress ?? ""}
            </span>
            <EnvironmentBadge className="mt-1 text-[10px]" />
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem onClick={() => navigate("/settings")}>
            <Settings />
            Settings
          </DropdownMenuItem>
          <DropdownMenuItem onClick={() => navigate("/subscription")}>
            <Sparkles />
            Subscription
          </DropdownMenuItem>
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
