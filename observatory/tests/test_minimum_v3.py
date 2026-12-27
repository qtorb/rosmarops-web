"""GTM-253 (signed by Albert, 30-11 15:32; texts in vigil docs/research/2026-11-30-estandar-y-verificacion-moat.md §8):
schema v3 with an optional own test per criterion, P1 and how to appeal on the Control Baseline page, expired results,
and the daily build that never deploys without Albert's approval.

    python3 -m unittest observatory/tests/test_minimum_v3.py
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
import minimum  # noqa: E402
from test_minimum import CRIT, FIX, PASS, cat, load, run_build, text  # noqa: E402

LANGS = ("en", "es", "ca")
TEST = {"procedure_url": "https://github.com/qtorb/rosmarops-lab/blob/main/kit/M6.md", "run_at": "2026-11-02",
        "evidence_url": "https://github.com/qtorb/rosmarops-lab/actions/runs/1", "by": "rosmarops"}


def v3(r):
    """The fixture result as schema v3, with an own test on M6 and a review address."""
    r = copy.deepcopy(r)
    r["schema_version"] = 3
    next(c for c in r["criteria"] if c["id"] == "M6")["test"] = dict(TEST)
    r["reviewed_by"], r["reviewed_at"], r["review_url"] = "second session", "2026-11-03", "https://example.com/review"
    return r


def validator(n):
    from jsonschema import Draft202012Validator
    return Draft202012Validator(load(minimum.SCHEMAS[n]))


class Schema(unittest.TestCase):
    def test_v3_is_v2_plus_test_and_review_url(self):
        two, three = load(minimum.SCHEMAS[2]), load(minimum.SCHEMAS[3])
        self.assertEqual(three["$id"], "https://rosmarops.com/observatory/minimum/minim-result.v3.schema.json")
        self.assertEqual(three["properties"]["schema_version"], {"const": 3})
        crit = three["properties"]["criteria"]["items"]["properties"]
        self.assertEqual(set(crit["test"]["required"]), {"procedure_url", "run_at", "evidence_url", "by"})
        self.assertIn("review_url", three["properties"])
        # apart from those, the same as v2
        for k in ("required", "$defs"):
            self.assertEqual(two[k], three[k])
        self.assertEqual(set(three["properties"]) - set(two["properties"]), {"review_url"})

    def test_v3_with_a_test_is_valid(self):
        try:
            r = v3(load(PASS))
            self.assertEqual(list(validator(3).iter_errors(r)), [])
        except ImportError:
            self.skipTest("jsonschema is installed only in the CI")
        self.assertEqual(minimum.problems(r, PASS), [])

    def test_v2_stays_valid_and_has_no_test(self):
        try:
            v = {2: validator(2), 3: validator(3)}
        except ImportError:
            self.skipTest("jsonschema is installed only in the CI")
        for f in minimum.files():
            r = load(f)
            # Paperclip's 30-11 result goes to v3 on 5-12 (GTM-276), with its own tests; the other results stay v2
            self.assertIn(r["schema_version"], v, f)
            self.assertEqual(list(v[r["schema_version"]].iter_errors(r)), [], f)
            if r["schema_version"] == 2:
                self.assertFalse(any("test" in c for c in r["criteria"]), f)  # a v2 result never has a test
            self.assertEqual(minimum.problems(r, f), [], f)
        with_test = copy.deepcopy(load(PASS))
        with_test["criteria"][5]["test"] = dict(TEST)
        self.assertTrue(list(v[2].iter_errors(with_test)))  # a test needs v3
        bad = copy.deepcopy(v3(load(PASS)))
        bad["criteria"][5]["test"].pop("by")
        self.assertTrue(list(validator(3).iter_errors(bad)))

    def test_unknown_schema_version(self):
        r = copy.deepcopy(load(PASS))
        r["schema_version"] = 4
        self.assertTrue(any("schema_version" in p for p in minimum.problems(r, PASS)))
        with self.assertRaises(ValueError):
            minimum.schema_for(r)


class Built(unittest.TestCase):
    """The fixture, with example-orchestrator as v3, built on given days."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.data = cls.tmp / "minimum"
        shutil.copytree(FIX, cls.data)
        (cls.data / "example-orchestrator" / "2026-11-01.json").write_text(json.dumps(v3(load(PASS)), ensure_ascii=False, indent=2), encoding="utf-8")
        cls.out = {}
        for day in ("2027-01-30", "2027-01-31"):  # its expires_at, and the day after
            out = cls.tmp / day
            p = run_build(out, cls.data, day)
            assert p.returncode == 0, p.stderr
            cls.out[day] = out

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def page(self, day, lang, rid=""):
        return (self.out[day] / CRIT[lang] / rid / "index.html").read_text(encoding="utf-8")

    def test_own_test_next_to_its_source(self):
        want = {"es": "Prueba propia · 2 de noviembre de 2026", "en": "Own test · 2 November 2026", "ca": "Prova pròpia · 2 de novembre de 2026"}
        for lang in LANGS:
            s = self.page("2027-01-30", lang, "example-orchestrator")
            self.assertIn(f'<a href="{TEST["evidence_url"]}" rel="noopener">{html.escape(want[lang], quote=True)}</a>', s)
            # GTM-276: then « · » and how it was tested, linked to the procedure
            self.assertIn(f'{html.escape(want[lang], quote=True)}</a> · <a href="{TEST["procedure_url"]}" rel="noopener">'
                          f'{html.escape(cat(lang)["minimum.test.how"], quote=True)}</a>', s)
            row = next(r for r in re.findall(r"<tr>.*?</tr>", s, re.S) if "M6 · " in r)
            self.assertIn(TEST["evidence_url"], row)
            self.assertEqual(s.count(TEST["evidence_url"]), 1)  # only on M6

    def test_current_on_its_expiry_day(self):
        for lang in LANGS:
            c = cat(lang)
            s = self.page("2027-01-30", lang, "example-orchestrator")
            self.assertIn(c["minimum.x.pass"], text(s))
            self.assertNotIn(c["minimum.expired"].split("{date}")[0], text(s))

    def test_expired_the_day_after(self):
        dates = {"en": "30 January 2027", "es": "30 de enero de 2027", "ca": "30 de gener de 2027"}
        for lang in LANGS:
            c = cat(lang)
            line = c["minimum.expired"].replace("{date}", dates[lang])
            page = text(self.page("2027-01-31", lang, "example-orchestrator"))
            self.assertIn(line, page)
            self.assertNotIn(c["minimum.x.pass"], page)
            self.assertNotIn(c["minimum.x.count"].replace("{n}", "7").replace("{t}", "7"), page)
            crit = self.page("2027-01-31", lang)
            # GTM-311: from 8-1-2027 the index replaces the «Results» section; the expired row goes last in it
            results = text(crit.split('id="index-h"')[1].split("</section>")[0])
            self.assertIn(line, results)
            self.assertNotIn(c["minimum.r.count"].replace("{n}", "7").replace("{t}", "7"), results)
        # the published JSON is never deleted
        d = self.out["2027-01-31"] / "observatory" / "minimum" / "example-orchestrator"
        self.assertTrue((d / "2026-11-01.json").exists())
        self.assertTrue((d / "latest.json").exists())

    def test_both_schemas_published(self):
        d = self.out["2027-01-30"] / "observatory" / "minimum"
        for n, f in minimum.SCHEMAS.items():
            self.assertEqual((d / f.name).read_bytes(), f.read_bytes())


