import { type ReactNode, Suspense } from "react"
import { Skeleton } from "@/components/ui/skeleton"

export function RouteLoading() {
  return (
    <output
      aria-busy="true"
      aria-label="Loading page"
      className="mx-auto flex min-h-full w-full max-w-4xl flex-col gap-6 py-6"
      data-testid="route-loading"
    >
      <Skeleton className="h-5 w-24" />
      <div className="space-y-3">
        <Skeleton className="h-9 w-52 max-w-full" />
        <Skeleton className="h-5 w-80 max-w-full" />
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        <Skeleton className="h-36 w-full rounded-xl" />
        <Skeleton className="h-36 w-full rounded-xl" />
      </div>
    </output>
  )
}

export function RouteSuspense({ children }: { children: ReactNode }) {
  return <Suspense fallback={<RouteLoading />}>{children}</Suspense>
}
