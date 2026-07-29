import Foundation

/// Block-level structure of an assistant message. The web renders answers
/// through ReactMarkdown with GFM tables plus a ```chart fence intercepted
/// into a figure (`frontend/src/pages/ChatPage.tsx`); SwiftUI's markdown is
/// inline-only, so this parser recovers the same block structure for native
/// rendering. Inline markdown inside paragraphs/cells stays untouched —
/// views render it with `AttributedString(markdown:)`.
public enum MessageBlock: Sendable, Equatable, Identifiable {
  case paragraph(String)
  case heading(level: Int, text: String)
  case listItem(marker: String, text: String)
  case code(language: String?, content: String)
  case chart(ChartSpec)
  /// A ```chart fence whose JSON didn't parse (usually still streaming).
  case chartPending
  case table(MarkdownTable)

  public var id: String {
    switch self {
    case .paragraph(let text): return "p:\(text.hashValue)"
    case .heading(let level, let text): return "h\(level):\(text.hashValue)"
    case .listItem(let marker, let text): return "li:\(marker.hashValue):\(text.hashValue)"
    case .code(let language, let content):
      return "code:\(language ?? ""):\(content.hashValue)"
    case .chart(let spec): return "chart:\(spec.hashValue)"
    case .chartPending: return "chart:pending"
    case .table(let table): return "table:\(table.hashValue)"
    }
  }
}

public struct MarkdownTable: Sendable, Equatable, Hashable {
  public let header: [String]
  public let rows: [[String]]
  /// Column indexes rendered right-aligned with tabular figures — sniffed
  /// from the first body row like the web's TableCard `isNumericText`.
  public let numericColumns: Set<Int>

  public init(header: [String], rows: [[String]]) {
    self.header = header
    self.rows = rows
    var numeric: Set<Int> = []
    if let first = rows.first {
      for (index, cell) in first.enumerated() where MarkdownTable.isNumericText(cell) {
        numeric.insert(index)
      }
    }
    self.numericColumns = numeric
  }

  /// "$1,234.56", "(42%)", "–8.1" all count as numeric.
  public static func isNumericText(_ text: String) -> Bool {
    var cleaned = text
    for junk in ["$", ",", " ", "%", "(", ")"] {
      cleaned = cleaned.replacingOccurrences(of: junk, with: "")
    }
    cleaned = cleaned.replacingOccurrences(of: "\u{2013}", with: "-")
    guard !cleaned.isEmpty else { return false }
    return Double(cleaned) != nil
  }
}

/// The agent's ```chart fence payload, same schema the web renders with
/// Recharts (`frontend/src/components/chat/ChartBlock.tsx`).
public struct ChartSpec: Sendable, Equatable, Hashable, Decodable {
  public enum Kind: String, Sendable, Decodable {
    case line, bar, area, pie
  }

  public struct Series: Sendable, Equatable, Hashable, Decodable {
    public let key: String
    public let label: String?
  }

  public let type: Kind
  public let xKey: String
  public let series: [Series]
  public let title: String?
  public let data: [[String: JSONValue]]

  public static func parse(_ json: String) -> ChartSpec? {
    guard let data = json.data(using: .utf8) else { return nil }
    let spec = try? JSONDecoder().decode(ChartSpec.self, from: data)
    guard let spec, !spec.series.isEmpty, !spec.data.isEmpty else { return nil }
    return spec
  }

