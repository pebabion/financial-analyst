# Component registry

This repo publishes its own [shadcn registry](https://ui.shadcn.com/docs/registry) so the
design system can be installed into other projects and consumed by AI codegen tools (v0, etc.)
— the generated UI uses **our** components and tokens instead of vanilla shadcn.

The registry is just static JSON served from the deployed frontend:

```
https://financier.pebabion.com/r/registry.json      # the index
https://financier.pebabion.com/r/<item>.json         # one item
```

## What's published

| Item | Type | Notes |
|------|------|-------|
| `utils` | lib | `cn()` (clsx + tailwind-merge) |
| `tokens` | file | color primitives, semantic tokens, the `type-*` scale, finance colors |
| `button` | ui | Base UI + CVA |
| `badge` | ui | Base UI + CVA |
| `skeleton` | ui | loading placeholder |
| `status-badge` | ui | maps a status string to a finance-tinted badge (needs `badge`) |
| `stat-card` | ui | label + value metric |
| `section-heading` | component | settings/section header (title + description + action) |

Cross-item dependencies (e.g. `button` → `utils`, `status-badge` → `badge`) are wired by URL, so
the CLI pulls them automatically.

## Consuming it in another project

The target project needs shadcn set up (a `components.json`). Then:

```bash
pnpm dlx shadcn@latest add https://financier.pebabion.com/r/section-heading.json
```

Components rely on the design tokens. Install them once and wire the imports:

```bash
pnpm dlx shadcn@latest add https://financier.pebabion.com/r/tokens.json
```

```css
/* src/index.css — after `@import "tailwindcss";` */
@import "./styles/primitives.css";
@import "./styles/tokens.css";
@import "./styles/typography.css";
```

## Using it with v0

In a v0 project, add the registry (Project settings → Registries) or paste an item URL directly.
Prompts like "build a settings row" then return code using our `Button` / `SectionHeading` and the
`type-*` / `text-positive` tokens.

## Regenerating after a change

The published JSON is generated from the source files, so after editing a registered component (or
adding a new one to `registry.json`):

```bash
cd frontend
pnpm registry:build      # writes public/r/*.json
```

Commit the regenerated `public/r/` — `vite build` copies it to `dist/r/`, and the deploy serves it.
When adding a new component, add an entry to `frontend/registry.json` first.

## Notes

- The items are a **dev/codegen-time** convenience; nothing here ships to end users at runtime.
- The host must serve `/r/*.json` as static files (they exist in `dist/r/`, so an nginx
  `try_files $uri …` setup serves them before the SPA fallback).
