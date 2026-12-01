"""GTM-254 (signed by Albert, 30-11 15:53): a visible line that links the program's repository on GitHub.

Text: the catalog key `common.github`, with `common.github.link` («on GitHub», «en GitHub», «a GitHub») as the linked
words. No icon, no button, no star count: each page shows it in the style its secondary text already has.

Where it goes:
- under the results table of the Control Baseline page and of each family page, and at the end of each result page
  (observatory/build.py, through html());
- under the download buttons of the homes (both download blocks; in the first, the short line `common.github.short`,
  GTM-255) and of the macOS and Linux pages. Those pages are
  hand-written: apply_hand() adds the line once, and the build runs it, so it cannot be left out.

The program's own report is not touched: it never links outside (TestNoExternalInHTML in qtorb/rosmarops).
"""

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
I18N = ROOT / "observatory" / "i18n"
REPO = "https://github.com/qtorb/rosmarops"
MARK = "data-gh-line"

# Hand-written pages: the class of the download block, and the class of the secondary text the line takes there.
HAND = {
    "index.html": ("get", "gh"), "es/index.html": ("get", "gh"), "ca/index.html": ("get", "gh"),
    "macos/index.html": ("dl", "meta"), "es/macos/index.html": ("dl", "meta"), "ca/macos/index.html": ("dl", "meta"),
    "linux/index.html": ("dl", "meta"), "es/linux/index.html": ("dl", "meta"), "ca/linux/index.html": ("dl", "meta"),
}


def texts(lang, key="common.github"):
    c = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    return c[key], c["common.github.link"]


def html_line(lang, cls, key="common.github"):
    """The line as a paragraph of class cls, with the linked words linked to the repository. key is the catalog text:
    the full line, or (GTM-255) `common.github.short` where the block already says the program is open source."""
    text, link = texts(lang, key)
    if text.count(link) != 1:
        raise ValueError(f"{key} ({lang}) must contain common.github.link once")
    t, l = html.escape(text, quote=True), html.escape(link, quote=True)
    return f'<p class="{cls}" {MARK}>' + t.replace(l, f'<a href="{REPO}" rel="noopener">{l}</a>') + "</p>"


def lang_of(page):
    m = re.search(r'<html lang="([a-z]{2})"', page)
    return m.group(1) if m else None


def add_to_hand_page(page, block, cls):
    """The page with the line after each download block (inside the homes' «.get», as its last paragraph; right after
    the macOS and Linux «.dl» and the star card that follows it). Lines already there are rebuilt, so a text change
    reaches them."""
    lang = lang_of(page)
    line = html_line(lang, cls)
    # GTM-255 (advisor, 30-11 16:35): the homes' first block already says «It's open source…» (its trustline), so
    # there the line is the short one, without «RosmarOps is open source».
    short = html_line(lang, cls, "common.github.short")
    page = re.sub(r'\n?<p class="[a-z]+" ' + MARK + r">.*?</p>", "", page)
    if block == "get":
        # each «.get» block is its buttons row («.dlrow», with no paragraph inside) and then paragraphs: the first
        # «</p></div>» after the block's start closes its last paragraph and the block itself
        # GTM-261 (signed by Albert, 01-12): the hero no longer carries the line; only the download band does. The
        # hero's block is the one with the system-dependent main button (data-os-btn).
        out, pos, n = [], 0, 0
        for m in re.finditer(r'<div class="get" data-star-block>', page):
            close = page.index("</p></div>", m.end()) + len("</p>")
            if "data-os-btn" in page[m.end():close]:
                continue
            out.append(page[pos:close] + "\n" + (short if (n == 0 and "data-os-btn" not in page) else line))
            n += 1
            pos = close
        return "".join(out) + page[pos:]
    m = re.search(r'<div class="dl" data-star-block>.*?</div>(<div class="star-card".*?</a></div>)?', page, re.S)
    return page[:m.end()] + "\n" + line + page[m.end():]


def apply_hand(site=SITE):
    """Adds (or refreshes) the line on the hand-written pages. Returns the pages it changed."""
    changed = []
    for rel, (block, cls) in HAND.items():
        f = Path(site) / rel
        if not f.exists():
            continue
        s = f.read_text(encoding="utf-8")
        new = add_to_hand_page(s, block, cls)
        if new != s:
            f.write_text(new, encoding="utf-8")
            changed.append(rel)
    return changed


if __name__ == "__main__":
    for p in apply_hand():
        print("line added:", p)
    sys.exit(0)
