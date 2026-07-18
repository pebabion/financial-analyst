import { useAuth } from "@clerk/clerk-react"
import { useCallback, useState } from "react"
import { ErrorState } from "@/components/ErrorState"
import { SectionHeading } from "@/components/SectionHeading"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import { StatCard } from "@/components/ui/stat-card"
import { StatusBadge } from "@/components/ui/status-badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { useApi } from "@/hooks/useApi"
import { usePageTitle } from "@/hooks/usePageTitle"
import { apiFetch } from "@/lib/api"
import { formatDateTime } from "@/lib/formatters"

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

function jobStatus(success: boolean | "queued"): string {
  if (success === "queued") return "queued"
  return success ? "success" : "failed"
}

export function WorkerStatusPage() {
  usePageTitle("Sync & worker")
  const { getToken } = useAuth()
  const {
    data: health,
    loading: healthLoading,
    error: healthError,
    refetch: refetchHealth,
  } = useApi<WorkerHealth>("/worker/health")
  const {
    data: jobs,
    loading: jobsLoading,
    error: jobsError,
    refetch: refetchJobs,
  } = useApi<JobRecord[]>("/worker/jobs")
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
    <div className="flex flex-col gap-6">
      <SectionHeading title="Sync & worker" description="Background sync status and recent jobs." />

      {/* Health */}
      <Card>
        <CardHeader>
          <CardTitle>Health</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {healthLoading ? (
            <div className="space-y-4">
              <Skeleton className="h-5 w-40" />
              <div className="flex gap-6 rounded-md bg-muted/50 px-4 py-3">
                {["s1", "s2", "s3", "s4", "s5"].map((s) => (
                  <div key={s} className="flex flex-1 flex-col items-center gap-2">
                    <Skeleton className="h-6 w-10" />
                    <Skeleton className="h-3 w-14" />
                  </div>
                ))}
              </div>
            </div>
          ) : health ? (
            <>
              <div className="flex items-center gap-3">
                <span
                  className={`inline-block h-3 w-3 rounded-full transition-colors motion-base ${
                    health.status === "online" ? "bg-positive" : "bg-negative"
                  }`}
                />
                <span className="type-label capitalize">{health.status}</span>
                {health.last_heartbeat && (
                  <span className="type-caption">Last heartbeat: {health.last_heartbeat}</span>
                )}
              </div>
              {health.status === "online" && (
                <div className="flex gap-6 rounded-md bg-muted/50 px-4 py-3">
                  <StatCard
                    label="Completed"
                    value={health.jobs_complete ?? 0}
                    className="flex-1 text-center"
                  />
                  <StatCard
                    label="Failed"
                    value={health.jobs_failed ?? 0}
                    className="flex-1 text-center"
                  />
                  <StatCard
                    label="Retried"
                    value={health.jobs_retried ?? 0}
                    className="flex-1 text-center"
                  />
                  <StatCard
                    label="In progress"
                    value={health.jobs_ongoing ?? 0}
                    className="flex-1 text-center"
                  />
                  <StatCard
                    label="Queued"
                    value={health.queued ?? 0}
                    className="flex-1 text-center"
                  />
                </div>
              )}
            </>
          ) : (
            <ErrorState
              title="Couldn't load worker health"
              message={healthError ?? "Failed to fetch health status"}
              onRetry={refetchHealth}
            />
          )}
        </CardContent>
      </Card>

      {/* Manual sync */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle>Manual sync</CardTitle>
            <Button onClick={triggerSync} disabled={syncing} size="sm">
              {syncing ? "Triggering…" : "Trigger sync now"}
            </Button>
          </div>
        </CardHeader>
        {syncResult && (
          <CardContent>
            <p className="type-caption">{syncResult}</p>
          </CardContent>
        )}
      </Card>

      {/* Job history */}
      <Card>
        <CardHeader>
          <CardTitle>Job history</CardTitle>
        </CardHeader>
        <CardContent>
          {jobsLoading ? (
            <div className="space-y-3">
              {["j1", "j2", "j3", "j4", "j5"].map((j) => (
                <div key={j} className="flex items-center gap-4">
                  <Skeleton className="h-4 w-28" />
                  <Skeleton className="h-4 flex-1" />
                  <Skeleton className="h-4 w-20" />
                  <Skeleton className="h-4 w-24" />
                </div>
              ))}
            </div>
          ) : jobsError ? (
            <ErrorState title="Couldn't load jobs" message={jobsError} onRetry={refetchJobs} />
          ) : jobs && jobs.length > 0 ? (
            <Table className="enter-fade">
              <TableHeader>
                <TableRow>
                  <TableHead>Job ID</TableHead>
                  <TableHead>Function</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Queued</TableHead>
                  <TableHead>Finished</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {jobs.map((job) => (
                  <TableRow key={job.job_id} className="hover:bg-transparent">
                    <TableCell className="whitespace-nowrap font-mono text-xs">
                      {job.job_id.slice(0, 12)}…
                    </TableCell>
                    <TableCell>{job.function}</TableCell>
                    <TableCell>
                      <StatusBadge status={jobStatus(job.success)} />
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      {formatDateTime(job.enqueue_time)}
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      {formatDateTime(job.finish_time)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <p className="text-muted-foreground">No jobs found. The worker may not have run yet.</p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
