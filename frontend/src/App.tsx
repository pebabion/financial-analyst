import { ClerkProvider, SignedIn, SignedOut, SignIn } from "@clerk/clerk-react"
import { dark } from "@clerk/themes"
import { lazy } from "react"
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { AppLayout } from "@/components/AppLayout"
import { RouteSuspense } from "@/components/RouteSuspense"
import { TooltipProvider } from "@/components/ui/tooltip"
import { ThemeProvider, useTheme } from "@/contexts/ThemeContext"

const SettingsLayout = lazy(() =>
  import("@/components/SettingsLayout").then((module) => ({ default: module.SettingsLayout })),
)
const AccountsPage = lazy(() =>
  import("@/pages/AccountsPage").then((module) => ({ default: module.AccountsPage })),
)
const AppearancePage = lazy(() =>
  import("@/pages/AppearancePage").then((module) => ({ default: module.AppearancePage })),
)
const ChatPage = lazy(() =>
  import("@/pages/ChatPage").then((module) => ({ default: module.ChatPage })),
)
const ConnectionsPage = lazy(() =>
  import("@/pages/ConnectionsPage").then((module) => ({ default: module.ConnectionsPage })),
)
const SubscriptionPage = lazy(() =>
  import("@/pages/SubscriptionPage").then((module) => ({ default: module.SubscriptionPage })),
)

const clerkPubKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY

if (!clerkPubKey) {
  throw new Error("Missing VITE_CLERK_PUBLISHABLE_KEY in environment variables")
}

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  return (
    <>
      <SignedIn>{children}</SignedIn>
      <SignedOut>
        <div className="flex min-h-svh items-center justify-center">
          <SignIn />
        </div>
      </SignedOut>
    </>
  )
}

export default function App() {
  return (
    <ThemeProvider>
      <ThemedApp />
    </ThemeProvider>
  )
}

/** Inside ThemeProvider so Clerk's own UI (sign-in, modals) follows the theme. */
function ThemedApp() {
  const { resolvedTheme } = useTheme()
  return (
    <ClerkProvider
      publishableKey={clerkPubKey}
      appearance={{ baseTheme: resolvedTheme === "dark" ? dark : undefined }}
    >
      <TooltipProvider>
        <BrowserRouter>
          <Routes>
            <Route
              element={
                <ProtectedRoute>
                  <AppLayout />
                </ProtectedRoute>
              }
            >
              {/* Landing: finance chat */}
              <Route
                path="/"
                element={
                  <RouteSuspense>
                    <ChatPage />
                  </RouteSuspense>
                }
              />

              {/* Accounts: balances and transactions, a module of its own */}
              <Route
                path="/accounts"
                element={
                  <RouteSuspense>
                    <AccountsPage />
                  </RouteSuspense>
                }
              />

              {/* Settings hub with sub-routes */}
              <Route
                path="/settings"
                element={
                  <RouteSuspense>
                    <SettingsLayout />
                  </RouteSuspense>
                }
              >
                <Route index element={<Navigate to="/settings/connections" replace />} />
                <Route
                  path="connections"
                  element={
                    <RouteSuspense>
                      <ConnectionsPage />
                    </RouteSuspense>
                  }
                />
                <Route
                  path="appearance"
                  element={
                    <RouteSuspense>
                      <AppearancePage />
                    </RouteSuspense>
                  }
                />
                <Route
                  path="subscription"
                  element={
                    <RouteSuspense>
                      <SubscriptionPage />
                    </RouteSuspense>
                  }
                />
              </Route>

              {/* Legacy paths — subscription moved into Settings, accounts moved out */}
              <Route
                path="/subscription"
                element={<Navigate to="/settings/subscription" replace />}
              />
              <Route path="/settings/accounts" element={<Navigate to="/accounts" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </TooltipProvider>
    </ClerkProvider>
  )
}
