"""GTM-277 (signed by Albert, 5-12 17:55; text in vigil docs/research/2026-12-05-especificacion-v1-borrador.md,
«Texto (EN, fuente)»): the Control Baseline specification v1, English only, and its link from «The data».

    python3 -m unittest observatory/tests/test_minimum_spec.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import build  # noqa: E402

PAGE = ROOT / "site" / "observatory" / "control-baseline" / "spec" / "v1" / "index.html"
MIN = {"en": "site/observatory/control-baseline/index.html", "es": "site/es/observatorio/minimo-de-control/index.html",
       "ca": "site/ca/observatori/minim-de-control/index.html"}
SPEC_TEXT = {"en": "The specification, version 1", "es": "La especificación, versión 1 (en inglés)",
             "ca": "L&#x27;especificació, versió 1 (en anglès)"}


class Spec(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = build.SPEC_SRC.read_text(encoding="utf-8")
        cls.html = PAGE.read_text(encoding="utf-8")

    def test_source_is_the_signed_text_with_its_date(self):
        self.assertTrue(self.src.startswith("**The RosmarOps Control Baseline · Specification v1**\n"))
        self.assertTrue(self.src.rstrip().endswith('citing "RosmarOps Control Baseline, specification v1" and linking to this page.'))
        self.assertNotIn("[date", self.src)
        self.assertIn("Published: 6 December 2026 · Criteria version 4", self.src)
        self.assertIn("- **Specification v1 (6 December 2026):**", self.src)

    def test_headings_and_lists(self):
        self.assertEqual(re.findall(r"<h1>(.*?)</h1>", self.html), ["The RosmarOps Control Baseline · Specification v1"])
        h2 = re.findall(r'<h2 id="[^"]+">(.*?)</h2>', self.html)
        self.assertEqual(len(h2), 13)
        self.assertEqual([h.split(".")[0] for h in h2[:12]], [str(i) for i in range(1, 13)])
        self.assertEqual(h2[12], "Licence")
        self.assertEqual(self.html.count("<ol>"), 1)  # «How it is measured»
        self.assertIn("<li>For each criterion, it records:\n<ul>", self.html)  # §7, a list inside a list

    def test_every_line_of_the_text_is_on_the_page(self):
        body = re.sub(r"<[^>]+>", "", self.html).replace("&quot;", '"').replace("&#x27;", "'")
        for line in self.src.splitlines():
            plain = re.sub(r"^(### |- |  - |\d+\. )", "", line).replace("**", "").replace("`", "")
            plain = re.sub(r"(?<!\w)\*(\S.*?)\*(?!\w)", r"\1", plain)
            if plain.strip():
                self.assertIn(plain, body)

    def test_links_title_description(self):
        self.assertIn('<a href="https://rosmarops.com/observatory/minimum/minim-result.v3.schema.json" rel="noopener">', self.html)
        self.assertIn('<a href="https://github.com/qtorb/rosmarops-web/issues" rel="noopener">github.com/qtorb/rosmarops-web</a>', self.html)
        self.assertIn("<title>Control Baseline · Specification v1 · RosmarOps</title>", self.html)
        self.assertIn('<meta name="description" content="Seven yes-or-no criteria for products that put AI agents to work, how they are '
                      'measured, the Verified rules and the result format. CC BY 4.0.">', self.html)
        self.assertNotIn('name="robots"', self.html)

    def test_english_only(self):
        alts = re.findall(r'<link rel="alternate" hreflang="([^"]+)"', self.html)
        self.assertEqual(alts, ["en", "x-default"])
        sitemap = (ROOT / "site" / "sitemap-pages.xml").read_text(encoding="utf-8")
        self.assertIn(f"<url><loc>{build.BASE}{build.SPEC_PATH}</loc></url>", sitemap)

    def test_the_data_links_v3_and_the_spec(self):
        for lang, p in MIN.items():
            s = (ROOT / p).read_text(encoding="utf-8")
            self.assertIn('href="/observatory/minimum/minim-result.v3.schema.json"', s)
            self.assertNotIn("minim-result.v2.schema.json", s)
            self.assertIn(f'<li><a href="/observatory/control-baseline/spec/v1/">{SPEC_TEXT[lang]}</a></li>', s)
            cat = json.loads((ROOT / "observatory" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))
            self.assertIn("minimum.d.spec", cat)

    def test_not_in_the_menu(self):
        for p in list(MIN.values()) + ["site/observatory/index.html"]:
            s = (ROOT / p).read_text(encoding="utf-8")
            menus = "".join(re.findall(r"<nav>.*?</nav>", s, re.S))
            self.assertNotIn("spec/v1", menus)


if __name__ == "__main__":
    unittest.main()
