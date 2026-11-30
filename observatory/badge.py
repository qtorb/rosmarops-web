"""GTM-259 (points signed by Albert, 30-11 21:41; vigil docs/research/2026-11-30-kit-fabricantes-verificado.md §2): the
Control Baseline badge, an SVG the build writes every day from the data, so it never says something that is no longer
true. Two parts, like the badges in GitHub READMEs: «RosmarOps» on the left; on the right «Verified · 14 Dec 2026» on
the brand blue while the result is Verified, or «Not verified · see result» in grey otherwise.

Text widths come from the table below, the advance width in pixels of each printable ASCII character (and «·») in
Verdana at 11 px, so the badge is measured without a font on the build machine and without any dependency. The table
is copied from data/verdana-11px-normal.json of the npm package anafanafo 2.0.0 (MIT licence, Copyright (c) 2018
Metabolize LLC), the measurements shields.io uses for its badges.
"""

import math

HEIGHT = 20
RADIUS = 3
FONT = "Verdana,'DejaVu Sans',sans-serif"
SIZE = 11
PAD = 6  # on each side of each text
WHITE = "#FFFFFF"
LEFT_BG = "#1B1A18"
VERIFIED_BG = "#2346B8"
NOT_VERIFIED_BG = "#66635D"
LEFT = "RosmarOps"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

VERDANA_11 = {
    ' ': 3.87, '!': 4.33, '"': 5.05, '#': 9, '$': 6.99, '%': 11.84, '&': 7.99, "'": 2.95, '(': 5, ')': 5, '*': 6.99,
    '+': 9, ',': 4, '-': 5, '.': 4, '/': 5, '0': 6.99, '1': 6.99, '2': 6.99, '3': 6.99, '4': 6.99, '5': 6.99,
    '6': 6.99, '7': 6.99, '8': 6.99, '9': 6.99, ':': 5, ';': 5, '<': 9, '=': 9, '>': 9, '?': 6, '@': 11, 'A': 7.52,
    'B': 7.54, 'C': 7.68, 'D': 8.48, 'E': 6.96, 'F': 6.32, 'G': 8.53, 'H': 8.27, 'I': 4.63, 'J': 5, 'K': 7.62,
    'L': 6.12, 'M': 9.27, 'N': 8.23, 'O': 8.66, 'P': 6.63, 'Q': 8.66, 'R': 7.65, 'S': 7.52, 'T': 6.78, 'U': 8.05,
    'V': 7.52, 'W': 10.88, 'X': 7.54, 'Y': 6.77, 'Z': 7.54, '[': 5, '\\': 5, ']': 5, '^': 9, '_': 6.99, '`': 6.99,
    'a': 6.61, 'b': 6.85, 'c': 5.73, 'd': 6.85, 'e': 6.55, 'f': 3.87, 'g': 6.85, 'h': 6.96, 'i': 3.02, 'j': 3.79,
    'k': 6.51, 'l': 3.02, 'm': 10.7, 'n': 6.96, 'o': 6.68, 'p': 6.85, 'q': 6.85, 'r': 4.69, 's': 5.73, 't': 4.33,
    'u': 6.96, 'v': 6.51, 'w': 9, 'x': 6.51, 'y': 6.51, 'z': 5.78, '{': 6.98, '|': 5, '}': 6.98, '~': 9, '·': 4,
}


def text_width(s):
    """The width in pixels of s in Verdana 11 px. A character outside the table counts as the widest one («W»)."""
    return sum(VERDANA_11.get(c, VERDANA_11["W"]) for c in s)


def date(iso):
    """«2026-12-14» → «14 Dec 2026»."""
    y, m, d = iso.split("-")
    return f"{int(d)} {MONTHS[int(m) - 1]} {y}"


def texts(verified_on=None):
    """(right text, title) for a Verified result measured on verified_on (YYYY-MM-DD), or for one that is not."""
    if verified_on:
        d = date(verified_on)
        return f"Verified · {d}", f"RosmarOps Control Baseline: Verified on {d}"
    return "Not verified · see result", "RosmarOps Control Baseline: not verified"


def _xml(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("·", "&#183;")


def svg(verified_on=None):
    """The badge. verified_on: measured_at of a Verified result, or None."""
    right, title = texts(verified_on)
    lw = math.ceil(text_width(LEFT)) + 2 * PAD
    rw = math.ceil(text_width(right)) + 2 * PAD
    w = lw + rw
    bg = VERIFIED_BG if verified_on else NOT_VERIFIED_BG
    # The namespace is the SVG identifier a browser needs to draw a standalone file; nothing is fetched from it.
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{HEIGHT}" viewBox="0 0 {w} {HEIGHT}" role="img" '
        f'aria-label="{_xml(title)}">'
        f"<title>{_xml(title)}</title>"
        f'<clipPath id="r"><rect width="{w}" height="{HEIGHT}" rx="{RADIUS}"/></clipPath>'
        f'<g clip-path="url(#r)"><rect width="{lw}" height="{HEIGHT}" fill="{LEFT_BG}"/>'
        f'<rect x="{lw}" width="{rw}" height="{HEIGHT}" fill="{bg}"/></g>'
        f'<g fill="{WHITE}" text-anchor="middle" font-family="{FONT}" font-size="{SIZE}">'
        f'<text x="{lw / 2:g}" y="14">{_xml(LEFT)}</text>'
        f'<text x="{lw + rw / 2:g}" y="14">{_xml(right)}</text></g>'
        "</svg>\n"
    )
