import CryptoKit
import Foundation

/// What the phone and the Mac tell each other before the story goes over. `iphone.py` is the other half: it explains the
/// steps, and both must work out the same number.
enum Greeting {
    /// The Mac announces itself with this. Also in Config/Info.plist.
    static let service = "_imsg-wrapped._tcp"
    static let version = "WRAPPED/1"

    /// The six digits the phone shows and the person types on the Mac.
    static func number(certificate: Data, phone: Data, mac: Data) -> String {
        let mixed = SHA256.hash(data: Data("imessage-wrapped number".utf8) + certificate + phone + mac)
        let value = mixed.prefix(8).reduce(UInt64(0)) { $0 << 8 | UInt64($1) } % 1_000_000
        return String(repeating: "0", count: 6 - "\(value)".count) + "\(value)"
    }

    /// The Mac sends this before it knows the phone's random value, so it cannot change its own afterwards.
    static func promise(certificate: Data, mac: Data) -> String {
        Data(SHA256.hash(data: Data("imessage-wrapped promise".utf8) + certificate + mac)).hex
    }

    static func random() -> Data { SymmetricKey(size: .bits128).withUnsafeBytes { Data($0) } }
}

extension Data {
    var hex: String { map { String(format: "%02x", $0) }.joined() }

    init?(hex: String) {
        let digits = hex.compactMap(\.hexDigitValue)
        guard digits.count == hex.count, digits.count.isMultiple(of: 2) else { return nil }
        self = Data(stride(from: 0, to: digits.count, by: 2).map { UInt8(digits[$0] << 4 | digits[$0 + 1]) })
    }
}
