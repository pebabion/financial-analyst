import Foundation

extension URLSession {
  /// Purpose-built session for financial data: nothing touches disk. The
  /// `shared` session's default configuration may write HTTPS responses to a
  /// persistent on-disk URL cache — undesirable for account balances,
  /// transactions, and chat content. Ephemeral configuration + no URL cache,
  /// no cookies, no credential storage; auth rides exclusively in the
  /// per-request Authorization header supplied by `TokenProvider`.
  public static let financier: URLSession = {
    let configuration = URLSessionConfiguration.ephemeral
    configuration.urlCache = nil
    configuration.requestCachePolicy = .reloadIgnoringLocalCacheData
    configuration.httpShouldSetCookies = false
    configuration.httpCookieStorage = nil
    configuration.urlCredentialStorage = nil
    configuration.waitsForConnectivity = true
    return URLSession(configuration: configuration)
  }()
}
