"""GTM-311 (signed by Albert when passing block 564; vigil docs/briefs/GTM-311.md): the index of the Control Baseline
on the three criterion pages, from the date of its edition (observatory/data/minimum-index.json) on.

    python3 -m unittest observatory/tests/test_minimum_index.py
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
from test_minimum import CRIT, cat, run_build  # noqa: E402

LANGS = ("en", "es", "ca")
DATA = ROOT / "observatory" / "data" / "minimum"
FAMILIES = {"en": "observatory/control-baseline/orchestrators-and-automation/",
            "es": "es/observatorio/minimo-de-control/orquestadores-y-automatizacion/",
            "ca": "ca/observatori/minim-de-control/orquestradors-i-automatitzacio/"}


def result(rid, name, res, runs_on="vendor_cloud", expires="2027-03-01"):
    """A made-up result with the fields the index reads; res is seven results, M1 to M7."""
    crit = [{"id": f"M{i + 1}", "result": x} for i, x in enumerate(res)]
    applicable = [c for c in crit if c["result"] != "not_applicable"]
    met = sum(1 for c in applicable if c["result"] == "yes")
    return {"candidate": {"id": rid, "name": name}, "criteria": crit, "met": met, "total": len(applicable),
            "passes": met == len(applicable), "applies": {"runs_on": {"value": runs_on}}, "tested_plan": "Pro",
            "measured_at": "2026-12-01", "expires_at": expires}


Y, N, U, NA = "yes", "no", "unknown", "not_applicable"
PASS = result("zeta", "Zeta", [Y, NA, NA, Y, Y, Y, Y])
LOW = result("alpha", "alpha", [Y, NA, NA, U, U, N, Y])
SELF = result("beta", "Beta", [N, N, N, Y, Y, Y, Y], runs_on="user_machine")
OLD = result("aardvark", "Aardvark", [Y, NA, NA, Y, Y, Y, Y], expires="2026-12-31")


def index(**kw):
    idx = build.min_index_load()
    return dict(idx, **kw)


class Unit(unittest.TestCase):
    def setUp(self):
        self.day = build.BUILD_DAY
        build.BUILD_DAY = "2027-01-08"

    def tearDown(self):
        build.BUILD_DAY = self.day

    def test_order_and_count(self):
        """§2.3 and §2.4: those that meet it first, then by name (case ignored); an expired result neither counts nor
        stays in its place: it goes last."""
        latest = [LOW, OLD, SELF, PASS]
        self.assertEqual([r["candidate"]["id"] for r in build.min_index_order(latest)], ["zeta", "alpha", "beta", "aardvark"])
        self.assertEqual(build.min_index_count(latest), (1, 3))

    def test_one_and_many(self):
        """§3.1: .one with n = 1, .many with 0 and 2."""
        t = build.T(cat("en"))
        idx = index()
        for latest, n, key in (([LOW, SELF], 0, "many"), ([PASS, LOW], 1, "one"), ([PASS, dict(PASS, candidate={"id": "z2", "name": "Z2"})], 2, "many")):
            s = build.min_index_section("en", t, latest, idx)
            self.assertIn(f'<span class="mindex-fig"><b>{n}</b> of {len(latest)}</span>', s)
            self.assertIn(html.escape(cat("en")["minimum.index.h2." + key], quote=True), s)
            other = "one" if key == "many" else "many"
            self.assertNotIn(html.escape(cat("en")["minimum.index.h2." + other], quote=True), s)

    def test_expired_row(self):
        t = build.T(cat("en"))
        s = build.min_index_section("en", t, [PASS, OLD], index())
        rows = re.findall(r"<li[ >].*?</li>", s.split('<ul class="mindex-list">')[1])
        self.assertIn("Aardvark", rows[-1])
        self.assertIn(html.escape(cat("en")["minimum.expired"].split("{")[0], quote=True), rows[-1])
        self.assertNotIn("mindex-strip", rows[-1])
        self.assertNotIn("mindex-count", rows[-1])

    def test_seven_cells_with_labels(self):
        """§4.1: every row has seven cells, M1 to M7, with the class and aria-label of its result."""
        t = build.T(cat("es"))
        row = build.min_index_row("es", t, SELF)
        cells = re.findall(r'<span class="(c-[a-z]+)" role="img" aria-label="([^"]+)">', row)
        self.assertEqual(len(cells), 7)
        self.assertEqual([c[1].split(":")[0] for c in cells], minimum.IDS)
        self.assertEqual(cells[0], ("c-no", "M1: " + cat("es")["minimum.res.no"]))
        self.assertEqual(cells[3], ("c-yes", "M4: " + cat("es")["minimum.res.yes"]))
        row = build.min_index_row("es", t, LOW)
        self.assertIn('<span class="c-na" role="img" aria-label="M2: ' + cat("es")["minimum.res.na"] + '">\u2013</span>', row)
        self.assertIn('<span class="c-unknown" role="img" aria-label="M4: ' + cat("es")["minimum.res.unknown"] + '">?</span>', row)

    def test_use_without_plan(self):
        t = build.T(cat("en"))
        self.assertIn(html.escape(cat("en")["minimum.use.cloud.noplan"], quote=True) + "</span>", build.min_index_row("en", t, LOW))
        self.assertNotIn("Pro", build.min_index_row("en", t, LOW))
        self.assertIn(cat("en")["minimum.use.self"] + "</span>", build.min_index_row("en", t, SELF))

    def test_names_need_every_product(self):
        """§2.1: each {id} becomes its count; one without a published result in force and the sentence is not shown."""
        t = build.T(cat("en"))
        self.assertEqual(build.min_index_names(t, "A: {zeta}; B: {alpha}.", [PASS, LOW]), "A: 5 of 5; B: 2 of 5.")
        self.assertEqual(build.min_index_names(t, "A: {zeta}; C: {gamma}.", [PASS, LOW]), "")
        self.assertEqual(build.min_index_names(t, "A: {aardvark}.", [PASS, OLD]), "")
        s = build.min_index_section("en", t, [PASS], index())
        self.assertNotIn("mindex-names", s)

    def test_safeguard(self):
        """§2.5: with another count, no «What has changed» box and one line in the build output."""
        t = build.T(cat("en"))
        good = build.min_index_section("en", t, [PASS, LOW], index(expects={"met": 1, "total": 2}))
        self.assertIn(cat("en")["minimum.index.changes.h3"], good)
        self.assertIn(html.escape(index()["en"]["next"], quote=True), good)
        bad = build.min_index_section("en", t, [PASS, LOW], index(expects={"met": 1, "total": 12}))
        self.assertNotIn(cat("en")["minimum.index.changes.h3"], bad)
        self.assertNotIn(html.escape(index()["en"]["next"], quote=True), bad)

    def test_conflict_link_once(self):
        for lang in LANGS:
            s = build.min_index_conflict(build.T(cat(lang)))
            self.assertEqual(s.count('<a href="#who">'), 1)
            self.assertIn(f'<a href="#who">{html.escape(cat(lang)["minimum.w.h2"], quote=True)}</a>', s)
        with self.assertRaises(SystemExit):
            build.min_index_conflict(build.T(dict(cat("en"), **{"minimum.index.conflict": "No link here."})))

    def test_data_file(self):
        idx = build.min_index_load()
        self.assertEqual((idx["edition"], idx["date"], idx["expects"]), (1, "2027-01-08", {"met": 1, "total": 12}))
        for lang in LANGS:
            self.assertEqual(len(idx[lang]["changes"]), 4)


def run_build_index(out, today, index_file=None):
    import subprocess
    cmd = [sys.executable, str(ROOT / "observatory" / "build.py"), "--out", str(out), "--minimum", str(DATA), "--today", today]
    if index_file:
        cmd += ["--minimum-index", str(index_file)]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


class Built(unittest.TestCase):
    """The real data built on the day of the edition, with the edition as it is and with its date moved far away."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.on, cls.off, cls.before = cls.tmp / "on", cls.tmp / "off", cls.tmp / "07"
        later = cls.tmp / "later.json"
        idx = json.loads(build.MIN_INDEX_FILE.read_text(encoding="utf-8"))
        later.write_text(json.dumps(dict(idx, date="2099-01-01")), encoding="utf-8")
        p = run_build_index(cls.on, "2027-01-08")
        assert p.returncode == 0, p.stderr
        cls.on_err = p.stderr
        p = run_build_index(cls.off, "2027-01-08", later)
        assert p.returncode == 0, p.stderr
        cls.off_err = p.stderr
        p = run_build_index(cls.before, "2027-01-07")
        assert p.returncode == 0, p.stderr
        cls.before_err = p.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def read(self, out, rel):
        return (out / rel.strip("/") / "index.html").read_text(encoding="utf-8")

    def test_before_the_date(self):
        """§5.1: before the date the criterion pages have their «Results» section and nothing of the index."""
        self.assertNotIn("minimum index", self.before_err + self.off_err)
        for out in (self.before, self.off):
            for lang in LANGS:
                s = self.read(out, CRIT[lang])
                self.assertIn('<section id="results"', s)
                self.assertNotIn('id="index"', s)
                self.assertNotIn("mindex", s)
                self.assertIn('<div class="layout">', s)
                self.assertIn(f'<p class="lead">{html.escape(cat(lang)["minimum.lead"], quote=True)}</p>\n</section>', s)

    def test_on_the_date(self):
        """§5.2 and §2.2: #index after the first section, then the lead on its own; no #results; the toc and the
        meta description change."""
        for lang in LANGS:
            s = self.read(self.on, CRIT[lang])
            self.assertNotIn('id="results"', s)
            self.assertIn('<div class="layout mindex-page">', s)
            self.assertRegex(s, r'<p class="pagemeta">[^<]*</p>\n</section>\n<section id="index" class="mindex"')
            lead = f'<p class="lead">{html.escape(cat(lang)["minimum.lead"], quote=True)}</p>'
            self.assertRegex(s, r'</section>\n<section>\n' + re.escape(lead) + r'\n</section>')
            self.assertLess(s.index('id="index"'), s.index(lead))
            toc = re.search(r'<nav class="toc".*?</nav>', s).group(0)
            self.assertTrue(re.search(r'<p>[^<]*</p><a href="#index">', toc))
            self.assertNotIn("#results", toc)
            desc = re.search(r'<meta name="description" content="([^"]*)"', s).group(1)
            self.assertRegex(html.unescape(desc), r"^\d+ ")
            self.assertIn(".mindex-fig{", s)
            # what followed the results table stays, in a section without a heading
            self.assertRegex(s, r'<section>\n<p class="note">[^\n]*</p>\n<p class="note" data-gh-line>')

    def test_order_on_the_page(self):
        s = self.read(self.on, CRIT["en"])
        names = re.findall(r'<span class="mindex-name"><a href="[^"]+">([^<]+)</a>( <span class="mindex-pill">)?', s)
        passing = [html.unescape(n) for n, p in names if p]
        rest = [html.unescape(n) for n, p in names if not p]
        self.assertEqual([html.unescape(n) for n, _ in names], passing + rest)
        self.assertEqual(rest, sorted(rest, key=str.lower))
        self.assertIn("OpenBot", rest)

    def test_only_the_criterion_pages_change(self):
        """§5.8: with and without the index, every other page (families, results, the rest of the site) is the same.
        llms-full.txt is made from the text of the pages, so it carries the criterion page's new text too."""
        crit = {(self.on / c).resolve() for c in CRIT.values()} | {self.on.resolve() / "llms-full.txt"}
        changed = []
        for f in sorted(self.on.rglob("*")):
            if f.is_file():
                g = self.off / f.relative_to(self.on)
                if not g.exists() or g.read_bytes() != f.read_bytes():
                    changed.append(f.parent.resolve() if f.name == "index.html" else f)
        self.assertEqual(set(changed), crit)


if __name__ == "__main__":
    unittest.main()
