import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { InstitutionLogo } from "@/components/InstitutionLogo"

describe("InstitutionLogo", () => {
  it("renders the bundled SVG when one matches the institution slug", () => {
    // example-bank.svg ships in src/assets/bank-logos as a template.
    render(<InstitutionLogo name="Example Bank" />)
    const img = screen.getByRole("img", { name: "Example Bank" })
    expect(img).toBeInTheDocument()
    expect(img.getAttribute("src")).toBeTruthy()
  })

  it("falls back to a monogram when there is no matching logo", () => {
    render(<InstitutionLogo name="Bank of America" />)
    expect(screen.getByText("BA")).toBeInTheDocument()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
  })

  it("builds the monogram from meaningful words", () => {
    render(<InstitutionLogo name="American Express" />)
    expect(screen.getByText("AE")).toBeInTheDocument()
  })

  it("falls back to raw words when a name is only connector words", () => {
    render(<InstitutionLogo name="of the" />)
    expect(screen.getByText("OT")).toBeInTheDocument()
  })
})
