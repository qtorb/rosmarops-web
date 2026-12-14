"""Tests for wp/mu-plugins/rosmarops-guia-clonar-permiso.php: the «before cloning» guide, scheduled for 15-12 11:00
Madrid, says «and nothing leaves your computer without your permission» in its three languages (Albert, 14-12), and
stays scheduled.

Run from the repository root:  python3 -m unittest wp/tests/test_guia_clonar_permiso.py   (needs php on PATH)
"""

import hashlib
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DRAFTS = TESTS.parent / "drafts"
PLUGIN = TESTS.parent / "mu-plugins" / "rosmarops-guia-clonar-permiso.php"
STUB = TESTS / "clonar-permiso-stub.php"
SITES = {"en": ("https://rosmarops.com", "before-cloning-subagents-skills-mcp",
                "and nothing leaves your computer.", "and nothing leaves your computer without your permission."),
         "es": ("https://rosmarops.com/es", "antes-de-clonar-subagentes-skills-mcp",
                "y nada sale de tu ordenador.", "y nada sale de tu ordenador sin tu permiso."),
         "ca": ("https://rosmarops.com/ca", "abans-de-clonar-subagents-skills-mcp",
                "i res no surt del teu ordinador.", "i res no surt del teu ordinador sense el teu permís.")}
DATE = "2026-12-15 11:00:00"


def sha(s):
    return hashlib.sha256(s.replace("\r\n", "\n").rstrip("\n").encode("utf-8")).hexdigest()


def draft(lang):
    return (DRAFTS / f"before-cloning-subagents-skills-mcp-{lang}.html").read_text(encoding="utf-8")


def scheduled(lang):
    """The post as the drafts plugin created it: the draft before this change."""
    _, _, old, new = SITES[lang]
    return draft(lang).replace(new, old)


def post(pid, slug, content, status="future"):
    return {"ID": pid, "post_name": slug, "post_type": "post", "post_status": status, "post_title": "Title",
            "post_content": content, "post_excerpt": "Excerpt.", "post_date": DATE}


@unittest.skipUnless(subprocess.run(["which", "php"], capture_output=True).returncode == 0, "needs php")
class ClonarPermiso(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def tearDown(self):
        self.tmp.cleanup()

    def run_site(self, lang, posts):
        self.db.write_text(json.dumps({"options": {}, "posts": posts}), encoding="utf-8")
        out = subprocess.run(["php", str(STUB), SITES[lang][0]], capture_output=True, text=True,
                             env={**os.environ, "CLONAR_DB": str(self.db), "CLONAR_CONTENT": str(self.content)})
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return json.loads(out.stdout), json.loads(self.db.read_text(encoding="utf-8"))

    def test_drafts_say_without_your_permission_once(self):
        for lang, (_, _, old, new) in SITES.items():
            self.assertEqual(draft(lang).count(new), 1, lang)
            self.assertEqual(draft(lang).replace(new, "").count(old), 0, lang)

    def test_plan_hashes_are_the_drafts(self):
        src = PLUGIN.read_text(encoding="utf-8")
        for lang in SITES:
            block = src.split(f"'lang' => '{lang}'")[1]
            self.assertEqual(re.search(r"'new' => '([0-9a-f]{64})'", block).group(1), sha(draft(lang)), lang)

    def test_scheduled_post_gets_the_sentence_and_stays_scheduled(self):
        for i, lang in enumerate(SITES):
            with self.subTest(lang=lang):
                slug = SITES[lang][1]
                log, db = self.run_site(lang, [post(500 + i, slug, scheduled(lang))])
                p = db["posts"][0]
                self.assertEqual(sha(p["post_content"]), sha(draft(lang)))
                self.assertEqual(p["post_status"], "future")
                self.assertEqual(p["post_date"], DATE)
                self.assertTrue(any(x.startswith("done:") and "matches the repository draft" in x for x in log), log)
                self.assertTrue((self.content / "rosmarops-private" / f"clonar-permiso-{lang}.log").exists())

    def test_published_post_is_changed_too(self):
        log, db = self.run_site("en", [post(501, SITES["en"][1], scheduled("en"), status="publish")])
        self.assertIn(SITES["en"][3], db["posts"][0]["post_content"])
        self.assertEqual(db["posts"][0]["post_status"], "publish")

    def test_already_changed_is_left_as_it_is(self):
        log, db = self.run_site("es", [post(502, SITES["es"][1], draft("es"))])
        self.assertTrue(any("already says" in x for x in log), log)
        self.assertEqual(db["posts"][0]["post_content"], draft("es"))

    def test_post_without_the_sentence_is_left_alone(self):
        body = "<p>Something else.</p>"
        log, db = self.run_site("ca", [post(503, SITES["ca"][1], body)])
        self.assertIn(f"skipped: post 503 {SITES['ca'][1]} has the sentence 0 times; nothing written", log)
        self.assertEqual(db["posts"][0]["post_content"], body)

    def test_two_posts_at_the_slug_are_left_alone(self):
        slug = SITES["en"][1]
        log, db = self.run_site("en", [post(504, slug, scheduled("en")), post(505, slug, scheduled("en"))])
        self.assertIn(f"skipped: more than one post at {slug}", log)

    def test_runs_once(self):
        slug = SITES["en"][1]
        self.run_site("en", [post(506, slug, scheduled("en"))])
        out = subprocess.run(["php", str(STUB), SITES["en"][0]], capture_output=True, text=True,
                             env={**os.environ, "CLONAR_DB": str(self.db), "CLONAR_CONTENT": str(self.content)})
        self.assertEqual(out.stdout.strip(), "null")

    def test_other_sites_do_nothing(self):
        self.db.write_text(json.dumps({"options": {}, "posts": []}), encoding="utf-8")
        out = subprocess.run(["php", str(STUB), "https://example.com"], capture_output=True, text=True,
                             env={**os.environ, "CLONAR_DB": str(self.db), "CLONAR_CONTENT": str(self.content)})
        self.assertEqual(out.stdout.strip(), "null")


if __name__ == "__main__":
    unittest.main()
