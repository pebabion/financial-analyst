import { render, screen } from "@testing-library/react"
import { describe, expect, it, vi } from "vitest"

vi.mock("@clerk/clerk-react", () => ({
  ClerkProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  SignInButton: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  SignedIn: () => null,
  SignedOut: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  UserButton: () => null,
  useAuth: () => ({ isLoaded: true }),
}))

vi.mock("react-router-dom", () => ({
  BrowserRouter: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}))

import { HomePage } from "@/pages/HomePage"

describe("HomePage", () => {
  it("renders the heading", () => {
    render(<HomePage />)
    expect(screen.getByText("Fullstack Template")).toBeInTheDocument()
  })

  it("shows sign in button when signed out", () => {
    render(<HomePage />)
    expect(screen.getByRole("button", { name: /sign in/i })).toBeInTheDocument()
  })
})
