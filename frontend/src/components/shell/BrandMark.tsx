import { cn } from "@/lib/utils"

/**
 * The Financier mark: a brand-filled tile with three ascending bars knocked
 * out of it. Drawn inline rather than shipped as an asset so it inherits the
 * brand token — the tile is `currentColor` (set `text-brand`, or let it take
 * the surrounding ink) and the bars are the brand's foreground, so the mark
 * stays legible in both themes and on either surface.
 */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      role="img"
      aria-label="Financier"
      className={cn("size-6 shrink-0 text-brand", className)}
    >
      <rect width="24" height="24" rx="6.5" fill="currentColor" />
      <g className="fill-brand-foreground">
        <rect x="6" y="13.5" width="3" height="4.5" rx="1.5" />
        <rect x="10.5" y="10" width="3" height="8" rx="1.5" />
        <rect x="15" y="6" width="3" height="12" rx="1.5" />
      </g>
    </svg>
  )
}
