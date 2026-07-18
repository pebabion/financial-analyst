import { Check, type LucideIcon, Monitor, Moon, Sun } from "lucide-react"
import { SectionHeading } from "@/components/SectionHeading"
import { type Theme, useTheme } from "@/contexts/ThemeContext"
import { usePageTitle } from "@/hooks/usePageTitle"
import { cn } from "@/lib/utils"

const OPTIONS: { value: Theme; label: string; description: string; icon: LucideIcon }[] = [
  {
    value: "light",
    label: "Light",
    description: "Bright surfaces, regardless of your device setting.",
    icon: Sun,
  },
  {
    value: "dark",
    label: "Dark",
    description: "Dimmed surfaces, regardless of your device setting.",
    icon: Moon,
  },
  {
    value: "system",
    label: "System",
    description: "Follow your device's appearance setting.",
    icon: Monitor,
  },
]

export function AppearancePage() {
  usePageTitle("Appearance")
  const { theme, setTheme } = useTheme()

  return (
    <div className="flex flex-col gap-6">
      <SectionHeading title="Appearance" description="Choose how Financier looks to you." />

      <div className="flex flex-col gap-3">
        {OPTIONS.map((option) => {
          const selected = theme === option.value
          return (
            <button
              key={option.value}
              type="button"
              onClick={() => setTheme(option.value)}
              aria-pressed={selected}
              className={cn(
                "flex items-start gap-4 rounded-xl border bg-card p-4 text-left shadow-card outline-none transition-colors motion-fast focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50",
                selected
                  ? "border-primary bg-primary/5"
                  : "border-border hover:border-muted-foreground/30",
              )}
            >
              <option.icon
                className={cn(
                  "mt-0.5 size-5 shrink-0",
                  selected ? "text-primary" : "text-muted-foreground",
                )}
              />
              <div className="flex-1">
                <div className="type-label">{option.label}</div>
                <p className="mt-0.5 type-body text-muted-foreground">{option.description}</p>
              </div>
              {selected && <Check className="mt-0.5 size-5 shrink-0 text-primary" />}
            </button>
          )
        })}
      </div>
    </div>
  )
}
