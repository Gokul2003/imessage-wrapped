"""Resolve phone numbers/emails to contact names."""
import json
import re
from pathlib import Path
from config import DATA_DIR, CONTACT_OVERRIDES_PATH


def normalize_phone(phone: str) -> str:
    """Normalize phone number to digits only."""
    digits = re.sub(r'\D', '', phone)
    if len(digits) == 11 and digits.startswith('1'):
        digits = digits[1:]
    return digits


def _card_name(contact):
    """Display name for a CNContact: given + family, else nickname, else organization."""
    name = f"{contact.givenName() or ''} {contact.familyName() or ''}".strip()
    if not name:
        try:
            name = (contact.nickname() or '').strip()
        except Exception:
            name = ''
    if not name:
        try:
            name = (contact.organizationName() or '').strip()
        except Exception:
            name = ''
    return name


def get_contacts_from_macos(return_card_ids=False):
    """Attempt to get contacts from macOS Contacts app.

    Returns {handle_key: name}. With return_card_ids=True returns (contacts_map, card_ids) where
    card_ids maps the same keys to the CNContact identifier, so callers can tell when two
    different cards share one display name.
    """
    card_ids = {}
    try:
        import Contacts

        store = Contacts.CNContactStore.alloc().init()

        keys = [
            Contacts.CNContactIdentifierKey,
            Contacts.CNContactGivenNameKey,
            Contacts.CNContactFamilyNameKey,
            Contacts.CNContactNicknameKey,
            Contacts.CNContactOrganizationNameKey,
            Contacts.CNContactPhoneNumbersKey,
            Contacts.CNContactEmailAddressesKey,
        ]

        request = Contacts.CNContactFetchRequest.alloc().initWithKeysToFetch_(keys)

        contacts_map = {}

        def enumerate_handler(contact, stop):
            name = _card_name(contact)
            if not name:
                return
            card_id = str(contact.identifier())

            for phone in contact.phoneNumbers():
                number = phone.value().stringValue()
                normalized = normalize_phone(number)
                if normalized:
                    for key in (normalized, f"+1{normalized}"):
                        contacts_map[key] = name
                        card_ids[key] = card_id

            for email in contact.emailAddresses():
                email_str = str(email.value()).strip().lower()
                contacts_map[email_str] = name
                card_ids[email_str] = card_id

        store.enumerateContactsWithFetchRequest_error_usingBlock_(
            request, None, enumerate_handler
        )

        print(f"Loaded {len(contacts_map)} contact mappings from macOS Contacts")
        return (contacts_map, card_ids) if return_card_ids else contacts_map

    except Exception as e:
        print(f"Could not access macOS Contacts: {e}")
        return ({}, {}) if return_card_ids else {}


def get_me_card_handles():
    """Phone numbers / emails on the Contacts 'Me' card (normalized). Empty set if unavailable."""
    try:
        import Contacts
        store = Contacts.CNContactStore.alloc().init()
        keys = [Contacts.CNContactPhoneNumbersKey, Contacts.CNContactEmailAddressesKey]
        me, _err = store.unifiedMeContactWithKeysToFetch_error_(keys, None)
        if me is None:
            return set()
        handles = set()
        for phone in me.phoneNumbers():
            n = normalize_phone(phone.value().stringValue())
            if n:
                handles.add(n)
        for email in me.emailAddresses():
            handles.add(str(email.value()).strip().lower())
        return handles
    except Exception as e:
        print(f"Could not read the Contacts 'Me' card: {e}")
        return set()


def resolve_contact_key(contact_id: str, contacts_map: dict):
    """Return the contacts_map key that matches contact_id, or None."""
    if not contact_id:
        return None
    if contact_id in contacts_map:
        return contact_id
    normalized = normalize_phone(contact_id)
    if normalized and normalized in contacts_map:
        return normalized
    lower = contact_id.strip().lower()
    if lower in contacts_map:
        return lower
    return None


