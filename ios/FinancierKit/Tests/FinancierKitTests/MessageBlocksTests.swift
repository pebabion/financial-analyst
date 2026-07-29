import Foundation
import Testing

@testable import FinancierKit

@Suite struct MessageBlocksTests {
  @Test func plainParagraphs() {
    let blocks = MessageBlockParser.parse("Hello **world**.\n\nSecond paragraph.")
    #expect(
      blocks == [.paragraph("Hello **world**."), .paragraph("Second paragraph.")])
  }

  @Test func headingAndList() {
    let blocks = MessageBlockParser.parse(
      "## Spending\n- Groceries: $200\n- Rent: $1,500\n1. First\n2. Second")
    #expect(
      blocks == [
        .heading(level: 2, text: "Spending"),
        .listItem(marker: "•", text: "Groceries: $200"),
        .listItem(marker: "•", text: "Rent: $1,500"),
        .listItem(marker: "1.", text: "First"),
        .listItem(marker: "2.", text: "Second"),
      ])
  }

  @Test func gfmTableWithNumericSniffing() {
    let text = """
      | Category | Amount |
      | --- | ---: |
      | Groceries | $1,234.56 |
      | Rent | $2,000.00 |
      """
    let blocks = MessageBlockParser.parse(text)
    guard case .table(let table) = blocks.first else {
      Issue.record("expected table, got \(blocks)")
      return
    }
    #expect(table.header == ["Category", "Amount"])
    #expect(table.rows == [["Groceries", "$1,234.56"], ["Rent", "$2,000.00"]])
    #expect(table.numericColumns == [1])
  }

  @Test func numericTextRules() {
    #expect(MarkdownTable.isNumericText("$1,234.56"))
    #expect(MarkdownTable.isNumericText("(42%)"))
    #expect(MarkdownTable.isNumericText("–8.1"))  // en-dash
    #expect(!MarkdownTable.isNumericText("Groceries"))
    #expect(!MarkdownTable.isNumericText(""))
    #expect(!MarkdownTable.isNumericText("2026-04-01"))
  }

  @Test func fencedCode() {
    let blocks = MessageBlockParser.parse("```sql\nSELECT 1;\n```\nAfter.")
    #expect(blocks == [.code(language: "sql", content: "SELECT 1;"), .paragraph("After.")])
  }

  @Test func chartFenceParsesSpec() {
    let text = """
      ```chart
      {"type":"bar","xKey":"month","title":"Spending",
       "series":[{"key":"total","label":"Total"}],
       "data":[{"month":"2026-04","total":812.5},{"month":"2026-05","total":649.0}]}
      ```
      """
    let blocks = MessageBlockParser.parse(text)
    guard case .chart(let spec) = blocks.first else {
      Issue.record("expected chart, got \(blocks)")
      return
    }
    #expect(spec.type == .bar)
    #expect(spec.xKey == "month")
    #expect(spec.series == [ChartSpec.Series(key: "total", label: "Total")])
    #expect(spec.data.count == 2)
    #expect(spec.data[0]["total"]?.doubleValue == 812.5)
  }

  @Test func unterminatedChartFenceIsPending() {
    let blocks = MessageBlockParser.parse("```chart\n{\"type\":\"bar\",")
    #expect(blocks == [.chartPending])
  }

  @Test func completeChartFenceWithBadJSONFallsBackToCode() {
    let blocks = MessageBlockParser.parse("```chart\nnot json\n```")
    #expect(blocks == [.code(language: "chart", content: "not json")])
  }

  @Test func axisLabels() {
    #expect(ChartSpec.axisLabel("2026-04") == "Apr 2026")
    #expect(ChartSpec.axisLabel("2026-04-15") == "Apr 15")
    #expect(ChartSpec.axisLabel("Groceries") == "Groceries")
    #expect(ChartSpec.axisLabel("2026-13") == "2026-13")
  }

  @Test func escapedPipesStayInCells() {
    let text = "| A | B |\n| - | - |\n| x \\| y | 2 |"
    let blocks = MessageBlockParser.parse(text)
    guard case .table(let table) = blocks.first else {
      Issue.record("expected table")
      return
    }
    #expect(table.rows == [["x \\| y", "2"]])
  }
}
