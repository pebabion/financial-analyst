import { ClerkProvider, SignedIn, SignedOut, SignIn } from "@clerk/clerk-react"
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom"
import { AppLayout } from "@/components/AppLayout"
import { SettingsLayout } from "@/components/SettingsLayout"
import { TooltipProvider } from "@/components/ui/tooltip"
import { SettingsProvider } from "@/contexts/SettingsContext"
import { ChatPage } from "@/pages/ChatPage"
import { ConnectionsPage } from "@/pages/ConnectionsPage"
import { DashboardPage } from "@/pages/DashboardPage"
import { SettingsPage } from "@/pages/SettingsPage"
import { SubscriptionPage } from "@/pages/SubscriptionPage"
import { WorkerStatusPage } from "@/pages/WorkerStatusPage"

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
    <ClerkProvider publishableKey={clerkPubKey}>
      <TooltipProvider>
        <BrowserRouter>
          <SettingsProvider>
            <Routes>
              <Route
                element={
                  <ProtectedRoute>
                    <AppLayout />
                  </ProtectedRoute>
                }
              >
                {/* Landing: finance chat */}
                <Route path="/" element={<ChatPage />} />

                {/* Settings hub with sub-routes */}
                <Route path="/settings" element={<SettingsLayout />}>
                  <Route index element={<Navigate to="/settings/accounts" replace />} />
                  <Route path="accounts" element={<DashboardPage />} />
                  <Route path="connections" element={<ConnectionsPage />} />
                  <Route path="environment" element={<SettingsPage />} />
                  <Route path="subscription" element={<SubscriptionPage />} />
                  <Route path="worker" element={<WorkerStatusPage />} />
                </Route>

                {/* Legacy path — subscription now lives inside Settings */}
                <Route
                  path="/subscription"
                  element={<Navigate to="/settings/subscription" replace />}
                />
              </Route>
            </Routes>
          </SettingsProvider>
        </BrowserRouter>
      </TooltipProvider>
    </ClerkProvider>
  )
}
