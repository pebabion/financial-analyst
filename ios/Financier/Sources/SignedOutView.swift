import ClerkKitUI
import SwiftUI

/// The only screen a signed-out person sees, so it does two jobs: say what
/// Financier is, and get out of the way.
///
/// It shows rather than claims — the headline names what you came to do, and the
/// ruled line above the button cycles questions the agent can really answer.
/// Everything is set left on one margin; a centred stack is what made the
/// previous version read as a tutorial screen.
struct SignedOutView: View {
  /// Questions the agent can answer from the tables it reads (`accounts`,
  /// `balances`, `transactions`, `enrollments`) — nothing here needs a budget, a
  /// goal, or a holding, because none of those exist yet, and nothing needs
  /// `transactions.category`, which is still always null (the agent infers
  /// merchants from `description`). Ordered relatable → surprising.
  ///
  /// Keep them under ~35 characters: they're set in monospace on one line, and
  /// longer ones shrink rather than wrap.
  private static let questions = [
    "How much did I spend on coffee?",
    "What's my net worth right now?",
    "Which subscriptions got pricier?",
    "Where did last month's pay go?",
    "What day of the week costs me most?",
    "Am I saving more than last quarter?",
  ]

  private static let rotation = Duration.seconds(4.5)

  /// Hero size. `.largeTitle` tops out at 34pt, which is too small to carry the
  /// screen, so the size is stated and scaled against that style rather than
  /// frozen — the headline still grows with the reader's text size.
  @ScaledMetric(relativeTo: .largeTitle) private var heroSize: CGFloat = 40

  @Environment(\.accessibilityReduceMotion) private var reduceMotion
  @State private var authIsPresented = false
  @State private var questionIndex = 0

  var body: some View {
    ZStack {
      Theme.background.ignoresSafeArea()
      watermark
      content
    }
    .sheet(isPresented: $authIsPresented) { AuthView() }
    .task { await rotateQuestions() }
  }

  /// The mark blown up and run off the bottom-right at near-nothing opacity —
  /// the intaglio watermark on a printed statement. Anchored to the corner so
  /// its only crops are screen edges, which read as intent; the sign-in button
  /// sits over it.
  private var watermark: some View {
    BrandMark()
      .fill(Theme.primary)
      .frame(height: 420)
      .offset(x: 104, y: 88)
      .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .bottomTrailing)
      .ignoresSafeArea()
      .opacity(0.08)
      .allowsHitTesting(false)
      .accessibilityHidden(true)
  }

  private var content: some View {
    VStack(alignment: .leading, spacing: 0) {
      wordmark
      headline.padding(.top, 56)
      subhead.padding(.top, 16)
      questionStrip.padding(.top, 32)
      Spacer(minLength: 32)
      signIn
      footnote.padding(.top, 14)
    }
    .padding(.horizontal, 28)
    .padding(.vertical, 12)
  }

  private var wordmark: some View {
    HStack(spacing: 10) {
      BrandMark()
        .fill(Theme.primary)
        // A Shape has no intrinsic size, so pin both axes or it eats the HStack.
        .frame(width: 20 * BrandMark.aspectRatio, height: 20)
      Text("Financier")
        .font(.subheadline.weight(.medium))
        .tracking(0.4)
    }
  }

  /// Set left and tight, with the payoff line in the brand accent.
  private var headline: some View {
    VStack(alignment: .leading, spacing: -4) {
      Text("Ask your")
      Text("bank accounts")
      Text("anything.").foregroundStyle(Theme.primary)
    }
    .font(.system(size: heroSize, weight: .semibold))
    .tracking(-0.8)
    .fixedSize(horizontal: false, vertical: true)
  }

  private var subhead: some View {
    Text("Link a bank once. Financier keeps it in sync and answers from your real transactions.")
      .font(.callout)
      .foregroundStyle(Theme.mutedForeground)
      .fixedSize(horizontal: false, vertical: true)
  }

  /// One question at a time, ruled above and below like a ledger line, cycling
  /// so the range shows without three lines competing. The headline sets it up,
  /// so it needs no label; no caret either, since you can't type here until
  /// you're in.
  private var questionStrip: some View {
    VStack(alignment: .leading, spacing: 0) {
      rule
      ZStack(alignment: .leading) {
        Text(Self.questions[questionIndex])
          .font(.system(.subheadline, design: .monospaced))
          .foregroundStyle(Theme.primary)
          .lineLimit(1)
          .minimumScaleFactor(0.75)
          .id(questionIndex)
          .transition(
            .asymmetric(
              insertion: .opacity.combined(with: .offset(y: 12)),
              removal: .opacity.combined(with: .offset(y: -12))))
      }
      .frame(maxWidth: .infinity, alignment: .leading)
      .padding(.vertical, 15)
      .clipped()
      rule
    }
  }

  private var rule: some View {
    Rectangle()
      .fill(Theme.border)
      .frame(height: 1)
  }

  private var signIn: some View {
    Button {
      authIsPresented = true
    } label: {
      Text("Sign in")
        .font(.headline)
        .foregroundStyle(Theme.primaryForeground)
        .frame(maxWidth: .infinity)
        .padding(.vertical, 16)
        .background(
          Theme.primary,
          in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
    }
  }

  private var footnote: some View {
    Text("Read-only bank access. Revoke it any time.")
      .font(.caption)
      .foregroundStyle(Theme.mutedForeground)
  }

  private func rotateQuestions() async {
    guard !reduceMotion else { return }
    while !Task.isCancelled {
      try? await Task.sleep(for: Self.rotation)
      guard !Task.isCancelled else { return }
      withAnimation(.easeInOut(duration: 0.4)) {
        questionIndex = (questionIndex + 1) % Self.questions.count
      }
    }
  }
}

#Preview {
  SignedOutView()
}
