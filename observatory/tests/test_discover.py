"""Tests for observatory/discover.py (rule E1 of observatory/rules/engine.md), with no network: fetch is replaced."""

import datetime
import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import discover  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DAY = datetime.date(2026, 12, 18)
MCP = "https://registry.modelcontextprotocol.io/v0/servers"
NPM = "https://registry.npmjs.org/-/v1/search"


def settings(**caps):
    s = json.loads((ROOT / "observatory" / "discovery.json").read_text(encoding="utf-8"))
    s["caps"].update(caps)
    s["official_prefixes"] = {"demo": ["https://demo.example/"]}
    return s


SOURCES = [{"id": "F14", "method": "osv-csv", "public_url": "https://osv.dev/list", "name": "OSV"},
           {"id": "F15", "method": "nvd", "public_url": "https://nvd.nist.gov/", "name": "NVD"},
           {"id": "F1", "method": "changelog-web", "public_url": "https://demo.example/changelog", "name": "Demo"}]
AGENT = {"agent": {"id": "demo"}, "sources": [{"source": {"url": "https://demo.example/docs", "official": True}}]}
RAW = {"sources": [
    {"id": "F14", "opened": True, "new": [{"date": "2026-12-17", "text": "MAL-2026-1 bad-pkg: Malicious code"}]},
    {"id": "F15", "opened": True, "new": [{"date": "2026-12-16", "text": "CVE-2026-2 [MCP]: something"}]},
    {"id": "F1", "opened": True, "new": [{"date": "2026-12-17", "text": "not an advisory source"}]},
]}


def server(name, day, status="active"):
    return {"server": {"name": name, "title": name.upper()},
            "_meta": {"io.modelcontextprotocol.registry/official": {"status": status, "publishedAt": f"{day}T05:00:00Z"}}}


class Fake:
    def __init__(self, pages=None, fail=()):
        self.pages, self.fail, self.calls = pages or {}, set(fail), []

    def __call__(self, url, prefixes):
        self.calls.append(url)
        if not discover.allowed(url, prefixes):
            raise discover.Refused(url)
        base = url.split("?")[0]
        if base in self.fail:
            raise OSError("down")
        if base == MCP:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            if "cursor" in q:
                return json.dumps({"servers": [server("io.x/second", "2026-12-17")], "metadata": {}})
            return json.dumps({"servers": [server("io.x/first", "2026-12-18"), server("io.x/old", "2026-12-18", "deleted")],
                               "metadata": {"nextCursor": "c1"}})
        if base == NPM:
            kw = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["text"][0]
            return json.dumps({"objects": [
                {"package": {"name": "agent-a", "date": "2026-12-17T10:00:00Z", "keywords": ["mcp-server"]}},
                {"package": {"name": "bad-pkg", "date": "2026-12-17T09:00:00Z"}},
                {"package": {"name": "cited-pkg", "date": "2026-12-17T08:00:00Z"}},
                {"package": {"name": "too-old", "date": "2026-11-01T10:00:00Z"}},
                {"package": {"name": f"only-{kw.split(':')[1]}", "date": "2026-12-18T01:00:00Z"}}]})
        if url in self.pages:
            return self.pages[url]
        raise OSError(f"no page {url}")


