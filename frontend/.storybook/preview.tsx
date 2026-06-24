import { withThemeByClassName } from "@storybook/addon-themes"
import type { Decorator, Preview } from "@storybook/react-vite"
import "../src/index.css"

// Render every story on the themed surface so tokens (bg-background, etc.) apply.
const withSurface: Decorator = (Story) => (
  <div className="bg-background text-foreground p-8">
    <Story />
  </div>
)

const preview: Preview = {
  tags: ["autodocs"],
  parameters: {
    layout: "centered",
    controls: { matchers: { color: /(background|color)$/i, date: /Date$/ } },
    options: { storySort: { method: "alphabetical" } },
  },
  decorators: [
    withThemeByClassName({
      themes: { light: "", dark: "dark" },
      defaultTheme: "light",
    }),
    withSurface,
  ],
}

export default preview
