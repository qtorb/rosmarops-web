"""Tests for wp/mu-plugins/rosmarops-guias-14-12.php: two guides already scheduled in WordPress are corrected to what
their repository drafts say now (Albert, 14-12): the before-cloning guide (15-12) says «and nothing leaves your
computer without your permission», and the vendor-computer guide (17-12) keeps one Google source (GTM-293, addendum
3). Both stay scheduled.

Run from the repository root:  python3 -m unittest wp/tests/test_guias_14_12.py   (needs php on PATH)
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
PLUGIN = TESTS.parent / "mu-plugins" / "rosmarops-guias-14-12.php"
STUB = TESTS / "guias-14-12-stub.php"
HOME = {"en": "https://rosmarops.com", "es": "https://rosmarops.com/es", "ca": "https://rosmarops.com/ca"}
CLONING = {"en": ("before-cloning-subagents-skills-mcp", "and nothing leaves your computer.", "and nothing leaves your computer without your permission."),
           "es": ("antes-de-clonar-subagentes-skills-mcp", "y nada sale de tu ordenador.", "y nada sale de tu ordenador sin tu permiso."),
           "ca": ("abans-de-clonar-subagents-skills-mcp", "i res no surt del teu ordinador.", "i res no surt del teu ordinador sense el teu permís.")}
VENDOR = {"en": "agents-on-the-vendors-computer-what-to-ask", "es": "agentes-ordenador-del-fabricante-que-preguntar",
          "ca": "agents-ordinador-del-fabricant-que-preguntar"}
BETA = "https://knowledge.workspace.google.com/p/gemini-agent-beta"
CUSTOM = "https://knowledge.workspace.google.com/admin/ai-and-agents/agent-management/about-custom-agents"
OLD_VENDOR_ITEMS = ('<li>Google, About the beta: personal and coworker agent features of Gemini in Workspace: <a href="{b}">{b}</a></li>\n'
                    '<!-- /wp:list-item -->\n\n<!-- wp:list-item -->\n'
                    '<li>Google, Workspace Admin Help, agents: <a href="{c}">{c}</a></li>').format(b=BETA, c=CUSTOM)
NEW_VENDOR_ITEM = '<li>Google, About the beta: Personal and coworker agent features of Gemini in Workspace: <a href="{c}">{c}</a></li>'.format(c=CUSTOM)
DATE = {"cloning": "2026-12-15 11:00:00", "vendor": "2026-12-17 11:00:00"}


def sha(s):
    return hashlib.sha256(s.replace("\r\n", "\n").rstrip("\n").encode("utf-8")).hexdigest()


def cloning_draft(lang):
    return (DRAFTS / f"before-cloning-subagents-skills-mcp-{lang}.html").read_text(encoding="utf-8")


def vendor_draft(lang):
    return (DRAFTS / f"agents-on-the-vendors-computer-{lang}.html").read_text(encoding="utf-8")


def cloning_scheduled(lang):
    """The post as the drafts plugin created it on 14-12: the draft before this change."""
    _, old, new = CLONING[lang]
    return cloning_draft(lang).replace(new, old)


def vendor_scheduled(lang):
    return vendor_draft(lang).replace(NEW_VENDOR_ITEM, OLD_VENDOR_ITEMS)


def post(pid, slug, content, date, status="future"):
    return {"ID": pid, "post_name": slug, "post_type": "post", "post_status": status, "post_title": "Title",
            "post_content": content, "post_excerpt": "Excerpt.", "post_date": date}


def site(lang, status="future"):
    return [post(1308, CLONING[lang][0], cloning_scheduled(lang), DATE["cloning"], status),
            post(1312, VENDOR[lang], vendor_scheduled(lang), DATE["vendor"])]


@unittest.skipUnless(subprocess.run(["which", "php"], capture_output=True).returncode == 0, "needs php")
class Guias1412(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def tearDown(self):
        self.tmp.cleanup()

    def env(self):
        return {**os.environ, "GUIAS1412_DB": str(self.db), "GUIAS1412_CONTENT": str(self.content)}

    def run_site(self, lang, posts):
        self.db.write_text(json.dumps({"options": {}, "posts": posts}), encoding="utf-8")
        out = subprocess.run(["php", str(STUB), HOME[lang]], capture_output=True, text=True, env=self.env())
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return json.loads(out.stdout), {p["post_name"]: p for p in json.loads(self.db.read_text(encoding="utf-8"))["posts"]}

    def test_drafts_are_corrected(self):
        for lang, (_, old, new) in CLONING.items():
            self.assertEqual(cloning_draft(lang).count(new), 1, lang)
            self.assertEqual(cloning_draft(lang).replace(new, "").count(old), 0, lang)
            v = vendor_draft(lang)
            self.assertNotIn(BETA, v, lang)
            self.assertEqual(v.count(CUSTOM), 2, lang)  # href and link text of the one entry
            self.assertEqual(v.count(NEW_VENDOR_ITEM), 1, lang)

    def test_plan_hashes_are_the_drafts(self):
        src = PLUGIN.read_text(encoding="utf-8")
        for lang in HOME:
            block = src.split(f"'lang' => '{lang}'")[1]
            hashes = re.findall(r"'draft' => '([0-9a-f]{64})'", block)[:2]
            self.assertEqual(hashes, [sha(cloning_draft(lang)), sha(vendor_draft(lang))], lang)

    def test_both_scheduled_posts_end_as_the_drafts_and_stay_scheduled(self):
        for lang in HOME:
            with self.subTest(lang=lang):
                log, posts = self.run_site(lang, site(lang))
                c, v = posts[CLONING[lang][0]], posts[VENDOR[lang]]
                self.assertEqual(sha(c["post_content"]), sha(cloning_draft(lang)))
                self.assertEqual(sha(v["post_content"]), sha(vendor_draft(lang)))
                for p in (c, v):
                    self.assertEqual(p["post_status"], "future")
                self.assertEqual(c["post_date"], DATE["cloning"])
                self.assertEqual(v["post_date"], DATE["vendor"])
                self.assertEqual(len([x for x in log if x.startswith("done:") and "matches the repository draft" in x]), 2, log)
                self.assertTrue((self.content / "rosmarops-private" / f"guias-1412-{lang}.log").exists())

    def test_published_post_is_corrected_too(self):
        log, posts = self.run_site("en", site("en", status="publish"))
        self.assertIn(CLONING["en"][2], posts[CLONING["en"][0]]["post_content"])
        self.assertEqual(posts[CLONING["en"][0]]["post_status"], "publish")

    def test_already_corrected_is_left_as_it_is(self):
        posts = [post(1, CLONING["es"][0], cloning_draft("es"), DATE["cloning"]),
                 post(2, VENDOR["es"], vendor_draft("es"), DATE["vendor"])]
        log, after = self.run_site("es", posts)
        self.assertEqual(len([x for x in log if "already has it" in x]), 2, log)
        self.assertEqual(after[VENDOR["es"]]["post_content"], vendor_draft("es"))

    def test_post_without_the_old_text_is_left_alone(self):
        posts = [post(3, CLONING["ca"][0], "<p>Something else.</p>", DATE["cloning"]),
                 post(4, VENDOR["ca"], vendor_scheduled("ca"), DATE["vendor"])]
        log, after = self.run_site("ca", posts)
        self.assertTrue(any(x.startswith("skipped:") and "has the old text 0 times" in x for x in log), log)
        self.assertEqual(after[CLONING["ca"][0]]["post_content"], "<p>Something else.</p>")
        self.assertEqual(sha(after[VENDOR["ca"]]["post_content"]), sha(vendor_draft("ca")))  # the other one still goes

    def test_two_posts_at_a_slug_are_left_alone(self):
        posts = site("en") + [post(9, CLONING["en"][0], cloning_scheduled("en"), DATE["cloning"])]
        log, _ = self.run_site("en", posts)
        self.assertIn(f"skipped: before-cloning guide, «without your permission», more than one post at {CLONING['en'][0]}", log)

    def test_runs_once(self):
        self.run_site("en", site("en"))
        out = subprocess.run(["php", str(STUB), HOME["en"]], capture_output=True, text=True, env=self.env())
        self.assertEqual(out.stdout.strip(), "null")

    def test_other_sites_do_nothing(self):
        self.db.write_text(json.dumps({"options": {}, "posts": []}), encoding="utf-8")
        out = subprocess.run(["php", str(STUB), "https://example.com"], capture_output=True, text=True, env=self.env())
        self.assertEqual(out.stdout.strip(), "null")


if __name__ == "__main__":
    unittest.main()
