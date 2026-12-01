"""GTM-254 (signed by Albert, 30-11 15:53): the visible line that links the program's repository on GitHub, on the three
kinds of page (the Control Baseline page and the family pages, each result page, the download blocks of the homes and of
the macOS and Linux pages), in the three languages.

    python3 -m unittest observatory/tests/test_github_line.py
"""
import html
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
sys.path.insert(0, str(ROOT / "observatory" / "tests"))
import github_line  # noqa: E402
import minimum  # noqa: E402
from test_minimum import CRIT, FIX, cat, run_build  # noqa: E402

LANGS = ("en", "es", "ca")
REPO = "https://github.com/qtorb/rosmarops"
SITE = ROOT / "site"
WANT = {
    "en": ("RosmarOps is open source. If it's useful, give it a star on GitHub.", "on GitHub"),
    "es": ("RosmarOps es código abierto. Si te sirve, dale una estrella en GitHub.", "en GitHub"),
    "ca": ("RosmarOps és codi obert. Si et serveix, dona-li una estrella a GitHub.", "a GitHub"),
}
# GTM-255 (advisor, 30-11 16:35): the short line, only in the homes' first download block
SHORT = {
    "en": "If it's useful, give it a star on GitHub.",
    "es": "Si te sirve, dale una estrella en GitHub.",
    "ca": "Si et serveix, dona-li una estrella a GitHub.",
}
OPEN = {"en": "open source", "es": "código abierto", "ca": "codi obert"}


def lines(page):
    return re.findall(r'<p class="([a-z]+)" data-gh-line>(.*?)</p>', page, re.S)


class Texts(unittest.TestCase):
    def test_literal(self):
        for lang, (text, link) in WANT.items():
            c = cat(lang)
            self.assertEqual((c["common.github"], c["common.github.link"]), (text, link))
            self.assertEqual(c["common.github.short"], SHORT[lang])

    def test_the_link_is_the_signed_words_and_points_to_the_repository(self):
        for lang, (text, link) in WANT.items():
            p = github_line.html_line(lang, "note")
            self.assertEqual(re.findall(r'<a href="([^"]+)"', p), [REPO])
            self.assertIn(f'<a href="{REPO}" rel="noopener">{html.escape(link, quote=True)}</a>', p)
            self.assertEqual(html.unescape(re.sub(r"<[^>]+>", "", p)), text)
            # no icon, no button, no count
            for word in ("<svg", "<img", "<button", "btn", "star-"):
                self.assertNotIn(word, p)


def check(test, page, lang, cls, n=1, first=None):
    """n lines of class cls, each linking only the repository; all the full line, or the first one `first`."""
    found = lines(page)
    test.assertEqual(len(found), n, lang)
    for i, (c, inner) in enumerate(found):
        test.assertEqual(c, cls)
        test.assertEqual(re.findall(r'href="([^"]+)"', inner), [REPO])
        test.assertIn(f'<a href="{REPO}" rel="noopener">{html.escape(WANT[lang][1], quote=True)}</a>', inner)
        test.assertEqual(html.unescape(re.sub(r"<[^>]+>", "", inner)), first if (i == 0 and first) else WANT[lang][0])


class Built(unittest.TestCase):
    """The fixture built on a day its results are out: the Control Baseline page, the family pages and a result page."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.out = cls.tmp / "out"
        p = run_build(cls.out, FIX, "2026-12-01")
        assert p.returncode == 0, p.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def read(self, rel):
        return (self.out / rel.strip("/") / "index.html").read_text(encoding="utf-8")

    def test_under_the_results_table_of_the_control_baseline_page(self):
        for lang in LANGS:
            s = self.read(CRIT[lang])
            check(self, s, lang, "note")
            results = s.split('id="results-h"')[1].split("</section>")[0]
            self.assertIn("data-gh-line", results)
            self.assertLess(results.index("</table>"), results.index("data-gh-line"))

    def test_under_the_results_of_each_family_page(self):
        for fam in minimum.families():
            for lang in LANGS:
                s = self.read(fam["path"][lang])
                check(self, s, lang, "note")
                results = s.split('id="results-h"')[1].split("</section>")[0]
                self.assertIn("data-gh-line", results)

    def test_at_the_end_of_each_result_page(self):
        for rid in ("example-orchestrator", "example-builder-cloud"):
            for lang in LANGS:
                s = self.read(CRIT[lang] + rid)
                check(self, s, lang, "disclaimer")
                article = s.split('<article class="article">')[1].split("</article>")[0]
                self.assertTrue(article.rstrip().endswith("</p>"))
                self.assertIn("data-gh-line", article.rstrip().rsplit("\n", 1)[-1])  # the last line of the page's text


class HandPages(unittest.TestCase):
    """The homes (both download blocks) and the macOS and Linux pages, as committed in site/."""

    def test_under_the_download_buttons(self):
        for rel, (block, cls) in github_line.HAND.items():
            s = (SITE / rel).read_text(encoding="utf-8")
            lang = github_line.lang_of(s)
            blocks = list(re.finditer(rf'<div class="{block}" data-star-block>', s))
            self.assertEqual(len(blocks), 2 if block == "get" else 1, rel)
            if block == "get":
                # GTM-261: the homes' hero block (its main button depends on the system) has no line; the download
                # band has the full one.
                hero, band = blocks
                self.assertIn("data-os-btn", s[hero.end():band.start()], rel)
                self.assertNotIn("data-gh-line", s[hero.end():band.start()], rel)
                blocks = [band]
            check(self, s, lang, cls, n=len(blocks))
            for m in blocks:  # each line comes after its block's buttons, before the next block
                self.assertLess(m.start(), s.index("data-gh-line", m.end()))

    def test_homes_hero_has_no_github_line(self):
        # GTM-261 (signed by Albert, 01-12): the hero's trustline and its GitHub line are gone; GitHub stays in the
        # download band at the end of the page.
        for rel in ("index.html", "es/index.html", "ca/index.html"):
            s = (SITE / rel).read_text(encoding="utf-8")
            first = s.split('<div class="get" data-star-block>')[1].split('<div class="star-card"')[0]
            self.assertNotIn("data-gh-line", first, rel)
            self.assertNotIn("trustline", first, rel)

    def test_every_language_has_its_pages(self):
        self.assertEqual(sorted(github_line.lang_of((SITE / r).read_text(encoding="utf-8")) for r in github_line.HAND),
                         sorted(LANGS * 3))

    def test_adding_it_again_changes_nothing(self):
        for rel, (block, cls) in github_line.HAND.items():
            s = (SITE / rel).read_text(encoding="utf-8")
            self.assertEqual(github_line.add_to_hand_page(s, block, cls), s, rel)

    def test_a_text_change_reaches_the_line(self):
        s = (SITE / "es/index.html").read_text(encoding="utf-8")
        old = 'class="gh" data-gh-line>RosmarOps es'
        self.assertIn(old, s)
        stale = s.replace(old, 'class="gh" data-gh-line>Texto viejo. RosmarOps es')
        self.assertEqual(github_line.add_to_hand_page(stale, "get", "gh"), s)


if __name__ == "__main__":
    unittest.main()
