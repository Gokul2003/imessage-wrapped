"""Numbers with the right word after them, shared by the data and the cards."""


def plural(n, one, many=None):
    """'message' for exactly one, 'messages' for anything else."""
    return one if round(n) == 1 else many or one + 's'


def count(n, one, many=None):
    """'1 message', '1,204 messages'."""
    return f'{int(round(n)):,} {plural(n, one, many)}'


def nb(html):
    """Keep 'one-on-one' in one piece: browsers break lines at its hyphens."""
    return html.replace('one-on-one', '<span style="white-space:nowrap">one-on-one</span>')
