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

### Dark mode

Dark values live under `.dark` in `tokens.css`. `ThemeProvider`
(`src/contexts/ThemeContext.tsx`) owns the class on `<html>`: an explicit
choice is stored in `localStorage` under `theme`, no key means follow the OS.
A pre-paint script in `index.html` applies the same logic before React mounts
so dark users never see a light flash. Users switch via Settings → Appearance
or the account menu's Theme submenu; Storybook's toolbar toggle uses the same
class. Because everything routes through semantic tokens, components get dark
mode for free — if you hardcode a raw color, you break it.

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

## Motion

Interactive elements always transition — a state that flips with no
transition reads as broken. Presets in `src/styles/motion.css` pair the
motion primitives (`--duration-*`, `--ease-*`); compose them with a
transition property utility:

| Preset | Use for | Timing |
|---|---|---|
| `motion-fast` | hover feedback (color, background) | 120ms, standard |
| `motion-base` | reveals & transforms (opacity, rotation) | 200ms, standard |
| `motion-slow` | layout changes (expand/collapse) | 320ms, emphasized |

```tsx
<button className="transition-colors motion-fast hover:bg-muted" />
<ChevronRight className="transition-transform motion-base rotate-90" />
```

- Expand/collapse: animate `grid-template-rows` (`grid-rows-[0fr]` ↔
  `grid-rows-[1fr]` with an `overflow-hidden` inner) — never `max-height`
  hacks. See `components/chat/StepsTimeline.tsx`.
- Enter animations use `tw-animate-css` (`animate-in fade-in …`) behind the
  `motion-safe:` variant; layout-moving transitions add
  `motion-reduce:transition-none`. Color/opacity transitions are fine under
  reduced motion.
- Note `Button` already ships `transition-all` — don't re-add transitions on
  top of it.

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

App code imports **directly from the component module**:
`import { Button } from "@/components/ui/button"`. This matches what the
shadcn CLI generates and is what the entire codebase does in practice.

The barrel (`src/components/ui/index.ts`) is the **registry/external
surface** — it exists so the published registry has a stable entry point,
not as the app's import path. Still add new ui components to it, but don't
route app imports through it (`pnpm dead-exports` excludes the barrel for
this reason).

## Feature components

Components that belong to one feature — not the design system — live in
`src/components/<feature>/` (e.g. `components/chat/ThreadRail.tsx`). They
follow the same code conventions as ui components (**`data-slot`** on the
root, **`cn()`** merging, extend `React.ComponentProps` and spread the rest,
CVA at module scope if they grow variants) but differ in surface:

- **Not** exported from the ui barrel and **not** published to the registry.
- Storybook stories are **optional** — add one when the component has visual
  states worth cataloging, otherwise unit tests are enough.
- Consume semantic tokens and the `type-*` scale exactly like ui components;
  never raw values.
- Promote to `components/ui/` (with stories + barrel + registry entry) when a
  second feature needs it.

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
pnpm dead-exports        # ts-prune: unused exports (ui barrel excluded)
pnpm dead-exports:check  # same, but fails on findings — runs in CI (Frontend Lint)
pnpm typecheck           # tsc --noEmit
pnpm test                # vitest (80% coverage gate)
```

`dead-exports:check` is enforced in CI: an export nothing imports either gets
deleted or gets a real consumer. `(used in module)` hits (exported types used
in their own file) are filtered as noise.

## Registry

These components are published as a shadcn registry so they can be installed elsewhere and used by
AI codegen tools (v0, etc.). After changing a registered component, run `pnpm registry:build` and
commit `public/r/`. See **`docs/registry.md`**.
