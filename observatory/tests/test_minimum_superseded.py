"""GTM-257 (rule signed by Albert, 30-11 17:47; ADR docs/decisions/2026-11-30-superseded-before-publication.md): a
Control Baseline result corrected before its publish_after never comes out, in the tables, the history or the public
JSON; one corrected after it came out stays in the history. Checked on the reviewed results of 30-11 and on a synthetic
case.

    python3 -m unittest observatory/tests/test_minimum_superseded.py
"""
import copy
import html
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
sys.path.insert(0, str(ROOT / "observatory" / "tests"))
import minimum  # noqa: E402
from test_minimum import CRIT, FIX, PASS, load, run_build  # noqa: E402

DAYS = ("2026-11-30", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-13", "2026-12-14")
# GTM-308: the first results that replace a published one (n8n and n8n Cloud, notified on 25-12, out on 8-1-2027).
DAYS_AGAIN = ("2026-12-24", "2027-01-07", "2027-01-08")


def known(res, d):
    """The files that existed on day d: a file is in the data from the day its vendor was notified."""
    return [(f, r) for f, r in res if r["vendor"]["notified_at"] <= d]


def current(res, today):
    """The file each product shows as its result on a day: the latest one published."""
    return {rid: rs[-1] for rid, rs in minimum.published(res, today).items()}


def latest(res, today):
    return {rid: (rs[-1]["measured_at"], rs[-1]["met"], rs[-1]["total"], len(rs))
            for rid, rs in minimum.published(res, today).items()}


class Rule(unittest.TestCase):
    def setUp(self):
        self.res = minimum.load()

    def test_paperclip_waits_for_14_12_and_comes_out_with_30_11(self):
        for d in ("2026-12-10", "2026-12-11", "2026-12-12", "2026-12-13"):
            self.assertNotIn("paperclip", minimum.published(self.res, d), d)
        self.assertEqual(latest(self.res, "2026-12-14")["paperclip"], ("2026-11-30", 4, 7, 1))

    def test_n8n_on_10_12_only_30_11_without_history(self):
        self.assertEqual(latest(self.res, "2026-12-10")["n8n"], ("2026-11-30", 4, 6, 1))

    def test_grok_bot_29_11_never_and_30_11_on_13_12(self):
        self.assertNotIn("grok-bot-cloud", minimum.published(self.res, "2026-12-12"))
        self.assertEqual(latest(self.res, "2026-12-13")["grok-bot-cloud"], ("2026-11-30", 3, 5, 1))

    def test_every_superseded_file_of_30_11_is_hidden(self):
        gone = minimum.superseded_before_publication(self.res)
        self.assertEqual(gone, {("paperclip", "2026-11-25"), ("n8n", "2026-11-25"), ("n8n", "2026-11-29"),
                                ("n8n-cloud", "2026-11-25"), ("dify-cloud", "2026-11-25"), ("gumloop", "2026-11-25"),
                                ("copilot-autopilot", "2026-11-27"), ("instinct", "2026-11-29"),
                                ("grok-bot-cloud", "2026-11-29")})

    def test_the_announcement_of_each_day_matches_its_table(self):
        """What the criterion page announces for a day is what comes out that day, and nothing else does. Each day is
        read with the files that existed then (known), and «comes out» is a product's result changing (current), so a
        product measured again counts like a new one (GTM-308)."""
        days = DAYS + DAYS_AGAIN
        for before, d in zip(days, days[1:]):
            res = known(self.res, before)
            due = sorted(r["candidate"]["id"] for r in minimum.pending(res, before) if r["vendor"]["publish_after"] <= d)
            was, now = current(res, before), current(res, d)
            new = sorted(rid for rid in now if now[rid] is not was.get(rid))
            self.assertEqual(due, new, (before, d))
            for rid in new:  # and it comes out with the file that was announced
                ann = next(r for r in minimum.pending(res, before) if r["candidate"]["id"] == rid)
                self.assertIs(now[rid], ann)
        self.assertEqual(sorted(current(self.res, "2027-01-08")[i]["measured_at"] for i in ("n8n", "n8n-cloud")),
                         ["2026-12-23", "2026-12-23"])

    def test_nothing_is_published_today(self):
        """The rule hides nothing already on rosmarops.com: on 30-11 no result is out yet."""
        self.assertEqual(minimum.published(self.res, "2026-11-30"), {})


def result(r, measured, publish, supersedes="", met=None):
    r = copy.deepcopy(r)
    r["measured_at"] = measured
    r["expires_at"] = {"2026-09-01": "2026-11-30", "2026-10-01": "2026-12-30", "2026-10-20": "2027-01-18"}[measured]
    import datetime
    notified = datetime.date.fromisoformat(publish) - datetime.timedelta(days=14)
    r["vendor"] = {"notified_at": notified.isoformat(), "notified_via": "email", "publish_after": publish,
                   "reply": "none", "reply_at": ""}
    r["supersedes"] = supersedes
    return r


class Synthetic(unittest.TestCase):
    """example-orchestrator: measured on 01-09 and out on 16-09; corrected on 01-10, after it came out, so 01-09 stays
    in the history; the file of 01-10 (due on 01-11) is corrected on 20-10, before its day, so it never comes out."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.data = cls.tmp / "minimum"
        d = cls.data / "example-orchestrator"
        d.mkdir(parents=True)
        base = load(PASS)
        files = [result(base, "2026-09-01", "2026-09-16"),
                 result(base, "2026-10-01", "2026-11-01", supersedes="2026-09-01"),  # after 09-01 came out: kept
                 result(base, "2026-10-20", "2026-11-04", supersedes="2026-10-01")]  # before 10-01 came out: hides it
        for r in files:
            (d / f'{r["measured_at"]}.json').write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        cls.res = minimum.load(cls.data)
        cls.out = cls.tmp / "out"
        p = run_build(cls.out, cls.data, "2026-11-10")
        assert p.returncode == 0, p.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_superseded_after_publication_stays_in_the_history(self):
        self.assertEqual(minimum.superseded_before_publication(self.res), {("example-orchestrator", "2026-10-01")})
        rs = minimum.published(self.res, "2026-11-10")["example-orchestrator"]
        self.assertEqual([r["measured_at"] for r in rs], ["2026-09-01", "2026-10-20"])

    def test_the_page_and_the_json(self):
        s = (self.out / CRIT["en"] / "example-orchestrator" / "index.html").read_text(encoding="utf-8")
        hist = s.split('id="history-h"')[1].split("</section>")[0]
        self.assertEqual(len(re.findall(r"<li>", hist)), 2)
        self.assertNotIn("1 October 2026", html.unescape(hist))
        d = self.out / "observatory" / "minimum" / "example-orchestrator"
        self.assertEqual(sorted(p.name for p in d.iterdir()), ["2026-09-01.json", "2026-10-20.json", "latest.json"])

    def test_before_its_day_the_announcement_names_the_corrected_file(self):
        """On 01-10 the file of 01-10 was due on 01-11; once the file of 20-10 corrects it, the announcement names
        20-10's day (04-11) and the file of 01-10 is never announced."""
        self.assertEqual([r["measured_at"] for r in minimum.pending(self.res, "2026-10-25")], ["2026-10-20"])


class Built(unittest.TestCase):
    """The site built with the real data on the five days, in Spanish."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.out = {}
        for d in ("2026-12-10", "2026-12-14"):
            p = run_build(cls.tmp / d, minimum.DATA, d)
            assert p.returncode == 0, p.stderr
            cls.out[d] = cls.tmp / d

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_n8n_history_on_10_12(self):
        s = (self.out["2026-12-10"] / CRIT["es"] / "n8n" / "index.html").read_text(encoding="utf-8")
        hist = html.unescape(re.sub(r"<[^>]+>", " ", s.split('id="history-h"')[1].split("</section>")[0]))
        self.assertIn("30 de noviembre de 2026", hist)
        self.assertNotIn("25 de noviembre", hist)
        self.assertNotIn("29 de noviembre", hist)
        self.assertEqual(sorted(p.name for p in (self.out["2026-12-10"] / "observatory" / "minimum" / "n8n").iterdir()),
                         ["2026-11-30.json", "latest.json"])
        self.assertFalse((self.out["2026-12-10"] / CRIT["es"] / "paperclip").exists())

    def test_paperclip_on_14_12(self):
        s = (self.out["2026-12-14"] / CRIT["es"] / "paperclip" / "index.html").read_text(encoding="utf-8")
        self.assertIn("4 de 7 criterios", s)
        self.assertNotIn("25 de noviembre de 2026", s.split('id="history-h"')[1].split("</section>")[0])


if __name__ == "__main__":
    unittest.main()
