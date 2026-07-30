import Charts
import FinancierKit
import SwiftUI

/// Native rendering of the agent's ```chart specs, port of the web's
/// Recharts ChartBlock: line/bar/area over a categorical x-axis, pie as a
/// donut; the same blue series ramp; "2026-04"-style labels humanized;
/// compact Y ticks.
struct ChartBlockView: View {
  let spec: ChartSpec

  /// The palette has 5 validated slots — extra cartesian series are dropped
  /// with a footer note, and extra pie slices fold into "Other (n)", like
  /// the web's ChartBlock.
  private static let maxSeries = 5

  private struct Point: Identifiable {
    let id = UUID()
    let x: String
    let series: String
    let value: Double
  }

  private var visibleSeries: [ChartSpec.Series] {
    Array(spec.series.prefix(Self.maxSeries))
  }

  private var truncatedSeriesCount: Int {
    max(0, spec.series.count - Self.maxSeries)
  }

  private var points: [Point] {
    visibleSeries.flatMap { series in
      spec.data.compactMap { row -> Point? in
        guard let value = row[series.key]?.doubleValue else { return nil }
        let x = row[spec.xKey]?.displayText ?? ""
        return Point(
          x: ChartSpec.axisLabel(x), series: series.label ?? series.key, value: value)
      }
    }
  }

  var body: some View {
    VStack(alignment: .leading, spacing: 0) {
      if let title = spec.title {
        Text(title)
          .font(.caption.weight(.medium))
          .foregroundStyle(Theme.mutedForeground)
          .frame(maxWidth: .infinity, alignment: .leading)
          .padding(.horizontal, 12)
          .padding(.vertical, 8)
          .background(Theme.muted.opacity(0.6))
        Divider().overlay(Theme.border)
      }
      chart
        .padding(12)
        .frame(height: 224)
      if spec.type != .pie, truncatedSeriesCount > 0 {
        Text("Showing the first \(Self.maxSeries) of \(spec.series.count) series.")
          .font(.caption2)
          .foregroundStyle(Theme.mutedForeground)
          .padding(.horizontal, 12)
          .padding(.bottom, 8)
      }
    }
    .background(Theme.card)
    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
    .overlay(
      RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        .strokeBorder(Theme.border, lineWidth: 1))
  }

  private var seriesNames: [String] {
    visibleSeries.map { $0.label ?? $0.key }
  }

  /// Slot-ordered assignment from the validated palette — never cycled.
  private var colorScale: [Color] {
    (0..<max(seriesNames.count, 1)).map { Theme.chart[min($0, Theme.chart.count - 1)] }
  }

  @ViewBuilder
  private var chart: some View {
    switch spec.type {
    case .pie:
      pieChart
    case .line, .bar, .area:
      cartesianChart
    }
  }

  private var cartesianChart: some View {
    Chart(points) { point in
      switch spec.type {
      case .bar:
        BarMark(x: .value("x", point.x), y: .value("value", point.value))
          .foregroundStyle(by: .value("Series", point.series))
          .clipShape(UnevenRoundedRectangle(topLeadingRadius: 4, topTrailingRadius: 4))
      case .area:
        AreaMark(x: .value("x", point.x), y: .value("value", point.value))
          .foregroundStyle(by: .value("Series", point.series))
          .opacity(0.15)
        LineMark(x: .value("x", point.x), y: .value("value", point.value))
          .foregroundStyle(by: .value("Series", point.series))
          .lineStyle(StrokeStyle(lineWidth: 2))
      default:
        LineMark(x: .value("x", point.x), y: .value("value", point.value))
          .foregroundStyle(by: .value("Series", point.series))
          .lineStyle(StrokeStyle(lineWidth: 2))
      }
    }
    .chartForegroundStyleScale(domain: seriesNames, range: colorScale)
    .chartLegend(seriesNames.count > 1 ? .visible : .hidden)
    .chartYAxis {
      AxisMarks { value in
        AxisGridLine(stroke: StrokeStyle(lineWidth: 1, dash: [3, 3]))
          .foregroundStyle(Theme.border)
        AxisValueLabel {
          if let doubleValue = value.as(Double.self) {
            Text(NumberDisplay.compact(doubleValue))
              .font(.caption2)
              .foregroundStyle(Theme.mutedForeground)
          }
        }
      }
    }
    .chartXAxis {
      AxisMarks { _ in
        AxisValueLabel()
          .font(.caption2)
          .foregroundStyle(Theme.mutedForeground)
      }
    }
  }

  /// Donut like the web (inner 45% / outer 75% → ratio 0.6), first series.
  /// Slices past the palette fold into one "Other (n)" slice.
  private var pieChart: some View {
    let series = spec.series[0]
    var slices = spec.data.compactMap { row -> (label: String, value: Double)? in
      guard let value = row[series.key]?.doubleValue else { return nil }
      return (ChartSpec.axisLabel(row[spec.xKey]?.displayText ?? ""), value)
    }
    if slices.count > Self.maxSeries {
      let rest = slices[Self.maxSeries...]
      slices = Array(slices.prefix(Self.maxSeries))
      slices.append(("Other (\(rest.count))", rest.reduce(0) { $0 + $1.value }))
    }
    let labels = slices.map(\.label)
    return Chart(Array(slices.enumerated()), id: \.offset) { _, slice in
      SectorMark(
        angle: .value("value", slice.value),
        innerRadius: .ratio(0.6),
        angularInset: 1.5
      )
      .foregroundStyle(by: .value("Category", slice.label))
    }
    .chartForegroundStyleScale(
      domain: labels,
      range: (0..<max(labels.count, 1)).map { Theme.chart[min($0, Theme.chart.count - 1)] }
    )
    .chartLegend(.visible)
  }
}