def resolve_contact_id(contact_id: str, contacts_map: dict) -> str:
    """Resolve a contact_id to a name."""
    if not contact_id:
        return "Unknown"
    key = resolve_contact_key(contact_id, contacts_map)
    return contacts_map[key] if key is not None else contact_id


def load_contact_overrides(path=CONTACT_OVERRIDES_PATH) -> dict:
    """Load the optional manual overrides file ({handle_or_name: display_name})."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        with open(path) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        overrides = {str(k): str(v).strip() for k, v in data.items() if str(v).strip()}
        print(f"Loaded {len(overrides)} contact overrides from {path}")
        return overrides
    except Exception as e:
        print(f"Ignoring contact overrides file {path}: {e}")
        return {}


def _override_lookup(overrides: dict) -> dict:
    """Index overrides by raw key, normalized phone and lowercase email."""
    idx = {}
    for k, v in overrides.items():
        idx[k] = v
        idx[k.strip().lower()] = v
        if '@' not in k:
            n = normalize_phone(k)
            if len(n) >= 5:
                idx[n] = v
    return idx


def create_contact_mappings(df, contacts_map: dict, overrides: dict = None) -> dict:
    """Create final contact mappings for all contacts in dataframe.

    Overrides win over Contacts: a handle key sets the name for that handle; a key equal to a
    resolved display name renames every handle that resolved to it.
    """
    unique_contacts = df['contact_id'].unique()
    idx = _override_lookup(overrides or {})

    mappings = {}
    unresolved = []
    n_overridden = 0

    for contact_id in unique_contacts:
        cid = str(contact_id)
        resolved = resolve_contact_id(cid, contacts_map)
        override = None
        if idx:
            override = (idx.get(cid) or idx.get(cid.strip().lower())
                        or (idx.get(normalize_phone(cid)) if '@' not in cid and normalize_phone(cid) else None)
                        or idx.get(resolved))
        if override:
            resolved = override
            n_overridden += 1
        mappings[cid] = resolved
        if resolved == cid:
            unresolved.append(contact_id)

    print(f"Resolved {len(mappings) - len(unresolved)}/{len(mappings)} contacts"
          + (f" ({n_overridden} via overrides)" if n_overridden else ""))

    if unresolved:
        print(f"Unresolved contacts: {len(unresolved)}")

    return mappings


def save_contact_mappings(mappings: dict):
    """Save contact mappings to JSON."""
    output_path = DATA_DIR / "contacts.json"
    with open(output_path, 'w') as f:
        json.dump(mappings, f, indent=2)
    print(f"Saved contact mappings to {output_path}")


def load_contact_mappings() -> dict:
    """Load contact mappings from JSON."""
    path = DATA_DIR / "contacts.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return {}


def prompt_for_unresolved(df, mappings: dict, top_n: int = 30, two_way_only: bool = False):
    """Identify top unresolved contacts for manual mapping.

    two_way_only: only handles with at least one message in each direction (real people rather
    than notification senders).
    """
    if two_way_only:
        g = df.groupby('contact_id')['is_from_me'].agg(['size', 'min', 'max'])
        g = g[(g['min'] == 0) & (g['max'] == 1)]
        contact_counts = g['size'].sort_values(ascending=False)
    else:
        contact_counts = df.groupby('contact_id').size().sort_values(ascending=False)

    unresolved_top = []
    for contact_id, count in contact_counts.items():
        contact_str = str(contact_id)
        if mappings.get(contact_str) == contact_str:
            unresolved_top.append((contact_str, int(count)))
            if len(unresolved_top) >= top_n:
                break

    return unresolved_top


if __name__ == "__main__":
    contacts_map = get_contacts_from_macos()
    from extract import extract_messages
    df = extract_messages()
    mappings = create_contact_mappings(df, contacts_map, load_contact_overrides())
    save_contact_mappings(mappings)
    unresolved = prompt_for_unresolved(df, mappings, two_way_only=True)
    if unresolved:
        print("\nTop unresolved two-way contacts:")
        for contact_id, count in unresolved[:10]:
            print(f"  {contact_id}: {count:,} messages")
