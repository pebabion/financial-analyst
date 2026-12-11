import { MessagesSquare, Settings, Wallet } from "lucide-react"
import type { ComponentType, Ref } from "react"
import { NavLink, useMatch } from "react-router-dom"
import { BrandMark } from "@/components/shell/BrandMark"
import { UserMenu } from "@/components/UserMenu"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  SidebarSeparator,
} from "@/components/ui/sidebar"

interface NavItem {
  to: string
  label: string
  icon: ComponentType<{ className?: string }>
}

/** The two peer modules. Order is the information hierarchy — don't shuffle. */
const MODULES: NavItem[] = [
  { to: "/chat", label: "Chat", icon: MessagesSquare },
  { to: "/accounts", label: "Accounts", icon: Wallet },
]

/** A destination, but not a module: it configures what the modules read. */
const HUB: NavItem = { to: "/settings", label: "Settings", icon: Settings }

function NavRow({ item }: { item: NavItem }) {
  // end:false so /settings stays lit on /settings/connections. Matching is
  // segment-wise, so /chat doesn't light up for some other /chat-prefixed path.
  const active = useMatch({ path: item.to, end: false }) !== null
  return (
    <SidebarMenuItem>
      <SidebarMenuButton render={<NavLink to={item.to} />} isActive={active} tooltip={item.label}>
        <item.icon />
        <span>{item.label}</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  )
}

/**
 * The one navigation surface in the app.
 *
 * Ordered the way navigation has to be ordered: identity, then where you can
 * go, then what's inside where you are, then who you are. The previous rail
 * inverted the middle two — module links sat at the *bottom*, under a
 * scrolling list of thread titles — which left the eye with nothing to anchor
 * on and is most of why the app read as unstructured.
 *
 * The contextual section is a portal target filled by the open page; see
 * `rail-slot.tsx` for why it isn't a context holding JSX.
 */
export function AppSidebar({ railSlotRef }: { railSlotRef: Ref<HTMLDivElement> }) {
  return (
    <Sidebar collapsible="offcanvas">
      <SidebarHeader className="px-3 py-3.5">
        <NavLink
          to="/chat"
          className="flex items-center gap-2.5 rounded-md outline-none focus-visible:ring-2 focus-visible:ring-sidebar-ring"
        >
          <BrandMark className="size-6" />
          <span className="font-semibold text-[0.9375rem] tracking-[-0.015em]">Financier</span>
        </NavLink>
      </SidebarHeader>

      <SidebarGroup className="py-0">
        {/* gap-1: `SidebarMenu` defaults to gap-0, which is fine for a list
         * where at most one row is ever filled. Here two rows sit next to each
         * other and both take a fill — one from data-active, the other from
         * hover — so at zero gap the two rounded rectangles abut and read as a
         * single merged block rather than two peers. */}
        <SidebarMenu className="gap-1">
          {MODULES.map((item) => (
            <NavRow key={item.to} item={item} />
          ))}
        </SidebarMenu>
      </SidebarGroup>

      {/* data-horizontal:w-auto — the base Separator sets its width under the same
       * variant, so a bare w-auto loses and the line overhangs the rail. */}
      <SidebarSeparator className="mx-3 my-2 data-horizontal:w-auto" />

      {/* Contextual: threads under Chat, accounts under Accounts, sections
       * under Settings. Scrolls on its own so the footer stays put. */}
      <SidebarContent className="min-h-0">
        <div ref={railSlotRef} className="flex min-h-0 flex-1 flex-col" />
      </SidebarContent>

      <SidebarFooter className="gap-1 p-2">
        <SidebarMenu>
          <NavRow item={HUB} />
        </SidebarMenu>
        <UserMenu />
      </SidebarFooter>

      <SidebarRail />
    </Sidebar>
  )
}