class Texts(unittest.TestCase):
    def test_p1_and_appeal_on_the_page(self):
        for lang in LANGS:
            c = cat(lang)
            s = (ROOT / "site" / CRIT[lang] / "index.html").read_text(encoding="utf-8")
            vendor = s.split('id="vendor-h"')[1].split("</section>")[0]
            esc = lambda x: html.escape(x, quote=True)
            self.assertIn(f'<li>{esc(c["minimum.f.1"])} {esc(c["minimum.p1"])}</li>', vendor)  # at the end of the 14 days
            self.assertIn(f'<li>{esc(c["minimum.appeal"])}</li>', vendor)
            self.assertLess(vendor.index(esc(c["minimum.f.3"])), vendor.index(esc(c["minimum.appeal"])))

    def test_literal(self):
        want = {
            "es": ("Si el fabricante confirma o corrige el resultado en público antes, puede publicarse antes de los 14 días, nunca antes de su respuesta.",
                   "Caducó el {date}: se está volviendo a medir.", "Prueba propia · {fecha}"),
            "en": ("If the vendor confirms or corrects the result in public first, it can be published before the 14 days, never before the reply.",
                   "Expired on {date}: being measured again.", "Own test · {fecha}"),
            "ca": ("Si el fabricant confirma o corregeix el resultat en públic abans, es pot publicar abans dels 14 dies, mai abans de la seva resposta.",
                   "Va caducar el {date}: s'està tornant a mesurar.", "Prova pròpia · {fecha}"),
        }
        for lang, (p1, exp, own) in want.items():
            c = cat(lang)
            self.assertEqual((c["minimum.p1"], c["minimum.expired"], c["minimum.test.own"]), (p1, exp, own))
            self.assertEqual(c["minimum.test.how"], {"es": "Cómo se probó", "en": "How it was tested", "ca": "Com es va provar"}[lang])
            self.assertIn("github.com/qtorb/rosmarops-web", c["minimum.appeal"])


class DailyBuild(unittest.TestCase):
    """The scheduled build commits and asks for a deploy; only deploy.yml deploys, in «production» (Albert approves).
    Read as text: the CI installs only jsonschema."""

    def setUp(self):
        wf = ROOT / ".github" / "workflows"
        self.daily = (wf / "daily-build.yml").read_text(encoding="utf-8")
        self.deploy = (wf / "deploy.yml").read_text(encoding="utf-8")

    def test_every_day_at_0530_utc(self):
        self.assertRegex(self.daily, r'(?m)^  schedule:\n    - cron: "30 5 \* \* \*"')

    def test_it_never_deploys_itself(self):
        self.assertNotRegex(self.daily, r"(?m)^\s+environment:")
        self.assertNotIn("secrets.", self.daily)  # no deploy credentials
        for word in ("sftp", "sshpass", "SFTP_", "ftp"):
            self.assertNotIn(word, self.daily)
        self.assertRegex(self.daily, r"(?m)^permissions:\n  contents: write.*\n  actions: write.*\n\n")
        self.assertIn("gh workflow run deploy.yml --ref main", self.daily)
        self.assertIn("python3 observatory/site_check.py --stage", self.daily)

    def test_deploy_waits_for_approval_whatever_starts_it(self):
        self.assertRegex(self.deploy, r"(?m)^  workflow_dispatch:")
        jobs = self.deploy.split("\njobs:\n", 1)[1]
        names = re.findall(r"(?m)^  ([a-z_-]+):$", jobs)
        envs = re.findall(r"(?m)^    environment: (\S+)$", jobs)
        self.assertEqual(envs, ["production"] * len(names))

    def test_only_when_something_changed(self):
        for name in ("Commit to main", "Ask for a deploy"):
            self.assertRegex(self.daily, r"- name: " + re.escape(name) + r"[^\n]*\n\s+if: steps\.build\.outputs\.changed == 'yes'\n")


if __name__ == "__main__":
    unittest.main()
