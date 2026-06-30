import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { SectionHeading } from "@/components/SectionHeading"

describe("SectionHeading", () => {
  it("renders the title as a level-2 heading", () => {
    render(<SectionHeading title="Connections" />)
    expect(screen.getByRole("heading", { level: 2, name: "Connections" })).toBeInTheDocument()
  })

  it("renders the optional description and action", () => {
    render(
      <SectionHeading
        title="Connections"
        description="Banks linked through Teller."
        action={<button type="button">Connect a bank</button>}
      />,
    )
    expect(screen.getByText("Banks linked through Teller.")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Connect a bank" })).toBeInTheDocument()
  })

  it("omits the description when not provided", () => {
    render(<SectionHeading title="Environment" />)
    expect(screen.queryByText("Banks linked through Teller.")).not.toBeInTheDocument()
  })
})
