"""Tests for wp/mu-plugins/rosmarops-gtm316-desde-0-27.php: the Umber Finch guide, already scheduled in WordPress,
says «since 0.27» instead of «the next version» (GTM-316, signed by Albert on 28-12).

Run from the repository root:  python3 -m unittest wp/tests/test_gtm316_desde_0_27.py   (needs php and git on PATH)
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent.parent
DRAFTS = TESTS.parent / "drafts"
SITES = {"en": "https://rosmarops.com", "es": "https://rosmarops.com/es", "ca": "https://rosmarops.com/ca"}
# The text the drafts plugin put in WordPress on 28-12 (deploy of GTM-315), before the change.
BEFORE = "6271cb6f"


def draft(lang):
    return json.loads((DRAFTS / f"claude-desktop-device-check-umber-finch-{lang}.json").read_text(encoding="utf-8"))


def html_now(lang):
    return (DRAFTS / f"claude-desktop-device-check-umber-finch-{lang}.html").read_text(encoding="utf-8")


def html_before(lang):
    path = f"wp/drafts/claude-desktop-device-check-umber-finch-{lang}.html"
    return subprocess.run(["git", "show", f"{BEFORE}:{path}"], cwd=ROOT, capture_output=True, text=True, check=True).stdout


class Gtm316(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.dbf = root / "db.json"
        self.content = root / "wp-content"
        self.content.mkdir()

    def db(self, lang, status="future", content=None, extra=()):
        posts = [{"ID": 70, "post_name": draft(lang)["slug"], "post_type": "post", "post_status": status,
                  "post_title": draft(lang)["title"], "post_content": html_before(lang) if content is None else content}]
        return {"options": {}, "posts": posts + list(extra), "post_meta": {}, "cleaned": []}

    def run_once(self, home, data=None):
        if data is not None:
            self.dbf.write_text(json.dumps(data), encoding="utf-8")
        env = dict(os.environ, GTM316_DB=str(self.dbf), GTM316_CONTENT=str(self.content))
        p = subprocess.run(["php", str(TESTS / "gtm316-stub.php"), home], env=env, capture_output=True, text=True, check=True)
        return json.loads(p.stdout), json.loads(self.dbf.read_text(encoding="utf-8"))

    def test_scheduled_post_ends_as_the_draft_in_the_repository(self):
        for lang, home in SITES.items():
            for status in ("future", "publish"):
                log, out = self.run_once(home, self.db(lang, status))
                p = out["posts"][0]
                self.assertEqual(p["post_content"], html_now(lang), (lang, status))
                self.assertEqual(p["post_status"], status)
                self.assertEqual(out["cleaned"], [70])
                self.assertTrue(any(l.startswith("done:") for l in log), log)
                self.assertTrue((self.content / "rosmarops-private" / f"gtm316-{lang}.log").is_file())

    def test_only_the_six_sentences_change(self):
        for lang in SITES:
            a, b = html_before(lang).splitlines(), html_now(lang).splitlines()
            self.assertEqual(len(a), len(b))
            self.assertEqual(sum(x != y for x, y in zip(a, b)), 1, lang)

    def test_runs_once(self):
        self.run_once(SITES["es"], self.db("es"))
        log, _ = self.run_once(SITES["es"])
        self.assertIsNone(log)

    def test_leaves_alone(self):
        log, out = self.run_once(SITES["ca"], self.db("ca", status="draft"))
        self.assertTrue(any(l.startswith("skipped:") for l in log))
        self.assertEqual(out["posts"][0]["post_content"], html_before("ca"))
        # already changed by hand, or the text is not the expected one
        log, out = self.run_once(SITES["en"], self.db("en", content=html_now("en")))
        self.assertTrue(any("exactly once" in l for l in log), log)
        self.assertEqual(out["posts"][0]["post_content"], html_now("en"))
        log, _ = self.run_once(SITES["es"], {"options": {}, "posts": [], "post_meta": {}, "cleaned": []})
        self.assertTrue(any(l.startswith("skipped: 0 posts") for l in log), log)

    def test_other_site_does_nothing(self):
        log, _ = self.run_once("https://example.com", self.db("en"))
        self.assertIsNone(log)


if __name__ == "__main__":
    unittest.main()
