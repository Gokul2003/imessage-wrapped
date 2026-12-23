import CryptoKit
import Foundation
import Network
import os
import Security

/// The conversation with one Mac: greet it, wait for the story, confirm it. See `Greeting`.
final class MacLink: Sendable {
    enum Problem: Error, Equatable {
        /// The connection ended, or nothing came in time.
        case lost
        /// The Mac closed the door: the number was not typed, or it gives out no more of them.
        case refused
        /// The Mac speaks another version, or this is not our Mac at all.
        case otherVersion
    }

    private let connection: NWConnection
    private let queue = DispatchQueue(label: "wrapped.mac")
    private let certificate = OSAllocatedUnfairLock<Data?>(initialState: nil)

    init(_ endpoint: NWEndpoint) {
        let certificate = certificate
        let tls = NWProtocolTLS.Options(), options = tls.securityProtocolOptions
        sec_protocol_options_set_min_tls_protocol_version(options, .TLSv12)
        // A resumed session would not show its certificate again
        sec_protocol_options_set_tls_resumption_enabled(options, false)
        // The Mac made its certificate a moment ago, so nobody can vouch for it. It goes into the number instead: with
        // somebody in between, the phone and the Mac would have different numbers.
        sec_protocol_options_set_verify_block(options, { _, trust, answer in
            let chain = SecTrustCopyCertificateChain(sec_trust_copy_ref(trust).takeRetainedValue()) as? [SecCertificate]
            let mark = chain?.first.map { Data(SHA256.hash(data: SecCertificateCopyData($0) as Data)) }
            certificate.withLock { $0 = mark }
            answer(mark != nil)
        }, queue)
        // The wait for the number can be long: notice when the Mac goes to sleep or leaves the network
        let tcp = NWProtocolTCP.Options()
        (tcp.enableKeepalive, tcp.keepaliveIdle, tcp.keepaliveInterval, tcp.keepaliveCount) = (true, 5, 5, 3)
        let parameters = NWParameters(tls: tls, tcp: tcp)
        parameters.prohibitedInterfaceTypes = [.cellular]
        parameters.includePeerToPeer = true
        connection = NWConnection(to: endpoint, using: parameters)
    }

    /// Connects, and returns the number to show.
    func greet() async throws -> String {
        // A connection that hangs is only given up when it is closed
        try await withTaskCancellationHandler { try await meet() } onCancel: { close() }
    }

    private func meet() async throws -> String {
        try await open()
        try await send(Greeting.version)
        let promise = try await words()
        if promise == ["NO"] { throw Problem.refused }
        guard promise.first == "PROMISE", promise.count == 2 else { throw Problem.otherVersion }
        let mine = Greeting.random()
        try await send("RANDOM \(mine.hex)")
        let answer = try await words()
        guard answer.first == "RANDOM", answer.count == 2, let mac = Data(hex: answer[1]), mac.count == 16, let certificate = certificate.withLock({ $0 }),
              Greeting.promise(certificate: certificate, mac: mac) == promise[1] else { throw Problem.otherVersion }
        return Greeting.number(certificate: certificate, phone: mine, mac: mac)
    }

    /// Waits until the number is typed on the Mac, then takes the story.
    func story() async throws -> Data {
        let head = try await words()
        if head == ["NO"] { throw Problem.refused }
        guard head.first == "STORY", head.count == 3, let size = Int(head[1]), (1...50_000_000).contains(size) else { throw Problem.lost }
        var story = Data()
        while story.count < size { story += try await receive(upTo: min(65_536, size - story.count)) }
        guard Data(SHA256.hash(data: story)).hex == head[2] else { throw Problem.lost }
        return story
    }

    /// Tells the Mac that the story is safely on the phone.
    func confirm() async throws { try await send("GOT") }

    func close() { connection.cancel() }

    // MARK: Lines and bytes

    private func open() async throws {
        let states = AsyncStream<NWConnection.State> { stream in connection.stateUpdateHandler = { stream.yield($0) } }
        connection.start(queue: queue)
        for await state in states {
            switch state {
            case .ready: return
            case .failed, .cancelled: throw Problem.lost
            default: break      // waiting for the network: it goes on by itself
            }
        }
        throw Problem.lost
    }

    private func send(_ line: String) async throws {
        try await withCheckedThrowingContinuation { (done: CheckedContinuation<Void, Error>) in
            connection.send(content: Data((line + "\n").utf8), completion: .contentProcessed { error in
                if error == nil { done.resume() } else { done.resume(throwing: Problem.lost) }
            })
        }
    }

    private func receive(upTo count: Int) async throws -> Data {
        try await withCheckedThrowingContinuation { done in
            connection.receive(minimumIncompleteLength: 1, maximumLength: count) { data, _, _, _ in
                if let data, !data.isEmpty { done.resume(returning: data) } else { done.resume(throwing: Problem.lost) }
            }
        }
    }

    /// One line, split at its spaces.
    private func words() async throws -> [String] {
        var line = Data()
        while line.count < 200 {
            let next = try await receive(upTo: 1)
            if next == Data([10]) { return String(decoding: line, as: UTF8.self).split(separator: " ").map(String.init) }
            line += next
        }
        throw Problem.otherVersion
    }
}
