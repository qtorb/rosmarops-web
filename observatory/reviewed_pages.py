"""GTM-303 (signed by Albert on 21-12): «reviewed by RosmarOps» pages, today only Masover's.

/reviewed/masover/, /es/revisado/masover/ and /ca/revisat/masover/. Texts in observatory/i18n/reviewed.json; the review
in observatory/data/reviews/masover.json (fingerprint, reviewed_on, expires_on, withdrawn_on, review_doc). The status
line is computed on every build from those dates, so the daily build (daily-build.yml) changes it on its own:
«valid until» while the day is on or before expires_on, «expired on» once it has passed, «withdrawn on» as soon as
withdrawn_on is set. Nothing reads masover.tech. Same shell and text style as the topic pages.
"""

import datetime
import html
import json
import re
from pathlib import Path

import sandbox_section
import topic_pages

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
TEXTS = ROOT / "observatory" / "i18n" / "reviewed.json"
DATA = ROOT / "observatory" / "data" / "reviews"
BASE = "https://rosmarops.com"
LANGS = ("en", "es", "ca")
# The words these pages never say (ROS-54, point 1.4; GTM-303), in the three languages and their forms.
FORBIDDEN = re.compile(r"(certific\w*|certifi\w*|segur\w*|secur\w*|\bsafe\w*|garanti\w*|garant\w*|guarant\w*|verific\w*|verifi\w*)", re.I)
MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
    "ca": ["gener", "febrer", "març", "abril", "maig", "juny", "juliol", "agost", "setembre", "octubre", "novembre", "desembre"],
}
CSS = """.doc .rv-status{font-weight:700}
.doc .rv-fp{font-size:15px;overflow-wrap:anywhere}
.doc details{border:1px solid var(--line);border-radius:12px;padding:12px 16px}
.doc summary{cursor:pointer;font-weight:600}
.doc details ul{margin-top:10px}
.doc .rv-action{border-top:1px solid var(--line);padding-top:20px;font-weight:600}"""


def esc(s):
    return html.escape(s, quote=True)


def fmt_date(iso, lang):
    """20 December 2026 · 20 de diciembre de 2026 · 20 de desembre de 2026 (CA: «d'» before abril, agost, octubre)."""
    y, m, d = (int(x) for x in iso.split("-"))
    month = MONTHS[lang][m - 1]
    if lang == "en":
        return f"{d} {month} {y}"
    if lang == "ca" and month[0] in "ao":
        return f"{d} d'{month} de {y}"
    return f"{d} de {month} de {y}"


def status(review, day):
    """(kind, date): withdrawn as soon as withdrawn_on is set (and has come); otherwise expired once expires_on has
    passed; otherwise valid until expires_on."""
    w = review.get("withdrawn_on")
    if w and w <= day:
        return "withdrawn", w
    if day > review["expires_on"]:
        return "expired", review["expires_on"]
    return "valid", review["expires_on"]


def load_texts(path=TEXTS):
    return {k: v for k, v in json.loads(Path(path).read_text(encoding="utf-8")).items() if not k.startswith("$")}


def load_review(rid, folder=DATA):
    r = json.loads((Path(folder) / f"{rid}.json").read_text(encoding="utf-8"))
    for k in ("reviewed_on", "expires_on"):
        datetime.date.fromisoformat(r[k])
    if not re.fullmatch(r"[0-9a-f]{64}", r["fingerprint"]):
        raise SystemExit(f"reviews/{rid}.json: the fingerprint is not 64 hex characters")
    if r.get("withdrawn_on"):
        datetime.date.fromisoformat(r["withdrawn_on"])
    return r


