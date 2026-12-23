import SwiftUI

/// Knows whether the touch that is going on has become a hold or a swipe. A button on a card asks before it acts.
@MainActor
@Observable
final class TouchGate {
    @ObservationIgnored var isSpent = false
}
