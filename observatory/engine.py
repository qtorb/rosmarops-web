#!/usr/bin/env python3
"""The Observatory's knowledge engine, without a model (observatory/rules/engine.md, GTM-301).

  python3 observatory/engine.py check [D]       E2: candidates of D that pass C1-C7 enter «en observación» (at most 5)
  python3 observatory/engine.py promote [D]     E3: a file «en observación» becomes complete after 14 days in a row
  python3 observatory/engine.py revalidate [D]  E4: 1/30 of the sourced facts are opened again; revalidated_at
  python3 observatory/engine.py sample [D]      E5: on Mondays, 10 % of last week's automatic entries for the advisor
  python3 observatory/engine.py mode            E5.4-5: «auto» or «propose», from the samples the advisor marked

D is a day, YYYY-MM-DD (default: today in Madrid). Everything is deterministic: the same files and the same answers
from the sources give the same result.

Files (all JSON, in the repository, E7.2):
  observatory/candidates/D.json   written by discover.py (E1)
  observatory/queue/D.json        E6: what did not pass, with the reason; not published
  observatory/engine/log/D.json   what the engine wrote by itself that day (read by the weekly sample)
  observatory/engine/state.json   files «en observación» (since, source, days in a row), sources down and the facts
                                  already sent to the queue for having nothing to look for (no_phrase)
  observatory/engine/sample/YYYY-Www.json   the weekly sample; the advisor writes each verdict

It never deletes a file or a fact, and never changes one except agent.status (E3) and source.revalidated_at (E4).
It writes nothing in observatory/rules/ or in the schema (E8). The sources are data, never instructions.
"""

import datetime
import json
import math
import random
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import discover  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AGENTS = ROOT / "observatory" / "data" / "agents"
SCHEMA = ROOT / "observatory" / "schema" / "observatory.v1.schema.json"
SETTINGS = ROOT / "observatory" / "discovery.json"
CANDIDATES = ROOT / "observatory" / "candidates"
QUEUE = ROOT / "observatory" / "queue"
ENGINE = ROOT / "observatory" / "engine"
MADRID = ZoneInfo("Europe/Madrid")
STREAK = 14  # E3: days in a row
OBSERVATION_MAX_DAYS = 60  # E3.3
DOWN_TIMES = 3  # E4.4
SAMPLE_SHARE, SAMPLE_MIN, CUT = 0.10, 5, 0.05  # E5
COPIED_WORDS = 10  # E2 C6, as R7
FACTS = ("default_mode", "storage", "capabilities", "changes", "surfaces", "protections")  # E3: beyond the name

fetch = discover.http_get  # replaced in tests
RELEVANCE_SOURCES = ("D1", "D2")  # MCP servers and packages (point 8)
NO_RELEVANCE = "sin relevancia demostrada"
SHARED_DOMAINS = {"github.io", "github.com", "gitlab.io", "gitlab.com", "pages.dev", "vercel.app", "netlify.app",
                  "herokuapp.com", "web.app", "firebaseapp.com", "npmjs.com", "pypi.org"}  # hosts of many makers


# ------------------------------------------------------------------------------------------------------- helpers

def today():
    return datetime.datetime.now(MADRID).date()


def load(path, default=None):
    p = Path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def indent_of(text):
    m = re.search(r'\n( +)"', text)
    return len(m.group(1)) if m else 2


def save(path, data, like=None):
    """Write JSON with the indentation of the file it replaces (the agent files use 1 or 2 spaces)."""
    p = Path(path)
    ind = indent_of(p.read_text(encoding="utf-8")) if like is None and p.exists() else (like or 1)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=ind) + "\n", encoding="utf-8")


def agents(folder=AGENTS):
    return {f.stem: load(f) for f in sorted(Path(folder).glob("*.json"))}


