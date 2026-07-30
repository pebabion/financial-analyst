import Foundation

/// Chat-history buckets, port of the web rail's `groupThreads`
/// (`frontend/src/components/chat/ThreadRail.tsx`): fixed order, empty
/// buckets dropped, grouped by `updated_at` against local start-of-day.
public struct ThreadGroup: Sendable, Identifiable {
  public let label: String
  public var threads: [AgentThread]

  public var id: String { label }
}

public func groupThreads(
  _ threads: [AgentThread], now: Date = Date(), calendar: Calendar = .current
) -> [ThreadGroup] {
  let today = calendar.startOfDay(for: now)
  guard let yesterday = calendar.date(byAdding: .day, value: -1, to: today),
    let weekAgo = calendar.date(byAdding: .day, value: -7, to: today)
  else { return threads.isEmpty ? [] : [ThreadGroup(label: "Earlier", threads: threads)] }

  var buckets: [String: [AgentThread]] = [:]
  for thread in threads {
    let stamp = thread.updatedAt ?? thread.createdAt ?? .distantPast
    let label: String
    if stamp >= today {
      label = "Today"
    } else if stamp >= yesterday {
      label = "Yesterday"
    } else if stamp >= weekAgo {
      label = "Previous 7 days"
    } else {
      label = "Earlier"
    }
    buckets[label, default: []].append(thread)
  }
  return ["Today", "Yesterday", "Previous 7 days", "Earlier"].compactMap { label in
    buckets[label].map { ThreadGroup(label: label, threads: $0) }
  }
}
