"""Tests for wp/mu-plugins/rosmarops-gtm297b-vite-en.php: the English Vite guide, scheduled in WordPress, is compared with
its repository draft; only a difference in visible text, links or code makes its content the draft's (Albert, 15-12).

Run from the repository root:  python3 -m unittest wp/tests/test_gtm297b_vite_en.py   (needs php on PATH)
"""

import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DRAFTS = TESTS.parent / "drafts"
NAME = "vite-dev-server-agent-sessions-en"
DRAFT = (DRAFTS / f"{NAME}.html").read_text(encoding="utf-8")
META = json.loads((DRAFTS / f"{NAME}.json").read_text(encoding="utf-8"))
HOME = "https://rosmarops.com"


def post(content, **extra):
    return {"ID": 1315, "post_name": META["slug"], "post_type": "post", "post_status": "future", "post_title": META["title"],
            "post_content": content, "post_excerpt": META["excerpt"], "post_date": "2026-12-16 18:00:00",
            "post_date_gmt": "2026-12-16 17:00:00", "post_modified_gmt": "2026-12-15 15:50:00", **extra}


@unittest.skipUnless(subprocess.run(["which", "php"], capture_output=True).returncode == 0, "needs php")
class ViteEnglish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)
        self.drafts = DRAFTS

    def php(self, home=HOME):
        env = {**os.environ, "GTM297B_DB": str(self.db), "GTM297B_CONTENT": str(self.content), "GTM297B_DRAFTS": str(self.drafts)}
        out = subprocess.run(["php", str(TESTS / "gtm297b-stub.php"), home], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return json.loads(out.stdout)

    def run_site(self, posts, **state):
        db = {"options": {}, "posts": posts, "terms": {"category": ["field-notes"], "post_tag": ["observatory"]},
              "image": META["image"], "alt": META["alt"], "edit_last": "", **state}
        self.db.write_text(json.dumps(db), encoding="utf-8")
        log = self.php()
        self.after = json.loads(self.db.read_text(encoding="utf-8"))
        return log, self.after["posts"]

    def test_equal(self):
        log, posts = self.run_site([post(DRAFT)])
        self.assertIn("already matches the repository draft; nothing written", log[-1])
        self.assertFalse([x for x in log if "differs" in x or "the draft has" in x], log)
        self.assertEqual(posts, [post(DRAFT)])

    def test_only_format_is_left_alone(self):
        editor = re.sub(r"(<!-- /wp:(?:paragraph|heading|list) -->)\n(?=<!-- wp:)", r"\1\n\n", DRAFT)
        for wp in (editor, editor.replace("agent's", "agent’s").replace('"Claude Code-credentials"', "“Claude Code-credentials”"),
                   DRAFT.replace(' class="wp-block-list"', "").replace("\n", "\r\n"), re.sub(r"<!--.*?-->", "", DRAFT),
                   DRAFT.replace("<a href=", '<a target="_blank" rel="noopener" href='), DRAFT.replace("agent's", "agent&#8217;s")):
            self.assertNotEqual(wp, DRAFT)
            log, posts = self.run_site([post(wp)])
            self.assertFalse([x for x in log if x.startswith("diff:")], log)
            self.assertTrue("only in format" in log[-1] or "already matches" in log[-1], log[-1])
            self.assertEqual(posts[0]["post_content"], wp)
            self.assertNotIn("rosmarops_gtm297b_before", self.after["options"])

    def test_text_link_or_code_becomes_the_draft(self):
        item = "<li>Update to a fixed version.</li>"
        for old, new in (("Update to a fixed version.", "Update now."), (item, item + "\n<li>Restart the dev server.</li>"),
                         ("<p>Albert</p>", ""), ('href="https://www.lupovis.io/', 'href="https://example.com/'),
                         ("<code>npm ls vite</code>", "npm ls vite"), ("<p>Albert</p>", '<p><img src="https://x.test/a.png"/>Albert</p>'),
                         ("<h2 class=\"wp-block-heading\">What to do</h2>", "<p>What to do</p>")):
            self.assertIn(old, DRAFT)
            before = post(DRAFT.replace(old, new, 1))
            log, posts = self.run_site([before])
            self.assertTrue([x for x in log if x.startswith("diff:")], (new, log))
            self.assertIn("its content is now the repository draft", log[-1])
            self.assertEqual(posts, [{**before, "post_content": DRAFT}])
            self.assertEqual(self.after["options"]["rosmarops_gtm297b_before"], before["post_content"])
            self.assertEqual((self.content / "rosmarops-private" / "gtm297b-before.html").read_text(encoding="utf-8"), before["post_content"])

    def test_diff_says_each_line(self):
        log, _ = self.run_site([post(DRAFT.replace("Update to a fixed version.", "Update now."))])
        diff = [re.sub(r"line \d+", "line N", x) for x in log if x.startswith("diff:")]
        self.assertEqual(diff, ["diff: draft line N: - Update to a fixed version.", "diff: WordPress line N: - Update now."])

    def test_other_fields_are_logged_and_not_written(self):
        other = post(DRAFT, post_excerpt="Other.", post_date_gmt="2026-12-16 18:00:00")
        log, posts = self.run_site([other], image="b.jpg", alt="Other alt", terms={"category": ["x"], "post_tag": []}, edit_last="3")
        text = "\n".join(log)
        for x in ("excerpt: differs, WordPress has: Other.", "category: differs, WordPress has (x)", "post_tag: differs", "b.jpg, the draft has",
                  "alt differs, WordPress has: Other alt", "the draft has 2026-12-16 17:00:00 UTC", "by user 3"):
            self.assertIn(x, text)
        self.assertEqual(posts, [other])

    def test_left_alone(self):
        wrong = DRAFT.replace("Update to", "Go to")
        for posts in ([], [post(wrong, ID=9)], [post(wrong), post(wrong, ID=9)], [post(wrong, post_status="draft")]):
            log, after = self.run_site(posts)
            self.assertTrue(log[-1].startswith("skipped:"), log)
            self.assertEqual(after, posts)

    def test_another_draft_on_the_server_writes_nothing(self):
        self.drafts = Path(self.tmp.name)
        (self.drafts / f"{NAME}.html").write_text(DRAFT + "<p>More.</p>", encoding="utf-8")
        (self.drafts / f"{NAME}.json").write_text(json.dumps(META), encoding="utf-8")
        posts = [post(DRAFT.replace("Update to", "Go to"))]
        log, after = self.run_site(posts)
        self.assertIn("skipped: the draft on the server is not the one", log[-1])
        self.assertEqual(after, posts)

    def test_runs_once_and_only_in_english(self):
        self.run_site([post(DRAFT)])
        self.assertIsNone(self.php())
        for home in (HOME + "/es", HOME + "/ca", "https://example.com"):
            self.db.write_text(json.dumps({"options": {}, "posts": []}), encoding="utf-8")
            self.assertIsNone(self.php(home))


if __name__ == "__main__":
    unittest.main()