class Discover(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        page = ('<p>Install cited-pkg for the MCP tools.</p><a href="/docs/permissions">p</a><a href="/blog/launch">b</a><a href="https://other.example/changelog">o</a>'
                '<a href="/changelog#top">known</a><a href="/docs/sandbox">s</a>')
        self.fake = Fake(pages={"https://demo.example/docs": page})
        self.orig = discover.fetch
        discover.fetch = self.fake
        self.addCleanup(lambda: setattr(discover, "fetch", self.orig))

    def run_it(self, **kw):
        args = dict(today=DAY, out_dir=self.out, settings=settings(candidates_per_source=100), sources=SOURCES,
                    agent_files=[AGENT], raw=RAW)
        args.update(kw)
        return discover.discover(**args)

    def ids(self, r, source=None):
        return [c["id"] for c in r["candidates"] if source in (None, c["source"])]

    def test_each_source(self):
        r = self.run_it()
        self.assertEqual(self.ids(r, "D1"), ["mcp:io.x/first", "mcp:io.x/second"])  # the deleted one is left out
        self.assertIn("npm:agent-a", self.ids(r, "D2"))
        self.assertNotIn("npm:too-old", self.ids(r, "D2"))
        self.assertEqual(sorted(self.ids(r, "D4")), ["advisory:CVE-2026-2", "advisory:MAL-2026-1"])
        self.assertEqual(sorted(self.ids(r, "D5")), ["source:https://demo.example/docs/permissions",
                                                     "source:https://demo.example/docs/sandbox"])
        self.assertEqual(r["sources"]["D3"]["opened"], False)
        self.assertTrue(r["sources"]["D3"]["reason"].startswith("paused"))

    def test_fields_of_e1_2(self):
        r = self.run_it()
        for c in r["candidates"]:
            self.assertTrue({"source", "id", "name", "url", "date", "kind"} <= set(c), c)
            self.assertTrue(c["url"].startswith("https://"), c)
        adv = {c["id"]: c for c in r["candidates"] if c["source"] == "D4"}
        self.assertEqual(adv["advisory:CVE-2026-2"]["url"], "https://nvd.nist.gov/vuln/detail/CVE-2026-2")
        self.assertEqual(adv["advisory:MAL-2026-1"]["url"], "https://osv.dev/vulnerability/MAL-2026-1")
        self.assertTrue(all(c["date"] is None for c in r["candidates"] if c["source"] == "D5"))

    def test_cap_and_order(self):
        r = self.run_it(settings=settings(candidates_per_day=3, candidates_per_source=100))
        self.assertEqual(len(r["candidates"]), 3)
        self.assertEqual([c["id"] for c in r["candidates"]], ["npm:bad-pkg", "advisory:MAL-2026-1", "advisory:CVE-2026-2"])
        self.assertTrue(r["over_cap"])
        self.assertTrue(all(o["reason"] == "fuera por tope" for o in r["over_cap"]))
        self.assertEqual(self.run_it(settings=settings(candidates_per_day=3, candidates_per_source=100)), r)  # deterministic

    def test_priority_of_e1_4(self):
        """With an advisory first, then cited by an official page, then the rest, most recent first; within the cap."""
        r = self.run_it()
        ids = [c["id"] for c in r["candidates"]]
        tier0 = ["npm:bad-pkg", "advisory:MAL-2026-1", "advisory:CVE-2026-2"]
        self.assertEqual(ids[:3], tier0)  # bad-pkg is named in the OSV advisory of today's raw
        tier1 = ids[3:6]
        self.assertEqual(tier1, ["npm:cited-pkg", "source:https://demo.example/docs/permissions",
                                 "source:https://demo.example/docs/sandbox"])
        rest = [c for c in r["candidates"][6:]]
        days = [c["date"] for c in rest]
        self.assertEqual(days, sorted(days, reverse=True))
        self.assertNotIn("npm:agent-a", tier0 + tier1)
        # a changelog that names a package is not an advisory
        raw = {"sources": RAW["sources"] + [{"id": "F1", "opened": True, "new": [{"date": "2026-12-17", "text": "fixed agent-a"}]}]}
        self.assertNotIn("npm:agent-a", [c["id"] for c in self.run_it(raw=raw)["candidates"][:3]])

    def test_kinds_from_the_source(self):
        r = {c["id"]: c for c in self.run_it()["candidates"]}
        self.assertEqual(r["mcp:io.x/first"]["kind"], "mcp_server")  # every entry of the MCP registry is one
        self.assertEqual(r["npm:agent-a"]["kind"], "mcp_server")  # keyword mcp-server in the package
        self.assertIsNone(r["npm:bad-pkg"]["kind"])  # nothing in the source says what it is

    def test_evidence_for_c4(self):
        """C4 a and b (point 8): the advisory that names the package, and the official page that cites it."""
        r = {c["id"]: c for c in self.run_it()["candidates"]}
        self.assertEqual(r["npm:bad-pkg"]["advisories"], ["MAL-2026-1"])
        self.assertEqual(r["npm:cited-pkg"]["cited_by"], ["https://demo.example/docs"])
        self.assertNotIn("advisories", r["npm:agent-a"])
        self.assertEqual(r["npm:agent-a"]["npm_packages"], ["agent-a"])

    def test_nothing_after_the_day(self):
        r = self.run_it(today=datetime.date(2026, 12, 17))
        self.assertTrue(all(c["date"] is None or c["date"] <= "2026-12-17" for c in r["candidates"]))
        self.assertNotIn("mcp:io.x/first", [c["id"] for c in r["candidates"]])  # published on 18-12

    def test_a_plain_word_is_not_a_citation(self):
        self.assertFalse(discover.mentioned("seo", "Improve the seo of your docs"))
        self.assertTrue(discover.mentioned("seo-mcp", "Install seo-mcp first"))
        self.assertTrue(discover.mentioned("@acme/seo", "npm i @acme/seo"))
        self.assertFalse(discover.mentioned("seo-mcp", "Install seo-mcp-pro first"))

    def test_cap_per_source(self):
        r = self.run_it(settings=settings(candidates_per_day=40, candidates_per_source=1))
        self.assertEqual(sorted(c["source"] for c in r["candidates"]), ["D1", "D2", "D4", "D5"])
        self.assertIn({"source": "D1", "id": "mcp:io.x/second", "reason": "fuera por tope"}, r["over_cap"])

    def test_no_host_outside_the_settings(self):
        self.run_it()
        allowed = [MCP, NPM, "https://demo.example/"]
        for url in self.fake.calls:
            self.assertTrue(any(url.startswith(p) for p in allowed), url)
        with self.assertRaises(discover.Refused):
            discover.http_get("https://evil.example/", ["https://demo.example/"])
        with self.assertRaises(discover.Refused):
            discover.http_get("http://demo.example/", ["https://demo.example/"])

    def test_a_failing_source_does_not_stop_the_others(self):
        self.fake.fail.add(MCP)
        r = self.run_it()
        self.assertFalse(r["sources"]["D1"]["opened"])
        self.assertTrue(self.ids(r, "D2"))
        r = self.run_it(raw={})
        self.assertEqual(self.ids(r, "D4"), [])

    def test_since_is_the_previous_file(self):
        (self.out / "2026-12-15.json").write_text("{}")
        (self.out / "2026-12-18.json").write_text("{}")
        self.assertEqual(self.run_it()["since"], "2026-12-15")
        self.assertEqual(discover.previous_day(Path(self.tmp.name) / "none", DAY), "2026-12-17")

    def test_settings_file(self):
        s = json.loads((ROOT / "observatory" / "discovery.json").read_text(encoding="utf-8"))
        self.assertEqual(s["keywords"], ["mcp-server", "model-context-protocol", "ai-agent", "coding-agent", "claude-code",
                                         "codex", "gemini-cli", "agent-orchestrator"])  # E1.3, signed
        self.assertEqual(s["caps"], {"candidates_per_day": 40, "candidates_per_source": 10, "observation_per_day": 5,
                                       "revalidation_share": 30})
        agents = {p.stem for p in (ROOT / "observatory" / "data" / "agents").glob("*.json")}
        self.assertEqual(set(s["official_prefixes"]), agents)
        for prefixes in s["official_prefixes"].values():
            self.assertTrue(all(p.startswith("https://") and p.endswith("/") for p in prefixes))


if __name__ == "__main__":
    unittest.main()
