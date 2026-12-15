"""Tests for wp/mu-plugins/rosmarops-gtm296-casa.php: the home guide, already scheduled in WordPress for 22-12, gets its
corrected step 2 and two new sources, and ends as its repository draft (signed by Albert on 15-12).

Run from the repository root:  python3 -m unittest wp/tests/test_gtm296_casa.py   (needs php on PATH)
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
PLUGIN = TESTS.parent / "mu-plugins" / "rosmarops-gtm296-casa.php"
STUB = TESTS / "gtm296-stub.php"
HOME = {"en": "https://rosmarops.com", "es": "https://rosmarops.com/es", "ca": "https://rosmarops.com/ca"}
SLUG = {"en": "before-connecting-an-agent-to-your-home", "es": "antes-de-conectar-un-agente-a-tu-casa",
        "ca": "abans-de-connectar-un-agent-a-casa"}
OLD_STEP = {
    "en": "<li>Sign in with a Home Assistant user that is not an administrator. With <code>/api/mcp/assist</code> you can; with the main address, out of the box, you can't.</li>",
    "es": "<li>Inicia sesión con un usuario de Home Assistant que no sea administrador. Con <code>/api/mcp/assist</code> se puede; con la dirección principal, de serie, no.</li>",
    "ca": "<li>Inicia sessió amb un usuari de Home Assistant que no sigui administrador. Amb <code>/api/mcp/assist</code> es pot; amb l'adreça principal, de sèrie, no.</li>"}
NEW_SOURCES = ["https://contributors.home-assistant.io/core/internals/permissions/",
               "https://www.home-assistant.io/voice_control/voice_remote_expose_devices/"]
DATE = "2026-12-22 11:00:00"


def sha(s):
    return hashlib.sha256(s.replace("\r\n", "\n").rstrip("\n").encode("utf-8")).hexdigest()


def draft(lang):
    return (DRAFTS / f"before-connecting-an-agent-to-your-home-{lang}.html").read_text(encoding="utf-8")


def scheduled(lang):
    """The post as the drafts plugin created it on 13-12: the draft before this change."""
    h = draft(lang)
    h = h.replace(re.findall(r"<li>.*</li>", h)[1], OLD_STEP[lang])
    for u in NEW_SOURCES:
        h = re.sub(r"\n<!-- /wp:list-item -->\n\n<!-- wp:list-item -->\n<li>[^<]*<a href=\"" + re.escape(u) + r"\">.*</li>", "", h)
    return h


def post(lang, content, pid=1310, status="future"):
    return {"ID": pid, "post_name": SLUG[lang], "post_type": "post", "post_status": status, "post_title": "Title",
            "post_content": content, "post_excerpt": "Excerpt.", "post_date": DATE}


@unittest.skipUnless(subprocess.run(["which", "php"], capture_output=True).returncode == 0, "needs php")
class HomeGuide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def php(self, home):
        env = {**os.environ, "GTM296_DB": str(self.db), "GTM296_CONTENT": str(self.content)}
        out = subprocess.run(["php", str(STUB), home], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return json.loads(out.stdout)

    def run_site(self, lang, posts):
        self.db.write_text(json.dumps({"options": {}, "posts": posts}), encoding="utf-8")
        return self.php(HOME[lang]), json.loads(self.db.read_text(encoding="utf-8"))["posts"]

    def test_drafts(self):
        for lang in HOME:
            h = draft(lang)
            self.assertNotIn(OLD_STEP[lang], h, lang)
            self.assertEqual(re.findall(r'<li>[^<]*<a href="([^"]+)">\1</a></li>', h)[-2:], NEW_SOURCES, lang)
            self.assertNotEqual(scheduled(lang), h, lang)

    def test_plan_hashes_are_the_drafts(self):
        hashes = re.findall(r"'draft' => '([0-9a-f]{64})'", PLUGIN.read_text(encoding="utf-8"))
        self.assertEqual(hashes, [sha(draft(lang)) for lang in HOME])

    def test_post_ends_as_the_draft_and_keeps_the_rest(self):
        for lang in HOME:
            for status in ("future", "publish"):
                with self.subTest(lang=lang, status=status):
                    before = post(lang, scheduled(lang), status=status)
                    log, posts = self.run_site(lang, [before])
                    self.assertEqual(sha(posts[0]["post_content"]), sha(draft(lang)))
                    self.assertEqual({**posts[0], "post_content": ""}, {**before, "post_content": ""})
                    self.assertTrue(log[1].startswith("done:") and log[1].endswith("corrected; matches the repository draft"), log)
                    self.assertTrue((self.content / "rosmarops-private" / f"gtm296-{lang}.log").exists())

    def test_already_corrected(self):
        log, posts = self.run_site("es", [post("es", draft("es"))])
        self.assertIn("already matches", log[1])
        self.assertEqual(posts[0]["post_content"], draft("es"))

    def test_both_edits_or_none(self):
        half = scheduled("ca").replace("2026.12.2: <a", "changed by hand: <a")
        self.assertIn(OLD_STEP["ca"], half)
        log, posts = self.run_site("ca", [post("ca", half)])
        self.assertIn("has old text 2 0 times; nothing written", log[1])
        self.assertEqual(posts[0]["post_content"], half)

    def test_left_alone(self):
        for posts, why in (([], "no post"), ([post("en", scheduled("en")), post("en", scheduled("en"), 9)], "more than one post"),
                           ([post("en", scheduled("en"), status="draft")], "not a scheduled or published post")):
            log, after = self.run_site("en", posts)
            self.assertTrue(log[1].startswith("skipped:") and why in log[1], log)
            self.assertEqual(after, posts)

    def test_runs_once_and_only_on_our_sites(self):
        self.run_site("en", [post("en", scheduled("en"))])
        self.assertIsNone(self.php(HOME["en"]))
        self.assertIsNone(self.php("https://example.com"))


if __name__ == "__main__":
    unittest.main()
