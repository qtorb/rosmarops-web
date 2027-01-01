#!/usr/bin/env python3
"""RosmarOps observatory: static page generator.

Reads observatory/data/agents/*.json (validated in CI against
observatory/schema/observatory.v1.schema.json) and the fixed-text catalogs
observatory/i18n/{en,es,ca}.json, and writes:

  site/observatory/              index (EN)
  site/es/observatorio/          index (ES)
  site/ca/observatori/           index (CA)
  site/<lang path>/<id>/         agent page, only if the agent has at least
                                 one entry in `changes` or `ratings`
  site/observatory/<id>.json     each agent file, unchanged
  site/observatory/data.json     all agents in one file

Every page carries noindex while this lives on the `observatory` branch
(NOINDEX below). Nothing here touches sitemaps or llms.txt.

Standard library only. Run from the repository root:  python3 observatory/build.py
"""

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

import github_line  # GTM-254: the visible line that links the program's repository on GitHub

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "observatory" / "data" / "agents"
I18N = ROOT / "observatory" / "i18n"
SITE = ROOT / "site"
BASE = "https://rosmarops.com"

# Index pages: indexable since GTM-11 (2026-10-28). Agent pages stay noindex until verified (see AGENT_PAGES_NOINDEX).
NOINDEX = False

LANGS = ["en", "es", "ca"]
INDEX_PATH = {"en": "/observatory/", "es": "/es/observatorio/", "ca": "/ca/observatori/"}
OG_LOCALE = {"en": "en_GB", "es": "es_ES", "ca": "ca_ES"}
LANG_NAME = {"en": "English", "es": "Español", "ca": "Català"}
JSON_BASE = "/observatory/"

# Daily synopsis (GTM-23): pages rendered by wp/mu-plugins/rosmarops-daily.php from these shells.
DAILY_PATH = {"en": "/observatory/daily/", "es": "/es/observatorio/diario/", "ca": "/ca/observatori/diari/"}
# GTM-223: the RosmarOps Control Baseline. Criterion page, one page per published result, and the data under one path.
MIN_PATH = {"en": "/observatory/control-baseline/", "es": "/es/observatorio/minimo-de-control/", "ca": "/ca/observatori/minim-de-control/"}
MIN_JSON = "/observatory/minimum/"
# GTM-259: the rules of «Verified», and the badges (English only: vendors' documentation is in English).
VERIFIED_PATH = {l: p + {"en": "verified/", "es": "verificado/", "ca": "verificat/"}[l] for l, p in MIN_PATH.items()}
BADGE_DIR = MIN_PATH["en"] + "badge/"
# GTM-277: the specification v1, English only, from vigil docs/research/2026-12-05-especificacion-v1-borrador.md
# («Texto (EN, fuente)», signed by Albert on 5-12 17:55), kept literal in observatory/data/minimum-spec/v1.en.md.
SPEC_PATH = MIN_PATH["en"] + "spec/v1/"
SPEC_SRC = ROOT / "observatory" / "data" / "minimum-spec" / "v1.en.md"
SPEC_TITLE = "Control Baseline · Specification v1 · RosmarOps"
SPEC_DESC = ("Seven yes-or-no criteria for products that put AI agents to work, how they are measured, the Verified rules "
             "and the result format. CC BY 4.0.")
SPEC_LINKS = [("https://rosmarops.com/observatory/minimum/minim-result.v3.schema.json",
               "https://rosmarops.com/observatory/minimum/minim-result.v3.schema.json"),
              ("github.com/qtorb/rosmarops-web", "https://github.com/qtorb/rosmarops-web/issues")]
MIN_CONTACT = "albert@rosmarops.com"  # GTM-223 point 9, as selectable text
MIN_DATA = ROOT / "observatory" / "data" / "minimum"
BUILD_DAY = None  # the day of the build (UTC), set in main(); results publish from vendor.publish_after on
DAILY_DIR = ROOT / "wp" / "daily"
# Cloud access review page (GTM-51), linked from the index (GTM-53).
CLOUD_PATH = {"en": "/cloud-access/", "es": "/es/acceso-en-la-nube/", "ca": "/ca/acces-al-nuvol/"}
DAILY_KEYS = ["common.date", "common.months", "site.observatory_brand",
              "daily.title", "daily.lead", "daily.empty", "daily.checked_h2", "daily.index_h1", "daily.rss_title", "daily.disclaimer",
              "daily.partial", "daily.partial_empty", "daily.none_checked",
              "index.today_checked", "index.today_incomplete", "index.today_source", "index.today_empty",
              "index.today_more", "index.today_held", "index.today_held_one",  # GTM-171
              # GTM-89: the security changes list, the «Latest security change» column and the agent histories, served live.
              "agent.change_meta", "agent.change_meta_noversion", "agent.before", "agent.after", "agent.source_official",
              "agent.source_rosmarops", "agent.verified", "agent.verified_writer_official_changelog",
              "agent.verified_writer_official_doc", "agent.corrected", "agent.history_empty", "index.no_change",
              "index.changes_empty", "index.last_check"] + [f"category.{c}" for c in (
                  "permissions", "approval_mode", "sandbox", "default_value", "config_path_or_format", "mcp", "hooks",
                  "instructions", "credentials", "telemetry", "data_destination", "agent_scope")] + [
              f"how.{h}" for h in ("official_doc", "official_changelog", "lab_observation")]


# ---------------------------------------------------------------- inputs

def load_catalogs():
    cats = {l: json.loads((I18N / f"{l}.json").read_text(encoding="utf-8")) for l in LANGS}
    keys = {l: set(k for k in c if not k.startswith("_")) for l, c in cats.items()}
    for l in LANGS[1:]:
        missing = keys["en"] - keys[l]
        extra = keys[l] - keys["en"]
        if missing or extra:
            sys.exit(f"catalog {l}.json differs from en.json: missing {sorted(missing)}, extra {sorted(extra)}")
    return cats


def is_observation(a):
    """Rule E2 of observatory/rules/engine.md (GTM-301): a file the engine wrote, not 14 days old yet. Missing
    agent.status means complete."""
    return a["agent"].get("status") == "observation"


def engine_state():
    """observatory/engine/state.json: when each file «en observación» was written, from which source, and whether it
    left the web after 60 days (E3.3). Missing file: none."""
    f = DATA.parent.parent / "engine" / "state.json"
    return (json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}).get("observation", {})


def load_observation():
    """The files «en observación» that still have a page: they get their own page with the mark of E2.1 and count
    nowhere else (index, families, map, data.json, sitemap, llms.txt, agent lists)."""
    state = engine_state()
    return [a for a in load_agents(observation=True) if not state.get(a["agent"]["id"], {}).get("off_web")]


def load_agents(observation=False):
    """The complete agent files (default), or only the ones «en observación»."""
    agents = []
    for f in sorted(DATA.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["agent"]["id"] != f.stem:
            sys.exit(f"{f.name}: agent.id {d['agent']['id']!r} does not match the file name")
        if is_observation(d) == observation:
            agents.append(d)
    if not agents and not observation:
        sys.exit("no agent files found")
    rank = {"evaluated": 0, "detected": 1, "not_supported": 2}

    def key(a):
        r = a["agent"]["rosmarops"]
        v = tuple(int(x) for x in r.get("since_version", "0.0.0").split("."))
        return (rank[r["status"]], tuple(-x for x in v), a["agent"]["name"].lower())

    return sorted(agents, key=key)


def load_candidates():
    """GTM-57: observatory/data/candidates.json, [{name, vendor, reason}] in the signed order. Missing file: none.

    GTM-98: a no_source candidate may also carry checked_url (https) and checked_at (date), the official page that was
    looked at for a dated source; they are internal and not shown on the page."""
    f = DATA.parent / "candidates.json"
    if not f.exists():
        return []
    items = json.loads(f.read_text(encoding="utf-8"))
    for i, c in enumerate(items):
        base = {"name", "vendor", "reason"}
        if not (set(c) == base or (set(c) == base | {"checked_url", "checked_at"} and c.get("reason") == "no_source"
                                   and str(c["checked_url"]).startswith("https://")
                                   and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(c["checked_at"])))) \
                or not c["name"] or not c["vendor"] or c["reason"] not in ("next_batch", "no_source"):
            sys.exit(f"candidates.json item {i}: needs non-empty name and vendor and reason next_batch or no_source"
                     " (and, for no_source only, checked_url https and checked_at date)")
    return items


# ---------------------------------------------------------------- helpers

def esc(s):
    return html.escape(str(s), quote=True)


class T:
    """Catalog lookup for one language. Values are plain text; fill() escapes the inserted values."""

    def __init__(self, cat):
        self.c = cat

    def raw(self, key):
        if key not in self.c:
            sys.exit(f"missing catalog key {key!r}")
        return self.c[key]

    def __call__(self, key, **kw):
        s = esc(self.raw(key))
        for k, v in kw.items():
            s = s.replace("{" + k + "}", v if isinstance(v, Markup) else esc(v))
        return s

    def text(self, key, **kw):
        """Unescaped, for <title>, meta and JSON-LD (escaped later where needed)."""
        s = self.raw(key)
        for k, v in kw.items():
            s = s.replace("{" + k + "}", str(v))
        return s

    def date(self, iso):
        y, m, d = iso.split("-")
        return self.text("common.date", day=str(int(d)), month=self.raw("common.months")[int(m) - 1], year=y)


class Markup(str):
    pass


def has_page(a):
    return any(a.get(k) for k in ("changes", "ratings", "capabilities", "storage", "default_mode"))


# Agent pages are generated for review whenever there is content, but stay noindex,
# unlinked and out of the deploy until their id is listed here (after product advisor verification).
PUBLISHED_AGENT_PAGES = {"claude-code", "cursor", "kanvas", "hermes-agent", "antigravity", "github-copilot",  # verified by the product advisor, ES/CA signed by Albert (2026-10-28; antigravity and github-copilot 2026-10-30)
                         "codex", "gemini-cli", "grok-build", "cline",  # verified by the product advisor, ES/CA signed by Albert (2026-11-10)
                         "grok-bot"}  # verified by the product advisor, texts signed by Albert (2026-11-13, GTM-159)


def texts(a):
    """Every prose object in an agent file (schema v1.3: {en, es, ca})."""
    out = []
    for x in [a.get("default_mode")] + a.get("capabilities", []) + a.get("storage", []):
        if x and "note" in x:
            out.append(x["note"])
        if x and "conflict" in x:  # GTM-165
            out.append(x["conflict"]["text"])
    for c in a["changes"]:
        out += [c["before"], c["after"]]
        if "correction" in c:
            out.append(c["correction"]["reason"])
    return out


def translated(a):
    return all(isinstance(t, dict) and all(t.get(l) for l in LANGS) for t in texts(a))


# GTM-169 A6 (signed by Albert 15-11): shown in the cloud family, like Codex cloud.
CLOUD_FAMILY = {"grok-bot"}


# GTM-191 (signed by Albert 20-11 07:08): five families, in this order. Agent orchestrators: kinds has orchestrator.
# Frameworks: kinds has framework or agent_tooling, without orchestrator. Workflow automation: kinds has
# workflow_automation, even with local_footprint "no". In the cloud and personal: local_footprint "no" or kinds has
# personal_agent. On your computer: the rest (GTM-57).
# GTM-208 (signed by Albert 25-11): a sixth family, no-code agent builders (kinds has agent_builder), after automation.
FAMILIES = ("local", "orchestrators", "tooling", "automation", "builders", "cloud")
FAMILY_H2 = {"local": "index.agents_h2", "orchestrators": "index.orchestrators_h2", "tooling": "index.tooling_h2",
             "automation": "index.automation_h2", "builders": "index.builders_h2", "cloud": "index.cloud_h2"}


def family(a):
    ag = a["agent"]
    if "orchestrator" in ag["kinds"]:
        return "orchestrators"
    if "framework" in ag["kinds"] or "agent_tooling" in ag["kinds"]:
        return "tooling"
    if "workflow_automation" in ag["kinds"]:
        return "automation"
    if "agent_builder" in ag["kinds"]:
        return "builders"
    if ag.get("local_footprint") == "no" or "personal_agent" in ag["kinds"] or ag["id"] in CLOUD_FAMILY:
        return "cloud"
    return "local"


def h1_key(ag, sfx=None):
    """GTM-191: agent.h1_orchestrator for an orchestrator; otherwise agent.h1 or agent.h1_tool, as before."""
    if "orchestrator" in ag["kinds"]:
        return "agent.h1_orchestrator"
    if sfx is None:
        sfx = "_tool" if "agent_tooling" in ag["kinds"] else ""
    return "agent.h1" + sfx


def is_published(a):
    # Never in any language until every text has en, es and ca (schema v1.3 rule).
    return has_page(a) and translated(a) and a["agent"]["id"] in PUBLISHED_AGENT_PAGES


def loc(text, lang):
    """(value, lang attribute) for a prose field; falls back to EN, marked, only on unpublished review pages."""
    if isinstance(text, str):
        return text, ("" if lang == "en" else ' lang="en"')
    if text.get(lang):
        return text[lang], ""
    return text["en"], ' lang="en"'


# GTM-198: «Read more» on an agent's page: Claude Code links to the subagents and MCP pages; an agent whose
# capabilities include MCP links to the MCP page. Other agents get no block.
def topic_links(lang, t, a):
    import topic_pages
    tp = topic_pages.load()["pages"]
    ag = a["agent"]
    keys = []
    if ag["id"] == "claude-code":
        keys = ["subagents", "mcp"]
    elif any("mcp" in (c.get("action") or "") for c in a.get("capabilities", [])):
        keys = ["mcp"]
    if not keys:
        return ""
    items = "".join(f'<li><a href="{tp[k]["path"][lang]}">{esc(tp[k][lang]["title"])}</a></li>' for k in keys)
    return (f'<section id="more" aria-labelledby="more-h"><h2 id="more-h">{t("agent.more_h2")}</h2>'
            f'<ul class="plain">{items}</ul></section>\n')


def agent_path(lang, aid):
    return f"{INDEX_PATH[lang]}{aid}/"


def date_modified(a):
    ds = [a["agent"]["reviewed_at"]]
    for c in a["changes"]:
        ds.append(c["date"])
        ds.append(c["verified"]["at"])
        if "correction" in c:
            ds.append(c["correction"]["at"])
    for v in a["versions"]:
        ds.append(v["released_at"])
    return max(ds)


def latest_change(a):
    return max(a["changes"], key=lambda c: (c["date"], c["id"])) if a["changes"] else None


def latest_version(a):
    return max(a["versions"], key=lambda v: (v["released_at"], v["version"]))["version"] if a["versions"] else None


def ld(obj):
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return '<script type="application/ld+json">' + s.replace("</", "<\\/") + "</script>"


# GTM-210 (advisor, 25-11): schema.org applicationCategory by family. No-code agent builders are
# BusinessApplication; every other family stays DeveloperApplication, workflow automation included.
APP_CATEGORY = {"builders": "BusinessApplication"}


def app_category(a):
    return APP_CATEGORY.get(family(a), "DeveloperApplication")


def software_app(a):
    ag = a["agent"]
    os_names = {"windows": "Windows", "macos": "macOS", "linux": "Linux", "web": "Web", "python": "Python"}
    return {
        "@type": "SoftwareApplication",
        "name": ag["name"],
        "applicationCategory": app_category(a),
        # v1.18: a file «en observación» may have no platforms yet; then nothing is said
        **({"operatingSystem": ", ".join(os_names[p] for p in ag["platforms"])} if ag.get("platforms") else {}),
        # v1.18: a file «en observación» may have no maker with a source yet; then no author is published
        **({"author": {"@type": "Organization", "name": ag["vendor"]}} if ag.get("vendor") else {}),
        # GTM-267 (Albert, 02-12): Cursor is now Grok Build; its page keeps the old name for search engines and assistants
        **({"alternateName": "Cursor"} if ag["id"] == "cursor" else {}),
    }


# ---------------------------------------------------------------- page shell

