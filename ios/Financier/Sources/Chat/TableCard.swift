import FinancierKit
import SwiftUI

/// A GFM table from the agent, port of the web's TableCard: header on the
/// muted fill, hairline row dividers, numeric columns right-aligned with
/// tabular figures (sniffed from the first body row), wide tables scroll
/// horizontally inside the card.
struct TableCard: View {
  let table: MarkdownTable

  var body: some View {
    ScrollView(.horizontal) {
      Grid(alignment: .leading, horizontalSpacing: 0, verticalSpacing: 0) {
        GridRow {
          ForEach(Array(table.header.enumerated()), id: \.offset) { index, cell in
            headerCell(cell, column: index)
          }
        }
        .background(Theme.muted.opacity(0.6))

        ForEach(Array(table.rows.enumerated()), id: \.offset) { rowIndex, row in
          Divider().overlay(Theme.border).gridCellUnsizedAxes(.horizontal)
          GridRow {
            ForEach(Array(row.enumerated()), id: \.offset) { index, cell in
              bodyCell(cell, column: index)
            }
          }
        }
      }
    }
    .background(Theme.card)
    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
    .overlay(
      RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        .strokeBorder(Theme.border, lineWidth: 1))
  }

  private func headerCell(_ text: String, column: Int) -> some View {
    Text(markdown: text)
      .font(.caption.weight(.medium))
      .foregroundStyle(Theme.mutedForeground)
      .frame(
        maxWidth: .infinity,
        alignment: table.numericColumns.contains(column) ? .trailing : .leading)
      .padding(.horizontal, 12)
      .padding(.vertical, 8)
  }

  private func bodyCell(_ text: String, column: Int) -> some View {
    let numeric = table.numericColumns.contains(column)
    return Text(markdown: text)
      .font(.caption)
      .monospacedDigit()
      .frame(maxWidth: .infinity, alignment: numeric ? .trailing : .leading)
      .padding(.horizontal, 12)
      .padding(.vertical, 8)
  }
}

/// Pulsing stand-in while a ```chart fence is still streaming.
struct ChartPlaceholder: View {
  @State private var pulsing = false

  var body: some View {
    RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
      .fill(Theme.muted)
      .frame(height: 160)
      .overlay {
        Text("Preparing chart…")
          .font(.caption)
          .foregroundStyle(Theme.mutedForeground)
      }
      .opacity(pulsing ? 0.55 : 1)
      .animation(.easeInOut(duration: 0.9).repeatForever(autoreverses: true), value: pulsing)
      .onAppear { pulsing = true }
  }
}