def body(lang, t, review, day):
    D = lambda iso: fmt_date(iso, lang)
    kind, when = status(review, day)
    fill = lambda s: s.format(reviewed=D(review["reviewed_on"]), expires=D(review["expires_on"]))
    checked = "".join(f"<li>{esc(x)}</li>" for x in t["checked"])
    return "\n".join([
        '<article class="doc">',
        f'<h1>{esc(t["title"])}</h1>',
        f'<p class="tp-first">{esc(t["owner"])}</p>',
        f'<p>{esc(t["what_is"])}</p>',
        f'<p><strong>{esc(t["reviewed_h"])}</strong> {esc(t["reviewed"])}</p>',
        f'<p><strong>{esc(t["not_reviewed_h"])}</strong> {esc(t["not_reviewed"])}</p>',
        f'<p><strong>{esc(t["version_h"])}</strong> {esc(fill(t["version"]))}</p>',
        f'<p class="rv-fp"><code>{esc(review["fingerprint"])}</code></p>',
        f'<p><strong>{esc(t["applies_h"])}</strong> {esc(fill(t["applies"]))}</p>',
        f'<p class="rv-status" data-status="{kind}">{esc(t["status." + kind].format(date=D(when)))}</p>',
        f'<p><strong>{esc(t["result_h"])}</strong> {esc(fill(t["result"]))}</p>',
        f'<details><summary>{esc(t["checked_summary"])}</summary><ul>{checked}</ul></details>',
        f'<p class="rv-action"><a href="{t["home"]}">{esc(t["action"])}</a></p>',
        "</article>",
    ])


def page_html(lang, rid, texts, review, day):
    t = texts[rid][lang]
    paths = {l: texts[rid][l]["path"] for l in LANGS}
    style, header, footer, scripts = sandbox_section.shell_parts(lang)
    header = header.replace(' aria-current="page"', "")
    url = BASE + paths[lang]
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{BASE}{p}">\n' for l, p in paths.items())
    alts += f'<link rel="alternate" hreflang="x-default" href="{BASE}{paths["en"]}">\n'
    desc = t["owner"] + " " + t["what_is"]
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(t["title"])} · RosmarOps</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
{alts}<meta property="og:type" content="article">
<meta property="og:site_name" content="RosmarOps">
<meta property="og:title" content="{esc(t["title"])} · RosmarOps">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}/assets/brand/rosmarops-social.png">
<meta name="twitter:card" content="summary_large_image">
{style.strip()}
<style>
{topic_pages.DOC_CSS}
{CSS}
</style>
</head>
<body>
{topic_pages.switch_langs(header, lang, paths)}

<main><div class="wrap">
{body(lang, t, review, day)}
</div></main>

{topic_pages.switch_langs(footer, lang, paths)}
{scripts}
</body>
</html>
"""


def check(texts):
    """Stops the build if a text is missing or says a word these pages never say."""
    for rid, by_lang in texts.items():
        for lang in LANGS:
            t = by_lang[lang]
            blob = " ".join(v if isinstance(v, str) else " ".join(v) for k, v in t.items() if k not in ("path", "home"))
            m = FORBIDDEN.search(blob)
            if m:
                raise SystemExit(f"reviewed/{rid}/{lang}: forbidden word «{m.group(0)}»")


def pages(day, texts=None, folder=DATA):
    texts = load_texts() if texts is None else texts
    check(texts)
    out = {}
    for rid in texts:
        review = load_review(rid, folder)
        for lang in LANGS:
            out[texts[rid][lang]["path"]] = page_html(lang, rid, texts, review, day)
    return out


def sitemap_urls(texts=None):
    """(path, {lang: path}, lastmod) for sitemap-pages.xml, with hreflang between the three languages (Albert, 21-12:
    the three pages are indexable)."""
    texts = load_texts() if texts is None else texts
    out = []
    for rid, by_lang in texts.items():
        group = {l: by_lang[l]["path"] for l in LANGS}
        last = load_review(rid)["reviewed_on"]
        out += [(group[l], group, last) for l in LANGS]
    return out


def llms_lines(texts=None):
    """One line per review for llms.txt, with the English URL; the text is the page's own title and first line."""
    texts = load_texts() if texts is None else texts
    return [f"- [{t['en']['title']}]({BASE}{t['en']['path']}): {t['en']['owner']}" for t in texts.values()]


def build(site=SITE, day=None):
    day = day or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    for path, text in pages(day).items():
        f = Path(site) / path.strip("/") / "index.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
