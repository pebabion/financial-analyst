import Foundation

/// URLProtocol-based HTTP mock for exercising `BackendClient`/`AgentClient`
/// without a network. Stubs and recorded requests are keyed by request host,
/// and each `MockTransport` mints a unique host — swift-testing runs suites in
/// parallel, so per-host routing keeps concurrent tests from seeing each
/// other's traffic.
final class MockURLProtocol: URLProtocol {
  struct Stub {
    let status: Int
    let headers: [String: String]
    /// Delivered as separate `didLoad` calls, so a stub can approximate
    /// chunked/streaming delivery (chunk boundaries may fall mid-line).
    let bodyChunks: [Data]
  }

  struct RecordedRequest {
    let request: URLRequest
    /// Resolved request body (URLSession hands bodies to protocols as a
    /// stream, never via `httpBody`).
    let body: Data?

    var method: String? { request.httpMethod }
    var url: URL? { request.url }
    func header(_ name: String) -> String? { request.value(forHTTPHeaderField: name) }
  }

  private static let lock = NSLock()
  private nonisolated(unsafe) static var stubs: [String: [Stub]] = [:]
  private nonisolated(unsafe) static var recorded: [String: [RecordedRequest]] = [:]

  static func enqueue(host: String, _ stub: Stub) {
    lock.lock()
    defer { lock.unlock() }
    stubs[host, default: []].append(stub)
  }

  static func requests(host: String) -> [RecordedRequest] {
    lock.lock()
    defer { lock.unlock() }
    return recorded[host] ?? []
  }

  private static func dequeue(host: String) -> Stub? {
    lock.lock()
    defer { lock.unlock() }
    guard var queue = stubs[host], !queue.isEmpty else { return nil }
    let stub = queue.removeFirst()
    stubs[host] = queue
    return stub
  }

  private static func record(host: String, _ entry: RecordedRequest) {
    lock.lock()
    defer { lock.unlock() }
    recorded[host, default: []].append(entry)
  }

  // MARK: - URLProtocol

  override class func canInit(with request: URLRequest) -> Bool { true }
  override class func canInit(with task: URLSessionTask) -> Bool { true }
  override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

  override func startLoading() {
    let host = request.url?.host ?? ""
    Self.record(host: host, RecordedRequest(request: request, body: Self.bodyData(of: request)))

    guard let stub = Self.dequeue(host: host), let url = request.url else {
      // No stub scripted for this host: fail loudly rather than hang.
      client?.urlProtocol(self, didFailWithError: URLError(.badServerResponse))
      return
    }
    guard
      let response = HTTPURLResponse(
        url: url, statusCode: stub.status, httpVersion: "HTTP/1.1", headerFields: stub.headers)
    else {
      client?.urlProtocol(self, didFailWithError: URLError(.badServerResponse))
      return
    }
    client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
    for chunk in stub.bodyChunks where !chunk.isEmpty {
      client?.urlProtocol(self, didLoad: chunk)
    }
    client?.urlProtocolDidFinishLoading(self)
  }

  override func stopLoading() {}

  private static func bodyData(of request: URLRequest) -> Data? {
    if let body = request.httpBody { return body }
    guard let stream = request.httpBodyStream else { return nil }
    stream.open()
    defer { stream.close() }
    var data = Data()
    let size = 4096
    let buffer = UnsafeMutablePointer<UInt8>.allocate(capacity: size)
    defer { buffer.deallocate() }
    while stream.hasBytesAvailable {
      let read = stream.read(buffer, maxLength: size)
      guard read > 0 else { break }
      data.append(buffer, count: read)
    }
    return data
  }
}

/// Per-test harness: a unique fake host plus a URLSession routed through
/// `MockURLProtocol`. The configuration mirrors `URLSession.financier`
/// (ephemeral, no cache) with the mock protocol installed.
struct MockTransport {
  let host: String
  let session: URLSession

  init() {
    host = "mock-\(UUID().uuidString.lowercased()).invalid"
    let configuration = URLSessionConfiguration.ephemeral
    configuration.urlCache = nil
    configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
    configuration.protocolClasses = [MockURLProtocol.self]
    session = URLSession(configuration: configuration)
  }

  var baseURL: URL { URL(string: "https://\(host)")! }

  func stub(
    status: Int = 200,
    headers: [String: String] = ["Content-Type": "application/json"],
    body: Data = Data()
  ) {
    MockURLProtocol.enqueue(
      host: host, .init(status: status, headers: headers, bodyChunks: [body]))
  }

  func stub(status: Int = 200, headers: [String: String] = [:], chunks: [Data]) {
    MockURLProtocol.enqueue(
      host: host, .init(status: status, headers: headers, bodyChunks: chunks))
  }

  func requests() -> [MockURLProtocol.RecordedRequest] {
    MockURLProtocol.requests(host: host)
  }
}
