import { type ReactNode, useState } from "react"
import { MemoryRouter } from "react-router-dom"
import { RailSlotProvider } from "@/components/shell/rail-slot"
import { SidebarProvider } from "@/components/ui/sidebar"
import { TooltipProvider } from "@/components/ui/tooltip"

/**
 * Test stand-in for the app shell.
 *
 * Pages render their rail content through a portal into a node the shell owns
 * (see `components/shell/rail-slot.tsx`), so a page rendered bare has no rail
 * at all. This provides the slot — plus the sidebar and tooltip contexts the
 * rail's components require — and mounts it in the document so rail content is
 * queryable exactly as it is in the real shell.
 */
export function ShellHarness({
  children,
  initialEntries,
}: {
  children: ReactNode
  initialEntries?: string[]
}) {
  const [slot, setSlot] = useState<HTMLDivElement | null>(null)
  return (
    <MemoryRouter initialEntries={initialEntries}>
      <TooltipProvider>
        <SidebarProvider>
          <div data-testid="rail-slot" ref={setSlot} />
          <RailSlotProvider value={slot}>{children}</RailSlotProvider>
        </SidebarProvider>
      </TooltipProvider>
    </MemoryRouter>
  )
}
