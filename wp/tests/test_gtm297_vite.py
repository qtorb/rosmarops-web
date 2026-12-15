"""Tests for wp/mu-plugins/rosmarops-gtm297-vite.php: one sentence of the Vite guide, already scheduled in WordPress for
16-12, says that Lupovis described the malware, and the post ends as its repository draft (signed by Albert on 15-12).

Run from the repository root:  python3 -m unittest wp/tests/test_gtm297_vite.py   (needs php on PATH)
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
PLUGIN = TESTS.parent / "mu-plugins" / "rosmarops-gtm297-vite.php"
STUB = TESTS / "gtm297-stub.php"
HOME = {"en": "https://rosmarops.com", "es": "https://rosmarops.com/es", "ca": "https://rosmarops.com/ca"}
SLUG = {"en": "vite-dev-server-agent-sessions", "es": "servidor-vite-sesiones-de-agentes", "ca": "servidor-vite-sessions-d-agents"}
SENTENCE = {
    "en": ("On 13 December, Lupovis published malware that gets in through this bug.",
           "On 13 December, the security company Lupovis described malware that gets in through this bug."),
    "es": ("El 13 de diciembre, Lupovis publicó un programa malicioso que entra por este fallo.",
           "El 13 de diciembre, la empresa de seguridad Lupovis describió un programa malicioso que entra por este fallo."),
    "ca": ("El 13 de desembre, Lupovis va publicar un programa maliciós que entra per aquest error.",
           "El 13 de desembre, l'empresa de seguretat Lupovis va descriure un programa maliciós que entra per aquest error."),
}


def sha(s):
    return hashlib.sha256(s.rstrip("\n").encode("utf-8")).hexdigest()


def draft(lang):
    return (DRAFTS / f"vite-dev-server-agent-sessions-{lang}.html").read_text(encoding="utf-8")


def scheduled(lang):
    """The post as the drafts plugin created it: the draft before this change."""
    old, new = SENTENCE[lang]
    return draft(lang).replace(new, old)


def post(lang, content, pid=1320, status="future"):
    return {"ID": pid, "post_name": SLUG[lang], "post_type": "post", "post_status": status, "post_title": "Title",
            "post_content": content, "post_excerpt": "Excerpt.", "post_date": "2026-12-16 18:00:00"}


@unittest.skipUnless(subprocess.run(["which", "php"], capture_output=True).returncode == 0, "needs php")
class ViteGuide(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def php(self, home):
        env = {**os.environ, "GTM297_DB": str(self.db), "GTM297_CONTENT": str(self.content)}
        out = subprocess.run(["php", str(STUB), home], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return json.loads(out.stdout)

    def run_site(self, lang, posts):
        self.db.write_text(json.dumps({"options": {}, "posts": posts}), encoding="utf-8")
        return self.php(HOME[lang]), json.loads(self.db.read_text(encoding="utf-8"))["posts"]

    def test_drafts_and_plan(self):
        for lang, (old, new) in SENTENCE.items():
            self.assertEqual((draft(lang).count(old), draft(lang).count(new)), (0, 1), lang)
        hashes = re.findall(r"'draft' => '([0-9a-f]{64})'", PLUGIN.read_text(encoding="utf-8"))
        self.assertEqual(hashes, [sha(draft(lang)) for lang in HOME])

    def test_post_ends_as_the_draft_and_keeps_the_rest(self):
        for lang in HOME:
            for status in ("future", "publish"):
                with self.subTest(lang=lang, status=status):
                    before = post(lang, scheduled(lang), status=status)
                    log, posts = self.run_site(lang, [before])
                    self.assertEqual(posts, [{**before, "post_content": draft(lang)}])
                    self.assertTrue(log[1].startswith("done:") and log[1].endswith("corrected; matches the repository draft"), log)
                    self.assertTrue((self.content / "rosmarops-private" / f"gtm297-{lang}.log").exists())

    def test_left_alone(self):
        for posts, why in (([post("en", draft("en"))], "already matches"), ([], "no post"),
                           ([post("en", "<p>Other.</p>")], "has old text 1 0 times; nothing written"),
                           ([post("en", scheduled("en")), post("en", scheduled("en"), 9)], "more than one post"),
                           ([post("en", scheduled("en"), status="draft")], "not a scheduled or published post")):
            log, after = self.run_site("en", posts)
            self.assertIn(why, log[1])
            self.assertEqual(after, posts)

    def test_runs_once_and_only_on_our_sites(self):
        self.run_site("en", [post("en", scheduled("en"))])
        self.assertIsNone(self.php(HOME["en"]))
        self.assertIsNone(self.php("https://example.com"))


if __name__ == "__main__":
    unittest.main()
