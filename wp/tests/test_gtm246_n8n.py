"""Tests for wp/mu-plugins/rosmarops-gtm246-n8n.php: the scheduled n8n notice posts get the two updated passages,
only if they still hold the draft as it was, and stay scheduled.

Run from the repository root:  python3 -m unittest wp/tests/test_gtm246_n8n.py   (needs php on PATH)
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
BEFORE = TESTS / "fixture-gtm246"  # the three drafts as the blog drafts plugin put them in WordPress
# GTM-256 (signed by Albert 30-11 16:37) changed wp/drafts/aviso-n8n-<lang>.html again, and rosmarops-gtm256-n8n.php
# carries that change into WordPress. GTM-246 has already run (logged as done on the three sites by the deploy of
# 30-11), and its «new» is the version it wrote, kept in fixture-gtm256/ (the posts as GTM-246 left them, which is
# GTM-256's «old»). So these tests check GTM-246 against that copy, not against the current draft.
SIGNED = TESTS / "fixture-gtm256"
SITES = {"en": ("https://rosmarops.com", 1278, "we-told-n8n-about-a-result"),
         "es": ("https://rosmarops.com/es", 1268, "avisamos-a-n8n-de-un-resultado"),
         "ca": ("https://rosmarops.com/ca", 121, "vam-avisar-n8n-dun-resultat")}
DATE = "2026-12-08 08:00:00"


def before(lang):
    return (BEFORE / f"aviso-n8n-{lang}-before.html").read_text(encoding="utf-8")


def after(lang):
    return (SIGNED / f"aviso-n8n-{lang}.html").read_text(encoding="utf-8")


def post(pid, slug, content, status="future", ptype="post"):
    return {"ID": pid, "post_name": slug, "post_type": ptype, "post_status": status, "post_title": "Title",
            "post_content": content, "post_excerpt": "Excerpt.", "post_date": DATE}


def paragraphs(html):
    return re.findall(r"<p>(.*?)</p>", html)


class Gtm246(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, home, posts, options=None, drafts=SIGNED):
        self.db.write_text(json.dumps({"options": options or {}, "posts": posts}))
        env = dict(os.environ, GTM246_DB=str(self.db), GTM246_CONTENT=str(self.content), GTM246_DRAFTS=str(drafts))
        out = subprocess.run(["php", str(TESTS / "gtm246-stub.php"), home], env=env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout), json.loads(self.db.read_text())

    def test_only_the_two_passages_change(self):
        """The draft differs from the version in WordPress in paragraph 29 and in paragraph 32, which becomes two."""
        for lang in SITES:
            with self.subTest(lang=lang):
                b, a = paragraphs(before(lang)), paragraphs(after(lang))
                self.assertEqual(len(a), len(b) + 1)
                i = next(k for k in range(len(b)) if a[k] != b[k])  # paragraph 29, then 32 right after it
                self.assertEqual(a[:i] + a[i + 3:], b[:i] + b[i + 2:])
                self.assertNotEqual(a[i], b[i])
                self.assertNotIn(b[i + 1], a)

    def test_scheduled_post_gets_the_new_text_and_stays_scheduled(self):
        for lang, (home, pid, slug) in SITES.items():
            with self.subTest(lang=lang):
                other = post(7, "other", "x")
                log, db = self.run_with(home, [post(pid, slug, before(lang)), other])
                p = next(x for x in db["posts"] if x["ID"] == pid)
                self.assertEqual(p, dict(post(pid, slug, before(lang)), post_content=after(lang)))
                self.assertEqual(next(x for x in db["posts"] if x["ID"] == 7), other)
                self.assertTrue(log[-1].startswith("done:"), log)
                self.assertTrue((self.content / "rosmarops-private" / f"gtm246-{lang}.log").exists())

    def test_post_that_differs_from_the_draft_is_left_alone(self):
        home, pid, slug = SITES["es"]
        p = post(pid, slug, before("es").replace("catorce", "quince"))
        log, db = self.run_with(home, [p])
        self.assertEqual(db["posts"], [p])
        self.assertTrue(log[-1].startswith("skipped:") and "differs from the draft" in log[-1], log)

    def test_unscheduled_missing_or_doubled_posts_are_left_alone(self):
        home, pid, slug = SITES["ca"]
        for posts in ([post(pid, slug, before("ca"), "publish")], [post(pid, slug, before("ca"), "draft")],
                      [post(pid, slug, before("ca"), ptype="page")], [post(pid, slug + "-2", before("ca"))],
                      [post(pid, slug, before("ca")), post(pid + 1, slug, before("ca"))], [post(pid + 1, slug, before("ca"))]):
            with self.subTest(posts=[(p["ID"], p["post_status"], p["post_name"], p["post_type"]) for p in posts]):
                log, db = self.run_with(home, posts)
                self.assertEqual(db["posts"], posts)
                self.assertTrue(log[-1].startswith("skipped:"), log)

    def test_a_changed_draft_file_is_not_written(self):
        home, pid, slug = SITES["en"]
        d = Path(self.tmp.name) / "drafts"
        os.mkdir(d)
        (d / "aviso-n8n-en.html").write_text(after("en").replace("independent", "outside"), encoding="utf-8")
        log, db = self.run_with(home, [post(pid, slug, before("en"))], drafts=d)
        self.assertEqual(db["posts"], [post(pid, slug, before("en"))])
        self.assertIn("not the signed version", log[-1])

    def test_already_updated_is_not_written_again(self):
        home, pid, slug = SITES["en"]
        log, db = self.run_with(home, [post(pid, slug, after("en"))])
        self.assertEqual(db["posts"], [post(pid, slug, after("en"))])
        self.assertIn("already has the new paragraphs", log[-1])

    def test_once_per_site_and_other_sites_do_nothing(self):
        home, pid, slug = SITES["en"]
        log, db = self.run_with(home, [post(pid, slug, before("en"))], options={"rosmarops_gtm246_done": "x"})
        self.assertIsNone(log)
        self.assertEqual(db["posts"], [post(pid, slug, before("en"))])
        log, db = self.run_with("https://rosmarops.com/fr", [post(pid, slug, before("en"))])
        self.assertIsNone(log)


if __name__ == "__main__":
    unittest.main()
