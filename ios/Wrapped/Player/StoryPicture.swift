import CoreTransferable
import ImageIO
import SwiftUI
import UniformTypeIdentifiers

/// The summary as a picture of 1080 by 1920 pixels. It is drawn when somebody wants to have it, not before.
struct StoryPicture: Transferable {
    let story: Story
    let title: String

    static var transferRepresentation: some TransferRepresentation {
        DataRepresentation(exportedContentType: .png) { try await $0.png() }
            .suggestedFileName { $0.title + ".png" }
    }

    @MainActor
    func png() throws -> Data {
        let space = CardSpace(size: CGSize(width: 360, height: 640), top: 24, bottom: 22)
        let renderer = ImageRenderer(content: SummarySheet(story)
            .padding(.top, space.top)
            .padding(.bottom, space.bottom)
            .frame(width: space.size.width, height: space.size.height)
            .background(SummaryCard.look.paper)
            .foregroundStyle(SummaryCard.look.ink)
            .environment(\.space, space)
            .environment(\.cardTime, .infinity))
        renderer.scale = 3
        renderer.isOpaque = true
        let data = NSMutableData()
        guard let image = renderer.cgImage,
              let file = CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil) else { throw CocoaError(.fileWriteUnknown) }
        CGImageDestinationAddImage(file, image, nil)
        guard CGImageDestinationFinalize(file) else { throw CocoaError(.fileWriteUnknown) }
        return data as Data
    }
}
