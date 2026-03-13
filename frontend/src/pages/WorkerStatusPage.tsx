import { useAuth, UserButton } from "@clerk/clerk-react"
import { useCallback, useState } from "react"
import { Link } from "react-router-dom"
import { buttonVariants } from "@/components/ui/button"
import { useApi } from "@/hooks/useApi"
import { apiFetch } from "@/lib/api"

interface WorkerHealth {
  status: "online" | "offline"
  last_heartbeat?: string
  jobs_complete?: number
  jobs_failed?: number
  jobs_retried?: number
  jobs_ongoing?: number
  queued?: number
}

interface JobRecord {
  job_id: string
  function: string
  success: boolean | "queued"
  enqueue_time: string | null
  start_time: string | null
  finish_time: string | null
}

function StatusBadge({ success }: { success: boolean | "queued" }) {
  if (success === "queued") {
    return <span className="rounded bg-yellow-500/10 px-2 py-0.5 text-xs font-medium text-yellow-500">Queued</span>
  }
  if (success === true) {
    return <span className="rounded bg-green-500/10 px-2 py-0.5 text-xs font-medium text-green-500">Success</span>
  }
  return <span className="rounded bg-red-500/10 px-2 py-0.5 text-xs font-medium text-red-500">Failed</span>
}

function formatTime(iso: string | null) {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleString()
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="text-center">
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-xs text-muted-foreground">{label}</div>
    </div>
  )
}

export function WorkerStatusPage() {
  const { getToken } = useAuth()
  const { data: health, loading: healthLoading } = useApi<WorkerHealth>("/worker/health")
  const { data: jobs, loading: jobsLoading } = useApi<JobRecord[]>("/worker/jobs")
  const [syncing, setSyncing] = useState(false)
  const [syncResult, setSyncResult] = useState<string | null>(null)

  const triggerSync = useCallback(async () => {
    setSyncing(true)
    setSyncResult(null)
    try {
      const token = await getToken()
      if (!token) throw new Error("Not authenticated")
      const result = await apiFetch<{ job_id: string }>("/worker/sync", token, { method: "POST" })
      setSyncResult(`Job queued: ${result.job_id}`)
    } catch (e) {
      setSyncResult(e instanceof Error ? e.message : "Failed to trigger sync")
    } finally {
      setSyncing(false)
    }
  }, [getToken])

  return (
    <div className="flex min-h-screen flex-col bg-background text-foreground">
      <header className="flex items-center justify-between border-b px-6 py-4">
        <div className="flex items-center gap-3">
          <Link to="/" className={buttonVariants({ variant: "ghost" })}>
            Home
          </Link>
          <Link to="/dashboard" className={buttonVariants({ variant: "ghost" })}>
            Dashboard
          </Link>
        </div>
        <UserButton />
      </header>

      <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 p-6">
        <h1 className="text-2xl font-bold">Worker Status</h1>

        {/* Health */}
        <div className="rounded-lg border p-4">
          <h2 className="mb-3 text-lg font-semibold">Health</h2>
          {healthLoading ? (
            <p className="text-muted-foreground">Checking...</p>
          ) : health ? (
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <span
                  className={`inline-block h-3 w-3 rounded-full ${
                    health.status === "online" ? "bg-green-500" : "bg-red-500"
                  }`}
                />
                <span className="font-medium capitalize">{health.status}</span>
                {health.last_heartbeat && (
                  <span className="text-sm text-muted-foreground">
                    Last heartbeat: {health.last_heartbeat}
                  </span>
                )}
              </div>
              {health.status === "online" && (
                <div className="flex gap-6 rounded-md bg-muted/50 px-4 py-3">
                  <Stat label="Completed" value={health.jobs_complete ?? 0} />
                  <Stat label="Failed" value={health.jobs_failed ?? 0} />
                  <Stat label="Retried" value={health.jobs_retried ?? 0} />
                  <Stat label="In Progress" value={health.jobs_ongoing ?? 0} />
                  <Stat label="Queued" value={health.queued ?? 0} />
                </div>
              )}
            </div>
          ) : (
            <p className="text-destructive">Failed to fetch health status</p>
          )}
        </div>

        {/* Manual sync */}
        <div className="rounded-lg border p-4">
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold">Manual Sync</h2>
            <button
              onClick={triggerSync}
              disabled={syncing}
              className="rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            >
              {syncing ? "Triggering..." : "Trigger Sync Now"}
            </button>
          </div>
          {syncResult && (
            <p className="mt-2 text-sm text-muted-foreground">{syncResult}</p>
          )}
        </div>

        {/* Job history */}
        <div className="rounded-lg border p-4">
          <h2 className="mb-3 text-lg font-semibold">Job History</h2>
          {jobsLoading ? (
            <p className="text-muted-foreground">Loading...</p>
          ) : jobs && jobs.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b bg-muted/50">
                  <tr>
                    <th className="px-4 py-2 text-left font-medium">Job ID</th>
                    <th className="px-4 py-2 text-left font-medium">Function</th>
                    <th className="px-4 py-2 text-left font-medium">Status</th>
                    <th className="px-4 py-2 text-left font-medium">Queued</th>
                    <th className="px-4 py-2 text-left font-medium">Finished</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((job) => (
                    <tr key={job.job_id} className="border-b last:border-0">
                      <td className="whitespace-nowrap px-4 py-2 font-mono text-xs">
                        {job.job_id.slice(0, 12)}...
                      </td>
                      <td className="px-4 py-2">{job.function}</td>
                      <td className="px-4 py-2">
                        <StatusBadge success={job.success} />
                      </td>
                      <td className="whitespace-nowrap px-4 py-2">{formatTime(job.enqueue_time)}</td>
                      <td className="whitespace-nowrap px-4 py-2">{formatTime(job.finish_time)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-muted-foreground">No jobs found. The worker may not have run yet.</p>
          )}
        </div>
      </main>
    </div>
  )
}
