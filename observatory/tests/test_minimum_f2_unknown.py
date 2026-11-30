"""GTM-256 (signed by Albert, 30-11 16:37; vigil docs/research/2026-11-30-cto-80-decisiones-y-correcciones.md §1 d):
F2 (applies.runs_on) may be unknown when no public source says where the agents run. Then M3 applies (it is
not_applicable only with vendor_cloud), tested_plan must be there (it may be empty) and tested_version is not required.
The result page and the rows say «Where it runs is not stated» with the keys signed for it.

    python3 -m unittest observatory/tests/test_minimum_f2_unknown.py
"""
import copy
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
import minimum  # noqa: E402
from test_minimum import CRIT, FIX, PASS, cat, load, run_build, text  # noqa: E402

LANGS = ("en", "es", "ca")


def unknown(r=None):
    """The passing fixture with F2 unknown: no evidence for where it runs, M3 unknown, an empty tested_plan and no
    tested_version (the shape of Instinct's corrected result of 30-11)."""
    r = copy.deepcopy(r or load(PASS))
    r["candidate"] = {"id": "example-unknown", "name": "Example Unknown"}
    r["applies"]["runs_on"] = {"value": "unknown"}
    r.pop("tested_version", None)
    r["tested_plan"] = ""
    m3 = r["criteria"][2]
    m3.update(result="unknown", how="official_doc", unknown_reason="No public source says where its agents run.")
    m3.pop("evidence_url", None)
    m3.pop("accessed_at", None)
    r["met"], r["total"], r["passes"] = 6, 7, False
    return r


class Rules(unittest.TestCase):
    def test_f2_unknown_with_m3_unknown_passes(self):
        r = unknown()
        self.assertEqual(minimum.problems(r), [])
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("jsonschema is installed only in the CI")
        for n in (2, 3):
            r["schema_version"] = n
            self.assertEqual(list(Draft202012Validator(load(minimum.SCHEMAS[n])).iter_errors(r)), [], n)

    def test_f2_unknown_with_m3_not_applicable_fails(self):
        r = unknown()
        r["criteria"][2] = {"id": "M3", "result": "not_applicable", "how": "official_doc"}
        r["total"] = 6
        self.assertTrue(any(p.startswith("M3 ") and "must not be not_applicable" in p for p in minimum.problems(r)))

    def test_f2_unknown_needs_tested_plan_not_tested_version(self):
        r = unknown()
        r.pop("tested_plan")
        self.assertIn("where it runs is unknown, without tested_plan", minimum.problems(r))
        r = unknown()
        r["tested_plan"] = "Pro"
        self.assertEqual(minimum.problems(r), [])

    def test_other_values_still_refused(self):
        r = unknown()
        r["applies"]["runs_on"]["value"] = "both"
        self.assertTrue(any("runs_on" in p for p in minimum.problems(r)))

    def test_literal(self):
        want = {
            "en": ("Where it runs is not stated", "Its public sources do not say where its agents run.", "not stated",
                   "Where it runs is not stated · measured on {fecha} · expires on {fecha2}"),
            "es": ("No consta dónde corre", "Sus fuentes públicas no dicen dónde corren sus agentes.", "no consta",
                   "No consta dónde corre · medido el {fecha} · caduca el {fecha2}"),
            "ca": ("No consta on corre", "Les seves fonts públiques no diuen on corren els seus agents.", "no consta",
                   "No consta on corre · mesurat el {fecha} · caduca el {fecha2}"),
        }
        for lang, w in want.items():
            c = cat(lang)
            self.assertEqual((c["minimum.use.unknown"], c["minimum.a.f2.unknown"], c["minimum.row.use.unknown"],
                              c["minimum.x.meta.unknown"]), w)


class Built(unittest.TestCase):
    """The fixture plus example-unknown, built on a day it is published."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.data = cls.tmp / "minimum"
        shutil.copytree(FIX, cls.data)
        (cls.data / "example-unknown").mkdir()
        (cls.data / "example-unknown" / "2026-11-01.json").write_text(json.dumps(unknown(), ensure_ascii=False), encoding="utf-8")
        cls.out = cls.tmp / "out"
        p = run_build(cls.out, cls.data, "2026-12-01")
        assert p.returncode == 0, p.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def page(self, lang, rid=""):
        return (self.out / CRIT[lang] / rid / "index.html").read_text(encoding="utf-8")

    def test_result_page_header_and_facts(self):
        want = {"en": "Where it runs is not stated · measured on 1 November 2026 · expires on 30 January 2027",
                "es": "No consta dónde corre · medido el 1 de noviembre de 2026 · caduca el 30 de enero de 2027",
                "ca": "No consta on corre · mesurat el 1 de novembre de 2026 · caduca el 30 de gener de 2027"}
        for lang in LANGS:
            c, s = cat(lang), self.page(lang, "example-unknown")
            meta = text(re.search(r'<p class="pagemeta">(.*?)</p>', s, re.S).group(1)).strip()
            self.assertEqual(meta, want[lang])
            body = text(s)
            self.assertIn(c["minimum.a.f2.unknown"], body)
            for k in ("minimum.a.f2.self", "minimum.a.f2.cloud", "minimum.use.cloud.noplan"):
                self.assertNotIn(c[k], body, k)
            row = text(next(x for x in re.findall(r"<tr>.*?</tr>", s, re.S) if "M3 · " in x))
            self.assertIn(c["minimum.res.unknown"], row)
            self.assertIn(c["minimum.x.count"].replace("{n}", "6").replace("{t}", "7"), body)

    def test_results_table_says_not_stated(self):
        for lang in LANGS:
            c = cat(lang)
            row = text(next(x for x in re.findall(r"<tr>.*?</tr>", self.page(lang), re.S) if "/example-unknown/" in x))
            self.assertIn(c["minimum.use.unknown"], row)
            self.assertNotIn(c["minimum.use.cloud.noplan"], row)


class IndexLine(unittest.TestCase):
    """The Observatory index names how each result is used when a product has two: «no consta» for F2 unknown."""

    def test_two_results_one_unknown(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for rid, r in (("example-agent", load(PASS)), ("example-agent-cloud", unknown())):
            r["candidate"]["id"] = rid
            d = tmp / "min" / rid
            d.mkdir(parents=True)
            (d / f'{r["measured_at"]}.json').write_text(json.dumps(r), encoding="utf-8")
        p = run_build(tmp / "out", tmp / "min", "2026-12-01", data=ROOT / "observatory" / "tests" / "fixture")
        self.assertEqual(p.returncode, 0, p.stderr)
        s = (tmp / "out" / "es" / "observatorio" / "index.html").read_text(encoding="utf-8")
        row = s.split('id="p-example-agent"')[1].split("</li>")[0]
        self.assertIn("Mínimo de control (instalado): 7 de 7 · 1 de noviembre de 2026", row)
        self.assertIn("Mínimo de control (no consta): 6 de 7 · 1 de noviembre de 2026", row)


if __name__ == "__main__":
    unittest.main()
