"""Tests for observatory/engine.py (rules E2-E5 of observatory/rules/engine.md), with no network: fetch is replaced."""

import copy
import datetime
import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DAY = datetime.date(2026, 12, 18)
GOOD = {"source": "D2", "id": "npm:new-agent", "name": "New Agent", "url": "https://registry.npmjs.org/new-agent",
        "date": "2026-12-17", "kind": "cli", "vendor": "New Co", "platforms": ["linux"], "local_footprint": "yes",
        "advisories": ["MAL-2026-1"]}  # C4 a: a package needs one of a, b, c, d (point 8)
API = "https://api.npmjs.org/downloads/point/last-week/"


class Fake:
    def __init__(self, pages=None, fail=()):
        self.pages, self.fail, self.calls = pages or {}, set(fail), []

    def __call__(self, url, prefixes):
        self.calls.append(url)
        if url in self.fail:
            raise OSError("down")
        return self.pages.get(url, "")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.agents = self.root / "observatory" / "data" / "agents"
        self.agents.mkdir(parents=True)
        shutil.copy(ROOT / "observatory" / "data" / "agents" / "n8n.json", self.agents)
        self.fake = Fake()
        orig = engine.fetch
        engine.fetch = self.fake
        self.addCleanup(lambda: setattr(engine, "fetch", orig))

    def eng(self, day=DAY):
        return engine.Engine(day, root=self.root)

    def candidates(self, *cands, day=DAY):
        p = self.root / "observatory" / "candidates" / f"{day.isoformat()}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"date": day.isoformat(), "candidates": list(cands)}))

    def sample_file(self, week, verdicts, cause_fixed=None):
        p = self.root / "observatory" / "engine" / "sample" / f"{week}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"week": week, "cause_fixed": cause_fixed, "items": [{"verdict": v} for v in verdicts]}))


