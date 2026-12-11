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
 *
 * The logo is painted as a mask filled with `currentColor` rather than drawn as
 * an `<img>`. Bundled marks are monochrome and most (Simple Icons) carry no
 * fill, so an `<img>` renders them black and they vanish on a dark background —
 * CSS can't reach inside an image. Masking takes only the shape and colours it
 * from the theme, so the tile reads in both light and dark mode.
 *
 * Every mark is drawn `contain`, inside padding. There used to be a "full
 * bleed" mode for artwork carrying its own background, drawn `cover` and
 * overscanned — but a mask discards colour, so such artwork resolved to a
 * single solid shape filling the tile. Amex rendered as a plain white square.
 * Masking and self-coloured artwork are mutually exclusive; the mask wins.
 *
 * The URL is quoted inside `url("…")`. Vite inlines small SVGs as data URIs
 * that contain spaces and single quotes; unquoted, the browser throws the
 * whole declaration away and the tile paints as a solid square.
 */
export function InstitutionLogo({ name, className }: InstitutionLogoProps) {
  const url = logosBySlug[slugify(name)]

  if (url) {
    return (
      <div
        className={cn(
          "flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-background p-1 text-foreground",
          className,
        )}
      >
        <span
          role="img"
          aria-label={name}
          data-logo-src={url}
          className="size-full bg-current"
          style={{
            maskImage: `url("${url}")`,
            maskSize: "contain",
            maskRepeat: "no-repeat",
            maskPosition: "center",
            WebkitMaskImage: `url("${url}")`,
            WebkitMaskSize: "contain",
            WebkitMaskRepeat: "no-repeat",
            WebkitMaskPosition: "center",
          }}
        />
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
