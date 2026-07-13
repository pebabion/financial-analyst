import { Check, Copy } from "lucide-react"
import { type ComponentProps, useEffect, useRef, useState } from "react"
import { Button } from "@/components/ui/button"

/** Money/count cell detector for column alignment. Exported for unit tests. */
export function isNumericText(text: string): boolean {
  // Strip currency/grouping/percent adornments; whatever remains must parse.
  const cleaned = text
    .trim()
    .replace(/[$,\s%()]/g, "")
    .replace("–", "-")
  return cleaned !== "" && !Number.isNaN(Number(cleaned))
}

/**
 * Data card for markdown tables from the assistant: bordered card, horizontal
 * dividers only, right-aligned tabular numerics, hover copy-as-TSV. Wired in
 * as a react-markdown `table` component override — the model's plain GFM
 * output is unchanged.
 */
export function TableCard(props: ComponentProps<"table">) {
  const ref = useRef<HTMLDivElement>(null)
  const [copied, setCopied] = useState(false)

  // Numeric columns can only be known from rendered content (GFM tables carry
  // no alignment from the model), so sniff the body cells after each render —
  // including mid-stream, as rows arrive.
  useEffect(() => {
    const table = ref.current?.querySelector("table")
    const firstRow = table?.tBodies[0]?.rows[0]
    if (!table || !firstRow) return
    const numericColumns = [...firstRow.cells].map((cell) => isNumericText(cell.textContent ?? ""))
    const rows = [
      ...(table.tHead ? [...table.tHead.rows] : []),
      ...[...table.tBodies].flatMap((body) => [...body.rows]),
    ]
    for (const row of rows) {
      ;[...row.cells].forEach((cell, i) => {
        if (numericColumns[i]) cell.classList.add("text-right", "numeric")
      })
    }
  })

  async function copyAsTsv() {
    const table = ref.current?.querySelector("table")
    if (!table) return
    const tsv = [...table.rows]
      .map((row) => [...row.cells].map((cell) => cell.textContent?.trim() ?? "").join("\t"))
      .join("\n")
    await navigator.clipboard.writeText(tsv)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <div
      ref={ref}
      data-slot="table-card"
      className="group/table relative my-3 overflow-hidden rounded-xl border border-border bg-card shadow-card"
    >
      <Button
        variant="ghost"
        size="icon"
        aria-label="Copy table"
        onClick={() => void copyAsTsv()}
        className="absolute top-1 right-1 size-7 bg-card/80 text-muted-foreground opacity-0 backdrop-blur-sm after:absolute after:-inset-2 group-hover/table:opacity-100 focus-visible:opacity-100 max-md:opacity-100"
      >
        {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
      </Button>
      <div className="overflow-x-auto">
        <table
          {...props}
          className="w-full border-collapse type-body [&_td]:border-b [&_td]:border-border/60 [&_td]:px-3.5 [&_td]:py-2 [&_th]:border-b [&_th]:border-border/60 [&_th]:bg-muted/40 [&_th]:px-3.5 [&_th]:py-2 [&_th]:type-caption [&_th]:text-left [&_th]:font-medium [&_tbody_tr:hover]:bg-muted/30 [&_tbody_tr:last-child_td]:border-b-0"
        />
      </div>
    </div>
  )
}