class Check(Base):
    def run_check(self, *cands):
        self.candidates(*cands)
        e = self.eng()
        out = e.check()
        e.write()
        return out, e

    def test_as_written_a_registry_candidate_goes_to_the_queue(self):
        c = {"source": "D1", "id": "mcp:io.x/a", "name": "A", "url": "https://registry.modelcontextprotocol.io/v0/servers/a",
             "date": "2026-12-18", "kind": None}
        out, e = self.run_check(c)
        self.assertEqual(out, [])
        reason = e.queue[0]["reason"]
        self.assertIn("C4:", reason)
        self.assertIn("C7:", reason)
        self.assertEqual(self.fake.calls, [])  # offline checks failed: the source is not opened
        self.assertEqual(sorted(p.name for p in self.agents.iterdir()), ["n8n.json"])

    def test_a_candidate_that_passes_enters_in_observation(self):
        self.fake.pages[GOOD["url"]] = '{"name": "New Agent", "author": "New Co"}'
        out, e = self.run_check(GOOD)
        self.assertEqual(out, ["new-agent"])
        data = json.loads((self.agents / "new-agent.json").read_text())
        self.assertEqual(data["agent"]["status"], "observation")
        self.assertEqual(list(engine.validator().iter_errors(data)), [])
        st = json.loads((self.root / "observatory" / "engine" / "state.json").read_text())
        self.assertEqual(st["observation"]["new-agent"]["source"], GOOD["url"])
        log = json.loads((self.root / "observatory" / "engine" / "log" / "2026-12-18.json").read_text())
        self.assertEqual(log["entries"][0]["kind"], "observation_created")

    def test_an_entry_in_observation_gets_an_empty_official_prefixes_list(self):
        # Block 539, option a: every agent file has its entry in discovery.json; one «en observación» has no official
        # page yet, so the engine writes "<id>": [] and keeps the others as they were, in order.
        real = (ROOT / "observatory" / "discovery.json").read_text(encoding="utf-8")
        self.fake.pages[GOOD["url"]] = '{"name": "New Agent", "author": "New Co"}'
        self.run_check(GOOD)
        written = json.loads((self.root / "observatory" / "discovery.json").read_text())
        before = json.loads(real)["official_prefixes"]
        self.assertEqual(written["official_prefixes"]["new-agent"], [])
        self.assertEqual({k: v for k, v in written["official_prefixes"].items() if k != "new-agent"}, before)
        self.assertEqual(list(written["official_prefixes"]), sorted(written["official_prefixes"]))
        self.assertEqual((ROOT / "observatory" / "discovery.json").read_text(encoding="utf-8"), real)  # only the run's root

    def test_nothing_entered_leaves_discovery_json_alone(self):
        self.run_check({**GOOD, "kind": "advisory"})
        self.assertFalse((self.root / "observatory" / "discovery.json").exists())

    def test_each_check_fails_alone(self):
        cases = {
            "C2": {**GOOD, "url": "https://blog.example/new-agent"},
            "C3": {**GOOD, "date": None},
            "C4": {**GOOD, "kind": "advisory"},
            "C5": {**GOOD, "name": "n8n"},
            "C7": {**GOOD, "name": "A"},  # an id the schema does not accept
        }
        for code, c in cases.items():
            with self.subTest(code):
                self.fake.pages[c["url"]] = f'{c["name"]} {c.get("vendor")}'
                out, e = self.run_check(c)
                self.assertEqual(out, [])
                self.assertIn(code + ":", e.queue[0]["reason"])
        self.fake.fail.add(GOOD["url"])
        out, e = self.run_check(GOOD)
        self.assertTrue(e.queue[0]["reason"].startswith("C1:"))
        self.fake.fail.clear()
        self.fake.pages[GOOD["url"]] = "something else"
        out, e = self.run_check(GOOD)
        self.assertTrue(e.queue[0]["reason"].startswith("C6:"))

    def test_at_most_five_a_day(self):
        cands = []
        for i in range(7):
            c = {**GOOD, "id": f"npm:a{i}", "name": f"Agent {i}", "url": f"https://registry.npmjs.org/a{i}"}
            self.fake.pages[c["url"]] = f'{c["name"]} New Co'
            cands.append(c)
        out, e = self.run_check(*cands)
        self.assertEqual(len(out), 5)
        self.assertEqual([q["reason"] for q in e.queue], ["E2.3: over the cap of the day"] * 2)

    def test_mode_propose_lets_nothing_in(self):
        self.sample_file("2026-W50", ["error"] * 5)
        self.fake.pages[GOOD["url"]] = "New Agent New Co"
        out, e = self.run_check(GOOD)
        self.assertEqual(out, [])
        self.assertIn("mode propose", e.queue[0]["reason"])

    def test_in_observation_without_platforms_or_footprint(self):
        """v1.18: «en observación», platforms and local_footprint may be missing; never filled with a guess."""
        c = {k: v for k, v in GOOD.items() if k not in ("platforms", "local_footprint")}
        self.fake.pages[c["url"]] = "New Agent New Co"
        out, e = self.run_check(c)
        self.assertEqual(out, ["new-agent"])
        ag = json.loads((self.agents / "new-agent.json").read_text())["agent"]
        self.assertNotIn("platforms", ag)
        self.assertNotIn("local_footprint", ag)
        self.assertEqual(sorted(s["field"] for s in ag["sources"]), ["kinds", "name", "vendor"])

    def test_mcp_server_kind(self):
        c = {**GOOD, "kind": "mcp_server"}
        self.fake.pages[c["url"]] = "New Agent New Co"
        out, e = self.run_check(c)
        self.assertEqual(out, ["new-agent"])
        self.assertEqual(json.loads((self.agents / "new-agent.json").read_text())["agent"]["kinds"], ["mcp_server"])

    def test_without_its_maker_enters_with_no_vendor(self):
        """v1.18 (signed 18-12 22:52): the MCP registry and npm do not name the maker; the file enters without vendor,
        and the registry's namespace is never taken as one."""
        url = "https://registry.modelcontextprotocol.io/v0/servers/io.github.openai%2Falpha/versions/latest"
        c = {"source": "D1", "id": "mcp:io.github.openai/alpha", "name": "Alpha Server", "url": url, "date": "2026-12-18",
             "kind": "mcp_server", "packages": ["io.github.openai/alpha"]}
        self.fake.pages[url] = '{"name": "io.github.openai/alpha", "title": "Alpha Server"}'
        out, e = self.run_check(c)
        self.assertEqual(out, ["alpha-server"])
        ag = json.loads((self.agents / "alpha-server.json").read_text())["agent"]
        self.assertNotIn("vendor", ag)
        self.assertEqual(sorted(s["field"] for s in ag["sources"]), ["kinds", "name"])
        self.assertEqual(list(engine.validator().iter_errors(json.loads((self.agents / "alpha-server.json").read_text()))), [])
        complete = json.loads((self.agents / "alpha-server.json").read_text())
        complete["agent"]["status"] = "complete"
        self.assertIn("'vendor' is a required property", [e.message for e in engine.validator().iter_errors(complete)])

    def test_no_candidates_file(self):
        e = self.eng()
        self.assertEqual(e.check(), [])
        self.assertEqual(e.queue[0]["reason"], "no candidates file for the day")