CSS = """
:root{--bg:#F6F5F2;--ink:#1B1A18;--ink2:#3A3833;--muted:#4F4C46;--line:#E3E0D8;--card:#FFFFFF;--paper:#FFFFFF;--brand:#2346B8;--brand-tint:#E6ECFB;--brand-on:#1E3C9E;--on-ink:#FFFFFF}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--ink)}a:hover{color:var(--brand)}
:focus-visible{outline:2px solid var(--brand);outline-offset:2px}
.wrap{max-width:1040px;margin:0 auto;padding:0 16px}
header .wrap{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:16px;padding-top:24px;padding-bottom:24px}
header img{height:30px;width:auto;display:block}
nav{display:flex;flex-wrap:wrap;gap:24px;font-size:16px}
nav a[aria-current]{font-weight:700;text-decoration:none}
main .wrap{display:flex;flex-direction:column;gap:56px;padding-top:48px;padding-bottom:64px}
.hero{display:flex;flex-direction:column;gap:20px;max-width:760px}
.eyebrow{margin:0;font-size:14px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
h1{margin:0;font-size:clamp(34px,6vw,52px);line-height:1.08;font-weight:700;letter-spacing:-.02em}
.lead{margin:0;font-size:20px;line-height:1.55;color:var(--ink2)}
.actions{display:flex;flex-wrap:wrap;gap:12px}
.btn{display:inline-flex;align-items:center;min-height:44px;padding:16px 24px;border-radius:12px;font-size:17px;font-weight:600;line-height:1;text-decoration:none;border:1px solid var(--ink)}
.btn.primary{background:var(--ink);color:var(--on-ink)}.btn.primary:hover{background:var(--ink2);color:var(--on-ink)}
.btn.secondary{background:transparent;color:var(--ink)}
section{display:flex;flex-direction:column;gap:16px}
section[hidden]{display:none}
h2{margin:0;font-size:26px;line-height:1.2}
h3{margin:0;font-size:18px}
.note{margin:0;font-size:15px;line-height:1.55;color:var(--muted)}
.box{background:var(--card);border:1px solid var(--line);border-radius:12px}
.tablebox{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:16px;min-width:760px;table-layout:fixed}
thead th{text-align:left;font-size:13px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);padding:14px 16px;border-bottom:1px solid var(--line)}
tbody th{text-align:left;font-weight:700;padding:14px 16px;border-bottom:1px solid var(--line);vertical-align:top;line-height:1.45}
td{padding:14px 16px;border-bottom:1px solid var(--line);vertical-align:top;line-height:1.45}
tr:last-child td,tr:last-child th{border-bottom:0}
.changes{list-style:none;margin:0;padding:0}
.changes li{padding:16px;border-bottom:1px solid var(--line);display:flex;flex-direction:column;gap:6px;line-height:1.5}
.changes li:last-child{border-bottom:0}
.changes .meta{margin:0;font-size:14px;color:var(--muted)}
.changes p{margin:0;overflow-wrap:anywhere}
.empty{margin:0;padding:20px;font-size:16px;line-height:1.55;color:var(--ink2)}
.trio{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;padding:24px}
.trio div{display:flex;flex-direction:column;gap:8px}
.trio p{margin:0;font-size:16px;line-height:1.55;color:var(--ink2)}
.disclaimer{margin:0;font-size:14px;line-height:1.5;color:var(--muted)}
.crumbs{margin:0;font-size:14px;color:var(--muted);display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.obs-brand{display:flex;align-items:center;gap:16px;margin:0 0 20px;font-size:22px;font-weight:700;letter-spacing:-.01em;line-height:1.2;color:var(--ink)}
.obs-brand img{display:block;width:64px;height:64px;flex:none}
.crumbs img{display:block;width:24px;height:24px;flex:none}
.layout{display:flex;flex-wrap:wrap;gap:40px;align-items:flex-start}
.toc{flex:1 1 200px;display:flex;flex-direction:column;gap:8px;font-size:15px}
.toc p{margin:0 0 4px;font-size:13px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.article{flex:999 1 600px;min-width:0;display:flex;flex-direction:column;gap:40px;overflow-wrap:break-word}
.article h1{font-size:clamp(30px,5vw,44px);line-height:1.12}
.pagemeta{margin:0;font-size:15px;color:var(--muted)}
.panel{padding:20px;display:flex;flex-direction:column;gap:12px}
.panel p{margin:0;font-size:16px;line-height:1.55}
.summary p:not(.eyebrow){font-size:17px}
.plain li,td,.panel p{overflow-wrap:anywhere}
td.keep{overflow-wrap:normal;word-break:normal;hyphens:none}
td code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:14px;overflow-wrap:anywhere}
.panel code{font-family:ui-monospace,SFMono-Regular,Consolas,monospace}
.panel pre{margin:0;white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px;line-height:1.5}
.plain{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:8px;font-size:16px;line-height:1.5}
.fam-line{display:block;margin-top:2px}
footer{border-top:1px solid var(--line)}
footer .wrap{padding-top:28px;padding-bottom:28px;font-size:15px;color:var(--muted)}
footer nav{gap:20px;font-size:15px}
@media (max-width:700px){.trio{grid-template-columns:1fr}.obs-brand{gap:12px;margin-bottom:16px;font-size:20px}.obs-brand img{width:48px;height:48px}
nav{gap:16px}main .wrap{gap:40px;padding-top:32px}.lead{font-size:18px}
table{min-width:0;table-layout:auto}colgroup,thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
table,tbody,tr,tbody th,td{display:block}
tbody tr{padding:16px;border-bottom:1px solid var(--line)}tbody tr:last-child{border-bottom:0}
tbody th{padding:0 0 8px;border:0;font-size:18px}
td{padding:4px 0;border:0;display:grid;grid-template-columns:minmax(110px,40%) 1fr;gap:12px;font-size:15px}
td::before{content:attr(data-label);font-size:13px;color:var(--muted)}
td:empty{display:none}}
""".strip()


def _templates_footer(lang):
    import templates_pages
    return templates_pages.footer_link(lang, templates_pages.load())


def nav_links(t, lang, alternates, current_obs=True):
    import sandbox_section  # GTM-175: «Sandbox» in the main menu
    current = ' aria-current="page"' if current_obs else ""
    parts = [
        f'<a href="{esc(t.text("site.nav.blog_url"))}">{t("site.nav.blog")}</a>',
        f'<a href="{esc(t.text("site.nav.about_url"))}">{t("site.nav.about")}</a>',
        f'<a href="{INDEX_PATH[lang]}"{current}>{t("site.nav.observatory")}</a>',
        f'<a href="{sandbox_section.SECTION_PATH[lang]}">Sandbox</a>',  # GTM-175: between Observatory and Methodology
        f'<a href="{esc(t.text("site.nav.methodology_url"))}">{t("site.nav.methodology")}</a>',
        f'<a href="{esc(t.text("site.nav.faq_url"))}">{t("site.nav.faq")}</a>',
    ]
    for l in LANGS:
        if l != lang:
            parts.append(f'<a href="{alternates[l]}" hreflang="{l}" lang="{l}" aria-label="{LANG_NAME[l]}">{l.upper()}</a>')
    return "".join(parts)


def page(lang, t, *, path, title, description, alternates, jsonld, body, og_type="website", noindex=None, published=None, modified=None, extra_head=None,
         og_image="observatory-social.png", og_image_alt=None):
    url = BASE + path
    head = [
        "<!doctype html>",
        f'<html lang="{lang}">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{esc(title)}</title>",
        f'<meta name="description" content="{esc(description)}">',
    ]
    if NOINDEX if noindex is None else noindex:
        head.append('<meta name="robots" content="noindex">')
    head.append(f'<link rel="canonical" href="{url}">')
    for l in LANGS:
        head.append(f'<link rel="alternate" hreflang="{l}" href="{BASE}{alternates[l]}">')
    head.append(f'<link rel="alternate" hreflang="x-default" href="{BASE}{alternates["en"]}">')
    head += [
        f'<meta property="og:type" content="{og_type}">',
        '<meta property="og:site_name" content="RosmarOps">',
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:url" content="{url}">',
        f'<meta property="og:locale" content="{OG_LOCALE[lang]}">',
        f'<meta property="og:image" content="https://rosmarops.com/assets/brand/observatory/{og_image}">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
    ]
    if og_image_alt:
        head.append(f'<meta property="og:image:alt" content="{esc(og_image_alt)}">')
    head += [
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="author" content="RosmarOps">',
    ]
    if published:
        head.append(f'<meta property="article:published_time" content="{published}">')
    if modified:
        head.append(f'<meta property="article:modified_time" content="{modified}">')
        head.append(f'<meta property="og:updated_time" content="{modified}">')
    head += [ld(j) for j in jsonld]
    head += list(extra_head or [])
    head += [
        '<link rel="stylesheet" href="/assets/consent/cookieconsent.css?v=3.1.0">',
        '<link rel="icon" href="/assets/brand/observatory/observatory-favicon.ico" sizes="48x48">',
        '<link rel="icon" href="/assets/brand/observatory/observatory-favicon.svg" type="image/svg+xml">',
        '<link rel="apple-touch-icon" href="/assets/brand/observatory/observatory-apple-touch-180.png">',
        f"<style>\n{CSS}\n</style>",
        "</head>",
        "<body>",
    ]
    logo = (
        f'<a href="{esc(t.text("site.home_url"))}"><img src="/assets/brand/rosmarops-logo.png?v=2" '
        'srcset="/assets/brand/rosmarops-logo.png?v=2 1x, /assets/brand/rosmarops-logo@2x.png?v=2 2x" '
        f'width="542" height="90" alt="{t("site.logo_alt")}"></a>'
    )
    links = nav_links(t, lang, alternates)
    import academy  # GTM-230: «Academy» in the header menu once RosmarOps Academy is open
    header = academy.nav(f'<header><div class="wrap">\n{logo}\n<nav>{links}</nav>\n</div></header>', lang)
    footer = (
        '<footer><div class="wrap">\n<nav>'
        + links
        + _templates_footer(lang)  # GTM-190: «Templates», once the pages exist
        + f'<a href="{esc(t.text("site.footer.videos_url"))}">{t("site.footer.videos")}</a>'  # GTM-199
        + f'<a href="{esc(t.text("site.footer.privacy_url"))}">{t("site.footer.privacy")}</a>'
        + f'<a href="{esc(t.text("site.footer.legal_url"))}">{t("site.footer.legal")}</a>'  # GTM-130
        + f'<a href="{esc(t.text("site.footer.terms_url"))}">{t("site.footer.terms")}</a>'
        + f'<a href="#" data-cc="show-preferencesModal">{t("site.footer.cookies")}</a>'
        + "</nav>\n</div></footer>"
    )
    tail = [
        '<script src="/assets/consent/cookieconsent.umd.js?v=3.1.0" defer></script>',
        '<script src="/assets/consent/consent.js?v=5" defer></script>',
        '<script src="/assets/visits/visits.js?v=5" defer></script>',  # GTM-111
        "</body>",
        "</html>",
        "",
    ]
    return "\n".join(head) + "\n" + header + "\n\n<main><div class=\"wrap\">\n" + body + "\n</div></main>\n\n" + footer + "\n" + "\n".join(tail)


def write(path, content):
    import star_card  # GTM-206: the GitHub star card, on pages with a marked download block
    content = star_card.apply(content)
    out = SITE / path.lstrip("/")
    if path.endswith("/"):
        out = out / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")


# ---------------------------------------------------------------- index

def kinds_text(t, a):
    return t.raw("common.list_sep").join(t.text("kind." + k) for k in a["agent"]["kinds"])


def platforms_text(t, a):
    return t.raw("common.list_sep").join(t.text("platform." + p) for p in a["agent"]["platforms"])


def status_text(t, a):
    st = a["agent"]["rosmarops"]
    v = st.get("since_version", "")
    return t.text("status." + st["status"], version=v)


def change_item(t, lang, a, c, with_agent):
    ag = a["agent"]
    cat = t.text("category." + c["category"])
    if with_agent:
        label = ag["name"] + (" " + c["version"] if c.get("version") else "")
        meta = f'{esc(t.date(c["date"]))} · {esc(label)} · {esc(cat)}'
    elif c.get("version"):
        meta = t("agent.change_meta", date=t.date(c["date"]), version=c["version"], category=cat)
    else:
        meta = t("agent.change_meta_noversion", date=t.date(c["date"]), category=cat)
    if "correction" in c:
        meta += " · " + t("agent.corrected", date=t.date(c["correction"]["at"]), reason=loc(c["correction"]["reason"], lang)[0])
    src_label = t("agent.source_official") if c["source"]["official"] else t("agent.source_rosmarops")
    before, bl = loc(c["before"], lang)
    after, al = loc(c["after"], lang)
    if c["verified"]["by"] == "writer" and c["verified"]["how"] in ("official_changelog", "official_doc"):
        verified = t("agent.verified_writer_" + c["verified"]["how"], date=t.date(c["verified"]["at"]))  # GTM-89
    else:
        verified = t("agent.verified", date=t.date(c["verified"]["at"]), how=t.text("how." + c["verified"]["how"]))
    name_link = ""
    if with_agent and is_published(a):
        name_link = f' <a href="{agent_path(lang, ag["id"])}">{esc(ag["name"])}</a> ·'
    return (
        "<li>"
        f'<p class="meta">{meta}</p>'
        f'<p><strong>{t("agent.before")}</strong> <span{bl}>{esc(before)}</span></p>'
        f'<p><strong>{t("agent.after")}</strong> <span{al}>{esc(after)}</span></p>'
        f'<p class="meta">{verified}{name_link} <a href="{esc(c["source"]["url"])}" rel="noopener">{src_label}</a></p>'
        "</li>"
    )


def item_list(lang, items):
    return [
        dict(
            {"@type": "ListItem", "position": i + 1, "item": software_app(a)},
            **({"url": BASE + agent_path(lang, a["agent"]["id"])} if is_published(a) else {}),
        )
        for i, a in enumerate(items)
    ]


def build_index(lang, t, agents, candidates):
    import map_page  # GTM-138: the map's button, with the first part of its signed title
    import sandbox_page  # GTM-167: the link to the sandbox comparison, with its signed title
    import sandbox_section  # GTM-175: «All about sandboxes»
    import company_page  # GTM-169: the Observatory by company
    path = INDEX_PATH[lang]
    reviewed = max(a["agent"]["reviewed_at"] for a in agents)
    modified = max(date_modified(a) for a in agents)
    title = t.text("index.title")
    desc = t.text("index.description")

    candidates_section = ""
    if candidates:
        cand_items = "".join(
            f'<li>{esc(c["name"])} · {esc(c["vendor"])} · {t("candidate." + c["reason"])}</li>' for c in candidates
        )
        candidates_section = f"""

<section aria-labelledby="candidates">
<h2 id="candidates">{t("index.candidates_h2")}</h2>
<p class="note">{t("index.candidates_note")}</p>
<ul class="changes box">{cand_items}</ul>
</section>"""
    criteria = "".join(f"<li>{t('index.criteria_' + str(i))}</li>" for i in range(1, 5))

    all_changes = sorted(
        ((c, a) for a in agents for c in a["changes"]), key=lambda x: (x[0]["date"], x[0]["id"]), reverse=True
    )[:10]
    if all_changes:
        changes = '<ol class="changes box" data-live-target>' + "".join(change_item(t, lang, a, c, True) for c, a in all_changes) + "</ol>"
    else:
        changes = f'<p class="empty box" data-live-target>{t("index.changes_empty")}</p>'

    daily_link = Markup(f'<a href="{DAILY_PATH[lang]}">{t("index.daily_link")}</a>')

    CT = company_page.texts()[lang]

    def family_label(a):
        return t.text(FAMILY_H2[family(a)])

    def status_html(a):
        return t("status.followed") if family(a) != "local" else esc(status_text(t, a))

    def last_html(a):
        lc = latest_change(a)
        return f'{esc(t.date(lc["date"]))} · {esc(t.text("category." + lc["category"]))}' if lc else t("index.no_change")

    companies = company_page.grid(lang, agents, family_label=family_label, status_html=status_html, last_html=last_html,
                                  href=lambda a: agent_path(lang, a["agent"]["id"]) if is_published(a) else None,
                                  more_html=lambda a: min_row_lines(lang, t, a))

    body = f"""<section class="hero co-hero">
<p class="obs-brand"><img src="/assets/brand/observatory/observatory-mark.svg" width="64" height="64" alt="">{t("site.observatory_brand")}</p>
<p class="co-k">{esc(CT["eyebrow"])}</p>
<h1>{esc(CT["h1"])}</h1>
<p class="lead">{esc(CT["lead"])}</p>
<div class="actions"><a class="btn primary" href="{map_page.MAP_PATH[lang]}">{esc(map_page.load()[2]["texts"][lang]["title"].split(":")[0])}</a><a class="btn secondary" href="{DAILY_PATH[lang]}">{t("index.cta_daily")}</a></div>
<p class="note"><a href="{sandbox_page.SANDBOX_PATH[lang]}">{esc(sandbox_page.texts()[lang]["title"])}</a> · <a href="{company_page.GUIDE_PATH[lang]}">{esc(CT["guide.title"])}</a> · <a href="{sandbox_section.SECTION_PATH[lang]}">{esc(sandbox_section.texts()[lang]["all_about"])}</a></p>
</section>

<section id="today" aria-labelledby="today-h2" data-src="{DAILY_PATH[lang]}today.html" hidden>
<h2 id="today-h2">{t("index.today_h2")}</h2>
<p class="note today-all"><a href="{DAILY_PATH[lang]}">{t("index.today_all")}</a></p>
</section>
<script src="/assets/observatory/today.js?v=3" defer></script>

<section id="companies" aria-label="{esc(CT["grid_label"])}" data-last-src="{DAILY_PATH[lang]}last-change.html">
{companies}
<p class="note">{t("index.status_note")}</p>
</section>

<section aria-labelledby="changes" data-live="{DAILY_PATH[lang]}changes.html">
<h2 id="changes">{t("index.changes_h2")}</h2>
{changes}
<p class="note">{t("index.changes_daily", link=daily_link)}</p>
</section>{candidates_section}

<section id="method" class="box trio" aria-label="{t("index.method_h3")}">
<div><h3>{t("index.method_h3")}</h3><p>{t("index.method_p")}</p></div>
<div><h3>{t("index.criteria_h3")}</h3><p>{t("index.criteria_intro")}</p><ol>{criteria}</ol><p>{t("index.criteria_after")}</p></div>
<div><h3>{t("index.independence_h3")}</h3><p>{t("index.independence_p")}</p></div>
<div><h3>{t("index.data_h3")}</h3><p>{t("index.data_p")}</p><a href="{JSON_BASE}data.json">{t("index.data_link")}</a></div>
</section>

<p class="disclaimer">{t("common.disclaimer")}</p>"""

    url = BASE + path
    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "Dataset",
            "@id": BASE + INDEX_PATH["en"] + "#dataset",
            "name": title.split(" · ")[-1],
            "description": desc,
            "url": url,
            "inLanguage": lang,
            "dateModified": modified,
            "isAccessibleForFree": True,
            "license": "https://creativecommons.org/licenses/by/4.0/",
            "creator": {"@type": "Organization", "@id": "https://rosmarops.com/#org", "name": "RosmarOps", "url": "https://rosmarops.com/"},
            "distribution": [
                {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": BASE + JSON_BASE + "data.json"}
            ],
        },
        *({
            "@context": "https://schema.org",
            "@type": "ItemList",
            "name": t.text(FAMILY_H2[f]),
            "numberOfItems": len(members),
            "itemListElement": item_list(lang, members),
        } for f, members in ((f, [a for a in agents if family(a) == f]) for f in FAMILIES) if f == "local" or members),
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": t.text("index.breadcrumb_home"), "item": BASE + t.text("site.home_url")},
                {"@type": "ListItem", "position": 2, "name": t.text("site.nav.observatory"), "item": url},
            ],
        },
    ]
    write(path, page(lang, t, path=path, title=title, description=desc, alternates=INDEX_PATH, jsonld=jsonld, body=body, modified=modified,
                      extra_head=[f"<style>{company_page.CSS}</style>"]))


