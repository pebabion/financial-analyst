import { UserButton, useUser } from "@clerk/clerk-react"
import { Link } from "react-router-dom"
import { buttonVariants } from "@/components/ui/button"

export function DashboardPage() {
  const { user } = useUser()

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="flex items-center justify-between border-b px-6 py-4">
        <Link to="/" className={buttonVariants({ variant: "ghost" })}>
          Home
        </Link>
        <UserButton />
      </header>

      <main className="flex flex-1 flex-col items-center justify-center gap-4 p-8">
        <h1 className="text-3xl font-bold">Dashboard</h1>
        <p className="text-muted-foreground">
          Welcome, {user?.firstName ?? "User"}. Start building your app here.
        </p>
      </main>
    </div>
  )
}
