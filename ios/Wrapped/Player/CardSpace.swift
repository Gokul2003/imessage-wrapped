import SwiftUI

/// The room a card has. Everything on a card is sized in parts of it, so one layout serves every phone.
struct CardSpace: Equatable {
    /// The whole card, edge to edge.
    var size = CGSize(width: 402, height: 874)
    /// Free of the status bar and the progress bars above, and of the home indicator below.
    var top: CGFloat = 112
    var bottom: CGFloat = 34

    /// One percent of the width.
    var u: CGFloat { size.width / 100 }
    /// One percent of the height that is free.
    var v: CGFloat { (size.height - top - bottom) / 100 }
    /// The margin left and right.
    var margin: CGFloat { u * 6 }
    /// Size of running text.
    var text: CGFloat { min(24, max(15, u * 4.35)) }

    /// `u`, held back on a phone that is wide for its height.
    var unit: CGFloat { min(u, v * 0.68) }
    /// Tall for its width. A short phone puts side by side what a tall one stacks.
    var isTall: Bool { v > u * 1.7 }
}

extension EnvironmentValues {
    @Entry var space = CardSpace()
}

/// Where the card stands on the screen. A tall phone is filled to the edges. On a wide one, such as an open foldable, the card
/// keeps the shape of a phone and stands in the middle.
struct Stage: Equatable {
    var space: CardSpace
    var fillsScreen: Bool
    /// From the middle of the screen to the middle of the card. A foldable has its camera and its clock on one side.
    var offset = CGSize.zero
    var corner: CGFloat { fillsScreen ? 0 : 28 }

    static let header: CGFloat = 50

    init(screen: CGSize, safe: EdgeInsets) {
        let full = CGSize(width: screen.width + safe.leading + safe.trailing, height: screen.height + safe.top + safe.bottom)
        fillsScreen = full.height >= full.width * 1.6
        if fillsScreen {
            space = CardSpace(size: full, top: max(safe.top, 14) + Self.header, bottom: max(safe.bottom, 16))
        } else {
            let height = max(1, screen.height - 16)
            space = CardSpace(size: CGSize(width: min(height * 0.6, max(1, screen.width - 16)), height: height), top: 12 + Self.header, bottom: 18)
            offset = CGSize(width: (safe.leading - safe.trailing) / 2, height: (safe.top - safe.bottom) / 2)
        }
    }
}