class Relevance(Base):
    """C4 for MCP servers and packages (point 8, signed 18-12 23:24): a, b, c or d, or the queue «sin relevancia
    demostrada». Never discarded."""

    def mcp(self, ns, **extra):
        url = f"https://registry.modelcontextprotocol.io/v0/servers/{ns}%2Fx/versions/latest"
        self.fake.pages[url] = "Some Server"
        return {"source": "D1", "id": f"mcp:{ns}/x", "name": "Some Server", "url": url, "date": "2026-12-18",
                "kind": "mcp_server", "packages": [f"{ns}/x"], **extra}

    def npm(self, name, weekly=None, **extra):
        url = f"https://registry.npmjs.org/{name}"
        self.fake.pages[url] = name
        if weekly is not None:
            self.fake.pages[API + name] = json.dumps({"downloads": weekly, "start": "2026-12-11", "end": "2026-12-17", "package": name})
        return {"source": "D2", "id": f"npm:{name}", "name": name, "url": url, "date": "2026-12-18", "kind": "mcp_server",
                "packages": [name], "npm_packages": [name], **extra}

    def run_check(self, *cands):
        self.candidates(*cands)
        e = self.eng()
        out = e.check()
        e.write()
        return out, e

    def entered_by(self, aid):
        return json.loads((self.root / "observatory" / "engine" / "state.json").read_text())["observation"][aid]["relevance"]

    def test_a_advisory(self):
        out, _ = self.run_check(self.npm("adv-pkg", advisories=["MAL-2026-1"]))
        self.assertEqual(out, ["adv-pkg"])
        self.assertEqual(self.entered_by("adv-pkg"), {"condition": "a", "evidence": ["MAL-2026-1"]})

    def test_b_cited_by_an_official_page(self):
        out, _ = self.run_check(self.npm("cited-pkg", cited_by=["https://code.claude.com/docs/en/mcp"]))
        self.assertEqual(out, ["cited-pkg"])
        self.assertEqual(self.entered_by("cited-pkg")["condition"], "b")

    def test_c_published_by_the_maker_of_an_agent(self):
        out, _ = self.run_check(self.mcp("io.github.openai"))  # github.com/openai/ is an official prefix of codex
        self.assertEqual(out, ["some-server"])
        self.assertEqual(self.entered_by("some-server")["evidence"]["agent"], "codex")
        s = json.loads((ROOT / "observatory/discovery.json").read_text())
        self.assertEqual(engine.official_maker(self.mcp("com.claude"), s)["agent"], "claude-code")  # code.claude.com
        for ns in ("io.github", "io.github.someone", "com.github", "ae.ovation", "dev.pages"):
            self.assertIsNone(engine.official_maker(self.mcp(ns), s), ns)
        s["official_npm_scopes"] = {"claude-code": ["@anthropic-ai"]}
        self.assertEqual(engine.official_maker(self.npm("@anthropic-ai/mcp"), s)["agent"], "claude-code")
        self.assertIsNone(engine.official_maker(self.npm("@someone/mcp"), s))

    def test_d_weekly_downloads(self):
        out, e = self.run_check(self.npm("popular-mcp", 5000), self.npm("quiet-mcp", 4999))
        self.assertEqual(out, ["popular-mcp"])
        ev = self.entered_by("popular-mcp")["evidence"]
        self.assertEqual((ev["weekly"], ev["read_on"], ev["url"]), (5000, "2026-12-18", API + "popular-mcp"))
        q = [i for i in e.queue if i["ref"] == "npm:quiet-mcp"][0]
        self.assertIn("C4: sin relevancia demostrada", q["reason"])
        self.assertEqual(q["candidate"]["downloads"][0]["weekly"], 4999)  # kept as the source of the decision
        self.assertTrue(all(u.startswith(("https://registry.", API)) for u in self.fake.calls))

    def test_none_goes_to_the_queue_never_discarded(self):
        out, e = self.run_check(self.mcp("ae.ovation"))
        self.assertEqual(out, [])
        self.assertEqual(e.queue[0]["reason"], "C4: sin relevancia demostrada")
        self.assertEqual(e.queue[0]["candidate"]["id"], "mcp:ae.ovation/x")

    def test_relevance_queue_top_ten(self):
        cands = [self.npm(f"pkg-{i}", 100 * i) for i in range(1, 13)]
        out, e = self.run_check(*cands)
        self.assertEqual(out, [])
        top = json.loads((self.root / "observatory" / "engine" / "relevance-queue.json").read_text())
        self.assertEqual([i["id"] for i in top["items"]], [f"npm:pkg-{i}" for i in range(12, 2, -1)])
        self.assertEqual(top["items"][0]["downloads"]["weekly"], 1200)


