"""GTM-287 addendum (signed by Albert, 12-12): a conflict-of-interest note per product on the Control Baseline result
page, with no schema change. When the catalog has minimum.x.conflict.<product id>, the result page shows it right after
the owner sentence (minimum.x.owner); without the key, the page stays as it was. The first product with the key is
Claude Duet: RosmarOps is built with Claude, and the reading and review were done with Anthropic models.

    python3 -m unittest observatory/tests/test_minimum_conflict.py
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
import build  # noqa: E402
from test_minimum import cat, run_build  # noqa: E402

LANGS = ("en", "es", "ca")
DATA = ROOT / "observatory" / "data" / "minimum"
WANT = {  # literal, signed by Albert on 12-12 (vigil docs/briefs/GTM-287.md, addendum)
    "en": "RosmarOps is built with Claude, which is made by Anthropic. This result was read with Claude models and checked by a person against Anthropic's own pages, with the same criteria as every other product.",
    "es": "RosmarOps se construye con Claude, que es de Anthropic. Este resultado se leyó con modelos de Claude y una persona lo comprobó en las páginas de Anthropic, con los mismos criterios que cualquier otro producto.",
    "ca": "RosmarOps es construeix amb Claude, que és d'Anthropic. Aquest resultat es va llegir amb models de Claude i una persona el va comprovar a les pàgines d'Anthropic, amb els mateixos criteris que qualsevol altre producte.",
}


class Texts(unittest.TestCase):
    def test_literal(self):
        for lang, text in WANT.items():
            self.assertEqual(cat(lang)["minimum.x.conflict.claude-duet"], text, lang)

    def test_only_claude_duet_has_a_note(self):
        for lang in LANGS:
            keys = [k for k in cat(lang) if k.startswith("minimum.x.conflict.")]
            self.assertEqual(keys, ["minimum.x.conflict.claude-duet"], lang)

    def test_with_and_without_the_key(self):
        t = build.T(cat("en"))
        self.assertEqual(build.min_conflict(t, "claude-duet"),
                         '\n<p class="disclaimer">' + html.escape(WANT["en"], quote=True) + "</p>")
        self.assertEqual(build.min_conflict(t, "gemini-minis"), "")


class Built(unittest.TestCase):
    """The real data built on 26-12-2026, the day Claude Duet comes out."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.out = cls.tmp / "out"
        p = run_build(cls.out, DATA, "2026-12-26")
        assert p.returncode == 0, p.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def read(self, lang, rid):
        return (self.out / build.min_result_path(lang, rid).strip("/") / "index.html").read_text(encoding="utf-8")

    def test_note_right_after_the_owner_sentence(self):
        for lang in LANGS:
            s = self.read(lang, "claude-duet")
            note = '<p class="disclaimer">' + html.escape(WANT[lang], quote=True) + "</p>"
            self.assertEqual(s.count(note), 1, lang)
            owner = html.escape(cat(lang)["minimum.x.owner"].split("{")[0], quote=True)
            self.assertRegex(s, re.escape(owner) + r'.*?</p>\n' + re.escape(note), lang)

    def test_other_results_unchanged(self):
        """Without the key, the owner sentence is followed straight by the call to action, as before GTM-287."""
        for lang in LANGS:
            cta = build.min_cta(lang, build.T(cat(lang)), "disclaimer")
            owner = html.escape(cat(lang)["minimum.x.owner"].split("{")[0], quote=True)
            for rid in ("gemini-minis", "paperclip", "copilot-autopilot"):
                s = self.read(lang, rid)
                self.assertNotIn("Anthropic", s, (lang, rid))
                self.assertRegex(s, re.escape(owner) + r'[^\n]*?</p>\n' + re.escape(cta), (lang, rid))


if __name__ == "__main__":
    unittest.main()
