import Foundation

/// Friendly names for the agent's tools, port of the web chat's `TOOL_META`
/// (`frontend/src/components/chat/StepsTimeline.tsx`). `activity` shows while
/// the tool runs; `step` labels the finished timeline entry; `symbol` is the
/// SF Symbol standing in for the web's lucide icon.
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
    case "write_todos":
      return ToolStepInfo(
        activity: "Planning the analysis…",
        step: "Planning the analysis",
        symbol: "checklist")
    case "task":
      return ToolStepInfo(
        activity: "Working on a subtask…",
        step: "Working on a subtask",
        symbol: "wrench")
    case "ls", "read_file", "write_file", "edit_file", "glob", "grep":
      return ToolStepInfo(
        activity: "Organizing notes…",
        step: "Organizing notes",
        symbol: "wrench")
    default:
      return ToolStepInfo(activity: "Looking that up…", step: tool, symbol: "wrench")
    }
  }
}
