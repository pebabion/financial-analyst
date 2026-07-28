import { cn } from "@/lib/utils"

interface StatCardProps {
  /** What the figure is. Rendered as an eyebrow above it. */
  label: string
  value: string | number
  /** Qualifier under the value — "5 accounts", "as of Tuesday". */
  hint?: string
  /**
   * Colours the figure. Reserve `positive`/`negative` for values whose *sign*
   * is the point (a delta, a gain). A balance is not a delta — leaving it
   * `default` is what keeps green meaningful elsewhere.
   */
  tone?: "default" | "positive" | "negative"
  className?: string
}

/**
 * A single headline figure on its own surface: label above, figure at display
 * size, optional qualifier below.
 *
 * The figure leads at 40px because in a finance app the number *is* the
 * content — these tiles used to set it at 24px, the same size as a page title,
 * which made a five-figure balance read as a subheading.
 */
export function StatCard({ label, value, hint, tone = "default", className }: StatCardProps) {
  return (
    <div
      data-slot="stat-card"
      className={cn("rounded-xl border bg-card p-5 shadow-card", className)}
    >
      <div className="type-eyebrow">{label}</div>
      <div
        className={cn(
          "mt-2 type-display",
          tone === "positive" && "text-positive",
          tone === "negative" && "text-negative",
        )}
      >
        {value}
      </div>
      {hint && <div className="mt-1 type-caption">{hint}</div>}
    </div>
  )
}