# ---------------------------------------------------------------- agent page

MAP_LINK_AGENTS = {"claude-code", "hermes-agent"}  # GTM-145: only these two, signed by Albert 12-11 23:50

def summary_paths(st_items, limit=3):
    """The paths named in the «In short» storage sentence: the first storage entries, in the order of the data, whose
    Windows path starts with an environment variable («%»), is a single path (no «, ») and points at a configuration
    file or folder: its last segment has a dot (a file such as settings.json) or it ends in «\\» (a folder of files).
    A bare folder such as %LOCALAPPDATA%\\Programs is where an app is installed, not where it keeps its settings, so it
    is not named (GTM-242, Grok Bot). At most three."""
    def named(p):
        return p.startswith("%") and ", " not in p and (p.endswith("\\") or "." in p.rsplit("\\", 1)[-1])
    return [x["path_windows"] for x in st_items if named(x["path_windows"])][:limit]


def build_agent(lang, t, a):
    import company_page  # GTM-169: «Try it in a test environment»
    ag = a["agent"]
    path = agent_path(lang, ag["id"])
    alternates = {l: agent_path(l, ag["id"]) for l in LANGS}
    reviewed = t.date(ag["reviewed_at"])
    tool = "agent_tooling" in ag["kinds"]
    sfx = "_tool" if tool else ""
    # GTM-145 (signed by Albert, 12-11 23:50): a few agents have their own title, and Claude Code its own description,
    # naming what people search for (Search Console, GTM-143); the rest keep the template.
    tkey = "agent.title" + sfx + "." + ag["id"]
    title = t.text(tkey if tkey in t.c else "agent.title" + sfx, agent=ag["name"])
    if "orchestrator" in ag["kinds"]:  # GTM-191 (advisor, 20-11): the h1 is also the title, no new text
        title = t.text("agent.h1_orchestrator", agent=ag["name"])
    dkey = "agent.description" + sfx + "." + ag["id"]
    vendor = ag.get("vendor") or t.text("agent.no_source_yet")  # v1.18: «Sin fuente todavía», never a guessed maker
    desc = t.text(dkey if dkey in t.c else "agent.description" + sfx, agent=ag["name"], vendor=vendor, date=reviewed)
    st = ag["rosmarops"]
    rosm = t("agent.rosmarops_" + st["status"], version=st.get("since_version", ""))
    observation_html = ""
    if is_observation(a):  # E2.1: the mark, with the day and the source the engine used
        st = engine_state().get(ag["id"], {})
        src = st.get("source", "")
        link = Markup(f'<a href="{esc(src)}" rel="nofollow noopener">{esc(src)}</a>') if src.startswith("https://") else src
        observation_html = f'<p class="note" data-observation>{t("agent.observation", date=t.date(st.get("since", ag["reviewed_at"])), source=link)}</p>\n'
        # v1.18: platforms and local footprint, or «Sin fuente todavía»; never a guessed value
        none = t("agent.no_source_yet")
        plat = esc(platforms_text(t, a)) if ag.get("platforms") else none
        foot = t("agent.footprint." + ag["local_footprint"]) if ag.get("local_footprint") else none
        observation_html += f'<p class="pagemeta" data-observation-fields>{t("index.th_platforms")}: {plat} · {t("agent.footprint_label")}: {foot}</p>\n'
    lv = latest_version(a)
    meta = t("agent.meta", vendor=vendor, kinds=kinds_text(t, a), date=reviewed)
    if lv:
        meta += " · " + t("agent.latest_version", version=lv)

    def note(x):
        if not x.get("note"):
            return "", ""
        v, attr = loc(x["note"], lang)
        return esc(v), attr

    def note_cell(x):
        if x.get("conflict"):  # GTM-165, rule (f): the vendor's sources contradict each other
            v, attr = loc(x["conflict"]["text"], lang)
            quotes = "".join(f'<br><q lang="en">{esc(q["quote"])}</q>' for q in x["conflict"]["sources"])
            return f'<td data-label="{t("agent.th_note")}"{attr}>{esc(v)}{quotes}</td>'
        v, attr = note(x)
        return f'<td data-label="{t("agent.th_note")}"{attr}>{v}</td>'

    def src_cell(x):
        srcs = [q["source"] for q in x["conflict"]["sources"]] if x.get("conflict") else [x["source"]]
        return " · ".join(src_link(s) for s in srcs)

    def src_link(src):
        label = t("agent.source_official") if src["official"] else t("agent.source_rosmarops")
        return f'<a href="{esc(src["url"])}" rel="noopener">{label}</a>'

    # «In short»: dated, citable sentences built only from verified data (GEO unit, decision §2.4).
    summary = []
    tool = "agent_tooling" in ag["kinds"]
    st_items = a.get("storage", [])
    k = sum(1 for x in st_items if x["secrets"] in ("plaintext", "sometimes_plaintext"))
    dm0 = a.get("default_mode")
    if dm0:
        since = t.text("summary.since", agent=ag["name"], version=dm0["since_version"]) if dm0.get("since_version") else ""
        basis = dm0.get("basis", "documented_default")
        summary.append(t("summary.mode." + basis, date=t.date(ag["reviewed_at"]), agent=ag["name"], mode=Markup("<code>" + esc(dm0["name"]) + "</code>"), since=since, who=t.text("summary.who." + dm0["who_decides"])))
    allow = [c for c in a.get("capabilities", []) if c["default"] == "allow"]
    if allow:
        frags = []
        for c in allow:
            base = "summary.cap." + c["action"] + "." + c["scope"]
            cand = ([base + "." + c["via"]] if c.get("via") else []) + [base]
            hit = next((x for x in cand if x in t.c), None)
            if hit is None:
                sys.exit(f"{ag['id']}: no «In short» fragment for allow capability {c.get('id')!r} (looked up {', '.join(cand)})")
            frags.append(t.text(hit))
        lst = frags[0] if len(frags) == 1 else t.raw("common.list_sep").join(frags[:-1]) + t.raw("summary.list_and") + frags[-1]
        summary.append(t("summary.allow", list=lst))
    if st_items:
        if tool and not dm0:
            if k:
                sys.exit(f"{ag['id']}: agent tooling with keys has no «In short» template")
            summary.append(t("summary.tooling", date=t.date(ag["reviewed_at"]), agent=ag["name"], n=str(len(st_items))))
        else:
            key = "summary.storage" if k else "summary.storage_none"
            paths = summary_paths(st_items)
            if paths:
                codes = ["<code>" + esc(x) + "</code>" for x in paths]
                lst = codes[0] if len(codes) == 1 else esc(t.raw("common.list_sep")).join(codes[:-1]) + esc(t.raw("summary.list_and")) + codes[-1]
                summary.append(t(key + ".paths", agent=ag["name"], n=str(len(st_items)), k=str(k), paths=Markup(lst)))
            else:
                summary.append(t(key, n=str(len(st_items)), k=str(k)))
    summary_html = ""
    if summary:
        summary_html = '<div class="box panel summary"><p class="eyebrow">' + t("summary.h") + "</p>" + "".join(f"<p>{x}</p>" for x in summary) + "</div>"

    mode_html = ""
    dm = a.get("default_mode")
    if dm:
        lines = [f'<p>{t("agent.mode_name", mode=Markup("<code>" + esc(dm["name"]) + "</code>"))}</p>',
                 f'<p>{t("agent.mode_who", who=t.text("who." + dm["who_decides"]))}</p>']
        if dm.get("since_version"):
            lines.append(f'<p>{t("agent.mode_since", agent=ag["name"], version=dm["since_version"])}</p>')
        if dm.get("note"):
            v, attr = note(dm)
            lines.append(f'<p class="note"{attr}>{v}</p>')
        lines.append(f'<p class="note">{src_link(dm["source"])} · {t("agent.accessed", date=t.date(dm["source"]["accessed_at"]))}</p>')
        mode_html = f'''<section id="mode" class="box panel" aria-labelledby="mode-h">
<h2 id="mode-h">{t("agent.mode_h2")}</h2>
{"".join(lines)}
</section>'''

    caps_html = ""
    if a.get("capabilities"):
        rows = "".join(
            "<tr>"
            f'<th scope="row">{t("action." + c["action"])}</th>'
            f'<td data-label="{t("agent.th_scope")}">{t("scope." + c["scope"])}</td>'
            f'<td class="keep" data-label="{t("agent.th_default")}">{t("default." + c["default"])}</td>'
            f'{note_cell(c)}'
            f'<td data-label="{t("agent.th_source")}">{src_cell(c)}</td>'
            "</tr>"
            for c in a["capabilities"]
        )
        cols = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in (15, 19, 15, 33, 18)) + "</colgroup>"
        map_link = ""
        if ag["id"] in MAP_LINK_AGENTS:  # GTM-145: to the agent's row in the map, which opens on arrival
            import map_page
            name = map_page.agent_names([ag], lang)[ag["id"]]
            map_link = f'\n<p class="note"><a href="{map_page.MAP_PATH[lang]}#{ag["id"]}">{t("agent.map_link", agent=name)}</a></p>'
        caps_html = f'''<section id="capabilities" aria-labelledby="caps-h">
<h2 id="caps-h">{t("agent.caps_h2")}</h2>
<p class="note">{t("agent.caps_note")}</p>
<div class="box tablebox"><table>{cols}
<thead><tr><th scope="col">{t("agent.th_action")}</th><th scope="col">{t("agent.th_scope")}</th><th scope="col">{t("agent.th_default")}</th><th scope="col">{t("agent.th_note")}</th><th scope="col">{t("agent.th_source")}</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p class="note">{t("agent.caps_ask_note")}</p>{map_link}
</section>'''

    storage_html = ""
    if a.get("storage"):
        rows = "".join(
            "<tr>"
            f'<th scope="row">{t("storage." + s["kind"])}</th>'
            f'<td data-label="{t("agent.th_path")}"><code>{esc(s["path_windows"])}</code></td>'
            f'<td data-label="{t("agent.th_keys")}">{t("secrets." + s["secrets"])}</td>'
            f'{note_cell(s)}'
            f'<td data-label="{t("agent.th_source")}">{src_link(s["source"])}</td>'
            "</tr>"
            for s in a["storage"]
        )
        cols = "<colgroup>" + "".join(f'<col style="width:{w}%">' for w in (16, 27, 14, 25, 18)) + "</colgroup>"
        storage_html = f'''<section id="storage" aria-labelledby="storage-h">
<h2 id="storage-h">{t("agent.storage_h2")}</h2>
<p class="note">{t("agent.storage_note")}</p>
<div class="box tablebox"><table>{cols}
<thead><tr><th scope="col">{t("agent.th_what")}</th><th scope="col">{t("agent.th_path")}</th><th scope="col">{t("agent.th_keys")}</th><th scope="col">{t("agent.th_note")}</th><th scope="col">{t("agent.th_source")}</th></tr></thead>
<tbody>{rows}</tbody></table></div>
</section>'''

    changes = sorted(a["changes"], key=lambda c: (c["date"], c["id"]), reverse=True)
    history = (
        '<ol class="changes box" data-live-target>' + "".join(change_item(t, lang, a, c, False) for c in changes) + "</ol>"
        if changes
        else f'<p class="empty box" data-live-target>{t("agent.history_empty")}</p>'
    )

    versions_html = ""
    if a["versions"]:
        items = "".join(
            f'<li>{t("agent.version_line", version=v["version"], date=t.date(v["released_at"]))} · '
            f'<a href="{esc(v["source"]["url"])}" rel="noopener">{t("agent.source_official") if v["source"]["official"] else t("agent.source_rosmarops")}</a></li>'
            for v in sorted(a["versions"], key=lambda v: (v["released_at"], v["version"]), reverse=True)
        )
        versions_html = f'<section id="versions" aria-labelledby="versions-h"><h2 id="versions-h">{t("agent.versions_h2")}</h2><ul class="plain">{items}</ul></section>'

    sources = {}
    for c in a["changes"]:
        sources.setdefault(c["source"]["url"], c["source"])
    for v in a["versions"]:
        sources.setdefault(v["source"]["url"], v["source"])
    for x in [a.get("default_mode")] + a.get("capabilities", []) + a.get("storage", []):
        if x:
            sources.setdefault(x["source"]["url"], x["source"])
            for q in (x.get("conflict") or {}).get("sources", []):
                sources.setdefault(q["source"]["url"], q["source"])
    src_items = "".join(
        f'<li><a href="{esc(u)}" rel="noopener">{esc(u)}</a> · {t("agent.accessed", date=t.date(s["accessed_at"]))}</li>'
        for u, s in sorted(sources.items())
    )
    src_items += f'<li><a href="{JSON_BASE}{ag["id"]}.json">{t("agent.json_link")}</a></li>'

    toc_items = []
    if mode_html:
        toc_items.append(("#mode", "agent.mode_h2"))
    if caps_html:
        toc_items.append(("#capabilities", "agent.caps_h2"))
    if storage_html:
        toc_items.append(("#storage", "agent.storage_h2"))
    toc_items.append(("#rosmarops", "agent.rosmarops_h2" + sfx))
    try_html = company_page.try_section(lang, a)  # GTM-169
    more_html = topic_links(lang, t, a)  # GTM-198
    if try_html:
        toc_items.append(("#try", None))
    toc_items.append(("#history", "agent.history_h2"))
    if versions_html:
        toc_items.append(("#versions", "agent.versions_h2"))
    toc_items += [("#sources", "agent.sources_h2"), ("#reply", "agent.reply_h2")]
    toc = "".join(f'<a href="{h}">{t(k) if k else esc(company_page.texts()[lang]["try.title"])}</a>' for h, k in toc_items)
    # GTM-302 B5 (texts signed by Albert, blocks 524 and 525): on published pages the button in the RosmarOps section
    # becomes the sentence «Use <agent>? …» and «Download RosmarOps», same btn primary and from=observatory-<id>.
    # Review pages (noindex) keep the old button with no parameter, so the counter's closed list does not change.
    if is_published(a):
        b5_html = (f'<p>{t("agent.b5_line", agent=ag["name"])}</p>\n'
                   f'<div class="actions" data-star-block><a class="btn primary" href="{esc(t.text("site.download_url") + "?from=observatory-" + ag["id"])}" '
                   f'target="_blank" rel="nofollow noopener">{t("agent.b5_button")}</a></div>')
    else:
        b5_html = (f'<div class="actions" data-star-block><a class="btn primary" href="{esc(t.text("site.download_url"))}" '
                   f'target="_blank" rel="nofollow noopener">{t("agent.cta_download")}</a></div>')

    # Block 540, option b: a file «en observación» keeps the history built with the page; it does not ask the daily
    # plugin for a live one (the plugin serves only complete files, wp/daily/i18n.json _agents).
    history_live = "" if is_observation(a) else f' data-live="{DAILY_PATH[lang]}history-{esc(ag["id"])}.html"'
    body = f"""<div class="layout">
<nav class="toc" aria-label="{t("agent.toc")}"><p>{t("agent.toc")}</p>{toc}</nav>
<article class="article">
<section>
<p class="crumbs"><img src="/assets/brand/observatory/observatory-mark.svg" width="24" height="24" alt=""><a href="{INDEX_PATH[lang]}">{t("site.nav.observatory")}</a> › {esc(ag["name"])}</p>
<h1>{t(h1_key(ag, sfx), agent=ag["name"])}</h1>
{observation_html}<p class="pagemeta">{meta}</p>
{summary_html}
<div class="actions"><a class="btn primary" href="{esc(t.text("site.download_url") + ("?from=observatory-" + ag["id"] + "-top" if is_published(a) else ""))}" target="_blank" rel="nofollow noopener">{t("agent.cta_download")}</a></div>
</section>
{mode_html}
{caps_html}
{storage_html}
<section id="rosmarops" class="box panel" aria-labelledby="rosmarops-h">
<h2 id="rosmarops-h">{t("agent.rosmarops_h2" + sfx)}</h2>
<p>{rosm}</p>
{b5_html}
</section>
{try_html}
{more_html}
<section id="history" aria-labelledby="history-h"{history_live}>
<h2 id="history-h">{t("agent.history_h2")}</h2>
<p class="note">{t("agent.history_note")}</p>
{history}
</section>
<script src="/assets/observatory/today.js?v=3" defer></script>
{versions_html}
<section id="sources" aria-labelledby="sources-h">
<h2 id="sources-h">{t("agent.sources_h2")}</h2>
<ul class="plain">{src_items}</ul>
</section>

<section id="reply" aria-labelledby="reply-h">
<h2 id="reply-h">{t("agent.reply_h2")}</h2>
<p class="note">{t("agent.reply_empty")}</p>
<p class="note">{t("agent.report_error")} <a href="mailto:{esc(t.text("agent.report_email"))}">{t("agent.report_email")}</a></p>
</section>

<p class="disclaimer">{t("common.disclaimer")}</p>
</article>
</div>"""

    published = min([c["date"] for c in a["changes"]] or [ag["reviewed_at"]])
    url = BASE + path
    jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "TechArticle",
            "@id": url + "#article",
            "headline": t.text(h1_key(ag, sfx), agent=ag["name"]),
            "description": desc,
            "inLanguage": lang,
            "datePublished": published,
            "dateModified": date_modified(a),
            "mainEntityOfPage": url,
            "about": software_app(a),
            "publisher": {"@type": "Organization", "@id": "https://rosmarops.com/#org", "name": "RosmarOps", "url": "https://rosmarops.com/"},
            "isBasedOn": BASE + JSON_BASE + ag["id"] + ".json",
        },
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": t.text("index.breadcrumb_home"), "item": BASE + t.text("site.home_url")},
                {"@type": "ListItem", "position": 2, "name": t.text("site.nav.observatory"), "item": BASE + INDEX_PATH[lang]},
                {"@type": "ListItem", "position": 3, "name": ag["name"], "item": url},
            ],
        },
    ]
    write(path, page(lang, t, path=path, title=title, description=desc, alternates=alternates, jsonld=jsonld, body=body, og_type="article", noindex=not is_published(a), published=published, modified=date_modified(a),
                      extra_head=[f"<style>{company_page.CSS}</style>"]))


