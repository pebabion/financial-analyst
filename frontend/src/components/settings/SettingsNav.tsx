import { Crown, Link2, SunMoon } from "lucide-react"
import type { ComponentType } from "react"
import { NavLink, useMatch } from "react-router-dom"
import { RailGroup } from "@/components/shell/RailGroup"
import { SidebarMenu, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"

interface SettingsSection {
  to: string
  label: string
  icon: ComponentType<{ className?: string }>
}

/**
 * Accounts is a module of its own (/accounts) — Settings configures the data
 * sources and preferences behind the modules, never the data itself.
 */
const SECTIONS: SettingsSection[] = [
  { to: "/settings/connections", label: "Connections", icon: Link2 },
  { to: "/settings/appearance", label: "Appearance", icon: SunMoon },
  { to: "/settings/subscription", label: "Subscription", icon: Crown },
]

function SectionRow({ section }: { section: SettingsSection }) {
  const active = useMatch({ path: section.to, end: true }) !== null
  return (
    <SidebarMenuItem>
      <SidebarMenuButton render={<NavLink to={section.to} />} isActive={active}>
        <section.icon />
        <span>{section.label}</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  )
}

/**
 * Settings' rail section. It sits in the same column as the chat thread list
 * and the account list rather than in a bespoke in-page nav, which is what
 * used to make Settings feel like a different application: it had its own
 * layout, its own width, its own sign-out, and a "Back to chat" link standing
 * in for navigation the rail already provides.
 */
export function SettingsNav() {
  return (
    <RailGroup label="Settings" testId="settings-nav">
      <SidebarMenu>
        {SECTIONS.map((section) => (
          <SectionRow key={section.to} section={section} />
        ))}
      </SidebarMenu>
    </RailGroup>
  )
}
