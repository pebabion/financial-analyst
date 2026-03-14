import { SignedIn, SignedOut, SignInButton, UserButton, useAuth } from "@clerk/clerk-react"
import { Link } from "react-router-dom"
import { Button, buttonVariants } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

export function HomePage() {
  const { isLoaded } = useAuth()

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-6 bg-background p-8 text-foreground">
      <h1 className="text-4xl font-bold tracking-tight">Fullstack Template</h1>
      <p className="max-w-md text-center text-muted-foreground">
        Vite + React + FastAPI + PostgreSQL. Ready to build.
      </p>

      {!isLoaded ? (
        <Skeleton className="h-10 w-32" />
      ) : (
        <>
          <SignedOut>
            <SignInButton mode="modal">
              <Button size="lg">Sign In</Button>
            </SignInButton>
          </SignedOut>

          <SignedIn>
            <div className="flex items-center gap-4">
              <Link to="/dashboard" className={buttonVariants()}>
                Go to Dashboard
              </Link>
              <UserButton />
            </div>
          </SignedIn>
        </>
      )}
    </div>
  )
}
