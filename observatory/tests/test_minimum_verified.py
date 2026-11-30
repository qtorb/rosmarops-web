"""GTM-259 (points signed by Albert, 30-11 21:41; texts signed with block 288; vigil
docs/research/2026-11-30-kit-fabricantes-verificado.md): «Verified». The badge each product with a published result gets
every day, the rules page, the link from the criterion page and «What's missing for Verified» on each result page.

    python3 -m unittest observatory/tests/test_minimum_verified.py
"""
import copy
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
import badge  # noqa: E402
import build  # noqa: E402
import minimum  # noqa: E402
from test_minimum import CRIT, FIX, PASS, cat, load, run_build, text  # noqa: E402

LANGS = ("en", "es", "ca")
RULES = {"en": "observatory/control-baseline/verified/", "es": "es/observatorio/minimo-de-control/verificado/",
         "ca": "ca/observatori/minim-de-control/verificat/"}
TEST = {"procedure_url": "https://github.com/qtorb/rosmarops-lab/blob/main/kit/M.md", "run_at": "2026-11-02",
        "evidence_url": "https://github.com/qtorb/rosmarops-lab/actions/runs/1", "by": "rosmarops"}


def verified(r=None):
    """The passing fixture as schema v3 with a test of our own on every criterion: Verified until its expires_at."""
    r = copy.deepcopy(r or load(PASS))
    r["schema_version"] = 3
    for c in r["criteria"]:
        c["test"] = dict(TEST)
    return r


def svg_texts(s):
    return re.findall(r"<text[^>]*>(.*?)</text>", s)