class Package(Relevance):
    """Point 9 (v1.19): an npm package that meets C4 and that its source does not declare an MCP server enters with
    kinds ["package"]. Point 10: the Monday list also has what met C4 but failed another check, with the reason."""

    def test_a_relevant_package_enters_as_package(self):
        out, _ = self.run_check(self.npm("big-pkg", 9000, kind=None))
        self.assertEqual(out, ["big-pkg"])
        data = json.loads((self.agents / "big-pkg.json").read_text())
        self.assertEqual(data["agent"]["kinds"], ["package"])
        self.assertEqual(list(engine.validator().iter_errors(data)), [])
        self.assertEqual(self.entered_by("big-pkg")["condition"], "d")

    def test_declared_mcp_server_stays_mcp_server(self):
        out, _ = self.run_check(self.npm("big-mcp", 9000))  # kind mcp_server from its keyword
        self.assertEqual(json.loads((self.agents / "big-mcp.json").read_text())["agent"]["kinds"], ["mcp_server"])

    def test_without_relevance_no_kind_is_given(self):
        out, e = self.run_check(self.npm("small-pkg", 10, kind=None))
        self.assertEqual(out, [])
        self.assertIn("C4: sin relevancia demostrada", e.queue[0]["reason"])
        self.assertIsNone(e.queue[0]["candidate"]["kind"])

    def test_relevant_but_blocked_in_the_monday_list(self):
        blocked = self.npm("n8n", 50000, kind=None)  # meets d, but a file named n8n exists (C5)
        out, e = self.run_check(blocked, self.npm("quiet", 20, kind=None))
        self.assertEqual(out, [])
        rq = json.loads((self.root / "observatory" / "engine" / "relevance-queue.json").read_text())
        self.assertEqual([i["id"] for i in rq["relevant_blocked"]], ["npm:n8n"])
        item = rq["relevant_blocked"][0]
        self.assertEqual(item["condition"], "d")
        self.assertIn("C5: duplicate", item["reason"])
        self.assertEqual(item["downloads"]["weekly"], 50000)
        self.assertEqual([i["id"] for i in rq["items"]], ["npm:quiet"])


