import Contacts
import Foundation

/// Names, numbers, emails and small pictures from Contacts, as the .vcf text the engine already reads.
enum People {
    private static let wanted = [CNContactGivenNameKey, CNContactFamilyNameKey, CNContactNicknameKey, CNContactOrganizationNameKey,
                                 CNContactPhoneNumbersKey, CNContactEmailAddressesKey, CNContactThumbnailImageDataKey] as [CNKeyDescriptor]

    /// Shows the normal macOS question the first time. nil when the answer is no: people then appear as unsaved.
    static func cards() async -> Data? {
        let store = CNContactStore()
        guard (try? await store.requestAccess(for: .contacts)) == true else { return nil }
        return await Task.detached {
            var out = Data()
            try? store.enumerateContacts(with: CNContactFetchRequest(keysToFetch: wanted)) { contact, _ in out.append(card(contact)) }
            return out.isEmpty ? nil : out
        }.value
    }

    static func card(_ c: CNContact) -> Data {
        func clean(_ s: String) -> String {
            s.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: ";", with: "\\;").replacingOccurrences(of: ",", with: "\\,")
                .components(separatedBy: .newlines).joined(separator: " ")
        }
        let phones = c.phoneNumbers.map(\.value.stringValue).filter { !$0.isEmpty }, emails = c.emailAddresses.map { $0.value as String }
        if phones.isEmpty && emails.isEmpty { return Data() }
        var lines = ["BEGIN:VCARD", "VERSION:3.0", "N:\(clean(c.familyName));\(clean(c.givenName));;;",
                     "FN:\(clean([c.givenName, c.familyName].filter { !$0.isEmpty }.joined(separator: " ")))"]
        if !c.nickname.isEmpty { lines.append("NICKNAME:" + clean(c.nickname)) }
        if !c.organizationName.isEmpty { lines.append("ORG:" + clean(c.organizationName)) }
        lines += phones.map { "TEL:" + clean($0) } + emails.map { "EMAIL:" + clean($0) }
        if let picture = c.thumbnailImageData ?? (c.isKeyAvailable(CNContactImageDataKey) ? c.imageData : nil) { lines.append("PHOTO;ENCODING=b:" + picture.base64EncodedString()) }
        return Data((lines + ["END:VCARD", ""]).joined(separator: "\r\n").utf8)
    }
}
