import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { InstitutionLogo } from "@/components/InstitutionLogo"

describe("InstitutionLogo", () => {
  it("renders the bundled SVG when one matches the institution slug", () => {
    // example-bank.svg ships in src/assets/bank-logos as a template.
    render(<InstitutionLogo name="Example Bank" />)
    const img = screen.getByRole("img", { name: "Example Bank" })
    expect(img).toBeInTheDocument()
    expect(img.getAttribute("data-logo-src")).toBeTruthy()
  })

  it("falls back to a monogram rather than rendering a solid block", () => {
    // Amex's available mark is a filled card silhouette. Masking flattens it to
    // one colour, so it drew as a plain white/black square at every size. The
    // asset is deliberately not bundled — the monogram is the honest fallback.
    render(<InstitutionLogo name="American Express" />)
    expect(screen.getByText("AE")).toBeInTheDocument()
    expect(screen.queryByRole("img", { name: "American Express" })).not.toBeInTheDocument()
  })

  it("pads every bundled mark inside its tile", () => {
    const { container } = render(<InstitutionLogo name="Chase" />)
    expect(container.firstElementChild).toHaveClass("p-1")
  })

  it("pads a bare glyph inside its tile", () => {
    const { container } = render(<InstitutionLogo name="Chase" />)
    expect(container.firstElementChild).toHaveClass("p-1")
  })

  it("paints the logo with currentColor so it survives dark mode", () => {
    // Drawn as a mask, not an <img>: a black SVG would be invisible on a dark tile.
    const img = render(<InstitutionLogo name="Chase" />).container.querySelector("[role=img]")
    expect(img).toHaveClass("bg-current")
    expect(img?.tagName).not.toBe("IMG")
  })

  it("falls back to a monogram when there is no matching logo", () => {
    render(<InstitutionLogo name="Bank of America" />)
    expect(screen.getByText("BA")).toBeInTheDocument()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
  })

  it("builds the monogram from meaningful words", () => {
    // No bundled logo for this one, so it falls back to a monogram.
    render(<InstitutionLogo name="Capital One" />)
    expect(screen.getByText("CO")).toBeInTheDocument()
  })

  it("uses a bundled logo for a known bank", () => {
    render(<InstitutionLogo name="Chase" />)
    expect(screen.getByRole("img", { name: "Chase" })).toBeInTheDocument()
  })

  it("falls back to raw words when a name is only connector words", () => {
    render(<InstitutionLogo name="of the" />)
    expect(screen.getByText("OT")).toBeInTheDocument()
  })
})