class Promote(Base):
    def enter(self, facts=True, cand=GOOD):
        self.fake.pages[GOOD["url"]] = "New Agent New Co"
        self.candidates(cand)
        e = self.eng()
        e.check()
        e.write()
        if facts:
            p = self.agents / "new-agent.json"
            d = json.loads(p.read_text())
            d["changes"] = copy.deepcopy(json.loads((self.agents / "n8n.json").read_text())["changes"][:1])  # a dated fact
            p.write_text(json.dumps(d, indent=2))

    def days(self, n, start=DAY):
        out = []
        for i in range(1, n + 1):
            e = self.eng(start + datetime.timedelta(days=i))
            out.append(e.promote())
            e.write()
        return out

    def status(self):
        return json.loads((self.agents / "new-agent.json").read_text())["agent"]["status"]

    def test_fourteen_days_in_a_row(self):
        self.enter()
        res = self.days(13)
        self.assertEqual(self.status(), "observation")
        self.assertTrue(all(r == [] for r in res))
        self.assertEqual(self.days(1, DAY + datetime.timedelta(days=13)), [["new-agent"]])
        self.assertEqual(self.status(), "complete")

    def test_a_failing_day_starts_again(self):
        self.enter()
        self.days(10)
        self.fake.fail.add(GOOD["url"])
        self.days(1, DAY + datetime.timedelta(days=10))
        self.fake.fail.clear()
        self.days(13, DAY + datetime.timedelta(days=11))
        self.assertEqual(self.status(), "observation")
        self.days(1, DAY + datetime.timedelta(days=24))
        self.assertEqual(self.status(), "complete")

    def test_no_fact_beyond_the_name(self):
        self.enter(facts=False)
        self.days(14)
        self.assertEqual(self.status(), "observation")

    def test_complete_needs_platforms_and_footprint_with_source(self):
        c = {k: v for k, v in GOOD.items() if k not in ("platforms", "local_footprint")}
        self.enter(cand=c)
        res = self.days(14)
        self.assertEqual(self.status(), "observation")
        q = json.loads((self.root / "observatory" / "queue" / "2027-01-01.json").read_text())["items"]
        self.assertIn("14 days, but no source yet for platforms and local_footprint", [i["reason"] for i in q])  # vendor has one
        p = self.agents / "new-agent.json"
        d = json.loads(p.read_text())
        d["agent"]["platforms"], d["agent"]["local_footprint"] = ["linux"], "yes"  # values without a source entry
        p.write_text(json.dumps(d, indent=2))
        self.days(1, DAY + datetime.timedelta(days=14))
        self.assertEqual(self.status(), "observation")
        src = d["agent"]["sources"][0]
        d["agent"]["sources"] += [{**src, "field": "platforms"}, {**src, "field": "local_footprint"}]
        p.write_text(json.dumps(d, indent=2))
        self.days(1, DAY + datetime.timedelta(days=15))
        self.assertEqual(self.status(), "complete")

    def test_complete_needs_vendor_with_an_official_source(self):
        c = {k: v for k, v in GOOD.items() if k != "vendor"}
        self.enter(cand=c)
        p = self.agents / "new-agent.json"
        d = json.loads(p.read_text())
        self.assertNotIn("vendor", d["agent"])
        self.days(14)
        self.assertEqual(self.status(), "observation")
        q = json.loads((self.root / "observatory" / "queue" / "2027-01-01.json").read_text())["items"]
        self.assertIn("14 days, but no source yet for vendor", [i["reason"] for i in q])
        src = d["agent"]["sources"][0]
        d["agent"]["vendor"] = "New Co"
        d["agent"]["sources"].append({**src, "field": "vendor", "source": {**src["source"], "official": False}})
        p.write_text(json.dumps(d, indent=2))
        self.days(1, DAY + datetime.timedelta(days=14))
        self.assertEqual(self.status(), "observation")  # a source that is not official does not count
        d["agent"]["sources"][-1]["source"]["official"] = True
        p.write_text(json.dumps(d, indent=2))
        self.days(1, DAY + datetime.timedelta(days=15))
        self.assertEqual(self.status(), "complete")

    def test_off_the_web_after_sixty_days(self):
        self.enter(facts=False)
        e = self.eng(DAY + datetime.timedelta(days=60))
        e.promote()
        e.write()
        st = json.loads((self.root / "observatory" / "engine" / "state.json").read_text())
        self.assertTrue(st["observation"]["new-agent"]["off_web"])
        self.assertTrue((self.agents / "new-agent.json").exists())  # never deleted


