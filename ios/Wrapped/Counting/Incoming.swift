import Foundation

/// One message as it comes in, whatever way it came. What the source does not say is nil, and `Sorter` works it out.
/// Tapbacks, stickers and texts that were not sent yet are no messages: they are left out before this.
struct Incoming: Sendable, Equatable {
    /// Milliseconds since 1970.
    var at: Int64
    var text: String
    /// The name the phone shows for who sent it. nil for somebody who is not in Contacts.
    var sender: String?
    var isFromMe: Bool?
    /// What the phone calls the chat: a person, a number, or a group.
    var chat: String
    /// Tells two groups with the same name apart.
    var chatKey: String?
    var isGroup: Bool?
    /// The others in a group, nil for somebody who is not in Contacts.
    var members: [String?]?
    /// "iMessage", "SMS" and so on.
    var service: String?
}

/// A part of the history that was read completely, for example one day. A part that was cut off is read again instead.
struct Stretch: Sendable {
    /// From (included) to (not included), in milliseconds since 1970.
    var span: Range<Int64>
    /// In the order of the source.
    var messages: [Incoming]
}
