import { cn } from "@/lib/utils"

/**
 * Filename marker for artwork that already includes its own background — a
 * solid card or badge rather than a bare glyph. Those bleed to the tile edges;
 * a bare glyph gets padding. `american-express-full.svg` serves "American
 * Express".
 */
const FULL_BLEED_SUFFIX = "-full"

// Bundled SVGs in src/assets/bank-logos/, keyed by slug (filename without .svg).
// Drop a new `<slug>.svg` in that folder and it's picked up automatically.
const logoUrls = import.meta.glob("../assets/bank-logos/*.svg", {
  eager: true,
  query: "?url",
  import: "default",
}) as Record<string, string>

interface Logo {
  url: string
  /** Artwork carries its own background (Amex's card), so it fills the tile. */
  fullBleed: boolean
}

const logosBySlug: Record<string, Logo> = {}
for (const [path, url] of Object.entries(logoUrls)) {
  // ".../american-express-full.svg" -> "american-express", fullBleed
  const file = path.slice(path.lastIndexOf("/") + 1)
  const name = file.slice(0, -".svg".length)
  const fullBleed = name.endsWith(FULL_BLEED_SUFFIX)
  const slug = fullBleed ? name.slice(0, -FULL_BLEED_SUFFIX.length) : name
  logosBySlug[slug] = { url, fullBleed }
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
 */
export function InstitutionLogo({ name, className }: InstitutionLogoProps) {
  const logo = logosBySlug[slugify(name)]

  if (logo) {
    const { url, fullBleed } = logo
    return (
      <div
        className={cn(
          "flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-lg border bg-background text-foreground",
          // A card-shaped mark fills the tile — padding would leave its square
          // corners floating inside the rounded border. A glyph gets room.
          fullBleed ? "p-0" : "p-1",
          className,
        )}
      >
        <span
          role="img"
          aria-label={name}
          data-logo-src={url}
          // The Amex card stops a hair short of its viewBox; the overscan keeps
          // a transparent hairline off the tile edge.
          className={cn("size-full bg-current", fullBleed && "scale-105")}
          style={{
            maskImage: `url(${url})`,
            maskSize: fullBleed ? "cover" : "contain",
            maskRepeat: "no-repeat",
            maskPosition: "center",
            WebkitMaskImage: `url(${url})`,
            WebkitMaskSize: fullBleed ? "cover" : "contain",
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