# ---------------------------------------------------------------- data files

SITEMAP = "sitemap-pages.xml"
SM_START, SM_END = "  <!-- observatory:start -->", "  <!-- observatory:end -->"


def build_sitemap(agents):
    """Keep the observatory index entries in site/sitemap-pages.xml, with the real lastmod."""
    f = SITE / SITEMAP
    if not f.exists():
        return
    lastmod = max(date_modified(a) for a in agents)
    alts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{INDEX_PATH[l]}"/>' for l in LANGS)
    alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{INDEX_PATH["en"]}"/>'
    lines = [SM_START] + [f"  <url><loc>{BASE}{INDEX_PATH[l]}</loc><lastmod>{lastmod}</lastmod>{alts}</url>" for l in LANGS]
    import map_page  # GTM-138: the map, with the generation date of the engine's data
    malts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{map_page.MAP_PATH[l]}"/>' for l in LANGS)
    malts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{map_page.MAP_PATH["en"]}"/>'
    mlast = map_page.load()[0]["generated_at"][:10]
    lines += [f"  <url><loc>{BASE}{map_page.MAP_PATH[l]}</loc><lastmod>{mlast}</lastmod>{malts}</url>" for l in LANGS]
    import sandbox_page  # GTM-167: which agents have a sandbox, with the latest reading date of its values
    salts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{sandbox_page.SANDBOX_PATH[l]}"/>' for l in LANGS)
    salts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{sandbox_page.SANDBOX_PATH["en"]}"/>'
    slast = sandbox_page.read_date(agents)
    smod = f"<lastmod>{slast}</lastmod>" if slast else ""
    lines += [f"  <url><loc>{BASE}{sandbox_page.SANDBOX_PATH[l]}</loc>{smod}{salts}</url>" for l in LANGS]
    import sandbox_section  # GTM-175: the «Sandbox» section, with the latest reading date of its templates
    xalts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{sandbox_section.SECTION_PATH[l]}"/>' for l in LANGS)
    xalts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{sandbox_section.SECTION_PATH["en"]}"/>'
    xlast = max((t["source"]["accessed_at"] for a in agents for t in (a.get("templates") or {}).values()), default=None)
    xmod = f"<lastmod>{xlast}</lastmod>" if xlast else ""
    lines += [f"  <url><loc>{BASE}{sandbox_section.SECTION_PATH[l]}</loc>{xmod}{xalts}</url>" for l in LANGS]
    dalts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{DAILY_PATH[l]}"/>' for l in LANGS)
    dalts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{DAILY_PATH["en"]}"/>'
    lines += [f"  <url><loc>{BASE}{DAILY_PATH[l]}</loc>{dalts}</url>" for l in LANGS]
    for a in agents:
        if not is_published(a):
            continue
        aid = a["agent"]["id"]
        aalts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{agent_path(l, aid)}"/>' for l in LANGS)
        aalts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{agent_path("en", aid)}"/>'
        lines += [f"  <url><loc>{BASE}{agent_path(l, aid)}</loc><lastmod>{date_modified(a)}</lastmod>{aalts}</url>" for l in LANGS]
    # GTM-223: the Control Baseline criterion page, and one page per published result.
    malts2 = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{MIN_PATH[l]}"/>' for l in LANGS)
    malts2 += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{MIN_PATH["en"]}"/>'
    mlast2 = max((rs[-1]["measured_at"] for rs in MIN_PUBLISHED.values()), default=None)
    mmod2 = f"<lastmod>{mlast2}</lastmod>" if mlast2 else ""
    lines += [f"  <url><loc>{BASE}{MIN_PATH[l]}</loc>{mmod2}{malts2}</url>" for l in LANGS]
    for fam in MIN_FAMILIES:  # GTM-232: the family pages, with or without results
        falts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{fam["path"][l]}"/>' for l in LANGS)
        falts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{fam["path"]["en"]}"/>'
        lines += [f"  <url><loc>{BASE}{fam['path'][l]}</loc>{falts}</url>" for l in LANGS]
    valts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{VERIFIED_PATH[l]}"/>' for l in LANGS)
    valts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{VERIFIED_PATH["en"]}"/>'
    lines += [f"  <url><loc>{BASE}{VERIFIED_PATH[l]}</loc>{valts}</url>" for l in LANGS]  # GTM-259
    lines.append(f"  <url><loc>{BASE}{SPEC_PATH}</loc></url>")  # GTM-277: English only, no alternates
    for rid, rs in MIN_PUBLISHED.items():
        ralts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{min_result_path(l, rid)}"/>' for l in LANGS)
        ralts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{min_result_path("en", rid)}"/>'
        lines += [f"  <url><loc>{BASE}{min_result_path(l, rid)}</loc><lastmod>{rs[-1]['measured_at']}</lastmod>{ralts}</url>" for l in LANGS]
    import templates_pages  # GTM-190: the template pages, hreflang EN<->ES, once they exist
    for path, group in templates_pages.sitemap_urls(templates_pages.load()):
        talts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{p}"/>' for l, p in group.items())
        talts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{group["en"]}"/>'
        lines.append(f"  <url><loc>{BASE}{path}</loc>{talts}</url>")
    import topic_pages  # GTM-198: orchestrators, Claude Code subagents and MCP servers, hreflang EN<->ES<->CA
    import videos_pages  # GTM-199: the videos index and each public video's page
    import academy  # GTM-230: the Academy page and the two lessons, only once Academy is open
    for path, group in topic_pages.sitemap_urls(topic_pages.load()) + videos_pages.sitemap_urls() + academy.sitemap_urls():
        palts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{p}"/>' for l, p in group.items())
        palts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{group["en"]}"/>'
        lines.append(f"  <url><loc>{BASE}{path}</loc>{palts}</url>")
    import reviewed_pages  # GTM-303: the «reviewed by RosmarOps» pages, indexable (Albert, 21-12)
    for path, group, last in reviewed_pages.sitemap_urls():
        ralts2 = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{BASE}{p}"/>' for l, p in group.items())
        ralts2 += f'<xhtml:link rel="alternate" hreflang="x-default" href="{BASE}{group["en"]}"/>'
        lines.append(f"  <url><loc>{BASE}{path}</loc><lastmod>{last}</lastmod>{ralts2}</url>")
    lines += [SM_END]
    xml = f.read_text(encoding="utf-8")
    if SM_START in xml:
        xml = xml[: xml.index(SM_START)] + "\n".join(lines) + xml[xml.index(SM_END) + len(SM_END):]
    else:
        xml = xml.replace("</urlset>", "\n".join(lines) + "\n</urlset>")
    f.write_text(xml, encoding="utf-8")


LLMS = "llms.txt"
# GTM-238: the source keeps the generators' markers (agent_lists.py and build_llms below); site/llms.txt is served
# without them, because a reader of the served text sees an HTML comment as text.
LLMS_SOURCE = ROOT / "observatory" / "data" / "llms.txt"
LL_START, LL_END = "<!-- observatory agents:start -->", "<!-- observatory agents:end -->"


def llms_served(txt):
    """The served llms.txt: the source without the generators' markers (their content stays)."""
    import agent_lists
    txt = re.sub(r"^(?:%s|%s)\n" % (re.escape(LL_START), re.escape(LL_END)), "", txt, flags=re.M)
    return agent_lists.MARKER.sub(lambda m: m.group(3), txt)


def build_llms(agents, t_en, save_source=True):
    """Keep one llms.txt line per published agent page, between markers, after the observatory line, in the source;
    then write the served copy without markers. A build into another folder (--out, tests) leaves the source alone."""
    f = LLMS_SOURCE
    if not f.exists():
        return
    txt = f.read_text(encoding="utf-8")
    import map_page  # GTM-138
    lines = [LL_START, f"- [{map_page.load()[2]['texts']['en']['title'].split(' · ')[0]}]({BASE}{map_page.MAP_PATH['en']}): each scored agent's default class from A to D, its six axes and its factory score, from the engine's data at each release"]
    for a in agents:
        if is_published(a):
            ag = a["agent"]
            h1 = t_en.text(h1_key(ag), agent=ag["name"])
            lines.append(f"- [{h1}]({BASE}{agent_path('en', ag['id'])}): observatory page, with its data at {BASE}{JSON_BASE}{ag['id']}.json")
    import templates_pages  # GTM-190: the three questions with their URL, once the pages exist
    lines += templates_pages.llms_lines(templates_pages.load())
    import topic_pages  # GTM-198: the three questions, each with its one-sentence answer
    lines += topic_pages.llms_lines(topic_pages.load())
    import sandbox_section  # GTM-251: the sandbox guide
    lines.append(sandbox_section.LLMS_LINE)
    import videos_pages  # GTM-199
    lines += videos_pages.llms_lines()
    import reviewed_pages  # GTM-303
    lines += reviewed_pages.llms_lines()
    lines.append(LL_END)
    block = "\n".join(lines)
    if LL_START in txt:
        txt = txt[: txt.index(LL_START)] + block + txt[txt.index(LL_END) + len(LL_END):]
    else:
        anchor = "- Observatory: what each AI coding agent can do on your computer"
        i = txt.index(anchor)
        j = txt.index("\n", i)
        txt = txt[: j + 1] + block + "\n" + txt[j + 1:]
    if save_source and f.read_text(encoding="utf-8") != txt:
        f.write_text(txt, encoding="utf-8")
    served = llms_served(txt)
    out = SITE / LLMS
    if not out.exists() or out.read_text(encoding="utf-8") != served:
        out.write_text(served, encoding="utf-8")