class Revalidate(Base):
    def test_a_thirtieth_a_day_and_nothing_else_changes(self):
        before = json.loads((self.agents / "n8n.json").read_text())
        points = engine.sourced(before)
        for _, src, version in points:
            self.fake.pages[src["url"]] = "page " + (version or "")
        e = self.eng()
        done = e.revalidate()
        e.write()
        self.assertEqual(len(done), math.ceil(sum(1 for p in points if p[2]) / 30))  # only what can be found
        self.assertTrue(all(d["how"] == "version" for d in done))
        after = json.loads((self.agents / "n8n.json").read_text())
        for p, src, _ in engine.sourced(after):
            src.pop("revalidated_at", None)
        self.assertEqual(after, before)
        self.assertEqual((self.agents / "n8n.json").read_text().splitlines()[1][:2], "  ")  # same indentation

    def test_oldest_first_round_the_whole_month(self):
        data = json.loads((self.agents / "n8n.json").read_text())
        for _, src, version in engine.sourced(data):
            self.fake.pages[src["url"]] = version or "x"
        n = sum(1 for p in engine.sourced(data) if p[2])  # a fact with nothing to look for is never revalidated
        for i in range(30):
            e = self.eng(DAY + datetime.timedelta(days=i))
            e.revalidate()
            e.write()
        data = json.loads((self.agents / "n8n.json").read_text())
        self.assertEqual(sum(1 for _, s, _ in engine.sourced(data) if s.get("revalidated_at")), n)
        self.assertNotIn("no_phrase", e.state)  # and it does not go to the queue either (GTM-305, addenda 1)

    def test_a_page_that_opens_is_not_enough(self):
        """GTM-305: the fact is found by its watched strings, or it goes to the queue; never «it opens»."""
        data = json.loads((self.agents / "n8n.json").read_text())
        path, src, _ = next(p for p in engine.sourced(data) if not p[2])
        src["watch"] = ["runs on any path", "blockReadsOutside"]
        (self.agents / "n8n.json").write_text(json.dumps(data, indent=2))
        settings = {**json.loads((ROOT / "observatory/discovery.json").read_text()), "caps": {"revalidation_share": 1, "observation_per_day": 5}}
        for _, s, version in engine.sourced(data):
            self.fake.pages[s["url"]] = "<html><body><p>It runs on <b>any</b> path. <code>blockReadsOutside</code> " + (version or "") + "</p></body></html>"
        e = engine.Engine(DAY, root=self.root, settings=settings, valid=lambda d: [])
        done = e.revalidate()
        self.assertIn({"kind": "revalidated", "file": "n8n.json", "ref": path, "how": "watch"}, done)
        self.assertNotIn("opens", {d["how"] for d in done})
        self.assertEqual(e.queue, [])  # the facts with nothing to look for are left alone
        self.assertEqual(sum(1 for _, s, v in engine.sourced(json.loads((self.agents / "n8n.json").read_text())) if not v and not s.get("watch")),
                         sum(1 for _, s, v in engine.sourced(data) if not v and not s.get("watch")))
        self.fake.pages[src["url"]] = "<html><body><p>Outside your working directories, most commands prompt.</p></body></html>"
        e = engine.Engine(DAY, root=self.root, settings=settings, valid=lambda d: [])
        done = e.revalidate()
        self.assertNotIn(path, [d["ref"] for d in done])
        self.assertTrue(any(q["ref"] == f"n8n:{path}" and q["reason"].startswith("no longer in the source: runs on") for q in e.queue))

    def test_a_release_is_found_by_its_version(self):
        data = {"versions": [{"version": "0.66.0", "released_at": "2026-10-27", "source": {"url": "https://x.test/r", "official": True, "accessed_at": "2026-10-30"}}]}
        self.assertEqual([(p, v) for p, _, v in engine.sourced(data)], [("/versions/0/source", "0.66.0")])

    def test_a_version_no_longer_there_goes_to_the_queue(self):
        data = json.loads((self.agents / "n8n.json").read_text())
        points = [p for p in engine.sourced(data) if p[2]]
        self.assertTrue(points, "n8n.json has a change with a version")
        for _, src, _ in engine.sourced(data):
            self.fake.pages[src["url"]] = "no versions here"
        e = engine.Engine(DAY, root=self.root, settings={**json.loads((ROOT / "observatory/discovery.json").read_text()),
                                                          "caps": {"revalidation_share": 1, "observation_per_day": 5}})
        e.revalidate()
        self.assertTrue(any("is no longer in the source" in q["reason"] for q in e.queue))
        self.assertTrue(engine.version_in("rust-v0.170.0", "released 0.170.0"))
        self.assertFalse(engine.version_in("1.5.7", "1.5.8"))

    def test_a_source_counts_once_a_day(self):
        shutil.copy(ROOT / "observatory" / "data" / "agents" / "kanvas.json", self.agents)
        (self.agents / "n8n.json").unlink()
        data = json.loads((self.agents / "kanvas.json").read_text())
        urls = [src["url"] for _, src, _ in engine.sourced(data)]
        self.assertGreater(len(urls), len(set(urls)), "n8n.json has facts sharing a source")
        for u in urls:
            self.fake.fail.add(u)
        settings = {**json.loads((ROOT / "observatory/discovery.json").read_text()), "caps": {"revalidation_share": 1, "observation_per_day": 5}}
        e = engine.Engine(DAY, root=self.root, settings=settings)
        e.revalidate()
        self.assertEqual(e.queue, [])
        self.assertEqual(set(e.state["down"].values()), {1})

    def test_down_three_times(self):
        data = json.loads((self.agents / "n8n.json").read_text())
        for _, src, _ in engine.sourced(data):
            self.fake.fail.add(src["url"])
        settings = {**json.loads((ROOT / "observatory/discovery.json").read_text()), "caps": {"revalidation_share": 1, "observation_per_day": 5}}
        queued = []
        for i in range(4):
            e = engine.Engine(DAY + datetime.timedelta(days=i), root=self.root, settings=settings)
            e.revalidate()
            e.write()
            queued.append(sum("fuente caída" in q["reason"] for q in e.queue))
        self.assertEqual(queued[:2], [0, 0])
        self.assertGreater(queued[2], 0)
        self.assertEqual(queued[3], 0)  # reported once, on the third time
        self.assertEqual(json.loads((self.agents / "n8n.json").read_text()), data)


