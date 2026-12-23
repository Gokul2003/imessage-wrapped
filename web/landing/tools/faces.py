"""Drawn portraits of the invented people in the demo, as small SVG data URIs. Nobody real, no image files."""
import base64

INK = "#0E0E10"


def _uri(body, bg):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="400" viewBox="0 0 100 100">'
           f'<rect width="100" height="100" fill="{bg}"/>{body}</svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def _bust(skin, top, shade):
    return (f'<path d="M8 104c1-20 16-28 42-28s41 8 42 28z" fill="{top}"/>'
            f'<path d="M40 60h20v18a10 9 0 0 1-20 0z" fill="{shade}"/>')


def _eyes(y=45, dx=9.5, r=2.3):
    return f'<circle cx="{50 - dx}" cy="{y}" r="{r}" fill="{INK}"/><circle cx="{50 + dx}" cy="{y}" r="{r}" fill="{INK}"/>'


def _smile(y=56, w=8, open_=False):
    if open_:
        return f'<path d="M{50 - w} {y - 1}h{2 * w}a{w} {w} 0 0 1-{2 * w} 0z" fill="{INK}"/><path d="M{50 - w + 3} {y - 1}h{2 * w - 6}v2.4h-{2 * w - 6}z" fill="#fff"/>'
    return f'<path d="M{50 - w} {y}q{w} {w} {2 * w} 0" fill="none" stroke="{INK}" stroke-width="2.4" stroke-linecap="round"/>'


def theo():
    skin, shade = "#9A6240", "#7E4D31"
    return _uri(
        _bust(skin, "#FF5A3C", shade)
        + f'<circle cx="27.500" cy="47" r="5" fill="{shade}"/><circle cx="72.500" cy="47" r="5" fill="{shade}"/>'
        + f'<path d="M28 34h44v16a22 22 0 0 1-44 0z" fill="{skin}"/>'
        + f'<path d="M28 50c3 4 6 2 10 1 6-2 18-2 24 0 4 1 7 3 10-1a22 23 0 0 1-44 0z" fill="{INK}"/>'
        + f'<path d="M26 40V24c0-9 8-12 24-12s24 3 24 12v16l-4-7c-10 2-30 2-40 0z" fill="{INK}"/>'
        + _eyes(43) + '<path d="M42 57.500a8 6.500 0 0 0 16 0z" fill="#fff"/>', "#FFC21A")


def juno():
    skin, shade, hair = "#F2C7A5", "#DDA57E", "#D8431F"
    curls = "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{hair}"/>' for x, y, r in (
        (50, 20, 15), (33, 23, 13), (67, 23, 13), (22, 36, 12), (78, 36, 12), (18, 52, 12), (82, 52, 12), (22, 67, 11), (78, 67, 11)))
    fringe = "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{hair}"/>' for x, y, r in ((36, 29, 8), (47, 26, 8), (58, 26, 8), (66, 31, 7)))
    return _uri(
        curls + _bust(skin, "#D4FF3A", shade)
        + f'<ellipse cx="50" cy="46" rx="21" ry="23" fill="{skin}"/>' + fringe + _eyes(46)
        + f'<g fill="none" stroke="{INK}" stroke-width="2.400"><circle cx="40.500" cy="46" r="7.500"/><circle cx="59.500" cy="46" r="7.500"/><path d="M48 45q2-1.500 4 0"/></g>'
        + _smile(57, 7), "#6B2BFF")


def mom():
    skin, shade, hair = "#D79A6C", "#BC7E52", "#3A2418"
    return _uri(
        f'<path d="M25 40c0-16 50-16 50 0v30c0 6-50 6-50 0z" fill="{hair}"/>' + _bust(skin, "#FFF3E0", shade)
        + f'<ellipse cx="50" cy="47" rx="20" ry="22" fill="{skin}"/>'
        + f'<path d="M31 42h38l-2 9c-1 5-13 5-15-2h-4c-2 7-14 7-15 2z" fill="{INK}"/>'
        + _smile(58, 8, True)
        + '<circle cx="29" cy="58" r="3" fill="#FFC21A"/><circle cx="71" cy="58" r="3" fill="#FFC21A"/>'
        + '<path d="M31 34c0-26 38-26 38 0z" fill="#FFC21A"/><path d="M30.500 27h39l.5 6h-40z" fill="#FF5A3C"/>'
        + '<ellipse cx="50" cy="35" rx="40" ry="6.500" fill="#FFC21A"/>', "#00C2A8")


