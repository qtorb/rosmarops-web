"""Tests for wp/mu-plugins/rosmarops-gtm256-n8n.php: the scheduled n8n notice posts get the corrected paragraph on the
keys (GTM-256, signed by Albert 30-11 16:37), only if they still hold exactly what GTM-246 wrote, and stay scheduled.

Run from the repository root:  python3 -m unittest wp/tests/test_gtm256_n8n.py   (needs php on PATH)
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
BEFORE = TESTS / "fixture-gtm256"  # the three posts as GTM-246 left them in WordPress (its «new»)
PLUGIN = TESTS.parent / "mu-plugins"
SITES = {"en": ("https://rosmarops.com", 1278, "we-told-n8n-about-a-result"),
         "es": ("https://rosmarops.com/es", 1268, "avisamos-a-n8n-de-un-resultado"),
         "ca": ("https://rosmarops.com/ca", 121, "vam-avisar-n8n-dun-resultat")}
DATE = "2026-12-08 08:00:00"
START = {"en": "With that, the code answers", "es": "Con eso, el código responde", "ca": "Amb això, el codi respon"}


def before(lang):
    return (BEFORE / f"aviso-n8n-{lang}.html").read_text(encoding="utf-8")


def after(lang):
    return (DRAFTS / f"aviso-n8n-{lang}.html").read_text(encoding="utf-8")


def sha(s):
    """The plugins' hash: SHA-256 with Windows line endings and trailing newlines set aside."""
    return hashlib.sha256(s.replace("\r\n", "\n").rstrip("\n").encode("utf-8")).hexdigest()


def plan_hashes(name):
    s = (PLUGIN / name).read_text(encoding="utf-8")
    return {lang: dict(re.findall(r"'(old|new)' => '([0-9a-f]{64})'", s.split(f"'lang' => '{lang}'")[1])[:2])
            for lang in SITES}


def post(pid, slug, content, status="future", ptype="post"):
    return {"ID": pid, "post_name": slug, "post_type": ptype, "post_status": status, "post_title": "Title",
            "post_content": content, "post_excerpt": "Excerpt.", "post_date": DATE}


def paragraphs(html):
    return re.findall(r"<p>(.*?)</p>", html)


class Gtm256(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, home, posts, options=None, drafts=DRAFTS):
        self.db.write_text(json.dumps({"options": options or {}, "posts": posts}))
        env = dict(os.environ, GTM256_DB=str(self.db), GTM256_CONTENT=str(self.content), GTM256_DRAFTS=str(drafts))
        out = subprocess.run(["php", str(TESTS / "gtm256-stub.php"), home], env=env, capture_output=True, text=True, check=True)
        return json.loads(out.stdout), json.loads(self.db.read_text())

    def test_hashes(self):
        """«old» is GTM-246's «new» (what the posts hold today), «new» the current draft."""
        old, new = plan_hashes("rosmarops-gtm246-n8n.php"), plan_hashes("rosmarops-gtm256-n8n.php")
        for lang in SITES:
            with self.subTest(lang=lang):
                self.assertEqual(new[lang]["old"], old[lang]["new"])
                self.assertEqual(new[lang]["old"], sha(before(lang)))
                self.assertEqual(new[lang]["new"], sha(after(lang)))

    def test_only_the_paragraph_on_the_keys_changes(self):
        """The second of the two paragraphs that came out of paragraph 32, and nothing else."""
        for lang in SITES:
            with self.subTest(lang=lang):
                b, a = paragraphs(before(lang)), paragraphs(after(lang))
                self.assertEqual(len(a), len(b))
                changed = [i for i in range(len(b)) if a[i] != b[i]]
                self.assertEqual(len(changed), 1)
                self.assertTrue(b[changed[0]].startswith(START[lang]) and a[changed[0]].startswith(START[lang]))
                rest = lambda s: s.replace(f"<p>{paragraphs(s)[changed[0]]}</p>", "")
                self.assertEqual(rest(after(lang)), rest(before(lang)))

    def test_scheduled_post_gets_the_new_text_and_stays_scheduled(self):
        for lang, (home, pid, slug) in SITES.items():
            with self.subTest(lang=lang):
                other = post(7, "other", "x")
                log, db = self.run_with(home, [post(pid, slug, before(lang)), other])
                p = next(x for x in db["posts"] if x["ID"] == pid)
                self.assertEqual(p, dict(post(pid, slug, before(lang)), post_content=after(lang)))
                self.assertEqual(next(x for x in db["posts"] if x["ID"] == 7), other)
                self.assertTrue(log[-1].startswith("done:"), log)
                self.assertTrue((self.content / "rosmarops-private" / f"gtm256-{lang}.log").exists())
                self.assertEqual(db["options"]["rosmarops_gtm256_log"], log)

    def test_post_that_differs_from_gtm246_is_left_alone(self):
        home, pid, slug = SITES["es"]
        for content in (before("es").replace("catorce", "quince"),
                        (TESTS / "fixture-gtm246" / "aviso-n8n-es-before.html").read_text(encoding="utf-8")):
            with self.subTest(content=content[:40]):
                p = post(pid, slug, content)
                log, db = self.run_with(home, [p])
                self.assertEqual(db["posts"], [p])
                self.assertTrue(log[-1].startswith("skipped:") and "differs from what GTM-256 expects" in log[-1], log)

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
        (d / "aviso-n8n-en.html").write_text(after("en").replace("HTTP Request", "HTTP"), encoding="utf-8")
        log, db = self.run_with(home, [post(pid, slug, before("en"))], drafts=d)
        self.assertEqual(db["posts"], [post(pid, slug, before("en"))])
        self.assertIn("not the signed version", log[-1])

    def test_already_updated_is_not_written_again(self):
        home, pid, slug = SITES["en"]
        log, db = self.run_with(home, [post(pid, slug, after("en"))])
        self.assertEqual(db["posts"], [post(pid, slug, after("en"))])
        self.assertIn("already has the corrected paragraph", log[-1])

    def test_once_per_site_and_other_sites_do_nothing(self):
        home, pid, slug = SITES["en"]
        log, db = self.run_with(home, [post(pid, slug, before("en"))], options={"rosmarops_gtm256_done": "x"})
        self.assertIsNone(log)
        self.assertEqual(db["posts"], [post(pid, slug, before("en"))])
        log, db = self.run_with("https://rosmarops.com/fr", [post(pid, slug, before("en"))])
        self.assertIsNone(log)

    def test_gtm246_done_does_not_stop_gtm256(self):
        home, pid, slug = SITES["es"]
        log, db = self.run_with(home, [post(pid, slug, before("es"))], options={"rosmarops_gtm246_done": "x"})
        self.assertTrue(log[-1].startswith("done:"), log)


if __name__ == "__main__":
    unittest.main()
