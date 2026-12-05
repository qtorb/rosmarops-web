"""Tests for observatory/minimum_watch.py (BV-338 part A §5): local fake pages served on 127.0.0.1, never the internet.

same, changed, gone (two days), moved, a page that only changes its date (same), blocked, and what is read from the
results: the latest file of each product, the evidence of F1, F2, the criteria and test.evidence_url.

Run from the repository root:  python3 -m unittest observatory/tests/test_minimum_watch.py
"""

import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import collect  # noqa: E402
import minimum_watch as mw  # noqa: E402


def page(main, date="November 3, 2026", nav="Home Docs Pricing"):
    return (f"<!doctype html><html><head><title>Doc</title><script>var t={date!r}</script></head><body>"
            f"<header><nav>{nav}</nav></header><main><h1>Workflows</h1><p>Last updated: {date} at 10:42 UTC</p>"
            f"<p>{main}</p></main><footer>© 2026 · built {date}</footer></body></html>")


class Site:
    """A local site: path -> (status, body) or ("redirect", target path)."""

    def __init__(self):
        self.pages = {}
        site = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                got = site.pages.get(self.path)
                if got is None:
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(b"not found")
                    return
                if got[0] == "redirect":
                    self.send_response(301)
                    self.send_header("Location", got[1])
                    self.end_headers()
                    return
                status, body = got
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body.encode("utf-8"))

            def log_message(self, *a):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, path):
        return self.base + path

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def result(pid, measured_at, urls, test_url=None):
    """A minimal result: F1 and F2 without evidence, M1.. with the given addresses."""
    crit = []
    for i, cid in enumerate(mw_ids()):
        c = {"id": cid, "result": "unknown", "how": "official_doc", "unknown_reason": "x"}
        if i < len(urls):
            c.update(result="yes", evidence_url=urls[i], accessed_at=measured_at)
        crit.append(c)
    if test_url:
        crit[0]["test"] = {"procedure_url": "https://example.test/kit/M1", "run_at": measured_at,
                           "evidence_url": test_url, "by": "rosmarops"}
    return {"candidate": {"id": pid, "name": pid}, "measured_at": measured_at,
            "applies": {"third_party_agents": {"value": "yes"}, "runs_on": {"value": "user_machine"}},
            "criteria": crit}


def mw_ids():
    return ["M1", "M2", "M3", "M4", "M5", "M6", "M7"]


