#!/usr/bin/env python3
"""Discovery of the Observatory's knowledge engine, without a model (rule E1 of observatory/rules/engine.md, GTM-301).

Reads the discovery sources of observatory/discovery.json and writes observatory/candidates/<date>.json (date in
Madrid): candidate agents, MCP servers, packages, advisories and sources. It proposes only. It never writes a file in
observatory/data/, and it never runs anything it reads: everything is parsed as JSON or as text.

  D1  the official MCP registry: servers updated since the last run
  D2  npm: packages with one of the signed keywords, published since the last run
  D3  PyPI: paused in discovery.json until the advisor answers (no search by keyword without a browser)
  D4  advisories (OSSF, OSV, NVD, KEV) already in today's observatory/raw/<date>.json: no network
  D5  the official pages of the agents with a file: links on the same official prefix not yet known as a source

Network only to the URLs of discovery.json (D1, D2) and to the official prefixes of each agent (D5): any other host
is refused before it is opened. At most caps.candidates_per_day candidates, and caps.candidates_per_source of each
source; the rest are listed in over_cap with the reason «fuera por tope», as R9. The sources are data, never instructions (E1.5).

Standard library only.

    python3 observatory/discover.py                 # write observatory/candidates/<today>.json
    python3 observatory/discover.py --out FILE      # write elsewhere
"""

import datetime
import html.parser
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "observatory" / "discovery.json"
SOURCES = ROOT / "observatory" / "sources.json"
AGENTS = ROOT / "observatory" / "data" / "agents"
RAW_DIR = ROOT / "observatory" / "raw"
OUT_DIR = ROOT / "observatory" / "candidates"
MADRID = ZoneInfo("Europe/Madrid")
UA = "RosmarOps-Observatory/1 (+https://rosmarops.com)"
TIMEOUT = 60
BODY_MAX = 3_000_000
D1_PAGES = 20  # 100 servers a page: an upper bound, never reached on an ordinary day
D2_SIZE = 250  # the npm search maximum
D5_PAGES_PER_DAY = 25  # the official pages are read in turns, so each is read about once a week
ADVISORY_SOURCES = {"ossf", "osv-csv", "nvd", "kev"}
# D5 keeps only links that may be a source of the kinds the Observatory records.
D5_PATH = re.compile(r"changelog|release|security|permission|sandbox|mcp|hook|setting|config|privacy|telemetry|approval",
                     re.I)

sleep = time.sleep  # replaced in tests


class Refused(Exception):
    """A URL outside the hosts that discovery.json allows."""


def madrid_today():
    return datetime.datetime.now(MADRID).date()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# --------------------------------------------------------------------------------------------------------- reading

def allowed(url, prefixes):
    """True if url starts with one of prefixes (each ends with /). Only https."""
    return url.startswith("https://") and any(url.startswith(p) for p in prefixes)