class Badge(unittest.TestCase):
    def test_verified(self):
        s = badge.svg("2026-12-14")
        self.assertEqual([html.unescape(x) for x in svg_texts(s)], ["RosmarOps", "Verified · 14 Dec 2026"])
        self.assertIn("<title>RosmarOps Control Baseline: Verified on 14 Dec 2026</title>", s)
        self.assertIn('fill="#1B1A18"', s)
        self.assertIn('fill="#2346B8"', s)
        self.assertNotIn("#66635D", s)

    def test_not_verified(self):
        s = badge.svg(None)
        self.assertEqual([html.unescape(x) for x in svg_texts(s)], ["RosmarOps", "Not verified · see result"])
        self.assertIn("<title>RosmarOps Control Baseline: not verified</title>", s)
        self.assertIn('fill="#66635D"', s)
        self.assertNotIn("#2346B8", s)

    def test_shape(self):
        for on in ("2026-12-14", None):
            s = badge.svg(on)
            right = badge.texts(on)[0]
            lw = -(-badge.text_width("RosmarOps") // 1) + 12
            rw = -(-badge.text_width(right) // 1) + 12
            self.assertIn(f'width="{int(lw + rw)}" height="20"', s)
            self.assertIn(f'<rect width="{int(lw)}" height="20" fill="#1B1A18"/>', s)
            self.assertIn(f'<rect x="{int(lw)}" width="{int(rw)}" height="20"', s)
            self.assertIn('rx="3"', s)
            self.assertIn('font-family="Verdana,\'DejaVu Sans\',sans-serif" font-size="11"', s)
            self.assertIn('<g fill="#FFFFFF"', s)
            # no address inside but the SVG namespace, which a browser needs and nothing fetches
            self.assertEqual(re.findall(r"https?://[^\s\"'<>)]+", s), ["http://www.w3.org/2000/svg"])

    def test_widths_from_the_verdana_table(self):
        self.assertAlmostEqual(badge.text_width("RosmarOps"), 63.3, places=2)
        self.assertEqual(badge.date("2027-01-05"), "5 Jan 2027")


class Texts(unittest.TestCase):
    def test_literal(self):
        """Literal from the brief; the placeholders take the catalogs' single names ({criterio}, {texto}, {lista},
        {fecha}) in every language, as the catalogs already do."""
        # the brief's 20 texts; outside fixture/, which build.py reads as agent files
        brief = ROOT / "observatory" / "tests" / "gtm259-texts.json"
        want = json.loads(brief.read_text(encoding="utf-8"))
        self.assertEqual(len(want), 20)
        for key, by in want.items():
            for lang in LANGS:
                self.assertEqual(cat(lang)[key], by[lang], (key, lang))


class Built(unittest.TestCase):
    """The fixture with example-orchestrator Verified (schema v3, a test on each criterion), built on its last valid day
    and on the day after, when it has expired."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.data = cls.tmp / "minimum"
        shutil.copytree(FIX, cls.data)
        (cls.data / "example-orchestrator" / "2026-11-01.json").write_text(json.dumps(verified(), ensure_ascii=False), encoding="utf-8")
        cls.out = {}
        for day in ("2027-01-30", "2027-01-31"):
            p = run_build(cls.tmp / day, cls.data, day)
            assert p.returncode == 0, p.stderr
            cls.out[day] = cls.tmp / day

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def read(self, day, rel):
        return (self.out[day] / rel.strip("/") / "index.html").read_text(encoding="utf-8")

    def badges(self, day):
        d = self.out[day] / "observatory" / "control-baseline" / "badge"
        return {p.stem: p.read_text(encoding="utf-8") for p in d.glob("*.svg")}

    def test_one_badge_per_published_result_and_no_other(self):
        b = self.badges("2027-01-30")
        self.assertEqual(sorted(b), ["example-builder-cloud", "example-orchestrator"])
        self.assertEqual(b["example-orchestrator"], badge.svg("2026-11-01"))
        self.assertEqual(b["example-builder-cloud"], badge.svg(None))
        self.assertEqual(self.badges("2027-01-31")["example-orchestrator"], badge.svg(None))  # expired

    def test_no_badge_without_a_published_result(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        p = run_build(tmp / "out", FIX, "2026-09-15")  # before any publish_after of the fixture
        self.assertEqual(p.returncode, 0, p.stderr)
        d = tmp / "out" / "observatory" / "control-baseline" / "badge"
        self.assertEqual(list(d.glob("*")) if d.exists() else [], [])

    def test_gap_when_verified(self):
        want = {"en": "Nothing is missing: this product is Verified until 30 January 2027.",
                "es": "No falta nada: este producto está verificado hasta el 30 de enero de 2027.",
                "ca": "No hi falta res: aquest producte està verificat fins al 30 de gener de 2027."}
        md = ("[![RosmarOps Control Baseline](https://rosmarops.com/observatory/control-baseline/badge/example-orchestrator.svg)]"
              "(https://rosmarops.com/observatory/control-baseline/example-orchestrator/)")
        for lang in LANGS:
            c, s = cat(lang), self.read("2027-01-30", CRIT[lang] + "example-orchestrator")
            gap = s.split('<section id="gap"')[1].split("</section>")[0]
            self.assertIn(f"<p>{html.escape(want[lang], quote=True)}</p>\n<p>{html.escape(c['minimum.gap.badge'], quote=True)}</p>\n"
                          f"<pre><code>{html.escape(md, quote=True)}</code></pre>", gap)
            self.assertNotIn("<ul", gap)

    def test_gap_when_not_verified(self):
        for lang in LANGS:
            c, s = cat(lang), self.read("2027-01-30", CRIT[lang] + "example-builder-cloud")
            self.assertLess(s.index('<section id="criteria"'), s.index('<section id="gap" class="box panel" aria-labelledby="gap-h">'))
            self.assertRegex(s, r'</table></div>\n</section>\n<section id="gap"')
            gap = s.split('<section id="gap"')[1].split("</section>")[0]
            self.assertIn(f'<h2 id="gap-h">{html.escape(c["minimum.gap.h2"], quote=True)}</h2>\n<p>{html.escape(c["minimum.gap.intro"], quote=True)}</p>', gap)
            items = re.findall(r"<li>(.*?)</li>", gap)
            e = lambda x: html.escape(x, quote=True)
            crit = lambda m: e(m + " · " + c[f"minimum.{m}.name"])
            # the fixture: M4 unknown, M5 no; M1, M6 and M7 yes without a test
            self.assertEqual(items, [
                e(c["minimum.gap.unknown"]).replace("{criterio}", crit("M4")).replace("{texto}", e(c["minimum.M4.text"])),
                e(c["minimum.gap.no"]).replace("{criterio}", crit("M5")).replace("{texto}", e(c["minimum.M5.text"])),
                e(c["minimum.gap.untested"]).replace("{lista}", "M1, M6, M7"),
            ])
            self.assertNotIn("<pre>", gap)

    def test_rules_page(self):
        for lang in LANGS:
            c, s = cat(lang), self.read("2027-01-30", RULES[lang])
            e = lambda k: html.escape(c[k], quote=True)
            order = [f"<h1>{e('minimum.verified.h1')}</h1>", f'<p class="lead">{e("minimum.verified.lead")}</p>',
                     "<ol>" + "".join(f"<li>{e(f'minimum.verified.r{i}')}</li>" for i in range(1, 8)) + "</ol>",
                     f">{e('minimum.verified.badge.h2')}</h2>", f"<p>{e('minimum.verified.badge.text')}</p>",
                     f'<ul class="plain"><li><a href="/{CRIT[lang]}example-orchestrator/">Example Orchestrator</a></li></ul>']
            pos = [s.index(x) for x in order]
            self.assertEqual(pos, sorted(pos), lang)
            self.assertNotIn(e("minimum.verified.none"), s)
            # hreflang like the other pages
            for l in LANGS:
                self.assertIn(f'hreflang="{l}" href="https://rosmarops.com/{RULES[l]}"', s)
            # expired the day after: nobody is Verified
            s2 = self.read("2027-01-31", RULES[lang])
            self.assertIn(f"<p>{e('minimum.verified.none')}</p>", s2)
            self.assertNotIn("example-orchestrator", s2.split('id="badge-h"')[1].split("</section>")[0])

    def test_link_from_the_criterion_page(self):
        for lang in LANGS:
            c, s = cat(lang), self.read("2027-01-30", CRIT[lang])
            how = s.split('<section id="how"')[1].split("</section>")[0]
            self.assertIn(f'<p>{html.escape(c["minimum.m.rules"], quote=True)}</p>\n<p><a href="/{RULES[lang]}">'
                          f'{html.escape(c["minimum.verified.link"], quote=True)}</a></p>', how)

    def test_sitemap(self):
        """The committed sitemap (written only for site/), with the hreflang of the three pages like the others."""
        s = (ROOT / "site" / "sitemap-pages.xml").read_text(encoding="utf-8")
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="https://rosmarops.com/{RULES[l]}"/>' for l in LANGS)
        alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="https://rosmarops.com/{RULES["en"]}"/>'
        for lang in LANGS:
            self.assertIn(f"<loc>https://rosmarops.com/{RULES[lang]}</loc>{alts}</url>", s)


class RealData(unittest.TestCase):
    """The data as committed, built as if it were 10-12."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        p = run_build(cls.tmp / "out", minimum.DATA, "2026-12-10")
        assert p.returncode == 0, p.stderr
        cls.out = cls.tmp / "out"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_n8n_cloud_gap_lists_only_m4_and_the_untested(self):
        for lang in LANGS:
            c = cat(lang)
            s = (self.out / CRIT[lang] / "n8n-cloud" / "index.html").read_text(encoding="utf-8")
            items = [html.unescape(x) for x in re.findall(r"<li>(.*?)</li>", s.split('<section id="gap"')[1].split("</section>")[0])]
            self.assertEqual(items, [
                c["minimum.gap.unknown"].replace("{criterio}", "M4 · " + c["minimum.M4.name"]).replace("{texto}", c["minimum.M4.text"]),
                c["minimum.gap.untested"].replace("{lista}", "M1, M5, M6, M7"),
            ])

    def test_badges_only_for_what_is_published(self):
        d = self.out / "observatory" / "control-baseline" / "badge"
        self.assertEqual(sorted(p.stem for p in d.glob("*.svg")),
                         sorted(minimum.published(minimum.load(), "2026-12-10")))
        self.assertFalse((d / "paperclip.svg").exists())  # out on 14-12
        for p in d.glob("*.svg"):
            self.assertEqual(p.read_text(encoding="utf-8"), badge.svg(None))  # none is Verified today

    def test_today_nobody_is_verified(self):
        s = (ROOT / "site" / RULES["es"] / "index.html").read_text(encoding="utf-8")
        self.assertIn(f"<p>{html.escape(cat('es')['minimum.verified.none'], quote=True)}</p>", s)


class Reserved(unittest.TestCase):
    def test_no_product_may_take_the_address_of_the_badges_or_the_rules(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        shutil.copytree(FIX, tmp / "min")
        r = load(PASS)
        r["candidate"]["id"] = "badge"
        (tmp / "min" / "badge").mkdir()
        (tmp / "min" / "badge" / "2026-11-01.json").write_text(json.dumps(r), encoding="utf-8")
        p = run_build(tmp / "out", tmp / "min", "2026-12-01")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("may not be", p.stderr)


if __name__ == "__main__":
    unittest.main()
