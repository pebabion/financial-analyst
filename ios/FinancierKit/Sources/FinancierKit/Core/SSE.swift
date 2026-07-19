/// Incremental Server-Sent Events parser (WHATWG EventSource spec), used for
/// LangGraph run streams. Byte-oriented so chunk boundaries may fall anywhere —
/// mid-line, mid-CRLF, or mid-UTF-8-character — feed whatever arrives and
/// complete events come out.
public struct ServerSentEvent: Sendable, Equatable {
  /// The `event:` field; nil means the default "message" event.
  public var event: String?
  /// All `data:` lines for the event, joined with newlines.
  public var data: String
  /// Last seen `id:` field (persists across events, per spec).
  public var id: String?
  /// Last seen `retry:` field, in milliseconds.
  public var retry: Int?

  public init(event: String? = nil, data: String, id: String? = nil, retry: Int? = nil) {
    self.event = event
    self.data = data
    self.id = id
    self.retry = retry
  }
}

public struct SSEParser: Sendable {
  private var lineBuffer: [UInt8] = []
  private var pendingCR = false
  private var eventType: String?
  private var dataLines: [String] = []
  private var lastEventID: String?
  private var retry: Int?

  public init() {}

  /// Feed a chunk of bytes; returns the events completed by this chunk.
  public mutating func feed(_ bytes: some Sequence<UInt8>) -> [ServerSentEvent] {
    var events: [ServerSentEvent] = []
    for byte in bytes {
      if pendingCR {
        pendingCR = false
        if byte == 0x0A { continue }  // LF of a CRLF pair, already handled
      }
      switch byte {
      case 0x0D:  // CR
        pendingCR = true
        endOfLine(into: &events)
      case 0x0A:  // LF
        endOfLine(into: &events)
      default:
        lineBuffer.append(byte)
      }
    }
    return events
  }

  public mutating func feed(_ text: String) -> [ServerSentEvent] {
    feed(Array(text.utf8))
  }

  private mutating func endOfLine(into events: inout [ServerSentEvent]) {
    let line = String(decoding: lineBuffer, as: UTF8.self)
    lineBuffer.removeAll(keepingCapacity: true)

    if line.isEmpty {
      dispatch(into: &events)
      return
    }
    if line.hasPrefix(":") { return }  // comment (keep-alive pings)

    let field: Substring
    var value: Substring
    if let colon = line.firstIndex(of: ":") {
      field = line[..<colon]
      value = line[line.index(after: colon)...]
      if value.first == " " { value = value.dropFirst() }
    } else {
      field = line[...]
      value = ""
    }

    switch field {
    case "event":
      eventType = String(value)
    case "data":
      dataLines.append(String(value))
    case "id":
      if !value.contains("\u{0}") { lastEventID = String(value) }
    case "retry":
      if !value.isEmpty, value.allSatisfy(\.isNumber) { retry = Int(value) }
    default:
      break  // unknown fields are ignored per spec
    }
  }

  private mutating func dispatch(into events: inout [ServerSentEvent]) {
    defer {
      eventType = nil
      dataLines = []
    }
    guard !dataLines.isEmpty else { return }
    events.append(
      ServerSentEvent(
        event: eventType,
        data: dataLines.joined(separator: "\n"),
        id: lastEventID,
        retry: retry
      ))
  }
}
