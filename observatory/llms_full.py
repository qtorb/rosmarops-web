"""GTM-238 §2 (signed by Albert with block 235): /llms-full.txt, the main pages of rosmarops.com in one file, in English.

Built at the end of observatory/build.py from the pages already built in site/, with no new text but the header (vigil
docs/research/2026-11-28-geo-arreglos-web.md §2). One section per page, in the order of the specification: home,
methodology, FAQ, agent map, Control Baseline, the two family pages, each published result, the three question pages
(MCP servers, Claude Code subagents, orchestrators), Academy and the two lessons. Each section is «## <the page's h1>»,
«Source: <address>», «Updated: <date>» when the page has a date (its dateModified, else its article:modified_time), and
the page's main text without header, menu, footer or scripts. A page that is not in site/ is left out, so a result
waiting for its publish_after (which has no page) never enters.

Also here (GTM-238 §3): softwareVersion of the homes' SoftwareApplication, from the version the release workflow copies
into observatory/data/map/ (rosmarops_version), and the two sameAs addresses of the specification.
"""

import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
BASE = "https://rosmarops.com"
OUT = "llms-full.txt"
HEADER = ("# RosmarOps: full text\n\n"
          "> The main pages of rosmarops.com in one file, in English. Each section gives its source address and, when the "
          "page has one, its date.\n")

HOMES = ("index.html", "es/index.html", "ca/index.html")
SAME_AS = ["https://apps.microsoft.com/detail/9P5WDLVWLN8R", "https://github.com/qtorb/homebrew-rosmarops"]
ORG_SAME_AS = ["https://www.youtube.com/@RosmarOps"]  # GTM-238, block 237: the channel's address, given by Albert


def paths(minimum_published=None):
    """The English addresses, in the order of §2. minimum_published: {id: [results]} of what is published today."""
    import minimum
    import topic_pages
    import course_pages
    import academy
    import map_page
    out = ["/", "/methodology/", "/faq/", map_page.MAP_PATH["en"], "/observatory/control-baseline/"]
    out += [f["path"]["en"] for f in minimum.families()]
    pub = minimum_published or {}
    names = {rid: rs[-1]["candidate"]["name"] for rid, rs in pub.items()}
    out += [f"/observatory/control-baseline/{rid}/" for rid in sorted(names, key=lambda r: (names[r].lower(), r))]
    pages = topic_pages.load()["pages"]
    out += [pages[p]["path"]["en"] for p in ("mcp", "subagents", "orchestrators")]
    data = academy.load()
    out.append(data["path"]["en"])
    lessons = course_pages.load_all()
    out += [lessons[n]["path"]["en"] for n in course_pages.LESSONS]
    return out


class _Text(HTMLParser):
    """The main text of a page: what is inside <main> (or <body> when there is none), without header, nav, footer,
    scripts, styles, forms and anything hidden. Blocks become lines; list items start with «- ». Inline elements that
    sit side by side with no text between them (buttons, links of the same row) become lines of their own (GTM-238 §8)."""

    SKIP = {"script", "style", "header", "nav", "footer", "noscript", "svg", "template", "button", "form", "aside"}
    BLOCK = {"p", "div", "section", "article", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "th", "td", "dt", "dd", "br", "ul", "ol",
             "table", "figure", "figcaption", "blockquote", "pre", "details", "summary", "main", "dl"}

    def __init__(self, has_main):
        super().__init__(convert_charrefs=True)
        self.inside = not has_main
        self.skip = 0
        self.lines, self.cur = [], []
        self.h1 = None
        self._in_h1 = False
        self._after_inline = False  # the last thing seen was the end of an inline element (whitespace aside)

    INLINE = {"a", "span", "strong", "em", "b", "i", "code", "small", "label", "time", "abbr", "mark", "sup", "sub"}
    EDGE = "\x00"  # an inline element's edge: becomes a space only between two letters or digits

    def _flush(self):
        line = "".join(self.cur)
        line = re.sub(r"(?<=\w)%s+(?=\w)" % self.EDGE, " ", line).replace(self.EDGE, "")
        line = re.sub(r"\s+", " ", line).strip()
        if line == "-":  # a list item whose content is in blocks of its own: the dash goes on its first line
            self._dash = True
        elif line:
            if getattr(self, "_dash", False) and not line.startswith(("- ", "#")):  # a heading keeps its own mark
                line = "- " + line
            self._dash = False
            self.lines.append(line)
        self.cur = []

    VOID = {"br", "img", "input", "meta", "link", "hr", "col", "source", "wbr", "area", "base", "embed", "track"}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "main":
            self.inside = True
        if not self.inside:
            return
        if self.skip:
            if tag not in self.VOID:
                self.skip += 1
            return
        if tag in self.SKIP or "hidden" in a or a.get("aria-hidden") == "true":
            if tag not in self.VOID:
                self.skip = 1
            return
        if tag in self.BLOCK:
            self._flush()
        elif tag in self.INLINE:
            if self._after_inline:
                self._flush()  # side by side with the element before it: a line of its own
            self.cur.append(self.EDGE)
        self._after_inline = False
        if tag == "li":
            self.cur.append("- ")
        if tag in ("h2", "h3"):
            self.cur.append("### " if tag == "h2" else "#### ")
        if tag == "h1":
            self._in_h1 = True
            self.h1_parts = []

    def handle_endtag(self, tag):
        if not self.inside:
            return
        if self.skip:
            self.skip -= 1
            return
        if tag == "h1" and self._in_h1:
            self._in_h1 = False
            self.h1 = re.sub(r"\s+", " ", "".join(self.h1_parts)).strip()
        if tag in self.BLOCK:
            self._flush()
            self._after_inline = False
        elif tag in self.INLINE:
            self.cur.append(self.EDGE)
            self._after_inline = True
        if tag == "main":
            self._flush()
            self.inside = False

    def handle_data(self, data):
        if self.inside and not self.skip:
            if data.strip():
                self._after_inline = False
            self.cur.append(data)
            if self._in_h1:
                self.h1_parts.append(data)

    def handle_entityref(self, name):  # convert_charrefs handles these; kept for old parsers
        self.handle_data(html.unescape("&%s;" % name))


