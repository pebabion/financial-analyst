import Foundation

/// Friendly names for the agent's tools, port of the web chat's `TOOL_META`
/// (`frontend/src/components/chat/StepsTimeline.tsx`). The agent exposes
/// exactly two tools (SQL + web search — Deep Agents 0.7 adds no todo or
/// file tools here); anything else falls back to a generic label. `activity`
/// shows while the tool runs; `step` labels the finished timeline entry;
/// `symbol` is the SF Symbol standing in for the web's lucide icon.
public struct ToolStepInfo: Sendable, Equatable {
  public let activity: String
  public let step: String
  public let symbol: String

  public static func lookup(_ tool: String) -> ToolStepInfo {
    switch tool {
    case "execute_postgres_sql_query":
      return ToolStepInfo(
        activity: "Querying your financial data…",
        step: "Querying your financial data",
        symbol: "cylinder.split.1x2")
    case "search_web":
      return ToolStepInfo(
        activity: "Searching the web…",
        step: "Searching the web",
        symbol: "magnifyingglass")
    default:
      return ToolStepInfo(activity: "Looking that up…", step: tool, symbol: "wrench")
    }
  }
}