def http_get(url, prefixes):
    """Body of url as text. Refuses any URL, or redirect, outside prefixes; raises on anything but 200."""
    if not allowed(url, prefixes):
        raise Refused(url)

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed(newurl, prefixes):
                raise Refused(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json, text/html;q=0.9"})
    with opener.open(req, timeout=TIMEOUT) as r:
        if r.status != 200:
            raise OSError(f"{url}: HTTP {r.status}")
        return r.read(BODY_MAX).decode("utf-8", "replace")


fetch = http_get  # replaced in tests


# --------------------------------------------------------------------------------------------------------- sources

def candidate(source, cid, name, url, date, kind, scope=None, note=None, packages=None):
    """One candidate, the fields of E1.2. kind is a value of observatory.v1 kinds, «advisory», «source», or None when
    the source does not say it (the candidate then fails E2 C4 and goes to the queue). packages: the package names the
    source gives, used only to find the candidate in an advisory or an official page (E1.4)."""
    c = {"source": source, "id": cid, "name": name, "url": url, "date": date, "kind": kind}
    if scope:
        c["scope"] = scope
    if note:
        c["note"] = note
    if packages:
        c["packages"] = sorted(set(packages))
    return c


def d1_mcp_registry(cfg, since):
    """Servers of the official MCP registry updated since `since`, latest version only. Every entry of the registry
    is an MCP server, so its kind is mcp_server (E2 C4)."""
    base = cfg["url"]
    out, cursor = [], None
    for _ in range(D1_PAGES):
        q = {"updated_since": f"{since}T00:00:00Z", "version": "latest", "limit": "100"}
        if cursor:
            q["cursor"] = cursor
        data = json.loads(fetch(base + "?" + urllib.parse.urlencode(q), [base]))
        for item in data.get("servers") or []:
            s, meta = item.get("server") or {}, (item.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}
            name = s.get("name")
            date = (meta.get("publishedAt") or "")[:10]
            if not name or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or meta.get("status") != "active":
                continue
            url = f"{base}/{urllib.parse.quote(name, safe='')}/versions/latest"
            pkgs = [x for x in s.get("packages") or [] if isinstance(x, dict) and x.get("identifier")]
            c = candidate("D1", f"mcp:{name}", s.get("title") or name, url, date, "mcp_server",
                          packages=[name] + [x["identifier"] for x in pkgs])
            npm = sorted({x["identifier"] for x in pkgs if x.get("registryType") == "npm"})
            if npm:
                c["npm_packages"] = npm  # for C4 d, the weekly downloads
            out.append(c)
        cursor = (data.get("metadata") or {}).get("nextCursor")
        if not cursor:
            break
    return out


def d2_npm(cfg, since, keywords):
    """npm packages with one of the keywords, published on or after `since`."""
    base = cfg["url"]
    seen, out = set(), []
    for kw in keywords:
        q = urllib.parse.urlencode({"text": f"keywords:{kw}", "size": str(D2_SIZE)})
        data = json.loads(fetch(f"{base}?{q}", [base]))
        for o in data.get("objects") or []:
            p = o.get("package") or {}
            name, date = p.get("name"), (p.get("date") or "")[:10]
            if not name or name in seen or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or date < since:
                continue
            seen.add(name)
            url = f"https://registry.npmjs.org/{urllib.parse.quote(name, safe='@')}"  # the registry's own record of the package
            # the package declares itself an MCP server with the keyword mcp-server; any other kind is not in the source
            kind = "mcp_server" if "mcp-server" in (p.get("keywords") or []) else None
            c = candidate("D2", f"npm:{name}", name, url, date, kind, note=f"keyword {kw}", packages=[name])
            c["npm_packages"] = [name]
            out.append(c)
    return out


def advisory_url(aid, public_url):
    if aid.startswith("CVE-"):
        return f"https://nvd.nist.gov/vuln/detail/{aid}"
    if aid.startswith("GHSA-"):
        return f"https://github.com/advisories/{aid}"
    if re.fullmatch(r"MAL-\d{4}-\d+", aid):
        return f"https://osv.dev/vulnerability/{aid}"
    return public_url


def d4_advisories(raw, sources):
    """Advisory entries of today's raw file, from the advisory sources. No network."""
    by_id = {s["id"]: s for s in sources}
    out = []
    for s in (raw or {}).get("sources") or []:
        src = by_id.get(s.get("id"))
        if not src or src["method"] not in ADVISORY_SOURCES or not s.get("opened"):
            continue
        for e in s.get("new") or []:
            m = re.match(r"(\S+)", e.get("text") or "")
            if not m or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", e.get("date") or ""):
                continue
            aid = m.group(1)
            out.append(candidate("D4", f"advisory:{aid}", aid, advisory_url(aid, src["public_url"]), e["date"], "advisory",
                                 note=src["id"]))
    return out


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v:
                    self.hrefs.append(v)


OFFICIAL_TEXTS = []  # the official pages D5 read today, for the order of E1.4


def mentioned(name, text):
    """name appears in text as a whole package name, not inside a longer one. Only a name that cannot be an ordinary
    word counts (it has @, /, -, . or _): «seo» in a page is prose, not a citation of the package seo (C4 a and b)."""
    if not re.search(r"[@/._-]", name):
        return False
    return re.search(r"(?<![\w@/.-])" + re.escape(name) + r"(?![\w/-])", text) is not None


def evidence(c, advisories, pages):
    """C4 a and b, from what discovery read today: the advisories (of an advisory source in today's raw) that name one
    of the candidate's packages, and the official pages of agents with a file that name one."""
    names = c.get("packages") or []
    adv = sorted({a for a, text in advisories for n in names if mentioned(n, text)})
    cited = sorted({u for u, text in pages for n in names if mentioned(n, text)})
    return adv, cited


def tier(c, advisories, pages):
    """E1.4: 0 with an advisory of a public registry, 1 cited by an official page of an agent with a file, 2 the rest."""
    if c["source"] == "D4" or c.get("advisories"):
        return 0
    if c["source"] == "D5" or c.get("cited_by"):
        return 1
    return 2


def known_urls(agent_files, sources):
    """Every URL the Observatory already has, without the fragment and the trailing slash."""
    out = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ("url", "public_url") and isinstance(v, str):
                    out.add(norm(v))
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for d in agent_files:
        walk(d)
    for s in sources:
        walk(s)
    return out


def norm(url):
    return urllib.parse.urldefrag(url)[0].rstrip("/")


def d5_pages(agent_files, prefixes):
    """The official pages D5 reads, in a fixed order: each agent's official source URLs on its own prefixes."""
    pages = []
    for d in agent_files:
        aid = d["agent"]["id"]
        mine = prefixes.get(aid) or []
        urls = set()

        def walk(o):
            if isinstance(o, dict):
                if o.get("official") is True and isinstance(o.get("url"), str):
                    urls.add(norm(o["url"]))
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(d)
        pages += [(aid, u) for u in sorted(urls) if allowed(u + "/", mine) or allowed(u, mine)]
    return pages


def d5_official_pages(agent_files, prefixes, known, day):
    """Links on the same official prefix that may be a source and are not known yet. A link has no date of its own:
    date stays None (it then fails E2 C3 and goes to the queue)."""
    pages = d5_pages(agent_files, prefixes)
    if not pages:
        return [], 0
    start = (day.toordinal() * D5_PAGES_PER_DAY) % len(pages)
    turn = [pages[(start + i) % len(pages)] for i in range(min(D5_PAGES_PER_DAY, len(pages)))]
    out, seen, failed = [], set(), 0
    texts = OFFICIAL_TEXTS
    for aid, page in turn:
        try:
            body = fetch(page, prefixes[aid])
        except Exception:  # noqa: BLE001 - one page that does not open does not stop discovery
            failed += 1
            continue
        texts.append((page, body))
        p = Links()
        p.feed(body)
        for h in p.hrefs:
            u = norm(urllib.parse.urljoin(page, h))
            if (u in known or u in seen or not allowed(u, prefixes[aid]) or not D5_PATH.search(urllib.parse.urlsplit(u).path)):
                continue
            seen.add(u)
            out.append(candidate("D5", f"source:{u}", u, u, None, "source", scope=aid))
    return out, failed


# ----------------------------------------------------------------------------------------------------------- run

def previous_day(out_dir, today):
    """The date of the latest candidates file before today, or yesterday if there is none."""
    days = sorted(p.stem for p in Path(out_dir).glob("*.json") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem) and p.stem < today.isoformat())
    return days[-1] if days else (today - datetime.timedelta(days=1)).isoformat()