def page_text(s):
    """(h1, main text) of a built page."""
    body = s[s.find("<body"):] if "<body" in s else s
    p = _Text(has_main="<main" in body)
    p.feed(body)
    p.close()
    p._flush()
    lines = list(p.lines)
    if p.h1 and p.h1 in lines:
        lines.remove(p.h1)  # the h1 is the section's title
    return p.h1, "\n".join(lines)


def page_date(s):
    """The page's date: dateModified of its JSON-LD, else its article:modified_time; None if it has neither."""
    for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
        try:
            d = json.loads(m.replace("<\\/", "</"))
        except ValueError:
            continue
        nodes = d.get("@graph", [d]) if isinstance(d, dict) else d
        for n in nodes:
            if isinstance(n, dict) and n.get("dateModified"):
                return str(n["dateModified"])[:10]
    m = re.search(r'<meta property="article:modified_time" content="([^"]+)"', s)
    return m.group(1)[:10] if m else None


def build(site=SITE, minimum_published=None):
    """Writes site/llms-full.txt. Returns its text."""
    parts = [HEADER]
    for p in paths(minimum_published):
        f = Path(site) / p.strip("/") / "index.html" if p != "/" else Path(site) / "index.html"
        if not f.exists():
            continue
        s = f.read_text(encoding="utf-8")
        h1, text = page_text(s)
        sec = [f"## {h1 or p}", f"Source: {BASE}{p}"]
        d = page_date(s)
        if d:
            sec.append(f"Updated: {d}")
        parts.append("\n".join(sec) + "\n\n" + text + "\n")
    out = "\n".join(parts)
    target = Path(site) / OUT
    if not target.exists() or target.read_text(encoding="utf-8") != out:
        target.write_text(out, encoding="utf-8")
    return out


def software_version():
    """The latest published version of the program, as the release workflow copies it into observatory/data/map/."""
    import map_page
    return map_page.load()[0]["rosmarops_version"].lstrip("v")


def fix_homes(site=SITE, version=None):
    """softwareVersion and the two sameAs of the SoftwareApplication in the homes' JSON-LD (GTM-238 §3), and the YouTube
    channel in the Organization's sameAs (block 237). Idempotent."""
    version = version or software_version()
    for rel in HOMES:
        f = Path(site) / rel
        s = f.read_text(encoding="utf-8")

        def fix(m):
            d = json.loads(m.group(1))
            for n in d.get("@graph", []):
                if n.get("@type") == "Organization":
                    same = list(n.get("sameAs", []))
                    n["sameAs"] = same + [u for u in ORG_SAME_AS if u not in same]
                if n.get("@type") == "SoftwareApplication":
                    out = {}
                    for k, v in n.items():
                        out[k] = v
                        if k == "operatingSystem":
                            out["softwareVersion"] = version
                    out["softwareVersion"] = version
                    same = list(out.get("sameAs", []))
                    out["sameAs"] = same + [u for u in SAME_AS if u not in same]
                    n.clear()
                    n.update(out)
            return '<script type="application/ld+json">' + json.dumps(d, ensure_ascii=False) + "</script>"
        new = re.sub(r'<script type="application/ld\+json">(.*?)</script>', fix, s, count=1, flags=re.S)
        if new != s:
            f.write_text(new, encoding="utf-8")
