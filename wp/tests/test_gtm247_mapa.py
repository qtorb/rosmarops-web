"""Tests for wp/mu-plugins/rosmarops-gtm247-mapa.php: the published AI agent map posts lose «safe» in one paragraph,
the same text as the map's b1.notice and line 64 of the drafts; nothing else changes.

Run from the repository root:  python3 -m unittest wp/tests/test_gtm247_mapa.py   (needs php on PATH)
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent.parent
PLUGIN = (TESTS.parent / "mu-plugins" / "rosmarops-gtm247-mapa.php").read_text(encoding="utf-8")
NOTICE = json.loads((ROOT / "observatory" / "i18n" / "map.json").read_text(encoding="utf-8"))["texts"]
SITES = {"en": ("https://rosmarops.com", 1241, "ai-agent-map"),
         "es": ("https://rosmarops.com/es", 1233, "mapa-agentes-ia"),
         "ca": ("https://rosmarops.com/ca", 85, "mapa-agents-ia")}
DATE = "2026-11-17 06:00:00"


def plan(lang):
    """The old and new paragraphs written in the plugin for a language."""
    block = PLUGIN.split(f"'lang' => '{lang}'", 1)[1].split("],", 1)[0]
    vals = re.findall(r"'(old|new)' => (?:\"(.*?)\"|'(.*?)')(?:,|\]|$)", block)
    return {k: a or b for k, a, b in vals}


def content(lang, para):
    return f"<!-- wp:paragraph -->\n<p>Before.</p>\n<!-- /wp:paragraph -->\n<!-- wp:paragraph -->\n{para}\n<!-- /wp:paragraph -->\n<p>After.</p>\n"


def post(pid, slug, c, status="publish", ptype="post"):
    return {"ID": pid, "post_name": slug, "post_type": ptype, "post_status": status, "post_title": "Title",
            "post_content": c, "post_date": DATE, "post_modified": "2026-11-13 11:50:13"}


class Gtm247(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, home, posts, options=None):
        self.db.write_text(json.dumps({"options": options or {}, "posts": posts}))
        env = dict(os.environ, GTM247_DB=str(self.db), GTM247_CONTENT=str(self.content))
        out = subprocess.run(["php", str(TESTS / "gtm247-stub.php"), home], env=env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout), json.loads(self.db.read_text())

    def test_the_plugin_carries_the_signed_text_and_the_old_draft_line(self):
        for lang in SITES:
            with self.subTest(lang=lang):
                p = plan(lang)
                self.assertEqual(p["new"], "<p>" + NOTICE[lang]["b1.notice"] + "</p>")
                draft = (TESTS.parent / "drafts" / f"mapa-agentes-{lang}.html").read_text(encoding="utf-8").split("\n")
                self.assertEqual(draft[63], p["new"])
                self.assertRegex(p["old"], r"\b(safe|seguro|segur)\b")
                self.assertNotRegex(p["new"], r"\b(safe|seguro|segura|segur)\b")

    def test_published_post_gets_only_the_new_paragraph(self):
        for lang, (home, pid, slug) in SITES.items():
            with self.subTest(lang=lang):
                p = plan(lang)
                other = post(7, "other", content(lang, p["old"]))
                log, db = self.run_with(home, [post(pid, slug, content(lang, p["old"])), other])
                got = next(x for x in db["posts"] if x["ID"] == pid)
                self.assertEqual(got, post(pid, slug, content(lang, p["new"])))
                self.assertEqual(next(x for x in db["posts"] if x["ID"] == 7), other)
                self.assertTrue(log[-1].startswith("done:"), log)
                self.assertTrue((self.content / "rosmarops-private" / f"gtm247-{lang}.log").exists())

    def test_missing_or_repeated_paragraph_is_left_alone(self):
        home, pid, slug = SITES["es"]
        p = plan("es")
        for c in (content("es", "<p>Otro texto.</p>"), content("es", p["old"]) + p["old"]):
            with self.subTest(c=c[-60:]):
                log, db = self.run_with(home, [post(pid, slug, c)])
                self.assertEqual(db["posts"], [post(pid, slug, c)])
                self.assertTrue(log[-1].startswith("skipped:"), log)

    def test_unexpected_posts_are_left_alone(self):
        home, pid, slug = SITES["ca"]
        c = content("ca", plan("ca")["old"])
        for posts in ([post(pid, slug, c, "draft")], [post(pid, slug, c, ptype="page")], [post(pid + 1, slug, c)],
                      [post(pid, slug + "-2", c)], [post(pid, slug, c), post(pid + 1, slug, c)]):
            with self.subTest(posts=[(x["ID"], x["post_status"], x["post_name"], x["post_type"]) for x in posts]):
                log, db = self.run_with(home, posts)
                self.assertEqual(db["posts"], posts)
                self.assertTrue(log[-1].startswith("skipped:"), log)

    def test_already_updated_and_once_per_site(self):
        home, pid, slug = SITES["en"]
        c = content("en", plan("en")["new"])
        log, db = self.run_with(home, [post(pid, slug, c)])
        self.assertEqual(db["posts"], [post(pid, slug, c)])
        self.assertIn("already has the new paragraph", log[-1])
        log, db = self.run_with(home, [post(pid, slug, c)], options={"rosmarops_gtm247_done": "x"})
        self.assertIsNone(log)
        log, db = self.run_with("https://rosmarops.com/fr", [post(pid, slug, c)])
        self.assertIsNone(log)


if __name__ == "__main__":
    unittest.main()
