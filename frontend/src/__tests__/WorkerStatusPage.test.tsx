import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

const mockGetToken = vi.fn().mockResolvedValue("test-token")

vi.mock("@clerk/clerk-react", () => ({
  useAuth: () => ({ getToken: mockGetToken }),
}))

const mockFetch = vi.fn()
global.fetch = mockFetch

import { WorkerStatusPage } from "@/pages/WorkerStatusPage"

describe("WorkerStatusPage", () => {
  beforeEach(() => {
    mockFetch.mockReset()
  })

  it("shows skeletons while loading", () => {
    // Never resolve fetches so it stays loading
    mockFetch.mockReturnValue(new Promise(() => {}))
    const { container } = render(<WorkerStatusPage />)
    expect(container.querySelectorAll('[data-slot="skeleton"]').length).toBeGreaterThan(0)
    expect(screen.queryByText("Checking...")).not.toBeInTheDocument()
  })

  it("renders health data when online", async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: "online",
            last_heartbeat: "2s ago",
            jobs_complete: 10,
            jobs_failed: 1,
            jobs_retried: 2,
            jobs_ongoing: 0,
            queued: 3,
          }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve([]),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText("online")).toBeInTheDocument()
    })
    expect(screen.getByText("10")).toBeInTheDocument()
  })

  it("renders offline status", async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve({ status: "offline" }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve([]),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText("offline")).toBeInTheDocument()
    })
  })

  it("renders job history", async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: "online",
            jobs_complete: 0,
            jobs_failed: 0,
            jobs_retried: 0,
            jobs_ongoing: 0,
            queued: 0,
          }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve([
            {
              job_id: "abcdef123456789",
              function: "sync_all",
              success: true,
              enqueue_time: "2026-03-01T10:00:00Z",
              start_time: "2026-03-01T10:00:01Z",
              finish_time: "2026-03-01T10:00:05Z",
            },
          ]),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText("sync_all")).toBeInTheDocument()
    })
    expect(screen.getByText("abcdef123456...")).toBeInTheDocument()
  })

  it("shows empty jobs message", async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: "online",
            jobs_complete: 0,
            jobs_failed: 0,
            jobs_retried: 0,
            jobs_ongoing: 0,
            queued: 0,
          }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve([]),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText(/no jobs found/i)).toBeInTheDocument()
    })
  })

  it("shows a recoverable error when health fails to load", async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        text: () => Promise.resolve("boom"),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve([]),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText("Couldn't load worker health")).toBeInTheDocument()
    })
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument()
  })

  it("distinguishes a jobs load failure from an empty list", async () => {
    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: "online",
            jobs_complete: 0,
            jobs_failed: 0,
            jobs_retried: 0,
            jobs_ongoing: 0,
            queued: 0,
          }),
      })
      .mockResolvedValueOnce({
        ok: false,
        status: 500,
        text: () => Promise.resolve("boom"),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText("Couldn't load jobs")).toBeInTheDocument()
    })
    expect(screen.queryByText(/no jobs found/i)).not.toBeInTheDocument()
  })

  it("triggers sync and shows result", async () => {
    const user = userEvent.setup()

    mockFetch
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () =>
          Promise.resolve({
            status: "online",
            jobs_complete: 0,
            jobs_failed: 0,
            jobs_retried: 0,
            jobs_ongoing: 0,
            queued: 0,
          }),
      })
      .mockResolvedValueOnce({
        ok: true,
        status: 200,
        json: () => Promise.resolve([]),
      })

    render(<WorkerStatusPage />)

    await waitFor(() => {
      expect(screen.getByText("online")).toBeInTheDocument()
    })

    // Mock sync response
    mockFetch.mockResolvedValueOnce({
      ok: true,
      status: 200,
      json: () => Promise.resolve({ job_id: "job_abc123" }),
    })

    await user.click(screen.getByText("Trigger sync now"))

    await waitFor(() => {
      expect(screen.getByText(/job queued.*job_abc123/i)).toBeInTheDocument()
    })
  })
})