def kofi():
    """His picture is his dog."""
    return _uri(
        '<path d="M22 104c0-22 12-32 28-32s28 10 28 32z" fill="#FFF3E0"/>'
        '<path d="M29 78q21 12 42 0l1 7q-22 13-44 0z" fill="#2B4BFF"/><circle cx="50" cy="90" r="5" fill="#FFC21A"/>'
        '<path d="M26 40c0-16 10-24 24-24s24 8 24 24v14c0 14-10 24-24 24s-24-10-24-24z" fill="#FFF3E0"/>'
        '<path d="M50 16c14 0 24 8 24 24v6c-14 4-20-6-20-16 0-6-1-10-4-14z" fill="#8A4B2A"/>'
        '<path d="M31 21c-14-2-20 12-19 30 .5 8 11 8 13 0 1.500-6 4-10 7-13z" fill="#8A4B2A"/>'
        '<path d="M69 21c14-2 20 12 19 30-.5 8-11 8-13 0-1.500-6-4-10-7-13z" fill="#5E3019"/>'
        f'<circle cx="39" cy="44" r="3.200" fill="{INK}"/><circle cx="61" cy="44" r="3.200" fill="{INK}"/>'
        f'<path d="M43 54c0-5 14-5 14 0 0 4-4 6-7 6s-7-2-7-6z" fill="{INK}"/>'
        f'<path d="M50 60v4m0 0q-5 5-10 1m10-1q5 5 10 1" fill="none" stroke="{INK}" stroke-width="2.200" stroke-linecap="round"/>'
        '<path d="M45.500 67h9v5a4.500 4.500 0 0 1-9 0z" fill="#FF9BD2"/>', "#FF5A3C")


def wren():
    skin, shade = "#F6D3B3", "#E0B28B"
    return _uri(
        f'<path d="M22 44c0-40 56-40 56 0v44H22z" fill="{INK}"/>' + _bust(skin, "#FF9BD2", shade)
        + f'<ellipse cx="50" cy="47" rx="20.500" ry="22.500" fill="{skin}"/>'
        + f'<path d="M28 44c0-30 44-30 44 0l-4-3H32z" fill="{INK}"/>' + _eyes(48)
        + '<circle cx="36" cy="54" r="3.400" fill="#FF9BD2"/><circle cx="64" cy="54" r="3.400" fill="#FF9BD2"/>' + _smile(57, 5), "#2B4BFF")


def otis():
    skin, shade = "#C98B5E", "#AD7147"
    return _uri(
        _bust(skin, "#0B7A4B", shade)
        + f'<circle cx="28" cy="48" r="5" fill="{shade}"/><circle cx="72" cy="48" r="5" fill="{shade}"/>'
        + f'<ellipse cx="50" cy="47" rx="22" ry="23" fill="{skin}"/>' + _eyes(46)
        + f'<path d="M50 53c-3-3-9-2-12 3 4 2 9 2 12 0 3 2 8 2 12 0-3-5-9-6-12-3z" fill="{INK}"/>' + _smile(60, 5)
        + '<path d="M27 38c0-32 46-32 46 0z" fill="#2B4BFF"/><path d="M27 38c14-5 40-5 60-1 3 1 3 5-1 5-22-3-40-4-59-1z" fill="#1B2C7A"/>'
        + '<circle cx="50" cy="26" r="6" fill="#D4FF3A"/>', "#FF9BD2")


def soup():
    return _uri(
        '<g fill="none" stroke="#FFF3E0" stroke-width="5" stroke-linecap="round"><path d="M36 38q-6-7 0-13t0-13"/><path d="M52 38q-6-7 0-13t0-13"/><path d="M68 38q-6-7 0-13t0-13"/></g>'
        '<path d="M12 48h76c0 24-14 38-38 38S12 72 12 48z" fill="#FFF3E0"/><path d="M12 48h76c0 4-1 8-2 11H14c-1-3-2-7-2-11z" fill="#FF5A3C"/>'
        '<rect x="34" y="84" width="32" height="7" rx="3.500" fill="#FFF3E0"/><circle cx="32" cy="53" r="3" fill="#D4FF3A"/><circle cx="55" cy="54" r="3" fill="#D4FF3A"/><circle cx="72" cy="52" r="3" fill="#D4FF3A"/>', "#1B2C7A")


def ball():
    return _uri(
        '<g transform="rotate(-32 50 50)"><path d="M8 50c14-30 70-30 84 0-14 30-70 30-84 0z" fill="#8A4B2A"/>'
        '<path d="M22 36q6 14 0 28M78 36q-6 14 0 28" fill="none" stroke="#FFF3E0" stroke-width="4"/>'
        '<path d="M34 50h32M40 45v10m7-10v10m7-10v10m7-10v10" stroke="#FFF3E0" stroke-width="3" stroke-linecap="round"/></g>', "#00C2A8")
