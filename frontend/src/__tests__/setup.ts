import { vi } from "vitest"
import "@testing-library/jest-dom/vitest"

// Clerk's billing components need a ClerkProvider and a live billing session.
// Page tests reach them through UpgradePrompt, so stub the module to a plain
// pass-through — the surrounding UI stays assertable. Files that test billing
// itself (SubscriptionPage) declare their own vi.mock, which wins over this.
vi.mock("@clerk/clerk-react/experimental", () => ({
  CheckoutButton: ({ children }: { children: React.ReactNode }) => children,
  SubscriptionDetailsButton: ({ children }: { children: React.ReactNode }) => children,
  useSubscription: () => ({
    data: null,
    isLoading: false,
    error: null,
    revalidate: () => {},
  }),
}))

// jsdom has no matchMedia, and the app shell reaches it on every render
// (SidebarProvider → useIsMobile). Default to desktop — the rail is expanded,
// not a drawer. Tests that need the mobile branch stub matchMedia themselves.
if (typeof window !== "undefined" && typeof window.matchMedia !== "function") {
  window.matchMedia = ((query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  })) as unknown as typeof window.matchMedia
}

// recharts' ResponsiveContainer needs ResizeObserver, which jsdom lacks.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = ResizeObserverStub as unknown as typeof ResizeObserver
}

// In jsdom, recharts' ResponsiveContainer measures 0x0 and never renders its
// chart. Give children fixed dimensions so charts render (and are testable).
vi.mock("recharts", async (importOriginal) => {
  const actual = await importOriginal<typeof import("recharts")>()
  const { cloneElement, isValidElement } = await import("react")
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) =>
      isValidElement(children)
        ? cloneElement(children as React.ReactElement<{ width?: number; height?: number }>, {
            width: 600,
            height: 300,
          })
        : children,
  }
})