class Base(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.addCleanup(self.site.close)
        self.tmp = Path(tempfile.mkdtemp())
        self.watch_dir = self.tmp / "watch"
        env = {k: v for k, v in os.environ.items() if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
        env.update(no_proxy="127.0.0.1,localhost", NO_PROXY="127.0.0.1,localhost")
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(collect, "sleep", lambda s: None),
                  mock.patch.object(mw, "WATCH_DIR", self.watch_dir)):
            p.start()
            self.addCleanup(p.stop)

    def run_day(self, day, results):
        prev, prev_date = mw.previous_readings(day, self.watch_dir)
        out = mw.watch(day, results, prev, prev_date)
        mw.write(self.watch_dir / f"{day}.json", out)
        return out

    def state(self, out, url):
        return next(e["state"] for e in out["entries"] if e["url"] == url)


class States(Base):
    def test_same_changed_moved_gone_and_date_only(self):
        s = self.site
        s.pages = {"/same": (200, page("Create and run workflows.")),
                   "/changed": (200, page("Deactivate a workflow from its settings.")),
                   "/moved": (200, page("Executions API.")),
                   "/gone": (200, page("Credentials API.")),
                   "/dated": (200, page("Stop an execution.", date="November 3, 2026"))}
        urls = [s.url(p) for p in ("/same", "/changed", "/moved", "/gone", "/dated")]
        results = [result("n8n", "2026-11-30", urls)]

        day1 = self.run_day("2026-12-06", results)
        self.assertEqual({e["state"] for e in day1["entries"]}, {"new"})
        self.assertIsNone(day1["previous_date"])

        s.pages["/changed"] = (200, page("Workflows can no longer be deactivated from their settings."))
        s.pages["/moved"] = ("redirect", "/moved-here")
        s.pages["/moved-here"] = (200, page("Executions API."))
        del s.pages["/gone"]
        s.pages["/dated"] = (200, page("Stop an execution.", date="December 7, 2026", nav="Home Docs Pricing Blog"))
        day2 = self.run_day("2026-12-07", results)
        self.assertEqual(day2["previous_date"], "2026-12-06")
        self.assertEqual(self.state(day2, urls[0]), "same")
        self.assertEqual(self.state(day2, urls[1]), "changed")
        self.assertEqual(self.state(day2, urls[2]), "moved")
        self.assertEqual(self.state(day2, urls[3]), "unreachable")  # first day of a 404: not gone yet
        self.assertEqual(self.state(day2, urls[4]), "same")  # only its date, clock time and menu changed
        moved = next(e for e in day2["entries"] if e["url"] == urls[2])
        self.assertEqual(moved["final_url"], s.url("/moved-here"))
        self.assertEqual(moved["previous_final_url"], urls[2])
        changed = next(e for e in day2["entries"] if e["url"] == urls[1])
        self.assertNotEqual(changed["sha256"], changed["previous_sha256"])
        self.assertEqual(len(changed["sha256"]), 64)

        day3 = self.run_day("2026-12-08", results)
        self.assertEqual(self.state(day3, urls[3]), "gone")  # second day in a row
        self.assertEqual(self.state(day3, urls[2]), "same")  # compared with yesterday's final address
        self.assertEqual(self.state(day3, urls[1]), "same")
        gone = next(e for e in day3["entries"] if e["url"] == urls[3])
        self.assertEqual((gone["status"], gone["sha256"]), (404, None))

    def test_domain_that_does_not_answer_two_days(self):
        dead = "http://127.0.0.1:9/nothing-listens-here"  # port 9 (discard): connection refused
        results = [result("x", "2026-11-30", [dead])]
        self.assertEqual(self.state(self.run_day("2026-12-06", results), dead), "unreachable")
        out = self.run_day("2026-12-07", results)
        self.assertEqual(self.state(out, dead), "gone")
        self.assertIsNone(out["entries"][0]["status"])

    def test_server_error_is_retried_then_two_days(self):
        self.site.pages = {"/err": (503, "down")}
        u = self.site.url("/err")
        pauses = []
        with mock.patch.object(collect, "sleep", pauses.append):
            out = self.run_day("2026-12-06", [result("x", "2026-11-30", [u])])
        self.assertEqual(self.state(out, u), "unreachable")
        self.assertEqual(pauses, [collect.PAUSE] * collect.RETRIES)

    def test_blocked(self):
        self.site.pages = {"/wall": (403, "<html><head><title>Just a moment...</title></head><body>cf-chl-</body></html>")}
        u = self.site.url("/wall")
        out = self.run_day("2026-12-06", [result("x", "2026-11-30", [u])])
        self.assertEqual(self.state(out, u), "blocked")
        out = self.run_day("2026-12-07", [result("x", "2026-11-30", [u])])
        self.assertEqual(self.state(out, u), "blocked")  # never gone: the site answers, it refuses the robot

    def test_user_agent_is_the_collectors(self):
        seen = []
        orig = mw._urllib

        def spy(url):
            with mock.patch("urllib.request.urlopen", side_effect=lambda req, timeout: seen.append(
                    (req.get_header("User-agent"), timeout)) or real(req, timeout=timeout)):
                return orig(url)
        real = __import__("urllib.request").request.urlopen
        self.site.pages = {"/a": (200, page("a"))}
        with mock.patch.object(mw, "_urllib", spy):
            self.run_day("2026-12-06", [result("x", "2026-11-30", [self.site.url("/a")])])
        self.assertEqual(seen, [(collect.UA, collect.TIMEOUT)])


class Results(Base):
    def test_latest_result_of_each_product_and_every_evidence_field(self):
        data = self.tmp / "minimum"
        old = result("n8n", "2026-11-25", ["https://old.test/a"])
        new = result("n8n", "2026-11-30", ["https://new.test/a", "https://new.test/b"], test_url="https://new.test/run")
        new["applies"]["runs_on"].update(evidence_url="https://new.test/f2", accessed_at="2026-11-30")
        other = result("dify", "2026-11-27", ["https://dify.test/a"])
        for r in (old, new, other):
            f = data / r["candidate"]["id"] / f"{r['measured_at']}.json"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(r))
        latest = mw.latest_results(data)
        self.assertEqual([(r["candidate"]["id"], r["measured_at"]) for r in latest], [("dify", "2026-11-27"), ("n8n", "2026-11-30")])
        t = [(p, c, f, u) for p, _m, c, f, u in mw.targets(latest)]
        self.assertEqual(t, [("dify", "M1", "evidence_url", "https://dify.test/a"),
                             ("n8n", "F2", "evidence_url", "https://new.test/f2"),
                             ("n8n", "M1", "evidence_url", "https://new.test/a"),
                             ("n8n", "M1", "test.evidence_url", "https://new.test/run"),
                             ("n8n", "M2", "evidence_url", "https://new.test/b")])

    def test_same_address_in_two_criteria_is_read_once(self):
        self.site.pages = {"/a": (200, page("a"))}
        u = self.site.url("/a")
        calls = []
        out = mw.watch("2026-12-06", [result("x", "2026-11-30", [u, u])], {}, None,
                       reader=lambda url: calls.append(url) or mw.read(url))
        self.assertEqual(calls, [u])
        self.assertEqual([e["criterion"] for e in out["entries"]], ["M1", "M2"])

    def test_real_results_on_disk_have_targets(self):
        t = mw.targets(mw.latest_results())
        self.assertTrue(t)
        self.assertTrue(all(u.startswith("https://") for *_x, u in t))


class Summary(Base):
    def test_warnings_only_for_changed_gone_moved(self):
        out = {"date": "2026-12-07", "previous_date": "2026-12-06", "counts": {}, "entries": [
            {"product": "n8n", "criterion": c, "state": s, "url": f"https://x.test/{s}"}
            for c, s in (("M1", "same"), ("M2", "changed"), ("M3", "gone"), ("M4", "moved"), ("M5", "unreachable"),
                         ("M6", "blocked"), ("M7", "new"))]}
        text, warnings = mw.summary(out)
        self.assertEqual(warnings, ["::warning::n8n M2 changed: https://x.test/changed",
                                    "::warning::n8n M3 gone: https://x.test/gone",
                                    "::warning::n8n M4 moved: https://x.test/moved"])
        self.assertIn("| n8n | M3 | gone |  | https://x.test/gone |  |", text)
        self.assertIn("https://x.test/blocked", text)

    def test_more_than_three_blocked_warns(self):
        out = {"date": "d", "previous_date": None, "counts": {}, "entries": [
            {"product": "p", "criterion": "M1", "state": "blocked", "url": f"https://b{i}.test/"} for i in range(4)]}
        _text, warnings = mw.summary(out)
        self.assertEqual(warnings, ["::warning::4 evidence addresses block the robot (more than three)"])

    def test_no_prose_from_the_page_in_the_file(self):
        self.site.pages = {"/a": (200, page("A secret-looking sentence that must not be stored."))}
        out = self.run_day("2026-12-06", [result("x", "2026-11-30", [self.site.url("/a")])])
        self.assertNotIn("secret-looking", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