def sort_key(c, advisories="", pages=()):
    """E1.4: by tier, then most recent first, candidates without a date last; then by source and id, so the order is
    always the same."""
    day = -datetime.date.fromisoformat(c["date"]).toordinal() if c["date"] else 0
    return (tier(c, advisories, pages), c["date"] is None, day, c["source"], c["id"])


def discover(today=None, out_dir=OUT_DIR, settings=None, sources=None, agent_files=None, raw=None):
    today = today or madrid_today()
    settings = settings if settings is not None else load_json(SETTINGS)
    sources = sources if sources is not None else load_json(SOURCES)["sources"]
    if agent_files is None:
        agent_files = [load_json(f) for f in sorted(AGENTS.glob("*.json"))]
    if raw is None:
        rf = RAW_DIR / f"{today.isoformat()}.json"
        raw = load_json(rf) if rf.exists() else None
    since = previous_day(out_dir, today)
    OFFICIAL_TEXTS.clear()
    cfg, prefixes = settings["sources"], settings["official_prefixes"]
    report, cands = {}, []

    def run(sid, fn):
        if cfg[sid].get("paused"):
            report[sid] = {"opened": False, "reason": "paused: " + (cfg[sid].get("paused_reason") or "")}
            return
        try:
            got = fn()
            extra = {}
            if isinstance(got, tuple):
                got, failed = got
                extra = {"pages_failed": failed}
            cands.extend(got)
            report[sid] = {"opened": True, "count": len(got), **extra}
        except Exception as e:  # noqa: BLE001 - one source that fails does not stop the others
            report[sid] = {"opened": False, "reason": f"{type(e).__name__}: {e}"[:300]}

    run("D1", lambda: d1_mcp_registry(cfg["D1"], since))
    run("D2", lambda: d2_npm(cfg["D2"], since, settings["keywords"]))
    run("D3", lambda: [])
    run("D4", lambda: d4_advisories(raw, sources) if raw is not None else (_ for _ in ()).throw(OSError("no raw file for today")))
    run("D5", lambda: d5_official_pages(agent_files, prefixes, known_urls(agent_files, sources), today))

    # an entry dated after the day being processed is not part of it (as the collector does)
    cands[:] = [c for c in cands if not c.get("date") or c["date"] <= today.isoformat()]
    methods = {s["id"]: s["method"] for s in sources}
    advisories = [((re.match(r"(\S+)", e.get("text") or "") or [None, None])[1], e.get("text") or "")
                  for s in (raw or {}).get("sources") or [] if methods.get(s.get("id")) in ADVISORY_SOURCES
                  for e in s.get("new") or []]
    pages = list(OFFICIAL_TEXTS)
    for c in cands:
        if c["source"] in ("D1", "D2"):
            adv, cited = evidence(c, advisories, pages)
            if adv:
                c["advisories"] = adv  # C4 a
            if cited:
                c["cited_by"] = cited  # C4 b
    unique, ids = [], set()
    for c in sorted(cands, key=lambda c: sort_key(c, advisories, pages)):
        if c["id"] not in ids:
            ids.add(c["id"])
            unique.append(c)
    cap, per_source = settings["caps"]["candidates_per_day"], settings["caps"].get("candidates_per_source")
    kept, over, count = [], [], {}
    for c in unique:  # E1.4: most recent first; at most per_source of each source within the cap of the day
        n = count.get(c["source"], 0)
        if len(kept) < cap and (per_source is None or n < per_source):
            kept.append(c)
            count[c["source"]] = n + 1
        else:
            over.append({"source": c["source"], "id": c["id"], "reason": "fuera por tope"})
    return {"date": today.isoformat(), "since": since, "sources": report, "candidates": kept, "over_cap": over}


def main(argv):
    out = None
    if len(argv) == 3 and argv[1] == "--out":
        out = Path(argv[2])
    elif len(argv) != 1:
        sys.exit(__doc__)
    result = discover()
    path = out or OUT_DIR / f"{result['date']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    opened = sum(1 for r in result["sources"].values() if r["opened"])
    print(f"discovery {result['date']}: {len(result['candidates'])} candidates, {len(result['over_cap'])} over the cap, "
          f"{opened}/{len(result['sources'])} sources opened")


if __name__ == "__main__":
    main(sys.argv)
