"""Stands in for pyobjc's Contacts module. FAKEMAC_CONTACTS=denied|empty|broken."""
import os

CNEntityTypeContacts = 0
_HOW = os.environ.get("FAKEMAC_CONTACTS", "denied")


def __getattr__(name):
    if name.startswith("CNContact") and name.endswith("Key"):
        return name
    raise AttributeError(name)


class CNContactStore:
    @classmethod
    def authorizationStatusForEntityType_(cls, _kind):
        return {"denied": 2, "not_asked": 0}.get(_HOW, 3)

    @classmethod
    def alloc(cls):
        return cls()

    def init(self):
        return self

    def enumerateContactsWithFetchRequest_error_usingBlock_(self, _request, _error, _block):
        if _HOW == "denied":
            return (False, "Access Denied")
        if _HOW == "broken":
            raise RuntimeError("CNErrorCodeAuthorizationDenied")
        return (True, None)

    def unifiedMeContactWithKeysToFetch_error_(self, _keys, _error):
        return (None, "not found")

    def requestAccessForEntityType_completionHandler_(self, _kind, handler):
        raise AssertionError("asking for access from a script can make macOS end the process")


class CNContactFetchRequest:
    @classmethod
    def alloc(cls):
        return cls()

    def initWithKeysToFetch_(self, _keys):
        return self