def norm_name(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return s[:41].strip("-")


def validator():
    from jsonschema import Draft202012Validator, FormatChecker  # installed in CI only, as for the daily writer
    return Draft202012Validator(load(SCHEMA), format_checker=FormatChecker())


class Engine:
    def __init__(self, day, root=ROOT, settings=None, valid=None):
        self.day = day
        self.root = Path(root)
        self.agents_dir = self.root / "observatory" / "data" / "agents"
        self.settings = settings if settings is not None else load(SETTINGS)
        self.state_path = self.root / "observatory" / "engine" / "state.json"
        self.state = load(self.state_path, {"observation": {}, "down": {}})
        self.queue, self.log = [], []
        self.valid = valid  # a function(dict) -> list of error messages; None: jsonschema

    # ------------------------------------------------------------------------------------------- shared

    def errors(self, data):
        if self.valid is not None:
            return self.valid(data)
        return [e.message for e in validator().iter_errors(data)]

    def prefixes(self):
        s = self.settings
        return list(s["registries"]) + [p for ps in s["official_prefixes"].values() for p in ps]

    def to_queue(self, origin, ref, reason, **extra):
        self.queue.append({"origin": origin, "ref": ref, "reason": reason, **extra})

    def write(self):
        d = self.day.isoformat()
        if self.queue:
            q = self.root / "observatory" / "queue" / f"{d}.json"
            old = load(q, {"date": d, "items": []})
            old["items"] += self.queue
            save(q, old, like=1)
        if self.log:
            lf = self.root / "observatory" / "engine" / "log" / f"{d}.json"
            old = load(lf, {"date": d, "entries": []})
            old["entries"] += self.log
            save(lf, old, like=1)
        save(self.state_path, self.state, like=1)
        if getattr(self, "settings_changed", False):
            s = self.settings
            s["official_prefixes"] = dict(sorted(s["official_prefixes"].items()))
            save(self.root / "observatory" / "discovery.json", s)
        if getattr(self, "checked", False):
            self.write_relevance_queue()

    # ------------------------------------------------------------------------------------------- E2

    def check(self):
        """E2: each candidate of the day, in the order discover.py wrote them. All of C1-C7 or the queue."""
        cand = load(self.root / "observatory" / "candidates" / f"{self.day.isoformat()}.json")
        if cand is None:
            self.to_queue("E2", None, "no candidates file for the day")
            return []
        files = agents(self.agents_dir)
        taken = {norm_name(a["agent"]["id"]) for a in files.values()} | {norm_name(a["agent"]["name"]) for a in files.values()}
        cap = self.settings["caps"]["observation_per_day"]
        entered, mode = [], current_mode(self.root)
        for c in cand.get("candidates") or []:
            failed, ficha = self.checks(c, taken)
            if not failed and mode != "auto":
                failed = ["E5: the engine only proposes (mode propose)"]
            if not failed and len(entered) >= cap:
                failed = ["E2.3: over the cap of the day"]
            if failed:
                self.to_queue("E2", c["id"], "; ".join(failed), candidate=c)
                continue
            aid = ficha["agent"]["id"]
            save(self.agents_dir / f"{aid}.json", ficha, like=2)
            # Every agent file has its entry in discovery.json's official_prefixes; one «en observación» has no official
            # page yet (it entered from a public registry), so its entry is an empty list (block 539, option a).
            if aid not in self.settings["official_prefixes"]:
                self.settings["official_prefixes"][aid] = []
                self.settings_changed = True
            taken |= {norm_name(aid), norm_name(ficha["agent"]["name"])}
            self.state["observation"][aid] = {"since": self.day.isoformat(), "source": c["url"], "name": ficha["agent"]["name"],
                                              "streak": 0, "last": None,
                                              **({"relevance": c["relevance"]} if c.get("relevance") else {})}
            self.log.append({"kind": "observation_created", "file": f"{aid}.json", "ref": c["id"], "source": c["url"],
                             **({"relevance": c["relevance"]} if c.get("relevance") else {})})
            entered.append(aid)
        self.checked = True  # write() then lists the queue's top downloads for the Monday review
        return entered

    def checks(self, c, taken):
        """The checks of E2. Offline ones first; C1 and C6 open the source only when the others passed."""
        failed = []
        url, prefixes = c.get("url") or "", self.prefixes()
        if not discover.allowed(url, prefixes):
            failed.append("C2: not an official source or a registry of E1")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", c.get("date") or ""):
            failed.append("C3: no date in the source")
        if c.get("source") in RELEVANCE_SOURCES:  # C4, point 8: an MCP server or a package needs one of a, b, c, d
            c["relevance"] = self.relevance(c)
            if c["relevance"] is None:
                failed.append("C4: " + NO_RELEVANCE)
            elif c.get("source") == "D2" and c.get("kind") is None:
                # point 9 (v1.19): what npm says it is, a package published in npm; an official source that later
                # gives it another kind changes it with correction
                c["kind"] = "package"
        kinds = load(SCHEMA)["properties"]["agent"]["properties"]["kinds"]["items"]["enum"]
        if c.get("kind") not in kinds:
            failed.append(f"C4: kind {c.get('kind')!r} is not one of observatory.v1 kinds")
        if norm_name(c.get("name")) in taken or slug(c.get("name")) in taken:
            failed.append("C5: duplicate of a file or a candidate")
        ficha = self.ficha(c)
        errs = self.errors(ficha)
        if errs:
            failed.append("C7: " + "; ".join(sorted(set(errs)))[:300])
        if failed:
            return failed, None
        try:
            body = fetch(url, prefixes)
        except Exception as e:  # noqa: BLE001
            return [f"C1: the source does not open ({type(e).__name__})"], None
        for k in ("name", "vendor"):  # the text fields the file copies from the source
            v = c.get(k)
            if v is not None and (len(v.split()) > COPIED_WORDS or v.lower() not in body.lower()):
                return [f"C6: the {k} is not in the source"], None
        return [], ficha

    def relevance(self, c):
        """C4 for MCP servers and packages (point 8, signed 18-12 23:24): the first condition met, with its evidence,
        or None. a and b come from what discovery read today; c from discovery.json; d reads npm's public downloads
        API, and the reading is kept on the candidate (c["downloads"]) with its day, as a source."""
        if c.get("advisories"):
            return {"condition": "a", "evidence": c["advisories"]}
        if c.get("cited_by"):
            return {"condition": "b", "evidence": c["cited_by"]}
        maker = official_maker(c, self.settings)
        if maker:
            return {"condition": "c", "evidence": maker}
        best = None
        for pkg in c.get("npm_packages") or []:
            reading = self.downloads(pkg)
            if reading is None:
                continue
            c.setdefault("downloads", []).append(reading)
            if best is None or reading["weekly"] > best["weekly"]:
                best = reading
        if best and best["weekly"] >= self.settings["relevance"]["weekly_downloads"]:
            return {"condition": "d", "evidence": best}
        return None

    def downloads(self, pkg):
        """The last week's downloads of an npm package, from api.npmjs.org (the only new network of point 8)."""
        api = self.settings["downloads_api"]
        url = api + urllib.parse.quote(pkg, safe="@/")
        try:
            data = json.loads(fetch(url, [api]))
        except Exception:  # noqa: BLE001 - no reading: condition d is not met
            return None
        if not isinstance(data.get("downloads"), int):
            return None
        return {"package": pkg, "weekly": data["downloads"], "url": url, "read_on": self.day.isoformat(),
                "period": f'{data.get("start")}..{data.get("end")}'}

    def write_relevance_queue(self):
        """For the Monday review (observatory/engine/relevance-queue.json), from the queue of the last 7 days:
        items, the 10 candidates «sin relevancia demostrada» with the most weekly downloads; and relevant_blocked
        (point 10), every candidate that met C4 but failed another check, with that check as its reason."""
        best, blocked = {}, {}
        for i in range(6, -1, -1):  # oldest first, so the latest queueing of a candidate is the one kept
            d = (self.day - datetime.timedelta(days=i)).isoformat()
            for item in (load(self.root / "observatory" / "queue" / f"{d}.json", {}) or {}).get("items") or []:
                c = item.get("candidate") or {}
                reason = item.get("reason") or ""
                if not c.get("id"):
                    continue
                top = max(c["downloads"], key=lambda r: r["weekly"]) if c.get("downloads") else None
                if NO_RELEVANCE in reason and top:
                    best[c["id"]] = {"id": c["id"], "name": c.get("name"), "url": c.get("url"), "downloads": top, "queued_on": d}
                elif c.get("relevance") and NO_RELEVANCE not in reason:
                    blocked[c["id"]] = {"id": c["id"], "name": c.get("name"), "url": c.get("url"),
                                        "condition": c["relevance"]["condition"], "reason": reason, "queued_on": d,
                                        **({"downloads": top} if top else {})}
        top = sorted(best.values(), key=lambda x: (-x["downloads"]["weekly"], x["id"]))[:self.settings["relevance"]["queue_top"]]
        rel = sorted(blocked.values(), key=lambda x: (-(x.get("downloads") or {}).get("weekly", 0), x["id"]))
        save(self.root / "observatory" / "engine" / "relevance-queue.json",
             {"date": self.day.isoformat(), "items": top, "relevant_blocked": rel}, like=1)
        return top

    def ficha(self, c):
        """The file a candidate would become: only what the candidate says (C7). What the source does not say is
        left out. «En observación», vendor, platforms and local_footprint may be missing (schema v1.18). The MCP
        registry's namespace and npm's publisher are never taken as the vendor (signed 18-12 22:52)."""
        aid = slug(c.get("name"))
        ag = {"id": aid, "name": c.get("name"), "status": "observation", "reviewed_at": self.day.isoformat()}
        if c.get("kind"):
            ag["kinds"] = [c["kind"]]
        for k in ("vendor", "platforms", "local_footprint"):
            if c.get(k) is not None:
                ag[k] = c[k]
        ag["rosmarops"] = {"status": "not_supported"}  # the program's own fact: it does not read a new product
        src = {"url": c.get("url"), "official": True, "accessed_at": self.day.isoformat()}
        ag["sources"] = [{"field": f, "source": dict(src), "verified": {"by": "writer", "at": self.day.isoformat(), "how": "official_doc"}}
                         for f in ("name", "vendor", "kinds", "platforms", "local_footprint") if f in ag]
        return {"schema_version": 1, "agent": ag, "versions": [], "changes": [], "ratings": []}

    # ------------------------------------------------------------------------------------------- E3

    def promote(self):
        """E3: the source of each file «en observación» is opened once a day; 14 days in a row with the name still in
        it, and one more fact, make it complete. A day it fails starts again from zero. After 60 days, off the web."""
        promoted, mode = [], current_mode(self.root)
        for aid, st in sorted(self.state["observation"].items()):
            if st.get("off_web") or st.get("complete"):
                continue
            path = self.agents_dir / f"{aid}.json"
            data = load(path)
            if data is None:
                continue
            if st.get("last") != self.day.isoformat():
                try:
                    ok = st["name"].lower() in fetch(st["source"], [host_prefix(st["source"])]).lower()
                except Exception:  # noqa: BLE001
                    ok = False
                st["streak"] = st["streak"] + 1 if ok else 0
                st["last"] = self.day.isoformat()
                if not ok:
                    self.to_queue("E3", aid, "the source did not open or no longer has the name: the count starts again")
            age = (self.day - datetime.date.fromisoformat(st["since"])).days
            if st["streak"] >= STREAK:
                sourced_fields = {s.get("field") for s in data["agent"].get("sources") or [] if (s.get("source") or {}).get("official") is True}
                missing = [f for f in ("vendor", "platforms", "local_footprint") if f not in data["agent"] or f not in sourced_fields]
                if not any(data.get(k) for k in FACTS):
                    self.to_queue("E3", aid, "14 days, but no verifiable fact beyond the name")
                elif missing:  # E3, v1.18: the three with an official source, or it stays «en observación»
                    self.to_queue("E3", aid, "14 days, but no source yet for " + " and ".join(missing))
                elif mode != "auto":
                    self.to_queue("E3", aid, "E5: the engine only proposes (mode propose); promotion held")
                else:
                    data["agent"]["status"] = "complete"
                    errs = self.errors(data)
                    if errs:
                        self.to_queue("E3", aid, "C7: " + "; ".join(errs)[:300])
                    else:
                        save(path, data)
                        st["complete"] = self.day.isoformat()
                        self.log.append({"kind": "promoted", "file": f"{aid}.json", "ref": aid})
                        promoted.append(aid)
                        continue
            if age >= OBSERVATION_MAX_DAYS and not st.get("complete"):
                st["off_web"] = self.day.isoformat()
                self.log.append({"kind": "left_web", "file": f"{aid}.json", "ref": aid})
        return promoted

    # ------------------------------------------------------------------------------------------- E4

    def revalidate(self):
        """E4: the facts with the oldest revalidation first, ceil(N/30) a day. Passed: the source opens and the fact
        is found in it: its version, or every string of source.watch. A page that opens proves nothing about the fact,
        so a fact with neither a version nor a watched string is never marked as revalidated: it goes to the queue,
        once, to get its strings or a review. Only revalidated_at is written. Nothing is deleted."""
        import collect  # the same comparison as the sandbox templates' watched strings (no tags, no Markdown marks)
        files = agents(self.agents_dir)
        points, blind = [], []
        for aid, data in files.items():
            for path, src, version in sourced(data):
                if version or src.get("watch"):
                    points.append((src.get("revalidated_at") or "", src.get("accessed_at") or "", aid, path, src, version))
                else:
                    blind.append(f"{aid}:{path}")
        share = self.settings["caps"]["revalidation_share"]
        asked = self.state.setdefault("no_phrase", [])
        pending = sorted(set(blind) - set(asked))
        for ref in pending[:math.ceil(len(blind) / share)]:
            self.to_queue("E4", ref, "nothing to look for: the fact has no version and no watched string; to review")
            asked.append(ref)
        if not points:
            return []
        points.sort(key=lambda p: (p[0], p[1], p[2], p[3]))
        today_points = points[:math.ceil(len(points) / share)]
        pages, done, touched, counted = {}, [], set(), set()
        for _, _, aid, path, src, version in today_points:
            url = src["url"]
            if url not in pages:
                try:
                    pages[url] = fetch(url, [host_prefix(url)])
                except Exception as e:  # noqa: BLE001
                    pages[url] = e
            body = pages[url]
            if isinstance(body, Exception):
                if url not in counted:  # a source counts once a day, however many facts it holds
                    counted.add(url)
                    n = self.state["down"].get(url, 0) + 1
                    self.state["down"][url] = n
                    if n == DOWN_TIMES:
                        self.to_queue("E4", url, "fuente caída: 3 revalidations in a row without opening", url=url)
                continue
            self.state["down"].pop(url, None)
            if version and not version_in(version, body):
                self.to_queue("E4", f"{aid}:{path}", f"the version {version} is no longer in the source", url=url)
                continue
            lost = collect.missing_strings(body, src.get("watch") or [])
            if lost:
                self.to_queue("E4", f"{aid}:{path}", "no longer in the source: " + "; ".join(lost)[:300], url=url)
                continue
            src["revalidated_at"] = self.day.isoformat()
            touched.add(aid)
            entry = {"kind": "revalidated", "file": f"{aid}.json", "ref": path, "how": "version" if version else "watch"}
            self.log.append(entry)
            done.append(entry)
        for aid in sorted(touched):
            errs = self.errors(files[aid])
            if errs:  # never written invalid: the facts of that file go to the queue instead
                self.to_queue("E4", aid, "C7: " + "; ".join(errs)[:300])
                continue
            save(self.agents_dir / f"{aid}.json", files[aid])
        return done


def sourced(data, path=""):
    """(json path, source object, version or None) of every sourced fact: each object with url and accessed_at. A
    change's version (changes[i].version) or a release's (versions[i].version) goes with its source."""
    out = []

    def walk(o, p, version):
        if isinstance(o, dict):
            if isinstance(o.get("url"), str) and "accessed_at" in o:
                out.append((p, o, version))
                return
            v = o.get("version") if isinstance(o.get("version"), str) and ("category" in o or "released_at" in o) else version
            for k, x in o.items():
                walk(x, f"{p}/{k}", v)
        elif isinstance(o, list):
            for i, x in enumerate(o):
                walk(x, f"{p}/{i}", version)
    walk(data, path, None)
    return out


def official_maker(c, settings):
    """C4 c: the agent file whose maker publishes the candidate. For the MCP registry, its namespace (reversed domain)
    matches an official domain of discovery.json, or io.github.<org> matches github.com/<org>/; for npm, the package's
    scope is one of official_npm_scopes. Returns {agent, by} or None. Shared hosts never count."""
    out = None
    if c.get("source") == "D1":
        ns = c["id"].split(":", 1)[1].split("/", 1)[0].lower()
        labels = ns.split(".")
        if labels[:2] == ["io", "github"] and len(labels) == 3:
            org_prefix = f"https://github.com/{labels[2]}/"
            for agent, prefixes in sorted(settings["official_prefixes"].items()):
                if org_prefix in prefixes:
                    return {"agent": agent, "by": f"namespace {ns} = {org_prefix}"}
        elif len(labels) >= 2:
            domain = ".".join(reversed(labels))
            if domain not in SHARED_DOMAINS:
                for agent, prefixes in sorted(settings["official_prefixes"].items()):
                    for p in prefixes:
                        host = p.split("/")[2]
                        if host not in SHARED_DOMAINS and (host == domain or host.endswith("." + domain)):
                            return {"agent": agent, "by": f"namespace {ns} = {p}"}
    for pkg in c.get("npm_packages") or []:
        if pkg.startswith("@"):
            scope = pkg.split("/", 1)[0]
            for agent, scopes in sorted((settings.get("official_npm_scopes") or {}).items()):
                if scope in scopes:
                    out = {"agent": agent, "by": f"npm scope {scope}"}
                    return out
    return out


def host_prefix(url):
    """https://host/ of a URL: a fact's own source may redirect within its host, never to another one."""
    m = re.match(r"(https://[^/]+/)", url + "/")
    return m.group(1) if m else url


def version_in(version, body):
    """The version, or its number without a prefix such as v or rust-v, is in the page."""
    forms = {version}
    m = re.search(r"\d+(?:\.\d+)+", version)
    if m:
        forms.add(m.group(0))
    return any(f in body for f in forms)


# ------------------------------------------------------------------------------------------------------------ E5

def week_of(day):
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def sample(day, root=ROOT):
    """E5.1: on a Monday, 10 % (at least 5, or all) of the automatic entries of the previous Monday to Sunday,
    drawn with the week as the seed. Returns the sample, or None on other days or with no entries."""
    if day.isoweekday() != 1:
        return None
    start = day - datetime.timedelta(days=7)
    entries = []
    for i in range(7):
        d = (start + datetime.timedelta(days=i)).isoformat()
        for n, e in enumerate((load(Path(root) / "observatory" / "engine" / "log" / f"{d}.json", {}) or {}).get("entries") or []):
            entries.append({"day": d, "n": n, **e})
    if not entries:
        return None
    week = week_of(start)
    k = min(len(entries), max(SAMPLE_MIN, math.ceil(len(entries) * SAMPLE_SHARE)))
    picked = sorted(random.Random(week).sample(range(len(entries)), k))
    out = {"week": week, "drawn_on": day.isoformat(), "entries": len(entries), "cause_fixed": None,
           "items": [{**entries[i], "verdict": None, "reason": None} for i in picked]}
    path = Path(root) / "observatory" / "engine" / "sample" / f"{week}.json"
    if not path.exists():  # a sample is drawn once; the advisor's verdicts are never overwritten
        save(path, out, like=1)
    return load(path)


def current_mode(root=ROOT):
    """E5.4-5: «propose» from the first sample whose error is over 5 %, until the advisor marks its cause as fixed
    (cause_fixed: true) and a later sample is at 5 % or less. A sample counts once every item has its verdict, or
    earlier when the errors already marked are over 5 % of the whole sample: the verdicts still missing cannot bring
    it back under the cut, and the cut does not wait (E5.4)."""
    mode, failing = "auto", None
    for f in sorted((Path(root) / "observatory" / "engine" / "sample").glob("*.json")):
        s = load(f)
        items = s.get("items") or []
        if not items:
            continue
        rate = sum(i.get("verdict") == "error" for i in items) / len(items)
        if rate <= CUT and any(i.get("verdict") not in ("ok", "error") for i in items):
            continue
        if rate > CUT:
            mode, failing = "propose", s  # the latest sample over 5 % is the one whose cause must be fixed
        elif mode == "propose" and failing.get("cause_fixed") is True:
            mode, failing = "auto", None
    return mode


# ------------------------------------------------------------------------------------------------------------ main

def main(argv):
    if len(argv) < 2 or argv[1] not in ("check", "promote", "revalidate", "sample", "mode"):
        sys.exit(__doc__)
    day = datetime.date.fromisoformat(argv[2]) if len(argv) > 2 else today()
    if argv[1] == "mode":
        print(current_mode())
        return
    if argv[1] == "sample":
        s = sample(day)
        print(f"sample: {'none today' if s is None else s['week'] + ', ' + str(len(s['items'])) + ' items'}; mode {current_mode()}")
        return
    eng = Engine(day)
    result = getattr(eng, argv[1])()
    eng.write()
    print(f"{argv[1]} {day}: {len(result)} written, {len(eng.queue)} to the queue; mode {current_mode()}")


if __name__ == "__main__":
    main(sys.argv)
