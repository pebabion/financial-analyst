import type { ReactNode } from "react"

interface SectionHeadingProps {
  title: string
  description?: string
  /** Optional control aligned to the right of the heading (e.g. a primary action). */
  action?: ReactNode
}

/**
 * The header at the top of every Settings section: a title, an optional
 * one-line description, and an optional right-aligned action. Keeping this in
 * one place is what makes the settings screens read as a consistent set.
 */
export function SectionHeading({ title, description, action }: SectionHeadingProps) {
  return (
    <div className="flex items-start justify-between gap-6">
      <div className="min-w-0">
        <h2 className="type-heading">{title}</h2>
        {description && (
          <p className="mt-1 max-w-prose type-body text-muted-foreground">{description}</p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}
