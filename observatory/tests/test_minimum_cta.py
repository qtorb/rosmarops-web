"""GTM-258 (signed by Albert, 30-11 19:33; vigil docs/research/2026-11-30-captacion-tres-firmas.md §1): the line that
invites to download RosmarOps on the Control Baseline pages, just before the GitHub line and with its class, linked to
the home of each language.

    python3 -m unittest observatory/tests/test_minimum_cta.py
"""
import html
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
sys.path.insert(0, str(ROOT / "observatory" / "tests"))
import build  # noqa: E402
import minimum  # noqa: E402
from test_minimum import CRIT, FIX, cat, run_build  # noqa: E402

LANGS = ("en", "es", "ca")
HOME = {"en": "/", "es": "/es/", "ca": "/ca/"}
WANT = {
    "en": ("Do you also run agents on your own computer? RosmarOps shows what each one can do and reach, without sending anything. It's free: download it.", "download it"),
    "es": ("¿También usas agentes en tu ordenador? RosmarOps te muestra qué puede hacer y a qué llega cada uno, sin enviar nada. Es gratis: descárgalo.", "descárgalo"),
    "ca": ("També fas servir agents al teu ordinador? RosmarOps et mostra què pot fer i a què arriba cadascun, sense enviar res. És gratuït: descarrega'l.", "descarrega'l"),
}


def cta_then_github(test, page, lang, cls):
    """The call to action appears once, as the paragraph right before the GitHub line, with its class."""
    text, link = WANT[lang]
    e = lambda s: html.escape(s, quote=True)
    line = f'<p class="{cls}">' + e(text).replace(e(link), f'<a href="{HOME[lang]}">{e(link)}</a>') + "</p>"
    test.assertEqual(page.count(line), 1, lang)
    test.assertEqual(page.count(e(text).split(e(link))[0]), 1, lang)
    test.assertRegex(page, re.escape(line) + rf'\n<p class="{cls}" data-gh-line>')


class Texts(unittest.TestCase):
    def test_literal(self):
        for lang, (text, link) in WANT.items():
            c = cat(lang)
            self.assertEqual((c["minimum.cta"], c["minimum.cta.link"]), (text, link))
            self.assertEqual(text.count(link), 1)

    def test_the_link_must_be_there_once(self):
        t = build.T(dict(cat("en"), **{"minimum.cta.link": "download"}))
        build.min_cta("en", t, "note")  # once: fine
        for bad in ("get it", "you"):  # missing, twice («you», «your»)
            t = build.T(dict(cat("en"), **{"minimum.cta.link": bad}))
            with self.assertRaises(SystemExit):
                build.min_cta("en", t, "note")


class Built(unittest.TestCase):
    """The fixture built on a day its results are out."""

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

    def test_control_baseline_page(self):
        for lang in LANGS:
            s = self.read(CRIT[lang])
            cta_then_github(self, s, lang, "note")
            self.assertIn(WANT[lang][1], html.unescape(s.split('id="results-h"')[1].split("</section>")[0]))

    def test_family_pages(self):
        for fam in minimum.families():
            for lang in LANGS:
                s = self.read(fam["path"][lang])
                cta_then_github(self, s, lang, "note")
                self.assertIn(WANT[lang][1], html.unescape(s.split('id="results-h"')[1].split("</section>")[0]))

    def test_result_pages(self):
        for rid in ("example-orchestrator", "example-builder-cloud"):
            for lang in LANGS:
                cta_then_github(self, self.read(CRIT[lang] + rid), lang, "disclaimer")


class Committed(unittest.TestCase):
    """The committed site: the Control Baseline page and the family pages carry it today."""

    def test_committed_pages(self):
        for lang in LANGS:
            cta_then_github(self, (ROOT / "site" / CRIT[lang] / "index.html").read_text(encoding="utf-8"), lang, "note")
            for fam in minimum.families():
                s = (ROOT / "site" / fam["path"][lang].strip("/") / "index.html").read_text(encoding="utf-8")
                cta_then_github(self, s, lang, "note")


if __name__ == "__main__":
    unittest.main()
