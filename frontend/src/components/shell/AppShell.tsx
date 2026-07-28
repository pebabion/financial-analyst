import { useState } from "react"
import { Outlet } from "react-router-dom"
import { AppSidebar } from "@/components/shell/AppSidebar"
import { BrandMark } from "@/components/shell/BrandMark"
import { RailSlotProvider } from "@/components/shell/rail-slot"
import { SidebarInset, SidebarProvider, SidebarTrigger, useSidebar } from "@/components/ui/sidebar"

/**
 * The rail is off-canvas below md, so mobile gets a bar to open it from — and
 * it doubles as the app's only identity anchor on small screens. It replaces
 * two `absolute top-4 left-2` toolbars that had no positioned ancestor to
 * resolve against.
 *
 * Gated on `isMobile` rather than `md:hidden` so the bar isn't in the DOM at
 * desktop width: a CSS-hidden copy would put a second "Financier" landmark and
 * a hidden drawer button in the accessibility tree.
 */
function MobileBar() {
  const { isMobile } = useSidebar()
  if (!isMobile) return null
  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b bg-background px-2">
      <SidebarTrigger aria-label="Open navigation" />
      <BrandMark className="size-5" />
      <span className="type-label">Financier</span>
    </header>
  )
}

/**
 * The authed shell: one rail, one canvas, one scroll owner per page.
 *
 * What this replaces is worth stating, because the old arrangement is easy to
 * drift back into: `AppLayout` used to be a bare flex div, so every page
 * re-implemented its own rail, its own mobile drawer, and its own scroll
 * container — the same forty lines in ChatPage and AccountsPage, and a third
 * variant in Settings. The shell owns all three now. A page renders content
 * and, if it has any, a `<RailSection>`.
 *
 * The wrapper is `h-svh overflow-hidden` and the inset doesn't scroll: each
 * page owns exactly one scroll container. Nesting two (a scrolling `<main>`
 * around a scrolling page) is what made the old scroll behaviour erratic.
 */
export function AppShell() {
  // Set by a ref callback in the sidebar, so it lands after first paint;
  // <RailSection> renders nothing until then. Held here because the sidebar
  // and the routed page are siblings and both need it.
  const [railSlot, setRailSlot] = useState<HTMLDivElement | null>(null)

  return (
    <SidebarProvider className="h-svh overflow-hidden">
      <RailSlotProvider value={railSlot}>
        <AppSidebar railSlotRef={setRailSlot} />
        <SidebarInset className="flex min-w-0 flex-col overflow-hidden">
          <MobileBar />
          <Outlet />
        </SidebarInset>
      </RailSlotProvider>
    </SidebarProvider>
  )
}