def build_daily_shells(cats):
    """Page shells and texts for the daily synopsis mu-plugin (GTM-23). Only @@MARKERS@@ are filled in PHP."""
    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    alternates = {"en": "@@ALT_EN@@", "es": "@@ALT_ES@@", "ca": "@@ALT_CA@@"}
    for lang in LANGS:
        t = T(cats[lang])
        html_ = page(lang, t, path="@@PATH@@", title="@@TITLE@@", description="@@DESCRIPTION@@",
                     alternates=alternates, jsonld=[], body="@@BODY@@", noindex=False,
                     extra_head=['<link rel="alternate" type="application/rss+xml" title="@@RSS_TITLE@@" href="@@RSS_PATH@@">'])
        for m in ["@@TITLE@@", "@@DESCRIPTION@@", "@@PATH@@", "@@ALT_EN@@", "@@ALT_ES@@", "@@ALT_CA@@", "@@BODY@@", "@@RSS_TITLE@@", "@@RSS_PATH@@"]:
            if m not in html_:
                sys.exit(f"daily shell {lang}: marker {m} missing after escaping")
        (DAILY_DIR / f"shell-{lang}.html").write_text(html_, encoding="utf-8")
    texts = {l: {k: cats[l][k] for k in DAILY_KEYS} for l in LANGS}
    texts["_paths"] = DAILY_PATH
    # GTM-89: which agent files the mu-plugin reads, which agent pages are published (their links), and where they live.
    texts["_agents"] = sorted(a["agent"]["id"] for a in load_agents())
    texts["_published"] = sorted(a["agent"]["id"] for a in load_agents() if is_published(a))
    texts["_index_paths"] = INDEX_PATH
    (DAILY_DIR / "i18n.json").write_text(json.dumps(texts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# GTM-105: the map data (schema v1.8) stays out of the published JSON until the advisor has checked a sample and the
# map views are signed; it lives only in observatory/data/agents/ for now.
UNPUBLISHED = ("surfaces", "reads_from")
UNPUBLISHED_AGENT = ("sources", "notes")  # GTM-106: notes wait for their signed texts


def build_data(agents):
    agents = [{k: ({kk: vv for kk, vv in v.items() if kk not in UNPUBLISHED_AGENT} if k == "agent" else v)
               for k, v in a.items() if k not in UNPUBLISHED} for a in agents]
    for a in agents:
        write(JSON_BASE + a["agent"]["id"] + ".json", json.dumps(a, ensure_ascii=False, indent=2) + "\n")
    write(JSON_BASE + "data.json", json.dumps({"schema_version": 1, "agents": agents}, ensure_ascii=False, indent=2) + "\n")



DL_PLUGIN = ROOT / "wp" / "mu-plugins" / "rosmarops-downloads.php"
DL_START, DL_END = "// observatory:published-start", "// observatory:published-end"


def build_download_sources(agents):
    """GTM-111: the ?from= values of the published agent pages, in the download counter's closed list. The same
    test as the download buttons (is_published), so a published page never counts as "other". Each published page
    has two values: observatory-<id> (the button in the RosmarOps section) and observatory-<id>-top (the button below
    «In short»)."""
    text = DL_PLUGIN.read_text(encoding="utf-8")
    head, rest = text.split(DL_START, 1)
    _, tail = rest.split(DL_END, 1)
    ids = sorted(a["agent"]["id"] for a in agents if is_published(a))
    body = " (generated by observatory/build.py from PUBLISHED_AGENT_PAGES; do not edit by hand)\n"
    # The page has the button twice (GTM-278): below «In short» with -top, and in the RosmarOps section without it.
    body += "".join(f"\t'observatory-{i}',\n\t'observatory-{i}-top',\n" for i in ids)
    new = head + DL_START + body + "\t" + DL_END + tail
    if new != text:
        DL_PLUGIN.write_text(new, encoding="utf-8")



# GTM-114: «About RosmarOps» served from the repository (site/_static/, mapped to its WordPress addresses by
# wp/htaccess-static.txt). The text is wp/pages/*.html, whose agent lists agent_lists.render() keeps current. The
# sixth element is the page's description (meta description and og:description), written here, not taken from the
# page's first sentence (GTM-313, signed by Albert on 27-12).
ABOUT_PAGES = {
    "en": ("about-en.html", "/blog/about/", "About RosmarOps", "en_US", "RosmarOps logo",
           "RosmarOps shows what the AI agents on your computer can do, and measures in public how much control products that put agents to work give you. Free and open source."),
    "es": ("que-es-rosmarops-es.html", "/es/blog/que-es-rosmarops/", "Qué es RosmarOps", "es_ES", "Logotipo de RosmarOps",
           "RosmarOps te muestra qué pueden hacer los agentes de IA de tu ordenador, y mide en público cuánto control te dan los productos que ponen agentes a trabajar. Gratis y de código abierto."),
    "ca": ("que-es-rosmarops-ca.html", "/ca/blog/que-es-rosmarops/", "Què és RosmarOps", "ca_ES", "Logotip de RosmarOps",
           "RosmarOps et mostra què poden fer els agents d'IA del teu ordinador, i mesura en públic quant control et donen els productes que posen agents a treballar. Gratuït i de codi obert."),
}
ABOUT_NAV = {
    "en": ('<a href="/blog/">Blog</a><a href="/blog/about/">About</a><a href="/observatory/">Observatory</a><a href="/sandbox/">Sandbox</a><a href="/methodology/">Methodology</a><a href="/faq/">FAQ</a>',
           '<a href="/videos/">Videos</a><a href="/privacy/">Privacy</a><a href="/legal-notice/">Legal notice</a><a href="/terms/">Terms</a><a href="#" data-cc="show-preferencesModal">Cookie settings</a>', "/"),
    "es": ('<a href="/es/blog/">Blog</a><a href="/es/blog/que-es-rosmarops/">Acerca de</a><a href="/es/observatorio/">Observatorio</a><a href="/es/sandbox/">Sandbox</a><a href="/es/metodologia/">Metodología</a><a href="/es/preguntas-frecuentes/">Preguntas</a>',
           '<a href="/es/videos/">Vídeos</a><a href="/es/privacidad/">Privacidad</a><a href="/es/aviso-legal/">Aviso legal</a><a href="/es/terminos/">Términos</a><a href="#" data-cc="show-preferencesModal">Configurar cookies</a>', "/es/"),
    "ca": ('<a href="/ca/blog/">Bloc</a><a href="/ca/blog/que-es-rosmarops/">Quant a</a><a href="/ca/observatori/">Observatori</a><a href="/ca/sandbox/">Sandbox</a><a href="/ca/metodologia/">Metodologia</a><a href="/ca/preguntes-frequents/">Preguntes</a>',
           '<a href="/ca/videos/">Vídeos</a><a href="/ca/privadesa/">Privadesa</a><a href="/ca/avis-legal/">Avís legal</a><a href="/ca/termes/">Termes</a><a href="#" data-cc="show-preferencesModal">Configura les galetes</a>', "/ca/"),
}
ABOUT_SWITCH_LABEL = {"en": "English", "es": "Español", "ca": "Català"}


def about_file(lang):
    """The file of a language's page in site/_static/."""
    return f"about-{lang}.html"


def _about_body(src):
    """WordPress block markup to the HTML WordPress shows: no block comments, and the apostrophes WordPress curls."""
    body = re.sub(r"<!--.*?-->", "", src, flags=re.S)
    body = re.sub(r' class="wp-block-[a-z-]+"', "", body)
    body = re.sub(r"\n\s*\n+", "\n", body).strip()
    parts = re.split(r"(<[^>]+>)", body)  # only text between tags, never attributes
    return "".join(p if p.startswith("<") else re.sub(r"(?<=\w)'(?=\w)", "’", p) for p in parts)


# GTM-322: the page in layers (UXR-14, signed by Albert on 01-01-2027). The three drawings are copied as they are in
# the UXR-14 sheet (B.1): the only icons on the public web, because they are the language of the report's map. They are
# decorative; the meaning is in each block's title. In the source, <!-- about:drawing-N --> marks where each goes.
ABOUT_DRAWINGS = [
    '<svg viewBox="0 0 160 100" aria-hidden="true" focusable="false"><path d="M46 50C80 50 84 20 116 20" stroke="#C2381C" stroke-width="4" fill="none"/><path d="M46 50H116" stroke="#B07A00" stroke-width="2.5" fill="none"/><path d="M46 50C80 50 84 80 116 80" stroke="#8A867D" stroke-width="1.5" fill="none"/><rect x="12" y="33" width="34" height="34" rx="8" fill="#fff" stroke="#1B1A18" stroke-width="2.5"/><path d="M22 44l6 6-6 6M31 57h6" fill="none" stroke="#1B1A18" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="124" cy="20" r="6" fill="#fff" stroke="#C2381C" stroke-width="2.5"/><path d="M130 20h13v6M137 20v4" fill="none" stroke="#C2381C" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M119 38h13l7 7v17h-20z" fill="#fff" stroke="#B07A00" stroke-width="2.5" stroke-linejoin="round"/><rect x="118" y="70" width="24" height="20" rx="5" fill="#fff" stroke="#8A867D" stroke-width="2.5"/></svg>',
    '<svg viewBox="0 0 160 100" aria-hidden="true" focusable="false"><path d="M46 50H92" stroke="#2E8B57" stroke-width="3" stroke-dasharray="2 6" stroke-linecap="round"/><path d="M98 36V64" stroke="#2E8B57" stroke-width="5"/><rect x="12" y="33" width="34" height="34" rx="8" fill="#fff" stroke="#1B1A18" stroke-width="2.5"/><path d="M22 44l6 6-6 6M31 57h6" fill="none" stroke="#1B1A18" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M119 38h13l7 7v17h-20z" fill="#fff" stroke="#1B1A18" stroke-width="2.5" stroke-linejoin="round"/></svg>',
    '<svg viewBox="0 0 160 100" aria-hidden="true" focusable="false"><rect x="10" y="14" width="82" height="60" rx="7" fill="#F6F5F2" stroke="#1B1A18" stroke-width="4"/><path d="M44 76h14l3 11H41z" fill="#D9D5CC"/><path d="M34 89h34" stroke="#D9D5CC" stroke-width="4" stroke-linecap="round"/><path d="M58 44H84" stroke="#1B1A18" stroke-width="2.5"/><path d="M84 32V56" stroke="#1B1A18" stroke-width="5"/><path d="M102 44H118" stroke="#8A867D" stroke-width="2.5" stroke-dasharray="2 6" stroke-linecap="round"/><rect x="22" y="27" width="34" height="34" rx="8" fill="#fff" stroke="#1B1A18" stroke-width="2.5"/><path d="M32 38l6 6-6 6M41 51h6" fill="none" stroke="#1B1A18" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><rect x="122" y="32" width="28" height="24" rx="6" fill="#fff" stroke="#8A867D" stroke-width="2.5"/></svg>',
]
ABOUT_CSS = """
/* UXR-14: the page in layers. The two colours that change to the design system's: --muted and the link on hover. */
:root{--brand:#2346B8;--muted:#4F4C46}a:hover{color:var(--brand)}
:focus-visible{outline:3px solid var(--brand);outline-offset:2px;border-radius:4px}
main .wrap{gap:48px;padding-top:32px}
.min{display:flex;flex-direction:column;gap:20px}
.min h1{max-width:900px;font-size:52px;line-height:1.08;font-weight:700;letter-spacing:-.02em;color:var(--ink);text-wrap:balance}
.btn{display:inline-flex;align-items:center;min-height:52px;padding:16px 24px;border-radius:12px;background:var(--ink);color:#fff;font-size:17px;line-height:1;font-weight:600;text-decoration:none}
.btn:hover{color:#fff}.btn:focus-visible{border-radius:12px}
.sep{margin:0;border-top:1px solid var(--line);padding-top:16px;font-size:15px;line-height:1.5;color:var(--ink2)}
.bls{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin:8px 0;padding:0;list-style:none;font-size:inherit;line-height:inherit}
.bl{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:24px;display:flex;flex-direction:column;gap:8px}
.bl svg{display:block;width:192px;height:120px;margin:0 auto 8px}
.bl b{font-size:18px;line-height:1.3;font-weight:700;color:var(--ink)}.bl .d{font-size:16px;line-height:1.55;color:var(--ink2)}
.layout{display:flex;flex-wrap:wrap;gap:40px;align-items:flex-start}
.toc{flex:0 0 200px;display:flex;flex-direction:column;gap:20px;font-size:15px;line-height:1.4;position:sticky;top:16px}
.toc p{margin:0 0 -8px;font-size:13px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.tg ul{list-style:none;margin:8px 0 0;padding:0;display:flex;flex-direction:column;gap:8px;font-size:15px;line-height:1.4}.tg .g{font-weight:700}
.secs{flex:1 1 600px;min-width:0;display:flex;flex-direction:column;gap:48px}
.gr{display:flex;flex-direction:column;gap:12px}
.gt{margin:0 0 4px;font-size:30px;line-height:1.2;font-weight:700;letter-spacing:-.01em;text-transform:none;color:var(--ink);scroll-margin-top:16px}
.sx{background:var(--card);border:1px solid var(--line);border-radius:12px}
.sx>summary{display:grid;grid-template-columns:minmax(0,1fr) 20px;column-gap:16px;row-gap:4px;padding:20px 24px;cursor:pointer;list-style:none;border-radius:12px}
.sx>summary::-webkit-details-marker{display:none}
.sx h3,.sx .h{font-size:22px;line-height:1.25;font-weight:700;letter-spacing:0;text-transform:none;color:var(--ink);margin:0}
.sx .r{grid-column:1;font-size:16px;line-height:1.5;color:var(--ink2)}
.sx>summary::after{content:"";grid-column:2;grid-row:1;align-self:center;justify-self:center;width:9px;height:9px;border:solid var(--ink);border-width:0 2px 2px 0;transform:rotate(45deg) translate(-2px,-2px)}
.sx[open]>summary::after{transform:rotate(-135deg) translate(-2px,-2px)}
.sx>summary:hover h3,.sx>summary:hover .h{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:4px}
.sx>summary:focus-visible{outline:3px solid var(--brand);outline-offset:2px;border-radius:12px}
.sx .b{margin:0 24px;padding:20px 0 24px;border-top:1px solid var(--line);scroll-margin-top:120px}
.tocm{display:none}
@media (max-width:880px){
main .wrap{gap:32px;padding-top:16px}.min{gap:16px}.lead{font-size:17px;line-height:1.5}.min h1{font-size:34px}
.bls{grid-template-columns:minmax(0,1fr);gap:8px;margin:0}
.bl{display:grid;grid-template-columns:96px minmax(0,1fr);column-gap:16px;align-items:center;padding:8px 16px 8px 12px;border-radius:12px}
.bl svg{width:96px;height:60px;margin:0}.bl b{font-size:17px}.bl .d{display:none}
.toc{display:none}.tocm{display:block;width:100%}.tocm nav{display:flex;flex-direction:column;gap:0;padding:4px 16px 12px;font-size:16px}
.tocm a{display:block;padding:10px 0;min-height:44px;line-height:1.5}.tocm .tg+.tg{border-top:1px solid var(--line);margin-top:8px;padding-top:8px}.tocm .tg ul{margin:0;gap:0;font-size:16px}
.layout{gap:32px}.secs{flex:1 1 100%;gap:32px}.gt{margin:0;font-size:24px}
.sx>summary{padding:16px;column-gap:12px}.sx h3,.sx .h{font-size:20px}.sx .b{margin:0 16px;padding:16px 0 20px}.sx .b.doc,.sx .b.doc ul{font-size:17px}
}
@media print{.sx::details-content{content-visibility:visible;block-size:auto}}
/* UXR-14 H.1 (block 704): each block in the colour of its idea, a 4 px band and a soft background behind the drawing */
.bl{position:relative;overflow:hidden;border:0;padding:25px}
.bl::before{content:"";position:absolute;inset:0 0 auto;height:4px;background:var(--c);z-index:1}
.bl::after{content:"";position:absolute;inset:0;border:1px solid var(--line);border-top:0;border-radius:inherit;pointer-events:none}
.bl:nth-child(1){--c:#C2381C;--t:#FDECE7}.bl:nth-child(2){--c:#2E8B57;--t:#E8F5EE}.bl:nth-child(3){--c:#2346B8;--t:#E6ECFB}
.bl svg{box-sizing:content-box;width:192px;height:120px;margin:-25px -25px 8px;padding:25px calc((100% + 50px - 192px)/2) 0;background:var(--t)}
@media (max-width:880px){.bl{padding:9px 17px 9px 13px}.bl svg{width:96px;height:60px;margin:-9px 0 -9px -13px;padding:9px 6px 9px 7px}}
@media print{.bl,.bl::before,.bl svg{print-color-adjust:exact}}
/* UXR-14 H.3: one accent, brand, on the group titles and on the group names of the index */
.gt{position:relative}.gt::before{content:"";position:absolute;left:0;top:-12px;width:32px;height:4px;background:var(--brand)}
.tg .g{position:relative}.tg .g::before{content:"";position:absolute;left:-12px;top:50%;width:4px;height:14px;margin-top:-7px;background:var(--brand)}
"""


def _about_drawings(src):
    return re.sub(r"<!-- about:drawing-([123]) -->", lambda m: ABOUT_DRAWINGS[int(m.group(1)) - 1], src)


def build_static_about():
    css = (SITE / "ca" / "privadesa" / "index.html").read_text(encoding="utf-8")
    style = css[css.index('<link rel="stylesheet"'):css.index("</head>")]
    out = SITE / "_static"
    out.mkdir(parents=True, exist_ok=True)
    for lang, (src, path, title, locale, alt, desc) in ABOUT_PAGES.items():
        body = _about_body(_about_drawings((ROOT / "wp" / "pages" / src).read_text(encoding="utf-8")))
        url = "https://rosmarops.com" + path
        nav, extra, home = ABOUT_NAV[lang]
        switch = "".join(f'<a href="{ABOUT_PAGES[o][1]}" hreflang="{o}" lang="{o}" aria-label="{ABOUT_SWITCH_LABEL[o]}">{o.upper()}</a>'
                         for o in ABOUT_PAGES if o != lang)
        alts = "".join(f'<link rel="alternate" hreflang="{o}" href="https://rosmarops.com{ABOUT_PAGES[o][1]}">\n' for o in ABOUT_PAGES)
        ld = json.dumps({"@context": "https://schema.org", "@type": "AboutPage", "@id": url + "#page", "url": url, "name": title,
                         "inLanguage": lang, "isPartOf": {"@id": "https://rosmarops.com/#website"}}, ensure_ascii=False)
        e = lambda s: html.escape(s, quote=True)
        page = f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} — RosmarOps</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">
{alts}<link rel="alternate" hreflang="x-default" href="https://rosmarops.com{ABOUT_PAGES['en'][1]}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="RosmarOps">
<meta property="og:title" content="{e(title)} — RosmarOps">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="{locale}">
<meta property="og:image" content="https://rosmarops.com/assets/brand/rosmarops-social.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{e(alt)}">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{ld}</script>
{style.replace('</style>', ABOUT_CSS + '</style>', 1)}</head>
<body>
<header><div class="wrap">
<a href="{home}"><img src="/assets/brand/rosmarops-logo.png?v=2" srcset="/assets/brand/rosmarops-logo.png?v=2 1x, /assets/brand/rosmarops-logo@2x.png?v=2 2x" width="542" height="90" alt="RosmarOps"></a>
<nav>{nav}{switch}</nav>
</div></header>

<main><div class="wrap">
{body}
</div></main>

<footer><div class="wrap">
<nav>{nav}{switch}{extra}</nav>
</div></footer>
<script src="/assets/consent/cookieconsent.umd.js?v=3.1.0" defer></script>
<script src="/assets/consent/consent.js?v=5" defer></script><script src="/assets/visits/visits.js?v=5" defer></script>
</body>
</html>
"""
        import academy  # GTM-230: «Academy» in the header menu once RosmarOps Academy is open
        page = academy.nav(page, lang)
        (out / about_file(lang)).write_text(page, encoding="utf-8")


VISITS_START, VISITS_END = "// static:pages-start", "// static:pages-end"


def build_visit_static_pages():
    """GTM-314: the addresses served from site/_static/ and their files, in the visit counter (ROSMAROPS_VISITS_STATIC
    in the mu-plugin), from ABOUT_PAGES. The counter looks for index.html at the address of a page, and these pages
    have none: without this list their visits are counted as "other"."""
    text = DL_PLUGIN.read_text(encoding="utf-8")
    head, rest = text.split(VISITS_START, 1)
    _, tail = rest.split(VISITS_END, 1)
    body = " (generated by observatory/build.py from ABOUT_PAGES; do not edit by hand)\n"
    body += "".join(f"\t'{entry[1]}' => '{about_file(lang)}',\n" for lang, entry in ABOUT_PAGES.items())
    new = head + VISITS_START + body + "\t" + VISITS_END + tail
    if new != text:
        DL_PLUGIN.write_text(new, encoding="utf-8")


# ---------------------------------------------------------------- map (GTM-138)

def build_map(lang, t, agents):
    """The Observatory map (GTM-138), published by Albert on 12-11: indexable, in the sitemap and llms.txt, linked from
    the home and the Observatory index. Data and texts in observatory/map_page.py."""
    import map_page
    T, body = map_page.body(lang, t, [a["agent"] for a in agents])
    shown = map_page.load()[0]["generated_at"][:10]  # GTM-238 §4: the date the page shows («…on 26 November 2026»)
    jsonld = [dataset_ld(T["b1.h1"], T["description"], BASE + map_page.MAP_PATH[lang], lang, date=shown,
                         downloads=[BASE + JSON_BASE + "data.json"])]
    html_out = page(lang, t, path=map_page.MAP_PATH[lang], title=T["title"], description=T["description"],
                    alternates=map_page.MAP_PATH, jsonld=jsonld, body=body, noindex=False, modified=shown,
                    extra_head=[f"<style>{map_page.CSS}</style>"],
                    og_image=f"map-social-{lang}.png", og_image_alt=T["b1.h1"])  # GTM-152, made by observatory/map_social.py
    html_out = html_out.replace('<main><div class="wrap">\n' + body + '\n</div></main>', "<main>\n" + body + "\n</main>", 1)
    html_out = html_out.replace("</body>", map_page.SCRIPT + "\n</body>", 1)
    write(map_page.MAP_PATH[lang], html_out)

# ---------------------------------------------------------------- sandbox comparison (GTM-167)

def build_sandbox(lang, t, agents):
    """«Which AI coding agents have a sandbox» (GTM-167): indexable, in the sitemap, linked from the Observatory index
    and from the glossary entry «Sandbox». Data from the protections field of each agent file; texts in
    observatory/i18n/sandbox.json."""
    import sandbox_page
    by_id = {a["agent"]["id"]: a for a in agents}
    T, body = sandbox_page.body(lang, agents, lambda aid: agent_path(lang, aid) if is_published(by_id[aid]) else None)
    html_out = page(lang, t, path=sandbox_page.SANDBOX_PATH[lang], title=T["title"], description=T["lead"],
                    alternates=sandbox_page.SANDBOX_PATH, jsonld=[], body=body, noindex=False)
    write(sandbox_page.SANDBOX_PATH[lang], html_out)


# ---------------------------------------------------------------- Control Baseline (GTM-223)

def min_results():
    """Published results by id, oldest first (vendor.publish_after on or before the day of the build)."""
    import minimum
    return minimum.published(minimum.load(MIN_DATA), BUILD_DAY)


def min_cta(lang, t, cls):
    """GTM-258 (signed by Albert, 30-11 19:33; vigil docs/research/2026-11-30-captacion-tres-firmas.md §1): the line that
    invites to download RosmarOps, just before the GitHub line and with its class. The words of minimum.cta.link are
    linked to the home of the page's language; they must be in minimum.cta exactly once, or the build stops."""
    text, link = t.raw("minimum.cta"), t.raw("minimum.cta.link")
    if text.count(link) != 1:
        raise SystemExit(f"minimum.cta ({lang}) must contain minimum.cta.link once")
    home = {"en": "/", "es": "/es/", "ca": "/ca/"}[lang]
    e, l = esc(text), esc(link)
    return f'<p class="{cls}">' + e.replace(l, f'<a href="{home}">{l}</a>') + "</p>"


def min_conflict(t, rid):
    """A conflict-of-interest note for one product, shown next to the owner sentence on its result page. It exists only
    when the catalog has the key minimum.x.conflict.<product id>: there is no field for it in the result file, so a
    product without the key keeps its page as it was. Used where the product's vendor also makes a tool RosmarOps is
    built with, so the reader sees that tie on the page itself."""
    key = "minimum.x.conflict." + rid
    return f'\n<p class="disclaimer">{t(key)}</p>' if key in t.c else ""


def min_result_path(lang, rid):
    return MIN_PATH[lang] + rid + "/"


def min_self(r):
    return r["applies"]["runs_on"]["value"] == "user_machine"


def min_where(r):
    """Where its agents run, as the catalog keys name it: self, cloud or (GTM-256, F2 unknown) unknown."""
    return {"user_machine": "self", "vendor_cloud": "cloud", "unknown": "unknown"}[r["applies"]["runs_on"]["value"]]


def min_use(t, r):
    if min_self(r):
        return t("minimum.use.self")
    if min_where(r) == "unknown":  # GTM-256: no public source says where it runs; no plan is named
        return t("minimum.use.unknown")
    # A product in the vendor's cloud with no named plan to cite has an empty tested_plan: the sentence then names no
    # plan (vigil docs/research/2026-11-27-minimo-de-control-fichas-de-familia.md §5).
    return t("minimum.use.cloud", plan=r["tested_plan"]) if r["tested_plan"] else t("minimum.use.cloud.noplan")


def min_vendor(t, r, link=True):
    v = r["vendor"]
    if v["reply"] == "none":
        return t("minimum.v.none", fecha=t.date(v["notified_at"]))
    key = {"received": "minimum.v.received", "changed_product": "minimum.v.changed", "disputed": "minimum.v.disputed"}[v["reply"]]
    text = t(key, fecha=t.date(v["reply_at"]))
    if link and v["reply"] == "disputed":  # f.3: the vendor's public reply is linked next to the result
        text = f'<a href="{esc(v["reply_url"])}" rel="noopener">{text}</a>'
    return text


def min_row_lines(lang, t, a):
    """The line(s) under a product's row on the Observatory index, one per published result (row.line, or row.line.use
    when it has two or more)."""
    import minimum
    res = [(rid, rs[-1]) for rid, rs in sorted(MIN_PUBLISHED.items())
           if minimum.owner_agent(rid, {a["agent"]["id"]}) == a["agent"]["id"]]
    out = []
    for rid, r in res:
        kw = {"n": str(r["met"]), "t": str(r["total"]), "fecha": t.date(r["measured_at"])}
        if len(res) > 1:
            text = t("minimum.row.line.use", forma=t.text("minimum.row.use." + min_where(r)), **kw)
        else:
            text = t("minimum.row.line", **kw)
        out.append(f'<p class="co-meta"><a href="{min_result_path(lang, rid)}">{text}</a></p>')
    return "".join(out)


def min_first_sentence(s):
    i = s.find(". ")
    return s if i < 0 else s[: i + 1]


def min_title(t, h1):
    return h1 + " · " + t.text("index.title").split(" · ")[-1]


def min_crumbs(lang, t, *rest):
    parts = [f'<a href="{INDEX_PATH[lang]}">{t("site.nav.observatory")}</a>'] + list(rest)
    return f'<p class="crumbs"><img src="/assets/brand/observatory/observatory-mark.svg" width="24" height="24" alt="">{" › ".join(parts)}</p>'


def min_toc(t, items, labels=None):
    """items: (anchor, catalog key); labels: {anchor: text already escaped} for h2 that come from data (GTM-232)."""
    labels = labels or {}
    return (f'<nav class="toc" aria-label="{t("agent.toc")}"><p>{t("agent.toc")}</p>'
            + "".join(f'<a href="#{h}">{labels[h] if h in labels else t(k)}</a>' for h, k in items) + "</nav>")


def min_table(heads, rows, widths=None):
    """A table with the Observatory's own component: the header cells are reused as data-label for 390. widths (in %)
    go in a colgroup like the agent pages' tables, which the CSS ignores below 700 px."""
    th = "".join(f'<th scope="col">{h}</th>' for h in heads)
    cols = ("<colgroup>" + "".join(f'<col style="width:{w}%">' for w in widths) + "</colgroup>") if widths else ""
    body = ""
    for r in rows:
        body += "<tr>" + f'<th scope="row">{r[0]}</th>' + "".join(f'<td data-label="{heads[i + 1]}">{c}</td>' for i, c in enumerate(r[1:])) + "</tr>"
    return f'<div class="box tablebox"><table>{cols}\n<thead><tr>{th}</tr></thead>\n<tbody>{body}</tbody></table></div>'


# GTM-238 §3: the Organization of the home, as the index Dataset already names it, and the Observatory data licence
# the web already declares (the index Dataset and «The data is open»).
ORG = {"@type": "Organization", "@id": "https://rosmarops.com/#org", "name": "RosmarOps", "url": "https://rosmarops.com/"}
CC_BY = "https://creativecommons.org/licenses/by/4.0/"


def dataset_ld(name, description, url, lang, date=None, downloads=(), about=None, licence=CC_BY):
    """A schema.org Dataset (GTM-238 §3). date is the date the page shows (its dateModified, §4); downloads are the
    addresses of its JSON files; about names the product a result is about."""
    d = {"@context": "https://schema.org", "@type": "Dataset", "@id": url + "#dataset", "name": name}
    if description:
        d["description"] = description
    d.update({"url": url, "inLanguage": lang, "creator": ORG})
    if date:
        d["dateModified"] = date
    if licence:
        d["license"] = licence
    if about:
        d["about"] = {"@type": "SoftwareApplication", "name": about}
    if downloads:
        d["distribution"] = [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": u} for u in downloads]
    return d


def min_latest_urls(latest):
    """The latest.json of each published result, in the order of the results table (GTM-238 §3)."""
    return [BASE + MIN_JSON + r["candidate"]["id"] + "/latest.json"
            for r in sorted(latest, key=lambda r: (r["candidate"]["name"].lower(), r["candidate"]["id"]))]


def min_breadcrumbs(lang, t, items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": BASE + u} for i, (n, u) in enumerate(items)]}


def min_verified(r):
    """GTM-259: a result is Verified while it passes, every criterion that applies has a test of our own (schema v3),
    and it has not expired. Only the latest published result of a product counts."""
    applies = [c for c in r["criteria"] if c["result"] != "not_applicable"]
    return bool(r["passes"]) and all(c.get("test") for c in applies) and not min_is_expired(r)


def build_min_badges():
    """GTM-259: one badge per product with a published result, and no other (site/observatory/ is rebuilt from scratch
    on every build, so a badge that should not exist is never left behind)."""
    import badge
    out = SITE / BADGE_DIR.strip("/")
    out.mkdir(parents=True, exist_ok=True)
    for rid, rs in MIN_PUBLISHED.items():
        r = rs[-1]
        (out / f"{rid}.svg").write_text(badge.svg(r["measured_at"] if min_verified(r) else None), encoding="utf-8")


def min_badge_markdown(rid):
    return (f"[![RosmarOps Control Baseline]({BASE}{BADGE_DIR}{rid}.svg)]"
            f"({BASE}{min_result_path('en', rid)})")


def min_gap_section(t, r):
    """GTM-259: «What's missing for Verified», right after the criteria table of a result page: each criterion without a
    yes (no answer: the documentation has to say it; no: the product has to change), then the ones met still without a
    test of our own. A Verified result shows instead until when, and the badge to show it."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    rid = r["candidate"]["id"]
    if min_verified(r):
        body = (f'<p>{k("gap.none", fecha=t.date(r["expires_at"]))}</p>\n<p>{k("gap.badge")}</p>\n'
                f"<pre><code>{esc(min_badge_markdown(rid))}</code></pre>")
    else:
        items = []
        for c in r["criteria"]:
            if c["result"] in ("unknown", "no"):
                crit = Markup(c["id"] + " · " + t("minimum." + c["id"] + ".name"))
                items.append(k("gap." + c["result"], criterio=crit, texto=Markup(t("minimum." + c["id"] + ".text"))))
        untested = [c["id"] for c in r["criteria"] if c["result"] == "yes" and not c.get("test")]
        if untested:
            items.append(k("gap.untested", lista=", ".join(untested)))
        body = '<ul class="plain">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
    return f"""<section id="gap" class="box panel" aria-labelledby="gap-h">
<h2 id="gap-h">{k("gap.h2")}</h2>
<p>{k("gap.intro")}</p>
{body}
</section>"""


def build_min_verified(lang, t):
    """GTM-259: the rules of «Verified», the badge, and the products Verified today (or minimum.verified.none)."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    now = sorted((rs[-1] for rs in MIN_PUBLISHED.values() if min_verified(rs[-1])),
                 key=lambda r: (r["candidate"]["name"].lower(), r["candidate"]["id"]))
    if now:
        products = '<ul class="plain">' + "".join(
            f'<li><a href="{min_result_path(lang, r["candidate"]["id"])}">{esc(r["candidate"]["name"])}</a></li>' for r in now) + "</ul>"
    else:
        products = f'<p>{k("verified.none")}</p>'
    rules = "<ol>" + "".join(f'<li>{k("verified.r" + str(i))}</li>' for i in range(1, 8)) + "</ol>"
    body = f"""<div class="layout">
<article class="article">
<section>
{min_crumbs(lang, t, f'<a href="{MIN_PATH[lang]}">{k("crumb")}</a>', k("verified.h1"))}
<h1>{k("verified.h1")}</h1>
<p class="lead">{k("verified.lead")}</p>
{rules}
</section>
<section id="badge" aria-labelledby="badge-h">
<h2 id="badge-h">{k("verified.badge.h2")}</h2>
<p>{k("verified.badge.text")}</p>
{products}
</section>
</article>
</div>"""
    path = VERIFIED_PATH[lang]
    h1 = t.text("minimum.verified.h1")
    jsonld = [min_breadcrumbs(lang, t, [(t.text("index.breadcrumb_home"), t.text("site.home_url")), (t.text("site.nav.observatory"), INDEX_PATH[lang]),
                                        (t.text("minimum.crumb"), MIN_PATH[lang]), (h1, path)])]
    write(path, page(lang, t, path=path, title=min_title(t, h1), description=t.text("minimum.verified.lead"),
                     alternates=VERIFIED_PATH, jsonld=jsonld, body=body, noindex=False))


def spec_inline(s):
    """GTM-277: **bold**, *italic*, `code` and the two addresses of the text as links; nothing else is rewritten."""
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*(\S.*?)\*(?![*\w])", r"<em>\1</em>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    for text, href in SPEC_LINKS:
        if s.count(text) > 1:
            raise SystemExit(f"spec: {text!r} appears more than once in a line")
        s = s.replace(text, f'<a href="{href}" rel="noopener">{text}</a>')
    if "*" in s or "`" in s:
        raise SystemExit(f"spec: markup left in {s!r}")
    return s


def spec_html(text):
    """(h1, body) of the specification. The text keeps its own lines: a bold first line is the h1, «### » an h2, «- » a
    list item (and «  - » one inside the item above), «1. » an ordered item, any other line a paragraph. Anything else
    stops the build: the text is published as it is signed, or not at all."""
    lines = text.split("\n")
    first = lines[0]
    if not (first.startswith("**") and first.endswith("**")):
        raise SystemExit("spec: the first line is not the bold title")
    h1 = first[2:-2]
    out, stack, sec = [], [], 0  # stack: open lists, as (tag, has open li)

    def close(depth=0):
        while len(stack) > depth:
            tag = stack.pop()
            out.append(f"</li></{tag}>")

    for line in lines[1:]:
        if not line.strip():
            close()
            continue
        m_ul, m_sub, m_ol = re.match(r"- (.+)$", line), re.match(r"  - (.+)$", line), re.match(r"\d+\. (.+)$", line)
        if line.startswith("### "):
            close()
            head = line[4:]
            sec += 1
            anchor = "licence" if head == "Licence" else f"s{sec}"
            if sec > 1:
                out.append("</section>")
            out.append(f'<section id="{anchor}" aria-labelledby="{anchor}-h">\n<h2 id="{anchor}-h">{spec_inline(head)}</h2>')
        elif m_sub:
            if len(stack) < 1:
                raise SystemExit(f"spec: a sub-item with no item above: {line!r}")
            if len(stack) == 1:
                out.append("<ul>")
                stack.append("ul")
            else:
                out.append("</li>")
            out.append(f"<li>{spec_inline(m_sub.group(1))}")
        elif m_ul or m_ol:
            tag = "ul" if m_ul else "ol"
            close(1)
            if stack and stack[0] != tag:
                close()
            if not stack:
                out.append(f"<{tag}>")
                stack.append(tag)
            else:
                out.append("</li>")
            out.append(f"<li>{spec_inline((m_ul or m_ol).group(1))}")
        elif line.startswith(("#", " ", ">", "|")):
            raise SystemExit(f"spec: a line that cannot be laid out as it is: {line!r}")
        else:
            close()
            out.append(f"<p>{spec_inline(line)}</p>")
    close()
    if sec:
        out.append("</section>")
    return h1, "\n".join(out)


def build_min_spec(t):
    """GTM-277: the specification v1 of the Control Baseline, in English only, at SPEC_PATH. Not in the menu; linked
    from «The data» of the three criterion pages."""
    lang = "en"
    h1, body = spec_html(SPEC_SRC.read_text(encoding="utf-8").rstrip("\n"))
    page_body = f"""<div class="layout">
<article class="article spec">
<section>
{min_crumbs(lang, t, f'<a href="{MIN_PATH[lang]}">{t("minimum.crumb")}</a>', esc(h1))}
<h1>{esc(h1)}</h1>
</section>
{body}
</article>
</div>"""
    jsonld = [min_breadcrumbs(lang, t, [(t.text("index.breadcrumb_home"), t.text("site.home_url")), (t.text("site.nav.observatory"), INDEX_PATH[lang]),
                                        (t.text("minimum.crumb"), MIN_PATH[lang]), (h1, SPEC_PATH)])]
    # English only: the menus keep ES and CA like every page (test_academy), and lead to the criterion page in that
    # language; the head declares only the English alternate.
    html_ = page(lang, t, path=SPEC_PATH, title=SPEC_TITLE, description=SPEC_DESC,
                 alternates={"en": SPEC_PATH, "es": MIN_PATH["es"], "ca": MIN_PATH["ca"]}, jsonld=jsonld, body=page_body, noindex=False,
                 # the schema address is one long word: it wraps like .plain li does, so 390 px has no horizontal scroll
                 extra_head=["<style>.spec li,.spec p{overflow-wrap:anywhere}</style>"])
    html_ = re.sub(r'<link rel="alternate" hreflang="(es|ca)"[^>]*>\n', "", html_)
    write(SPEC_PATH, html_)


def min_is_expired(r):
    """GTM-253: expires_at is before the day of this build: the result is no longer shown as current."""
    import minimum
    return BUILD_DAY is not None and minimum.expired(r, BUILD_DAY)  # outside a build (tests), nothing is expired


def min_expired_line(t, r):
    return t("minimum.expired", date=t.date(r["expires_at"]))


def min_results_html(lang, t, latest):
    """The «Results» table of the criterion page (and of a family page, GTM-232): the latest published result of each
    product, in alphabetical order; or the «no results yet» line."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    if not latest:
        return f'<p class="empty box">{k("r.empty")}</p>'
    rows = []
    for r in sorted(latest, key=lambda r: (r["candidate"]["name"].lower(), r["candidate"]["id"])):
        name = f'<a href="{min_result_path(lang, r["candidate"]["id"])}">{esc(r["candidate"]["name"])}</a>'
        result = min_expired_line(t, r) if min_is_expired(r) else k("r.count", n=str(r["met"]), t=str(r["total"]))
        rows.append([name, min_use(t, r), result, esc(t.date(r["measured_at"])), min_vendor(t, r)])
    return min_table([esc(x) for x in t.raw("minimum.r.th").split(" · ")], rows) + f'\n<p class="note">{k("r.note")}</p>'


def min_upcoming_html(lang, t, pending, after_first=False):
    """GTM-244: the results still waiting for their publication day, announced with the vendor, the plan, when the
    vendor was told, the day it comes out and where the notice is. Nothing of the result itself (met, total, criteria,
    answers) goes in. GTM-280: with results already out above it (after_first), the line says «the next results»,
    not «the first results»."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    items = []
    for r in pending:
        v = r["vendor"]
        # Block 270: the plan is named only for a result in the vendor's cloud, as on the result pages (min_use). An
        # installed result can carry tested_plan («self-hosted» for n8n), which is not a plan to cite.
        plan = r.get("tested_plan") if r["applies"]["runs_on"]["value"] == "vendor_cloud" else None
        if v.get("notice_url"):
            notice = Markup(f'<a href="{esc(v["notice_url"])}">{k("upcoming.notice.public")}</a>')
        elif v.get("notified_via") == "email":
            notice = Markup(k("upcoming.notice.email"))
        else:
            sys.exit(f"{r['candidate']['id']}: a pending result needs vendor.notice_url or vendor.notified_via email")
        items.append(k("upcoming.item", candidate=r["candidate"]["name"],
                       plan=Markup(k("upcoming.plan", plan=plan)) if plan else "",
                       notified=t.date(v["notified_at"]), publish=t.date(v["publish_after"]), notice=notice))
    first = min(r["vendor"]["publish_after"] for r in pending)
    return (f'<p>{k("upcoming.intro.next" if after_first else "upcoming.intro", first=t.date(first))}</p>\n'
            '<ul class="plain">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>")


def min_criterion_results(lang, t, latest, pending):
    """The «Results» section of the criterion page (GTM-244): the published table first, then the announcement of the
    results still waiting; with nothing waiting, as before."""
    if not pending:
        return min_results_html(lang, t, latest)
    return ((min_results_html(lang, t, latest) + "\n") if latest else "") + min_upcoming_html(lang, t, pending, bool(latest))


def min_vendor_section(t):
    """«If you are the vendor», the same on the criterion page and on each family page (GTM-232 §2)."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    # GTM-253: P1 closes the item that explains the 14 days (f.1); how to appeal follows the public reply (f.3).
    items = [f'{k("f.1")} {k("p1")}', k("f.2"), k("f.3"), k("appeal"), k("f.4")]
    plain = '<ul class="plain">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
    return f"""<section id="vendor" class="box panel" aria-labelledby="vendor-h">
<h2 id="vendor-h">{k("f.h2")}</h2>
{plain}
<p>{k("f.contact", correo=MIN_CONTACT)}</p>
</section>"""


MIN_INDEX_FILE = ROOT / "observatory" / "data" / "minimum-index.json"
MIN_INDEX_CSS = """.mindex{gap:20px}
.mindex-h{display:flex;flex-direction:column;gap:12px;max-width:680px;font-size:26px;line-height:1.25}
.mindex-fig{font-size:88px;line-height:1;letter-spacing:-.03em}
.mindex-fig b{color:var(--brand)}
.mindex-names{margin:0;max-width:680px;font-size:18px;line-height:1.55;color:var(--ink2)}
.mindex-list{list-style:none;margin:0;padding:0}
.mindex-list li{display:grid;grid-template-columns:minmax(0,1fr) 232px 88px;column-gap:24px;align-items:center;padding:16px 20px;border-bottom:1px solid var(--line)}
.mindex-list li:last-child{border-bottom:0}
.mindex-list li.pass{background:var(--brand-tint)}
.mindex-list li.mindex-head{padding-top:12px;padding-bottom:12px;font-size:13px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--muted)}
.mindex-name{font-size:18px;font-weight:700;line-height:1.3}
.mindex-use{display:block;margin-top:4px;font-size:14px;font-weight:400;line-height:1.45;color:var(--muted)}
.mindex-pill{display:inline-block;margin-left:8px;padding:3px 10px;border-radius:999px;background:var(--brand);color:var(--on-ink);font-size:13px;font-weight:700;line-height:1.4;vertical-align:2px;white-space:nowrap}
.mindex-strip{display:grid;grid-template-columns:repeat(7,28px);gap:6px}
.mindex-strip span,.mindex-key span{display:flex;align-items:center;justify-content:center;width:28px;height:28px;border-radius:6px;font-size:15px;font-weight:700;line-height:1}
.mindex-head .mindex-strip span{height:auto;font-size:12px;letter-spacing:0}
.c-yes{background:var(--brand);color:var(--on-ink)}
.c-no{background:var(--card);color:var(--ink);border:2px solid var(--ink)}
.c-unknown{background:var(--card);color:var(--muted);border:1px dashed var(--muted)}
.c-na{color:var(--muted)}
.mindex-count{font-size:20px;font-weight:700;text-align:right;white-space:nowrap}
.mindex-head .mindex-count{font-size:13px}
.pass .mindex-count{color:var(--brand-on)}
.mindex-legend{display:flex;flex-wrap:wrap;gap:8px 20px}
.mindex-key{display:inline-flex;align-items:center;gap:8px}
.mindex-key span{width:22px;height:22px;border-radius:5px;font-size:13px}
.mindex-key svg{width:13px;height:13px}
@media (max-width:700px){.mindex-fig{font-size:64px}.mindex-h{font-size:22px}
.mindex-list li{grid-template-columns:minmax(0,1fr) auto;row-gap:12px;padding:16px}
.mindex-list li.mindex-head{display:none}
.mindex-strip{grid-column:1 / -1;grid-row:2}
.mindex-count{grid-column:2;grid-row:1;align-self:start}
.layout.mindex-page .toc{order:2}}
.mindex-expired{grid-column:2 / -1;font-size:15px;color:var(--muted)}
@media (max-width:700px){.mindex-expired{grid-column:1 / -1;grid-row:2}}"""
MIN_SVG_CHECK = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8" fill="none" '
                 'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
MIN_SVG_CROSS = ('<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" '
                 'stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>')
# result in the data -> (class, content, catalog key of its name)
MIN_CELL = {"yes": ("c-yes", MIN_SVG_CHECK, "res.yes"), "no": ("c-no", MIN_SVG_CROSS, "res.no"),
            "unknown": ("c-unknown", "?", "res.unknown"), "not_applicable": ("c-na", "\u2013", "res.na")}


def min_index_load(path=None):
    """The edition of the index (observatory/data/minimum-index.json): its number, the day it comes out, the count it
    was written for and its own texts (names, changes, next) in each language. The build stops on a malformed file."""
    d = json.loads(Path(path or MIN_INDEX_FILE).read_text(encoding="utf-8"))
    ok = (isinstance(d.get("edition"), int) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(d.get("date")))
          and isinstance(d.get("expects"), dict) and all(isinstance(d["expects"].get(x), int) for x in ("met", "total")))
    for lang in LANGS:
        L = d.get(lang)
        ok = ok and isinstance(L, dict) and isinstance(L.get("names"), str) and isinstance(L.get("next"), str) \
            and isinstance(L.get("changes"), list) and all(isinstance(x, str) and x for x in L["changes"])
    if not ok:
        raise SystemExit(f"{path or MIN_INDEX_FILE}: needs edition, date, expects (met, total) and, per language, names, changes and next")
    return d


def min_index_on(idx):
    """The index is shown from its date on; before, the criterion page stays as it was."""
    return BUILD_DAY is not None and BUILD_DAY >= idx["date"]


def min_index_count(latest):
    """(n, t): products with a published result that has not expired, and those of them that meet the baseline."""
    live = [r for r in latest if not min_is_expired(r)]
    return sum(1 for r in live if r["passes"]), len(live)


def min_index_order(latest):
    """Those that meet it first, then the rest; each group by name (case ignored), then id. Expired results last."""
    key = lambda r: (min_is_expired(r), not r["passes"], r["candidate"]["name"].lower(), r["candidate"]["id"])
    return sorted(latest, key=key)


def min_index_names(t, text, latest):
    """The edition's «best-known» sentence: each {id} becomes that product's count. If one has no published result in
    force today, the sentence is not shown at all."""
    by = {r["candidate"]["id"]: r for r in latest if not min_is_expired(r)}
    ids = re.findall(r"\{([a-z0-9-]+)\}", text)
    if any(i not in by for i in ids):
        return ""
    s = esc(text)
    for i in ids:
        s = s.replace("{" + i + "}", t("minimum.r.count", n=str(by[i]["met"]), t=str(by[i]["total"])))
    return s


def min_index_use(t, r):
    """Where it is used, under the name: no plan in the index (the plan stays on the result page)."""
    return t({"self": "minimum.use.self", "unknown": "minimum.use.unknown", "cloud": "minimum.use.cloud.noplan"}[min_where(r)])


def min_index_cell(t, cid, result, legend=False):
    cls, inner, key = MIN_CELL[result]
    if legend:
        return f'<span class="{cls}">{inner}</span>'
    return f'<span class="{cls}" role="img" aria-label="{cid}: {t("minimum." + key)}">{inner}</span>'


def min_index_row(lang, t, r):
    k = lambda key, **kw: t("minimum." + key, **kw)
    passes = r["passes"] and not min_is_expired(r)
    name = (f'<span class="mindex-name"><a href="{min_result_path(lang, r["candidate"]["id"])}">{esc(r["candidate"]["name"])}</a>'
            + (f' <span class="mindex-pill">{k("index.pill")}</span>' if passes else "")
            + f'<span class="mindex-use">{min_index_use(t, r)}</span></span>')
    if min_is_expired(r):
        return f'<li>{name}<span class="mindex-expired">{min_expired_line(t, r)}</span></li>'
    res = {c["id"]: c["result"] for c in r["criteria"]}
    strip = "".join(min_index_cell(t, cid, res[cid]) for cid in __import__("minimum").IDS)
    count = k("r.count", n=str(r["met"]), t=str(r["total"]))
    cls = ' class="pass"' if passes else ""
    return f'<li{cls}>{name}<span class="mindex-strip">{strip}</span><span class="mindex-count">{count}</span></li>'


def min_index_conflict(t):
    """minimum.index.conflict, with the words of minimum.w.h2 linked to «Who does this» (#who). They must be in the
    text exactly once, or the build stops, as in min_cta."""
    text, link = t.raw("minimum.index.conflict"), t.raw("minimum.w.h2")
    if text.count(link) != 1:
        raise SystemExit("minimum.index.conflict must contain minimum.w.h2 once")
    return esc(text).replace(esc(link), f'<a href="#who">{esc(link)}</a>')


def min_index_section(lang, t, latest, idx):
    """The index (GTM-311): edition and date, the count of products that meet the baseline, the edition's
    «best-known» sentence, one row per product with its seven criteria, the legend, the order note and, only when
    the data still gives the count the edition was written for, what has changed and the next edition."""
    import minimum
    k = lambda key, **kw: t("minimum." + key, **kw)
    L = idx[lang]
    n, tot = min_index_count(latest)
    fig = k("r.count", n=Markup(f"<b>{n}</b>"), t=str(tot))
    h2 = k("index.h2.one" if n == 1 else "index.h2.many")
    names = min_index_names(t, L["names"], latest)
    head = ('<li class="mindex-head" aria-hidden="true">'
            f'<span>{k("index.th.product")}</span>'
            '<span class="mindex-strip">' + "".join(f"<span>{c}</span>" for c in minimum.IDS) + "</span>"
            f'<span class="mindex-count">{k("index.th.result")}</span></li>')
    rows = "\n".join(min_index_row(lang, t, r) for r in min_index_order(latest))
    legend = "".join(f'<span class="mindex-key">{min_index_cell(t, None, res, legend=True)} {k(MIN_CELL[res][2])}</span>'
                     for res in ("yes", "no", "unknown", "not_applicable"))
    exp = idx["expects"]
    if (n, tot) == (exp["met"], exp["total"]):
        changes = (f'\n<div class="box panel"><h3>{k("index.changes.h3")}</h3><ul class="plain">'
                   + "".join(f"<li>{esc(x)}</li>" for x in L["changes"]) + f'</ul><p class="note">{esc(L["next"])}</p></div>')
    else:
        changes = ""
        if lang == LANGS[0]:  # once per build
            print(f'minimum index: edition {idx["edition"]} expects {exp["met"]} of {exp["total"]}, the data says {n} of {tot}', file=sys.stderr)
    return f"""<section id="index" class="mindex" aria-labelledby="index-h">
<p class="eyebrow">{k("index.eyebrow", n=str(idx["edition"]), date=t.date(idx["date"]))}</p>
<h2 id="index-h" class="mindex-h"><span class="mindex-fig">{fig}</span> <span>{h2}</span></h2>
{f'<p class="mindex-names">{names}</p>' + chr(10) if names else ""}<div class="box"><ul class="mindex-list">
{head}
{rows}
</ul></div>
<p class="note mindex-legend">{legend}</p>
<p class="note">{k("index.order")} {min_index_conflict(t)}</p>{changes}
</section>"""


def build_min_criterion(lang, t):
    """The criterion page (GTM-223 point 3): published with or without results. GTM-311: from the edition's date on,
    the index goes right after the first section, the lead gets a section of its own after it, and the «Results»
    section is replaced by a section without a heading that keeps what came after its table."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    latest = [rs[-1] for rs in MIN_PUBLISHED.values()]
    import minimum
    if latest:
        meta = k("meta", v=str(minimum.CRITERIA_VERSION), fecha=t.date(max(r["measured_at"] for r in latest)))
    else:
        meta = k("meta.none", v=str(minimum.CRITERIA_VERSION))
    when = {"M2": "when.M2", "M3": "when.M3"}
    crit = min_table(
        t.raw("minimum.c.th").split(" · "),
        [[cid, k(cid + ".name"), k(cid + ".text"), k(when.get(cid, "when.always"))] for cid in minimum.IDS],
        widths=(8, 24, 44, 24),  # GTM-224 point 1, from 700 px
    )
    pending = minimum.pending(minimum.load(MIN_DATA), BUILD_DAY)
    idx = min_index_load()
    index_on = min_index_on(idx)
    plain = lambda items: '<ul class="plain">' + "".join(f"<li>{x}</li>" for x in items) + "</ul>"
    # GTM-232 §4: the family's name (link, bold) on one line and its fam.line on the next, 2 px below, in the block's text.
    fam_items = [f'<strong><a href="{f["path"][lang]}">{esc(f[lang]["h1"])}</a></strong><span class="fam-line">{esc(f[lang]["fam.line"])}</span>'
                 for f in MIN_FAMILIES]
    toc = min_toc(t, ([("index", "minimum.index.toc")] if index_on else [])
                  + [("criteria", "minimum.c.h2"), ("who-meets", "minimum.p.h2"), ("families", "minimum.family.fam.h2"),
                     ("how", "minimum.m.h2")] + ([] if index_on else [("results", "minimum.r.h2")])
                  + [("vendor", "minimum.f.h2"), ("not", "minimum.n.h2"), ("who", "minimum.w.h2"), ("data", "minimum.d.h2")])
    if index_on:
        top = f"""{min_crumbs(lang, t, k("crumb"))}
<h1>{k("h1")}</h1>
<p class="pagemeta">{meta}</p>
</section>
{min_index_section(lang, t, latest, idx)}
<section>
<p class="lead">{k("lead")}</p>"""
        upcoming = (min_upcoming_html(lang, t, pending, bool(latest)) + "\n") if pending else ""
        results = f"""<section>
{upcoming}{min_cta(lang, t, "note")}
{github_line.html_line(lang, "note")}
</section>"""
    else:
        top = f"""{min_crumbs(lang, t, k("crumb"))}
<h1>{k("h1")}</h1>
<p class="pagemeta">{meta}</p>
<p class="lead">{k("lead")}</p>"""
        results = f"""<section id="results" aria-labelledby="results-h">
<h2 id="results-h">{k("r.h2")}</h2>
{min_criterion_results(lang, t, latest, pending)}
{min_cta(lang, t, "note")}
{github_line.html_line(lang, "note")}
</section>"""
    body = f"""<div class="layout{' mindex-page' if index_on else ''}">
{toc}
<article class="article">
<section>
{top}
</section>
<section id="criteria" aria-labelledby="criteria-h">
<h2 id="criteria-h">{k("c.h2")}</h2>
{crit}
<p class="note">{k("c.note")}</p>
</section>
<section id="who-meets" class="box panel" aria-labelledby="who-meets-h">
<h2 id="who-meets-h">{k("p.h2")}</h2>
<p>{k("p.text")}</p>
</section>
<section id="families" class="box panel" aria-labelledby="families-h">
<h2 id="families-h">{k("family.fam.h2")}</h2>
{plain(fam_items)}
</section>
<section id="how" class="box panel" aria-labelledby="how-h">
<h2 id="how-h">{k("m.h2")}</h2>
{plain([k("m.1"), k("m.2"), k("m.3")])}
<p>{k("m.rules")}</p>
<p><a href="{VERIFIED_PATH[lang]}">{k("verified.link")}</a></p>
</section>
{results}
{min_vendor_section(t)}
<section id="not" class="box panel" aria-labelledby="not-h">
<h2 id="not-h">{k("n.h2")}</h2>
{plain([esc(x) for x in t.raw("minimum.n.list").split(" · ")])}
</section>
<section id="who" class="box panel" aria-labelledby="who-h">
<h2 id="who-h">{k("w.h2")}</h2>
<p>{k("w.text")}</p>
</section>
<section id="data" class="box panel" aria-labelledby="data-h">
<h2 id="data-h">{k("d.h2")}</h2>
<p>{k("d.text")}</p>
{plain([f'<a href="{MIN_JSON}{minimum.SCHEMAS[3].name}">{k("d.schema")}</a>', f'<a href="{SPEC_PATH}">{k("d.spec")}</a>'])}
</section>
</article>
</div>"""
    path = MIN_PATH[lang]
    h1 = t.text("minimum.h1")
    shown = max(r["measured_at"] for r in latest) if latest else None  # GTM-238 §4: «last measured: …»
    desc = min_first_sentence(t.text("minimum.lead"))
    meta_desc = desc
    if index_on:  # GTM-311 §3.2: only the page's meta description; the Dataset keeps its description
        n, tot = min_index_count(latest)
        meta_desc = t.text("minimum.index.desc.one" if n == 1 else "minimum.index.desc.many", n=str(n), t=str(tot))
    jsonld = [dataset_ld(h1, desc, BASE + path, lang, date=shown, downloads=min_latest_urls(latest)),
              min_breadcrumbs(lang, t, [(t.text("index.breadcrumb_home"), t.text("site.home_url")), (t.text("site.nav.observatory"), INDEX_PATH[lang]),
                                         (t.text("minimum.crumb"), path)])]
    write(path, page(lang, t, path=path, title=min_title(t, h1), description=meta_desc, alternates=MIN_PATH,
                     jsonld=jsonld, body=body, noindex=False, modified=shown,
                     extra_head=[f"<style>{MIN_INDEX_CSS}</style>"] if index_on else None))


def build_min_result(lang, t, rid, history):
    """One result's page (GTM-223 point 4): the latest published result of rid, and its history."""
    k = lambda key, **kw: t("minimum." + key, **kw)
    r = history[-1]
    name = r["candidate"]["name"]
    if min_self(r):
        meta = k("x.meta.self", **{"versión": r["tested_version"]}, fecha=t.date(r["measured_at"]), fecha2=t.date(r["expires_at"]))
    elif min_where(r) == "unknown":  # GTM-256: where it runs is not stated, with no version and no plan
        meta = k("x.meta.unknown", fecha=t.date(r["measured_at"]), fecha2=t.date(r["expires_at"]))
    elif r["tested_plan"]:
        meta = k("x.meta.cloud", plan=r["tested_plan"], fecha=t.date(r["measured_at"]), fecha2=t.date(r["expires_at"]))
    else:  # no named plan to cite (§5 of the family specification)
        meta = k("x.meta.cloud.noplan", fecha=t.date(r["measured_at"]), fecha2=t.date(r["expires_at"]))
    missing = r["total"] - r["met"]
    verdict = k("x.pass") if r["passes"] else (k("x.fail.one") if missing == 1 else k("x.fail", k=str(missing)))
    summary = (f'<div class="box panel summary"><p class="eyebrow">{k("x.eyebrow")}</p>'
               f'<h2>{k("x.count", n=str(r["met"]), t=str(r["total"]))}</h2><p>{verdict}</p><p>{k("x.what")}</p></div>')  # GTM-224 point 3
    if min_is_expired(r):  # GTM-253: neither the count nor the verdict is shown as current any more
        summary = (f'<div class="box panel summary"><p class="eyebrow">{k("x.eyebrow")}</p>'
                   f'<p class="expired">{min_expired_line(t, r)}</p><p>{k("x.what")}</p></div>')

    def ev_link(x):
        return f' <a href="{esc(x["evidence_url"])}" rel="noopener">{k("ev.link", fecha=t.date(x["accessed_at"]))}</a>' if x.get("evidence_url") else ""

    f1, f2 = r["applies"]["third_party_agents"], r["applies"]["runs_on"]
    facts = [k("a.f1.yes" if f1["value"] == "yes" else "a.f1.no") + ev_link(f1), k("a.f2." + min_where(r)) + ev_link(f2)]
    res_key = {"yes": "res.yes", "no": "res.no", "unknown": "res.unknown", "not_applicable": "res.na"}
    how_key = {"official_doc": "how.doc", "official_code": "how.code", "test": "how.test", "vendor_reply": "how.reply"}
    rows = []
    for c in r["criteria"]:
        if c["result"] == "not_applicable":
            ev = k("ev.na")
        elif c["result"] == "unknown":
            ev = ("<span>" + (ev_link(c).strip() + "<br>" if c.get("evidence_url") else "") + k("ev.reason")
                  + f'<br><span lang="en">{esc(c["unknown_reason"])}</span></span>')  # one child, so the 390 layout keeps it in one cell
        else:
            ev = ev_link(c).strip()
        if c.get("test"):  # GTM-253 (schema v3): the own test, next to its source, linked to the test's evidence
            tl = f'<a href="{esc(c["test"]["evidence_url"])}" rel="noopener">{k("test.own", fecha=t.date(c["test"]["run_at"]))}</a>'
            # GTM-276 (5-12): then how it was tested, linked to the procedure
            tl += f' · <a href="{esc(c["test"]["procedure_url"])}" rel="noopener">{k("test.how")}</a>'
            ev = f"<span>{ev}<br>{tl}</span>" if ev else tl
        how = k("ev.na") if c["result"] == "not_applicable" else k(how_key[c["how"]])  # GTM-224 point 2
        rows.append([f'{c["id"]} · {k(c["id"] + ".name")}', f'<strong>{k(res_key[c["result"]])}</strong>', how, ev])
    table = min_table(t.raw("minimum.t.th").split(" · "), rows, widths=(21, 15, 20, 44))  # GTM-238 §6 and §8: from 700 px
    v = r["vendor"]
    links = []
    if v.get("reply_url"):
        links.append(f'<a href="{esc(v["reply_url"])}" rel="noopener">{k("y.link")}</a>')
    if v.get("notice_url"):
        links.append(f'<a href="{esc(v["notice_url"])}" rel="noopener">{k("y.notice")}</a>')
    reply = f"<p>{min_vendor(t, r, link=False)}</p>" + (f'<ul class="plain">{"".join(f"<li>{x}</li>" for x in links)}</ul>' if links else "")
    hist = "".join(
        f'<li>{k("h.item", fecha=t.date(h["measured_at"]), n=str(h["met"]), t=str(h["total"]))}{(" " + k("h.current")) if h is r else ""}</li>'
        for h in reversed(history)
    )
    json_url = f'{MIN_JSON}{rid}/{r["measured_at"]}.json'
    crit_link = Markup(f'<a href="{MIN_PATH[lang]}">{t("minimum.h1")}</a>')
    import minimum
    fam = minimum.family_of(r, MIN_FAMILIES)  # GTM-232: Observatory › Control Baseline › family › product
    fam_crumb = [f'<a href="{fam["path"][lang]}">{esc(fam[lang]["h1"])}</a>'] if fam else []
    toc = min_toc(t, [("measured", "minimum.a.h2"), ("criteria", "minimum.t.h2"), ("gap", "minimum.gap.h2"), ("reply", "minimum.y.h2"), ("history", "minimum.h.h2"), ("data", "minimum.d.h2")])
    body = f"""<div class="layout">
{toc}
<article class="article">
<section>
{min_crumbs(lang, t, f'<a href="{MIN_PATH[lang]}">{k("crumb")}</a>', *fam_crumb, esc(name))}
<h1>{k("x.h1", producto=name)}</h1>
<p class="pagemeta">{meta}</p>
{summary}
</section>
<section id="measured" class="box panel" aria-labelledby="measured-h">
<h2 id="measured-h">{k("a.h2")}</h2>
<ul class="plain">{"".join(f"<li>{x}</li>" for x in facts)}</ul>
</section>
<section id="criteria" aria-labelledby="criteria-h">
<h2 id="criteria-h">{k("t.h2")}</h2>
{table}
</section>
{min_gap_section(t, r)}
<section id="reply" class="box panel" aria-labelledby="reply-h">
<h2 id="reply-h">{k("y.h2")}</h2>
{reply}
</section>
<section id="history" class="box panel" aria-labelledby="history-h">
<h2 id="history-h">{k("h.h2")}</h2>
<ul class="plain">{hist}</ul>
</section>
<section id="data" class="box panel" aria-labelledby="data-h">
<h2 id="data-h">{k("d.h2")}</h2>
<ul class="plain"><li><a href="{json_url}">{k("j.link")}</a></li></ul>
</section>
<p class="disclaimer">{t("minimum.x.owner", **{"enlace a la página del criterio": crit_link})}</p>{min_conflict(t, rid)}
{min_cta(lang, t, "disclaimer")}
{github_line.html_line(lang, "disclaimer")}
</article>
</div>"""
    path = min_result_path(lang, rid)
    h1 = t.text("minimum.x.h1", producto=name)
    jsonld = [dataset_ld(h1, None, BASE + path, lang, date=r["measured_at"], downloads=[BASE + json_url], about=name),  # GTM-238 §3
              min_breadcrumbs(lang, t, [(t.text("index.breadcrumb_home"), t.text("site.home_url")), (t.text("site.nav.observatory"), INDEX_PATH[lang]),
                                         (t.text("minimum.crumb"), MIN_PATH[lang])]
                            + ([(fam[lang]["h1"], fam["path"][lang])] if fam else []) + [(name, path)])]
    write(path, page(lang, t, path=path, title=min_title(t, h1), description=min_first_sentence(t.text("minimum.x.what")),
                     alternates={l: min_result_path(l, rid) for l in LANGS}, jsonld=jsonld, body=body, noindex=False, modified=r["measured_at"]))


def build_min_family(lang, t, fam):
    """A family page (GTM-232): what belongs, why it matters, what is measured, (only hosted agents) what the baseline
    does not measure yet, the family's published results and «If you are the vendor». Published with or without results;
    a result shows only from its publish_after, like everywhere else."""
    import minimum
    k = lambda key, **kw: t("minimum." + key, **kw)
    F = fam[lang]
    latest = [rs[-1] for rs in MIN_PUBLISHED.values() if minimum.family_of(rs[-1], [fam])]
    blocks = [("what", k("family.what.h2"), f'<p>{esc(F["what.p"])}</p>'),
              ("why", k("family.why.h2"), f'<p>{esc(F["why.p"])}</p>'),
              ("measure", k("family.measure.h2"), f'<p>{esc(F["measure.p"])}</p>\n<p><a href="{MIN_PATH[lang]}">{k("family.measure.link")}</a></p>')]
    if "notyet.h2" in F:
        blocks.append(("notyet", esc(F["notyet.h2"]), f'<p>{esc(F["notyet.p"])}</p>'))
    panels = "\n".join(f'<section id="{i}" class="box panel" aria-labelledby="{i}-h">\n<h2 id="{i}-h">{h}</h2>\n{b}\n</section>' for i, h, b in blocks)
    toc = min_toc(t, [(i, None) for i, _, _ in blocks] + [("results", "minimum.family.results.h2"), ("vendor", "minimum.f.h2")],
                  labels={i: h for i, h, _ in blocks})
    body = f"""<div class="layout">
{toc}
<article class="article">
<section>
{min_crumbs(lang, t, f'<a href="{MIN_PATH[lang]}">{k("crumb")}</a>', esc(F["h1"]))}
<h1>{esc(F["h1"])}</h1>
<p class="lead">{esc(F["lead"])}</p>
</section>
{panels}
<section id="results" aria-labelledby="results-h">
<h2 id="results-h">{k("family.results.h2")}</h2>
{min_results_html(lang, t, latest)}
{min_cta(lang, t, "note")}
{github_line.html_line(lang, "note")}
</section>
{min_vendor_section(t)}
</article>
</div>"""
    path = fam["path"][lang]
    # GTM-238 §3: the page shows no date of its own, so its Dataset has no dateModified.
    jsonld = [dataset_ld(F["h1"], F["lead"], BASE + path, lang, downloads=min_latest_urls(latest)),
              min_breadcrumbs(lang, t, [(t.text("index.breadcrumb_home"), t.text("site.home_url")), (t.text("site.nav.observatory"), INDEX_PATH[lang]),
                                         (t.text("minimum.crumb"), MIN_PATH[lang]), (F["h1"], path)])]
    write(path, page(lang, t, path=path, title=F["h1"] + " · " + t.text("minimum.crumb"), description=F["lead"],
                     alternates=fam["path"], jsonld=jsonld, body=body))


def build_min_data():
    """The public copies (GTM-223 point 2): every published result as it is on disk, latest.json of each id, and the
    schema. Nothing else from observatory/data/minimum/ is copied."""
    import minimum
    out = SITE / MIN_JSON.strip("/")
    out.mkdir(parents=True, exist_ok=True)
    for f in minimum.SCHEMAS.values():  # GTM-253: v2 and v3, each at its own address ($id)
        (out / f.name).write_bytes(f.read_bytes())
    for rid, rs in MIN_PUBLISHED.items():
        d = out / rid
        d.mkdir(parents=True, exist_ok=True)
        for r in rs:
            (d / f'{r["measured_at"]}.json').write_bytes((MIN_DATA / rid / f'{r["measured_at"]}.json').read_bytes())
        (d / "latest.json").write_bytes((MIN_DATA / rid / f'{rs[-1]["measured_at"]}.json').read_bytes())


MIN_PUBLISHED = {}
MIN_FAMILIES = []


def main():
    global DATA, SITE, MIN_DATA, BUILD_DAY, MIN_PUBLISHED, MIN_FAMILIES
    import datetime
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, default=DATA, help="folder with the agent JSON files")
    ap.add_argument("--out", type=Path, default=SITE, help="output root (default: site/)")
    ap.add_argument("--minimum", type=Path, default=MIN_DATA, help="folder with the Control Baseline results (GTM-223)")
    ap.add_argument("--today", default=None, help="the day of the build, YYYY-MM-DD (default: today, UTC)")
    ap.add_argument("--minimum-index", type=Path, default=None, help="the edition of the Control Baseline index (GTM-311; default: observatory/data/minimum-index.json)")
    args = ap.parse_args()
    default_out = args.out == SITE
    DATA, SITE, MIN_DATA = args.data, args.out, args.minimum
    if args.minimum_index:
        global MIN_INDEX_FILE
        MIN_INDEX_FILE = args.minimum_index
    BUILD_DAY = args.today or datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    MIN_PUBLISHED = min_results()
    import minimum
    MIN_FAMILIES = minimum.families()
    clash = minimum.clashes(MIN_FAMILIES, minimum.load(MIN_DATA), MIN_PATH)  # GTM-232: a family and a product never share an address
    if clash:
        raise SystemExit("; ".join(clash))
    # GTM-259: the rules page and the badges live next to the result pages; no product may take their address.
    taken = {"badge", "spec"} | {p.rstrip("/").rsplit("/", 1)[1] for p in VERIFIED_PATH.values()}  # GTM-277: spec/
    for _, r in minimum.load(MIN_DATA):
        if r["candidate"]["id"] in taken:
            raise SystemExit(f'{r["candidate"]["id"]}: a Control Baseline id may not be {", ".join(sorted(taken))}')
    cats = load_catalogs()
    agents = load_agents()
    observation = load_observation()  # GTM-301: their own page, with the mark, and nothing else
    candidates = load_candidates()
    for p in INDEX_PATH.values():
        shutil.rmtree(SITE / p.strip("/"), ignore_errors=True)
    if default_out:
        import academy  # GTM-230: the header menu of the hand-written pages follows the RosmarOps Academy switch
        academy.fix_site(SITE)
    build_data(agents)
    build_min_data()  # GTM-223
    build_min_badges()  # GTM-259
    build_sitemap(agents)
    build_llms(agents, T(cats["en"]), default_out)
    if default_out:
        build_daily_shells(cats)
        build_download_sources(agents)
        # GTM-99: the lists of scored and detected agents in the 13 pages, from agent.rosmarops of each file.
        import agent_lists
        agent_lists.render()
        build_static_about()
        build_visit_static_pages()  # GTM-314: the counter knows the addresses of those pages
        import sandbox_section  # GTM-175: /sandbox/, /es/sandbox/, /ca/sandbox/ (shell: the guide of each language)
        sandbox_section.build(agents, SITE)
        import templates_pages  # GTM-190: /templates/ and /es/plantillas/, only once BV-266's export is copied in
        templates_pages.build(SITE)
        import topic_pages  # GTM-198: /agent-orchestrators/, /claude-code-subagents/, /mcp-servers/ and their ES and CA pages
        topic_pages.build(SITE)
        import reviewed_pages  # GTM-303: /reviewed/masover/ and its ES and CA pages; the status follows the build day
        reviewed_pages.build(SITE, BUILD_DAY)
        import course_pages  # GTM-206: lesson 2 of the course, noindex and not linked until Albert opens it
        course_pages.build(SITE)
        import videos_pages  # GTM-199: /videos/ and one page per public video, in EN, ES and CA
        videos_pages.build(SITE)
        import academy  # GTM-230: /academy/, /es/academy/, /ca/academy/, only while its switch is open
        academy.build(SITE)
        import llms_full  # GTM-238 §3: softwareVersion and sameAs of the homes' SoftwareApplication
        llms_full.fix_homes(SITE)
        # GTM-254: the line that links the program's repository, under the download buttons of the homes and of the
        # macOS and Linux pages (hand-written; the line is rebuilt from the catalogs on every build).
        github_line.apply_hand(SITE)
    pages = 0
    for lang in LANGS:
        t = T(cats[lang])
        build_index(lang, t, agents, candidates)
        pages += 1
        build_map(lang, t, agents)
        pages += 1
        build_sandbox(lang, t, agents)
        pages += 1
        build_min_criterion(lang, t)  # GTM-223
        build_min_verified(lang, t)  # GTM-259
        if lang == "en":
            build_min_spec(t)  # GTM-277
        for fam in MIN_FAMILIES:
            build_min_family(lang, t, fam)  # GTM-232
        pages += 1
        for rid, rs in MIN_PUBLISHED.items():
            build_min_result(lang, t, rid, rs)
            pages += 1
        for a in agents + observation:
            if has_page(a) or is_observation(a):  # E2.1: a file «en observación» always has its page, with the mark
                build_agent(lang, t, a)
                pages += 1
    build_llms(agents, T(cats["en"]), default_out)  # again, after agent_lists.render() above: the served copy follows the source
    import llms_full  # GTM-238 §2: /llms-full.txt, from the pages just built; a result not published has no page
    llms_full.build(SITE, MIN_PUBLISHED)
    print(f"observatory: {len(agents)} agents, {pages} pages, {len(agents) + 1} JSON files")


if __name__ == "__main__":
    main()
