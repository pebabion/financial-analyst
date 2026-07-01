# Design System

The frontend design system: layered tokens, a typed component library, a
Storybook catalog, and the conventions that keep them consistent. Inspired by
the structure of the Harmonic `ui` package, scaled to this single Vite app.

## Stack

Tailwind CSS v4 (CSS-first config) · shadcn/ui on Base UI primitives ·
class-variance-authority (CVA) · `cn()` (clsx + tailwind-merge) · Geist
Variable font · Storybook (catalog + docs).

## Token architecture

Tokens are layered so a re-theme happens in one place and flows upward. All
live in `src/styles/` and are imported by `src/index.css`.

```
primitives.css  → raw, context-free values (easings, durations, finance hues)
tokens.css      → semantic, role-based (--card, --positive, --shadow-card …)
typography.css  → named type scale exposed as @utility (type-display, …)
index.css       → imports the above, then @theme bridges semantics → utilities
```

- **Primitives** are never used directly in components. They're the palette the
  semantic layer is built from (e.g. `--green-500` → `--positive`).
- **Semantic tokens** are what components consume (`bg-card`, `text-positive`).
- The `@theme inline` block in `index.css` maps each semantic CSS variable to a
  Tailwind utility namespace, so `--color-positive` becomes `bg-positive` /
  `text-positive`, `--shadow-card` becomes `shadow-card`, etc.

### Adding a token

1. If it's a new raw value, add it to `primitives.css`.
2. Add the role token to `tokens.css` under **both** `:root` and `.dark`.
3. If components need a Tailwind utility for it, map it in the `@theme inline`
   block in `index.css` (`--color-x`, `--shadow-x`, …).

### Finance tokens

This is a financial app, so the semantic layer includes:

- `positive` / `negative` / `warning` (+ `-foreground`) — gains, losses,
  caution. Use `text-positive` / `text-negative` for money deltas, never raw
  green/red hex.
- `numeric` utility — applies `tabular-nums` so figures align in columns. Put it
  on any monetary cell or stat.

## Typography

Use the named scale instead of ad-hoc `text-2xl font-semibold`:

| Utility | Use for |
|---|---|
| `type-display` | hero / page-level numbers |
| `type-title` | page titles (h1) |
| `type-heading` | section/card headings |
| `type-body` | default body text |
| `type-label` | form labels, dense UI |
| `type-caption` | secondary/muted helper text |

## Component conventions

Patterns every `src/components/ui/*` component follows:

- **CVA for variants, defined outside the component** (module scope), so the
  variant map isn't recreated each render.
- **Extend native attributes** via `React.ComponentProps<"button">` (or the
  relevant element / Base UI primitive) and **spread the rest** onto the root.
- **`data-slot`** attribute on the root for styling/testing identification;
  `data-state` for stateful components.
- **Single responsibility** — one root element per component; compose, don't
  branch into unrelated markup.
- Merge classes with **`cn()`** so callers can override.

### Naming

- Components: PascalCase (`Button`, `StatCard`).
- Props/types: camelCase, `Props` suffix (`ButtonProps`).
- CSS variables & data attributes: kebab-case (`--positive`, `data-slot`).

### Public API

Import from the barrel: `import { Button, Card } from "@/components/ui"`.
Add new components to `src/components/ui/index.ts`.

## Catalog (Storybook)

```bash
pnpm storybook         # dev catalog at http://localhost:6006
pnpm build-storybook   # static build (CI)
```

Every component has a `*.stories.tsx` colocated in its folder. Storybook has a
**light/dark theme toggle** (toolbar) and an **a11y** panel — check both when
adding or changing a component.

## Governance

```bash
pnpm dead-exports   # ts-prune: flags unused exports in the UI barrel
pnpm typecheck      # tsc --noEmit
pnpm test           # vitest (80% coverage gate)
```

## Registry

These components are published as a shadcn registry so they can be installed elsewhere and used by
AI codegen tools (v0, etc.). After changing a registered component, run `pnpm registry:build` and
commit `public/r/`. See **`docs/registry.md`**.
