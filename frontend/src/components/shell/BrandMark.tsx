import { useId } from "react"
import { cn } from "@/lib/utils"

/**
 * The Financier mark: an emerald tile carrying an "F" drawn as three strokes
 * that step down in length — the letter, and a column of figures in a ledger.
 * It replaced three ascending bars, which is the icon every charting product
 * ships and identified nothing.
 *
 * Drawn inline rather than shipped as an asset so it takes its colours from the
 * brand ramp. The tile keeps the same bright gradient in both themes: a logo is
 * the one thing that should not change with the surface behind it. The same
 * artwork is in `public/favicon.svg`; change them together.
 */
export function BrandMark({ className }: { className?: string }) {
  // Two marks can be on screen at once (rail and mobile bar), and a gradient
  // is referenced by document-wide id.
  const gradient = useId()
  return (
    <svg
      viewBox="0 0 24 24"
      role="img"
      aria-label="Financier"
      className={cn("size-6 shrink-0", className)}
    >
      <defs>
        <linearGradient id={gradient} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="var(--brand-300)" />
          <stop offset="1" stopColor="var(--brand-500)" />
        </linearGradient>
      </defs>
      <rect width="24" height="24" rx="6.5" fill={`url(#${gradient})`} />
      <g transform="skewX(-10) translate(2.2 0)" fill="var(--brand-950)">
        <rect x="6.6" y="6" width="11" height="3" rx="1.5" />
        <rect x="6.6" y="10.5" width="7.6" height="3" rx="1.5" />
        <rect x="6.6" y="15" width="3" height="3" rx="1.5" />
      </g>
    </svg>
  )
}
