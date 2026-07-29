import Charts
import FinancierKit
import SwiftUI

/// Native rendering of the agent's ```chart specs, port of the web's
/// Recharts ChartBlock: line/bar/area over a categorical x-axis, pie as a
/// donut; the same blue series ramp; "2026-04"-style labels humanized;
/// compact Y ticks.
struct ChartBlockView: View {
  let spec: ChartSpec

  private struct Point: Identifiable {
    let id = UUID()
    let x: String
    let series: String
    let value: Double
  }

  private var points: [Point] {
    spec.series.flatMap { series in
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
    }
    .background(Theme.card)
    .clipShape(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
    .overlay(
      RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
        .strokeBorder(Theme.border, lineWidth: 1))
  }

  private var seriesNames: [String] {
    spec.series.map { $0.label ?? $0.key }
  }

  private var colorScale: [Color] {
    (0..<max(seriesNames.count, 1)).map { Theme.chart[$0 % Theme.chart.count] }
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
  private var pieChart: some View {
    let series = spec.series[0]
    let slices = spec.data.compactMap { row -> (label: String, value: Double)? in
      guard let value = row[series.key]?.doubleValue else { return nil }
      return (row[spec.xKey]?.displayText ?? "", value)
    }
    return Chart(Array(slices.enumerated()), id: \.offset) { index, slice in
      SectorMark(
        angle: .value("value", slice.value),
        innerRadius: .ratio(0.6),
        angularInset: 1.5
      )
      .foregroundStyle(by: .value("Category", ChartSpec.axisLabel(slice.label)))
    }
    .chartForegroundStyleScale(
      domain: slices.map { ChartSpec.axisLabel($0.label) },
      range: (0..<max(slices.count, 1)).map { Theme.chart[$0 % Theme.chart.count] }
    )
    .chartLegend(.visible)
  }
}
