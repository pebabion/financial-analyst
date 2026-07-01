import { cn } from "@/lib/utils"

// Bundled SVGs in src/assets/bank-logos/, keyed by slug (filename without .svg).
// Drop a new `<slug>.svg` in that folder and it's picked up automatically.
const logoUrls = import.meta.glob("../assets/bank-logos/*.svg", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>

const logosBySlug: Record<string, string> = {}
for (const [path, url] of Object.entries(logoUrls)) {
  // ".../american-express.svg" -> "american-express"
  const file = path.slice(path.lastIndexOf("/") + 1)
  logosBySlug[file.slice(0, -".svg".length)] = url
}

/** "American Express" -> "american-express" */
function slugify(name: string): string {
  return name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
}

const STOP_WORDS = new Set(["of", "the", "and", "for", "&"])

/** Up to two initials, skipping connector words, e.g. "Bank of America" -> "BA". */
function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean)
  const meaningful = words.filter((w) => !STOP_WORDS.has(w.toLowerCase()))
  return (meaningful.length ? meaningful : words)
    .slice(0, 2)
    .map((w) => w.charAt(0).toUpperCase())
    .join("")
}

interface InstitutionLogoProps {
  name: string
  className?: string
}

/**
 * Square tile for a financial institution: its bundled SVG logo when we have
 * one, otherwise a monogram of the institution name.
 */
export function InstitutionLogo({ name, className }: InstitutionLogoProps) {
  const src = logosBySlug[slugify(name)]

  if (src) {
    return (
      <div
        className={cn(
          "flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-background",
          className,
        )}
      >
        <img src={src} alt={name} className="size-full object-contain p-1" />
      </div>
    )
  }

  return (
    <div
      className={cn(
        "flex size-9 shrink-0 items-center justify-center rounded-lg border bg-muted type-label",
        className,
      )}
    >
      {initials(name)}
    </div>
  )
}
