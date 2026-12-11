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

### Brand

The brand is emerald (`--brand-*`, hue 158 at full chroma). There is exactly
**one** accent, wired through `--primary`, and it is spent on *action*: primary
buttons, send, focus rings, links, and the mark. Rail selection is a neutral
wash, not a brand fill.

**Brand acts; gains and losses colour numerals.** A green brand in a finance app
only works if those two jobs never share a surface — the moment an accent block
sits next to a figure, the accent reads as "this went up". Chat's user bubble is a
neutral card for exactly this reason, and `StatCard`'s `tone` is reserved for
values whose *sign* is the point (a delta), never for a balance.

The ramp was once the same hue held under 0.1 chroma ("pine"), with green-tinted
greys and green selection fills. On a dark canvas that read as murky, and the
accent had nothing to stand out against.

### Surfaces

Surfaces form an elevation ladder, and the rail must never share `--background`:

```
dark    background 0.13   <  sidebar 0.16   <  card 0.185  <  popover 0.215
light   sidebar 0.968     <  background 0.985  <  card 1   =  popover 1
```

In light mode the canvas sits just under white, so a card is a surface you can
see the edge of without leaning on its border. Neutrals are cool (hue 264,
chroma ≤ 0.012) and carry none of the brand hue, so the emerald is the only
colour on screen until a number gains or loses.

A rail with the canvas's own value reads as text floating in a void rather than a
panel — that, plus navigation ordering, is most of what made the app feel
unstructured before. `bg-card` + `border` + `shadow-card` is the one panel
treatment; use `Card` rather than re-rolling it.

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

| Utility | Size | Use for |
|---|---|---|
| `type-display` | 40 | hero money figures — the one number a screen is about |
| `type-headline` | 30 | page-level hero text (the chat greeting) |
| `type-title` | 24 | page titles |
| `type-heading` | 18 | section / card / page-header headings |
| `type-body-lg` | 16 | reading text — chat prose, empty-state copy |
| `type-body` | 14 | dense UI body |
| `type-label` | 14 | form labels, emphasised dense UI |
| `type-caption` | 12 | secondary/muted helper text |
| `type-eyebrow` | 11 | uppercase section labels above a group |

`type-body-lg` and `type-headline` exist to close gaps that made everything read
as either a banner or fine print: before them the scale jumped 36 → 24 → 14, so
chat prose was set at the same size as a table cell. Prose that is *read* gets
`type-body-lg`; UI that is *scanned* gets `type-body`.

## Shell, rails, and pages

The app has **one** navigation surface and **one** scroll owner per page. Both
were previously per-page, which is why Chat, Accounts, and Settings each looked
like a different product.

```
AppShell (components/shell/AppShell.tsx)
├── AppSidebar          the only nav: mark → modules → contextual → hub → account
│   └── <rail slot>     filled by the open page, via portal
└── SidebarInset
    ├── MobileBar       isMobile only — opens the rail as a drawer
    └── <Outlet/>       the routed page
```

**Rail ordering is load-bearing.** Identity, then where you can go, then what's
inside where you are, then who you are. The previous rail pinned Chat/Accounts to
the *bottom*, under a scrolling list of thread titles — primary navigation below
secondary content, which leaves the eye with no anchor. Don't reintroduce that.

### A page's rail section

A page contributes rail content by rendering `<RailSection>`, which portals into
the shell. Wrap the content in `RailGroup` (eyebrow label, at most one action, its
own scroll):

```tsx
<RailSection>
  <RailGroup label="Chats" testId="thread-list" action={<SidebarGroupAction …/>}>
    …
  </RailGroup>
</RailSection>
```

A portal rather than a context holding JSX: portalled children re-render inside
the *page's* render pass, so a streaming token doesn't re-render the shell. In
unit tests, wrap the page in `ShellHarness` (`src/__tests__/shellHarness.tsx`) —
a bare page renders no rail at all.

### Page frame

`Page` / `PageHeader` / `PageScroll` (`components/Page.tsx`) own height, the page
header, and the single scroll container. Width is named by what the content is
*for*:

| Width | Max | Use for |
|---|---|---|
| `data` | 88rem | dashboards, tables — fills the canvas |
| `prose` | 3xl | reading text |
| `form` | 3xl | settings |

Capping a data module at `prose` is what left Accounts as a narrow strip floating
mid-canvas with the rail orphaned at the far left. Reading text needs a measure;
data does not.

### Lists and their totals

A figure that sums a list lives with the list. Net worth, cash, investments, and
debt sit at the top of the accounts rail (`PortfolioSummary` in
`components/accounts/AccountList.tsx`); the main pane belongs to the open
account and leads with that account's own balance. Portfolio tiles used to sit
between an account's header and its transactions, which made one page about two
things.

### Empty states

Use `EmptyState` (`components/EmptyState.tsx`): an icon, what is missing, and the
one action that fixes it, centred in the space it is given. Don't pin a dashed
box with one grey sentence to the top of a blank canvas.

Every module gets a `PageHeader`, so the subject of the screen is never
ambiguous — Accounts used to open with portfolio totals and no page title, which
left the first heading on screen belonging to something two levels down.

## Charts

Chart colour is a **validated set**, not a preference. The five categorical slots
(`--chart-1…5`, from `--series-*` primitives) were checked against both surfaces
for lightness band, chroma floor, CVD separation, normal-vision separation, and
contrast. Slot 1 is the brand green so single-series figures stay on-brand.

Rules that follow from the set being validated:

- **Assign in slot order; never cycle.** A sixth series repainted as slot 1 is
  indistinguishable from it. `ChartBlock` truncates past five and says so; pie
  folds the surplus into one `Other` slice so the total still adds up.
- **Re-validate before changing any `--series-*` value** — don't eyeball ΔE.
- Thin marks, recessive grid, a legend whenever there are ≥ 2 series, and text in
  text tokens rather than the series colour.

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
