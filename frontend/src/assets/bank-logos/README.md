# Bank logos

SVG logos shown by `<InstitutionLogo>` in the Connections list. They're bundled
(no external requests, no third-party CDN, nothing about which banks a user
connects leaves the app).

## Adding a logo

1. Drop an SVG here named after the institution's **slug** — the lowercased
   name with non-alphanumeric runs replaced by hyphens:

   | Institution name  | File name              |
   |-------------------|------------------------|
   | Chase             | `chase.svg`            |
   | American Express  | `american-express.svg` |
   | Bank of America   | `bank-of-america.svg`  |

   There is deliberately **no** `american-express.svg` bundled: the readily
   available mark is a filled card silhouette, and masking flattens it to a
   solid rectangle. Amex shows its `AE` monogram until a glyph-shaped mark
   exists.

2. That's it — `InstitutionLogo` picks it up automatically (via
   `import.meta.glob`). No code change needed. Institutions without a matching
   file fall back to a monogram (e.g. `AE`).

## Where to get SVGs

- The bank's own brand / press kit.
- [Simple Icons](https://simpleicons.org) — many banks, permissive licensing.

Use **single-colour glyph** marks. The tile paints the SVG as a mask filled with
the theme's foreground colour, so only the shape matters — whatever fill or
stroke colour the file carries is ignored, and the logo stays legible in light
and dark mode.

Because of that, **artwork with its own background does not work here**: a solid
card or badge masks down to one filled shape and renders as a plain rectangle.
Trim such artwork to its glyph before adding it, or leave the institution on its
monogram fallback.

Keep them square-ish and trimmed; they're rendered inside a 36px rounded tile
with a little padding. `example-bank.svg` is a generic placeholder/template — it
only shows for an institution literally named "Example Bank".