class Sample(Base):
    def log(self, day, n, root=None):
        p = (root or self.root) / "observatory" / "engine" / "log" / f"{day.isoformat()}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"entries": [{"kind": "revalidated", "file": "n8n.json", "ref": f"/x/{i}"} for i in range(n)]}))

    def test_monday_ten_percent_at_least_five(self):
        monday = datetime.date(2026, 12, 21)
        self.log(datetime.date(2026, 12, 15), 60)
        self.log(datetime.date(2026, 12, 20), 40)
        self.log(monday, 99)  # this week: not in this sample
        s = engine.sample(monday, self.root)
        self.assertEqual(s["entries"], 100)
        self.assertEqual(len(s["items"]), 10)
        self.assertTrue(all(i["verdict"] is None for i in s["items"]))
        again = engine.sample(monday, self.root)
        self.assertEqual(again, s)
        self.assertIsNone(engine.sample(datetime.date(2026, 12, 22), self.root))

    def test_small_week_and_fixed_draw(self):
        monday = datetime.date(2026, 12, 21)
        self.log(datetime.date(2026, 12, 16), 3)
        self.assertEqual(len(engine.sample(monday, self.root)["items"]), 3)
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        for r in (self.root, Path(other.name)):
            self.log(datetime.date(2026, 12, 16), 80, root=r)
        p = self.root / "observatory" / "engine" / "sample"
        shutil.rmtree(p)
        a = engine.sample(monday, self.root)
        b = engine.sample(monday, Path(other.name))
        self.assertEqual([i["ref"] for i in a["items"]], [i["ref"] for i in b["items"]])

    def test_mode(self):
        self.assertEqual(engine.current_mode(self.root), "auto")
        self.sample_file("2026-W50", ["ok"] * 19 + ["error"])  # exactly 5 %
        self.assertEqual(engine.current_mode(self.root), "auto")
        self.sample_file("2026-W51", ["ok"] * 9 + ["error"])  # 10 %
        self.assertEqual(engine.current_mode(self.root), "propose")
        self.sample_file("2026-W52", ["ok"] * 10)
        self.assertEqual(engine.current_mode(self.root), "propose")  # the cause is not marked as fixed
        self.sample_file("2026-W51", ["ok"] * 9 + ["error"], cause_fixed=True)
        self.assertEqual(engine.current_mode(self.root), "auto")
        self.sample_file("2027-W01", ["ok", None])  # not reviewed yet: does not count
        self.assertEqual(engine.current_mode(self.root), "auto")
        # one error in five is 20 % whatever the two missing verdicts say: the cut does not wait for them
        self.sample_file("2027-W02", ["error", "ok", "ok", None, None])
        self.assertEqual(engine.current_mode(self.root), "propose")
        self.sample_file("2027-W02", ["error"] + ["ok"] * 18 + [None])  # 1 of 20 so far: still not over the cut
        self.assertEqual(engine.current_mode(self.root), "auto")


class Real(unittest.TestCase):
    def test_every_file_has_sourced_facts_and_validates(self):
        v = engine.validator()
        for f in sorted((ROOT / "observatory" / "data" / "agents").glob("*.json")):
            d = json.loads(f.read_text())
            self.assertEqual(list(v.iter_errors(d)), [], f.name)
            self.assertTrue(engine.sourced(d), f.name)


if __name__ == "__main__":
    unittest.main()
