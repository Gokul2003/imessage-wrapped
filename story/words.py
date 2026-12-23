"""Small pieces shared by the data and the cards: numbers with the right word after them, and avatars."""
import hashlib

from report import esc


def plural(n, one, many=None):
    """'message' for exactly one, 'messages' for anything else."""
    return one if round(n) == 1 else many or one + 's'


def count(n, one, many=None):
    """'1 message', '1,204 messages'."""
    return f'{int(round(n)):,} {plural(n, one, many)}'


def nb(html):
    """Keep 'one-on-one' in one piece: browsers break lines at its hyphens."""
    return html.replace('one-on-one', '<span style="white-space:nowrap">one-on-one</span>')


# ---------------------------------------------------------------- avatars
#
# (circle, letters): readable together, and none of them is close to a card background.
_AVATAR_COLOURS = (('#6CC9FF', '#0E0E10'), ('#C3A6FF', '#0E0E10'), ('#8FEBC0', '#0E0E10'), ('#FF9A3D', '#0E0E10'),
                   ('#0B7A4B', '#FFF3E0'), ('#8A1C6E', '#FFF3E0'), ('#1B2C7A', '#FFF3E0'), ('#C2185B', '#FFF3E0'))

# Set the size with `width` on the .av element (or --av on a parent); the letters scale with it.
AVATAR_CSS = """
.av{flex:none;display:inline-grid;grid-template:100%/100%;place-items:center;width:var(--av,14cqw);aspect-ratio:1;border-radius:50%;overflow:hidden;
  container-type:size;vertical-align:middle;background:var(--av-bg);color:var(--av-ink)}
.av img{display:block;width:100%;height:100%;object-fit:cover;object-position:50% 34%;-webkit-user-drag:none}
.av b{font-size:42cqw;font-weight:800;line-height:1;letter-spacing:-.03em;white-space:nowrap}
.av b.one{font-size:50cqw;letter-spacing:0}
"""


def avatar(S, name, cls='', photo=''):
    """A round picture of a person, or their initials on a colour that is always the same for that name.

    For a group, pass its own photo, also when that is None: avatar(S, g['name'], photo=g['photo']).
    Without it, a group that is called like a person would get that person's face.
    """
    name = str(name or '')
    cls = f'av {cls}'.strip()
    if photo == '':
        photo = (S.get('photos') or {}).get(name)
    if photo:       # sync: WebKit decodes large pictures late otherwise, and the frame is empty for a moment
        return f'<span class="{esc(cls)}"><img decoding="sync" src="{esc(photo)}" alt="{esc(name)}" draggable="false"></span>'
    letters = (S.get('initials') or {}).get(name)
    if not letters:
        from photos import initials
        letters = initials(name)
    pick = int(hashlib.md5(name.encode('utf-8')).hexdigest(), 16) % len(_AVATAR_COLOURS)
    bg, ink = _AVATAR_COLOURS[pick]
    one = '' if len(letters) == 2 and letters.isalnum() else ' class="one"'
    return (f'<span class="{esc(cls)}" role="img" aria-label="{esc(name)}" style="--av-bg:{bg};--av-ink:{ink}">'
            f'<b{one} aria-hidden="true">{esc(letters)}</b></span>')
