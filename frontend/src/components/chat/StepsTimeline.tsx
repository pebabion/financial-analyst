import { Check, ChevronRight, Database, ListTodo, type LucideIcon, Wrench } from "lucide-react"
import { type ComponentProps, useState } from "react"
import { cn } from "@/lib/utils"

/** Per-tool presentation, in one place so labels and icons can't drift. */
const TOOL_META: Record<string, { activity: string; step: string; icon: LucideIcon }> = {
  // Finance data tool
  execute_postgres_sql_query: {
    activity: "Querying your financial data…",
    step: "Querying your financial data",
    icon: Database,
  },
  // deepagents harness built-ins
  write_todos: {
    activity: "Planning the analysis…",
    step: "Planning the analysis",
    icon: ListTodo,
  },
  task: { activity: "Working on a subtask…", step: "Working on a subtask", icon: Wrench },
  ls: { activity: "Organizing notes…", step: "Organizing notes", icon: Wrench },
  read_file: { activity: "Organizing notes…", step: "Organizing notes", icon: Wrench },
  write_file: { activity: "Organizing notes…", step: "Organizing notes", icon: Wrench },
  edit_file: { activity: "Organizing notes…", step: "Organizing notes", icon: Wrench },
  glob: { activity: "Organizing notes…", step: "Organizing notes", icon: Wrench },
  grep: { activity: "Organizing notes…", step: "Organizing notes", icon: Wrench },
}

/** Friendly in-flight label for a tool ("Querying your financial data…"). */
export function toolActivityLabel(toolName: string): string {
  return TOOL_META[toolName]?.activity ?? "Looking that up…"
}

/** Friendly completed-step label for a tool. */
export function toolStepLabel(toolName: string): string {
  return TOOL_META[toolName]?.step ?? toolName
}

export interface Step {
  kind: "thinking" | "tool"
  text: string
  /** Tool name for tool steps — picks the icon. */
  tool?: string
}

function StepIcon({ step }: { step: Step }) {
  if (step.kind === "thinking") {
    return (
      <span aria-hidden className="mt-px w-3 text-center leading-4">
        •
      </span>
    )
  }
  const Icon = (step.tool && TOOL_META[step.tool]?.icon) || Wrench
  return <Icon aria-hidden className="mt-0.5 size-3 shrink-0" />
}

interface StepsTimelineProps extends ComponentProps<"div"> {
  steps: Step[]
  /** Present while the turn is running: the pulsing current-activity label. */
  activity?: string
}

/**
 * The agent's work, step by step: thinking summaries and tool calls streamed
 * per turn. Expanded live while running; collapsed under a "Done · n queries"
 * disclosure once the answer lands.
 */
export function StepsTimeline({ steps, activity, className, ...props }: StepsTimelineProps) {
  const running = activity !== undefined
  const [open, setOpen] = useState(false)
  const expanded = running || open
  const queries = steps.filter((s) => s.kind === "tool").length

  return (
    <div data-slot="steps-timeline" className={cn("mb-2 type-caption", className)} {...props}>
      {!running && (
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((v) => !v)}
          className="flex items-center gap-1.5 rounded-md py-0.5 pr-1.5 hover:text-foreground"
        >
          <ChevronRight
            aria-hidden
            className={cn("size-3 transition-transform", open && "rotate-90")}
          />
          Done
          {queries > 0 && ` · ${queries} ${queries === 1 ? "query" : "queries"}`}
        </button>
      )}
      {expanded && steps.length > 0 && (
        <ol className="mt-2 ml-1.5 flex flex-col gap-2.5 border-border/70 border-l pl-3.5">
          {steps.map((step, i) => (
            // biome-ignore lint/suspicious/noArrayIndexKey: steps are append-only
            <li key={i} className="flex items-start gap-2">
              <StepIcon step={step} />
              <span className="min-w-0">{step.text}</span>
            </li>
          ))}
          {!running && (
            <li className="flex items-start gap-2">
              <Check aria-hidden className="mt-0.5 size-3 shrink-0" />
              Done
            </li>
          )}
        </ol>
      )}
      {running && (
        <div className={cn("flex items-center gap-2", steps.length > 0 && "mt-2.5")}>
          <span aria-hidden>✦</span>
          <span className="motion-safe:animate-pulse">{activity}</span>
        </div>
      )}
    </div>
  )
}
