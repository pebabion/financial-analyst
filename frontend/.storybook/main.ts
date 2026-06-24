import { createRequire } from "node:module"
import { dirname, join } from "node:path"
import type { StorybookConfig } from "@storybook/react-vite"

// pnpm's non-flat node_modules means addons must be resolved by absolute path.
const require = createRequire(import.meta.url)
const abs = (value: string): string => dirname(require.resolve(join(value, "package.json")))

const config: StorybookConfig = {
  stories: ["../src/**/*.stories.@(ts|tsx|mdx)"],
  addons: [
    abs("@storybook/addon-docs"),
    abs("@storybook/addon-themes"),
    abs("@storybook/addon-a11y"),
  ],
  framework: {
    name: abs("@storybook/react-vite"),
    options: {},
  },
}

export default config
