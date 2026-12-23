import Foundation
import Testing
@testable import Wrapped

struct GreetingTests {
    /// The same values are in tests/test_iphone.py: the phone and the Mac must agree on them.
    @Test func knownNumbers() {
        let certificate = Data(0..<32), phone = Data(0..<16), mac = Data(16..<32)
        #expect(Greeting.number(certificate: certificate, phone: phone, mac: mac) == "412741")
        #expect(Greeting.promise(certificate: certificate, mac: mac) == "37d8cb3cb0819bce628419e740aa7f667b0c77d7522a5f8ebd20ed8276e3e86a")
    }

    @Test func theNumberAlwaysHasSixDigits() {
        for i in UInt8(0)..<200 {
            let number = Greeting.number(certificate: Data([i]), phone: Data([1]), mac: Data([2]))
            #expect(number.count == 6 && number.allSatisfy(\.isNumber))
        }
    }

    @Test func everyRandomValueIsNew() {
        #expect(Set((0..<50).map { _ in Greeting.random() }).count == 50)
        #expect(Greeting.random().count == 16)
    }

    @Test func hex() {
        #expect(Data([0, 15, 255]).hex == "000fff")
        #expect(Data(hex: "000fff") == Data([0, 15, 255]))
        #expect(Data(hex: "0") == nil)
        #expect(Data(hex: "zz") == nil)
    }
}
