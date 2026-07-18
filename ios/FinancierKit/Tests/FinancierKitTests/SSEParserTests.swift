import Testing

@testable import FinancierKit

@Suite struct SSEParserTests {
  @Test func singleEvent() {
    var parser = SSEParser()
    let events = parser.feed("event: metadata\ndata: {\"run_id\":\"r1\"}\n\n")
    #expect(events == [ServerSentEvent(event: "metadata", data: "{\"run_id\":\"r1\"}")])
  }

  @Test func defaultEventNameIsNil() {
    var parser = SSEParser()
    let events = parser.feed("data: hello\n\n")
    #expect(events == [ServerSentEvent(data: "hello")])
  }

  @Test func multiLineDataJoinsWithNewline() {
    var parser = SSEParser()
    let events = parser.feed("data: line1\ndata: line2\n\n")
    #expect(events.count == 1)
    #expect(events[0].data == "line1\nline2")
  }

  @Test func chunkBoundaryMidLine() {
    var parser = SSEParser()
    var events = parser.feed("da")
    #expect(events.isEmpty)
    events += parser.feed("ta: par")
    events += parser.feed("tial\n\n")
    #expect(events == [ServerSentEvent(data: "partial")])
  }

  @Test func chunkBoundaryMidUTF8Character() {
    var parser = SSEParser()
    let bytes = Array("data: caf\u{00E9}\n\n".utf8)
    // Split inside the two-byte é sequence.
    let splitAt = bytes.count - 3
    var events = parser.feed(bytes[..<splitAt])
    events += parser.feed(bytes[splitAt...])
    #expect(events == [ServerSentEvent(data: "caf\u{00E9}")])
  }

  @Test func crlfAndCrLineEndings() {
    var parser = SSEParser()
    let events = parser.feed("event: a\r\ndata: 1\r\r\n")
    #expect(events == [ServerSentEvent(event: "a", data: "1")])
  }

  @Test func crlfSplitAcrossChunks() {
    var parser = SSEParser()
    var events = parser.feed("data: x\r")
    events += parser.feed("\n\r\n")
    #expect(events == [ServerSentEvent(data: "x")])
  }

  @Test func commentsAreIgnored() {
    var parser = SSEParser()
    let events = parser.feed(": keep-alive\n\ndata: real\n\n")
    #expect(events == [ServerSentEvent(data: "real")])
  }

  @Test func emptyBlockDispatchesNothing() {
    var parser = SSEParser()
    let events = parser.feed("event: orphan\n\n")
    #expect(events.isEmpty)
  }

  @Test func eventNameResetsAfterDispatch() {
    var parser = SSEParser()
    let events = parser.feed("event: first\ndata: 1\n\ndata: 2\n\n")
    #expect(events.count == 2)
    #expect(events[0].event == "first")
    #expect(events[1].event == nil)
  }

  @Test func lastEventIDPersistsAcrossEvents() {
    var parser = SSEParser()
    let events = parser.feed("id: 42\ndata: a\n\ndata: b\n\n")
    #expect(events.map(\.id) == ["42", "42"])
  }

  @Test func dataWithoutSpaceAfterColon() {
    var parser = SSEParser()
    let events = parser.feed("data:tight\n\n")
    #expect(events == [ServerSentEvent(data: "tight")])
  }

  @Test func retryParsesDigitsOnly() {
    var parser = SSEParser()
    let events = parser.feed("retry: 3000\ndata: x\n\nretry: abc\ndata: y\n\n")
    #expect(events.map(\.retry) == [3000, 3000])
  }
}