  /// "2026-04" → "Apr 2026", "2026-04-15" → "Apr 15", anything else verbatim.
  public static func axisLabel(_ raw: String) -> String {
    let months = [
      "Jan", "Feb", "Mar", "Apr", "May", "Jun",
      "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]
    let parts = raw.split(separator: "-").map(String.init)
    if parts.count == 2, parts[0].count == 4,
      let month = Int(parts[1]), (1...12).contains(month)
    {
      return "\(months[month - 1]) \(parts[0])"
    }
    if parts.count == 3, parts[0].count == 4,
      let month = Int(parts[1]), (1...12).contains(month),
      let day = Int(parts[2])
    {
      return "\(months[month - 1]) \(day)"
    }
    return raw
  }
}

public enum MessageBlockParser {
  public static func parse(_ text: String) -> [MessageBlock] {
    var blocks: [MessageBlock] = []
    var paragraph: [String] = []

    func flushParagraph() {
      let joined = paragraph.joined(separator: "\n")
        .trimmingCharacters(in: .whitespacesAndNewlines)
      if !joined.isEmpty { blocks.append(.paragraph(joined)) }
      paragraph = []
    }

    let lines = text.components(separatedBy: "\n")
    var index = 0
    while index < lines.count {
      let line = lines[index]
      let trimmed = line.trimmingCharacters(in: .whitespaces)

      // Fenced code / chart.
      if trimmed.hasPrefix("```") {
        flushParagraph()
        let language = String(trimmed.dropFirst(3)).trimmingCharacters(in: .whitespaces)
        var body: [String] = []
        index += 1
        var closed = false
        while index < lines.count {
          if lines[index].trimmingCharacters(in: .whitespaces).hasPrefix("```") {
            closed = true
            index += 1
            break
          }
          body.append(lines[index])
          index += 1
        }
        let content = body.joined(separator: "\n")
        if language == "chart" {
          if let spec = ChartSpec.parse(content) {
            blocks.append(.chart(spec))
          } else if closed {
            // Complete fence with bad JSON: show it as code, don't hide data.
            blocks.append(.code(language: "chart", content: content))
          } else {
            blocks.append(.chartPending)
          }
        } else {
          blocks.append(.code(language: language.isEmpty ? nil : language, content: content))
        }
        continue
      }

      // GFM table: a pipe row whose next line is the header separator.
      if trimmed.hasPrefix("|"), index + 1 < lines.count,
        isTableSeparator(lines[index + 1])
      {
        flushParagraph()
        let header = tableCells(trimmed)
        index += 2
        var rows: [[String]] = []
        while index < lines.count {
          let rowLine = lines[index].trimmingCharacters(in: .whitespaces)
          guard rowLine.hasPrefix("|") else { break }
          rows.append(tableCells(rowLine))
          index += 1
        }
        blocks.append(.table(MarkdownTable(header: header, rows: rows)))
        continue
      }

      // ATX heading.
      if trimmed.hasPrefix("#") {
        let hashes = trimmed.prefix { $0 == "#" }
        let rest = trimmed.dropFirst(hashes.count)
        if hashes.count <= 6, rest.first == " " {
          flushParagraph()
          blocks.append(
            .heading(level: hashes.count, text: rest.trimmingCharacters(in: .whitespaces)))
          index += 1
          continue
        }
      }

      // List items.
      if let item = listItem(trimmed) {
        flushParagraph()
        blocks.append(item)
        index += 1
        continue
      }

      // Blank line ends a paragraph.
      if trimmed.isEmpty {
        flushParagraph()
      } else {
        paragraph.append(line)
      }
      index += 1
    }
    flushParagraph()
    return blocks
  }

  private static func listItem(_ trimmed: String) -> MessageBlock? {
    for marker in ["- ", "* ", "+ "] where trimmed.hasPrefix(marker) {
      let text = String(trimmed.dropFirst(marker.count))
      guard !text.isEmpty else { return nil }
      return .listItem(marker: "•", text: text)
    }
    let digits = trimmed.prefix(while: \.isNumber)
    if !digits.isEmpty, digits.count <= 3 {
      let rest = trimmed.dropFirst(digits.count)
      if rest.hasPrefix(". ") {
        return .listItem(marker: "\(digits).", text: String(rest.dropFirst(2)))
      }
    }
    return nil
  }

  private static func isTableSeparator(_ line: String) -> Bool {
    let trimmed = line.trimmingCharacters(in: .whitespaces)
    guard trimmed.hasPrefix("|") else { return false }
    let allowed = Set("|-: ")
    return trimmed.allSatisfy { allowed.contains($0) } && trimmed.contains("-")
  }

  private static func tableCells(_ line: String) -> [String] {
    var cells: [String] = []
    var current = ""
    var escaped = false
    for character in line {
      if escaped {
        current.append(character)
        escaped = false
      } else if character == "\\" {
        escaped = true
        current.append(character)
      } else if character == "|" {
        cells.append(current)
        current = ""
      } else {
        current.append(character)
      }
    }
    cells.append(current)
    // The leading/trailing "|" produce empty edge cells — drop them.
    if let first = cells.first, first.trimmingCharacters(in: .whitespaces).isEmpty {
      cells.removeFirst()
    }
    if let last = cells.last, last.trimmingCharacters(in: .whitespaces).isEmpty {
      cells.removeLast()
    }
    return cells.map { $0.trimmingCharacters(in: .whitespaces) }
  }
}
