import { render, screen } from "@testing-library/react"
import { lazy } from "react"
import { describe, expect, it } from "vitest"
import { RouteSuspense } from "@/components/RouteSuspense"

const PendingRoute = lazy(() => new Promise<never>(() => {}))

describe("RouteSuspense", () => {
  it("shows an accessible skeleton while a route module loads", () => {
    render(
      <RouteSuspense>
        <PendingRoute />
      </RouteSuspense>,
    )

    expect(screen.getByRole("status", { name: "Loading page" })).toHaveAttribute(
      "aria-busy",
      "true",
    )
    expect(screen.getByTestId("route-loading")).toBeInTheDocument()
  })
})
