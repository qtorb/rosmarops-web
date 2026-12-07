"""GTM-238 (block 235): llms.txt, llms-full.txt, structured data, dates and the width of the result tables.
Specification: vigil docs/research/2026-11-28-geo-arreglos-web.md §1 to §6. The two closed lists of the visit counter
(§5) are tested in wp/tests/test_visits.py.

    python3 -m unittest observatory/tests/test_geo.py
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import academy  # noqa: E402
import build  # noqa: E402
import llms_full  # noqa: E402
import map_page  # noqa: E402
import minimum  # noqa: E402

SITE = ROOT / "site"
FIX = ROOT / "observatory" / "tests" / "fixture" / "minimum"
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
CRIT = {"en": "observatory/control-baseline/", "es": "es/observatorio/minimo-de-control/", "ca": "ca/observatori/minim-de-control/"}
NEW_LINES = """- [Control Baseline](https://rosmarops.com/observatory/control-baseline/): seven yes-or-no questions about what AI agent products do out of the box, answered from official documentation, public code or a test; each vendor is told 14 days before publication; data under CC BY 4.0
- [Orchestrators and automation](https://rosmarops.com/observatory/control-baseline/orchestrators-and-automation/): the Control Baseline family for products that launch AI agents for you
- [Agents on the vendor's computer](https://rosmarops.com/observatory/control-baseline/agents-on-the-vendors-computer/): the Control Baseline family for AI agents that run on a machine the vendor provides
- [RosmarOps Academy](https://rosmarops.com/academy/): short lessons and videos on what an AI agent can do on your computer without asking you
- [Full text](https://rosmarops.com/llms-full.txt): the main pages of rosmarops.com in one file"""
HEADER = """# RosmarOps: full text

> The main pages of rosmarops.com in one file, in English. Each section gives its source address and, when the page has one, its date."""


def lds(html_s):
    out = []
    for m in LD.findall(html_s):
        d = json.loads(m.replace("<\\/", "</"))
        out += d.get("@graph", [d]) if isinstance(d, dict) else d
    return out


def of_type(html_s, t):
    return [x for x in lds(html_s) if x.get("@type") == t]


def read(rel, site=SITE):
    return (Path(site) / rel).read_text(encoding="utf-8")


def run_build(out, today, minimum_dir=FIX):
    cmd = [sys.executable, str(ROOT / "observatory" / "build.py"), "--out", str(out), "--minimum", str(minimum_dir), "--today", today]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


class Llms(unittest.TestCase):
    """§1."""

    def test_served_without_markers(self):
        s = read("llms.txt")
        self.assertNotIn("<!--", s)
        self.assertIn("<!-- agents:scored", build.LLMS_SOURCE.read_text(encoding="utf-8"))  # the source keeps them
        self.assertEqual(build.llms_served(build.LLMS_SOURCE.read_text(encoding="utf-8")), s)

    def test_without_the_0_3_and_0_4_lines(self):
        s = read("llms.txt")
        self.assertNotIn("[RosmarOps 0.3.0](", s)
        self.assertNotIn("[RosmarOps 0.4.0](", s)

    def test_five_new_lines_at_the_end(self):
        self.assertTrue(read("llms.txt").rstrip("\n").endswith(NEW_LINES))


class LlmsFull(unittest.TestCase):
    """§2, on the committed site (today no result is published) and on a test build where the fixture's results are."""

    def test_header_and_order(self):
        s = read("llms-full.txt")
        self.assertTrue(s.startswith(HEADER + "\n"))
        sources = re.findall(r"^Source: https://rosmarops\.com(\S+)$", s, re.M)
        import datetime
        today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        published = minimum.published(minimum.load(), today)
        want = [p for p in llms_full.paths(published) if (SITE / p.strip("/") / "index.html").exists() or p == "/"]
        self.assertEqual(sources, want)
        self.assertEqual(sources[:5], ["/", "/methodology/", "/faq/", map_page.MAP_PATH["en"], "/observatory/control-baseline/"])
        self.assertEqual(sources[-9:], ["/mcp-servers/", "/claude-code-subagents/", "/agent-orchestrators/", "/academy/",
                                        "/course/the-inspector/", "/course/the-chain/", "/course/what-can-be-known/",
                                        "/course/how-its-measured/", "/course/why-trust-it/"])  # GTM-274: lessons 3 to 5

    def test_each_section(self):
        s = read("llms-full.txt")
        sections = re.split(r"^## ", s, flags=re.M)[1:]
        for sec in sections:
            head, _, body = sec.partition("\n\n")
            lines = head.split("\n")
            self.assertTrue(lines[1].startswith("Source: https://rosmarops.com/"), lines)
            if len(lines) > 2:
                self.assertRegex(lines[2], r"^Updated: \d{4}-\d{2}-\d{2}$")
            self.assertTrue(body.strip(), lines[0])
            for bad in ("<script", "<nav", "<footer", "function(", "@@"):
                self.assertNotIn(bad, body, lines[0])
        # the h1 of each page is its section title
        self.assertIn("## " + read("academy/index.html").split("<h1>")[1].split("</h1>")[0] + "\n", s)
        # the map shows its date and has it
        self.assertIn("Updated: " + map_page.load()[0]["generated_at"][:10], s)

    def test_side_by_side_elements_are_lines_of_their_own(self):
        """§8: buttons and links of the same row, with no text between them, are not glued together; words inside a
        sentence stay on their line, and so do the cells of a table row."""
        h1, text = llms_full.page_text('<main><h1>T</h1><p><a href="/m">Mac (preview)</a> <a href="/l">Linux</a></p>'
                                       '<p>Read <a href="/x">the method</a> first.</p>'
                                       '<table><tr><th>No.</th><td>What it does</td></tr></table>'
                                       '<ul><li><h3>Only reads</h3><p>It changes nothing.</p></li></ul></main>')
        self.assertEqual(text.split("\n"), ["Mac (preview)", "Linux", "Read the method first.", "No.", "What it does",
                                            "#### Only reads", "It changes nothing."])
        s = read("llms-full.txt")
        self.assertIn("\nMac (preview)\nLinux\n", s)
        self.assertNotIn("Mac (preview)Linux", s)
        self.assertNotRegex(s, r"(?m)^-$")

    def test_published_results_only(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            early, late = tmp / "early", tmp / "late"
            for out, day in ((early, "2026-11-15"), (late, "2026-12-01")):
                self.assertEqual(run_build(out, day).returncode, 0)
            e, l_ = read("llms-full.txt", early), read("llms-full.txt", late)
            self.assertNotIn("example-builder-cloud", e)  # publish_after 2026-11-16
            self.assertIn("Source: https://rosmarops.com/observatory/control-baseline/example-builder-cloud/", l_)
            self.assertIn("Source: https://rosmarops.com/observatory/control-baseline/example-orchestrator/", l_)
        finally:
            shutil.rmtree(tmp)

    def test_in_indexnow_and_deployed(self):
        deploy = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
        self.assertIn("put site/llms-full.txt llms-full.txt", deploy)
        self.assertIn("echo https://rosmarops.com/llms-full.txt;", deploy)


class Structured(unittest.TestCase):
    """§3 and §4, one test per new type, on a test build dated 2026-12-01 with the fixture's results published."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.out = cls.tmp / "out"
        p = run_build(cls.out, "2026-12-01")
        assert p.returncode == 0, p.stderr

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_map_dataset(self):
        ep = map_page.load()[0]
        for lang, path in map_page.MAP_PATH.items():
            s = read(path.strip("/") + "/index.html", self.out)
            (d,) = of_type(s, "Dataset")
            T = map_page.load()[2]["texts"][lang]
            self.assertEqual(d["name"], T["b1.h1"])
            self.assertEqual(d["description"], T["description"])
            self.assertEqual(d["url"], "https://rosmarops.com" + path)
            self.assertEqual(d["creator"]["@id"], "https://rosmarops.com/#org")
            self.assertEqual(d["license"], build.CC_BY)  # the Observatory index already declares it for this data
            self.assertEqual(d["distribution"], [{"@type": "DataDownload", "encodingFormat": "application/json",
                                                  "contentUrl": "https://rosmarops.com/observatory/data.json"}])
            # §4: the date the page shows
            self.assertEqual(d["dateModified"], ep["generated_at"][:10])
            self.assertIn(f'<meta property="article:modified_time" content="{ep["generated_at"][:10]}">', s)
            self.assertIn(map_page.fmt_date(ep["generated_at"], lang), s)

    def test_criterion_dataset(self):
        for lang, p in CRIT.items():
            s = read(p + "index.html", self.out)
            (d,) = of_type(s, "Dataset")
            self.assertEqual(d["license"], "https://creativecommons.org/licenses/by/4.0/")
            self.assertEqual(d["url"], "https://rosmarops.com/" + p)
            self.assertEqual([x["contentUrl"] for x in d["distribution"]],
                             ["https://rosmarops.com/observatory/minimum/example-builder-cloud/latest.json",
                              "https://rosmarops.com/observatory/minimum/example-orchestrator/latest.json"])
            # §4: «last measured: 1 November 2026»
            self.assertEqual(d["dateModified"], "2026-11-01")
            self.assertIn('<meta property="article:modified_time" content="2026-11-01">', s)
            self.assertIn(d["name"], s.split("<h1")[1].split("</h1>")[0])

    def test_criterion_dataset_before_any_result(self):
        import datetime
        if minimum.published(minimum.load(), datetime.datetime.now(datetime.timezone.utc).date().isoformat()):
            # GTM-280: from the day the first results are out, the Dataset has its distribution and its date
            # (test_criterion_dataset, on a test build, checks that).
            self.skipTest("results are published from their publish_after on")
        for lang, p in CRIT.items():
            s = read(p + "index.html")  # the committed site: nothing published yet
            (d,) = of_type(s, "Dataset")
            self.assertNotIn("distribution", d)
            self.assertNotIn("dateModified", d)
            self.assertNotIn("article:modified_time", s)

    def test_family_dataset(self):
        fams = minimum.families()
        for f in fams:
            for lang in ("en", "es", "ca"):
                s = read(f["path"][lang].strip("/") + "/index.html", self.out)
                (d,) = of_type(s, "Dataset")
                self.assertEqual(d["name"], f[lang]["h1"])
                self.assertEqual(d["description"], f[lang]["lead"])
                self.assertEqual(d["license"], build.CC_BY)
                urls = [x["contentUrl"] for x in d.get("distribution", [])]
                for u in urls:
                    rid = u.split("/minimum/")[1].split("/")[0]
                    self.assertTrue(minimum.family_of(json.loads((FIX / rid / "2026-11-01.json").read_text(encoding="utf-8")), [f]))
        orch = read(fams[0]["path"]["en"].strip("/") + "/index.html", self.out)
        self.assertEqual(len(of_type(orch, "Dataset")[0]["distribution"]), 2)
        hosted = read(fams[1]["path"]["en"].strip("/") + "/index.html", self.out)
        self.assertNotIn("distribution", of_type(hosted, "Dataset")[0])

    def test_result_dataset(self):
        for lang, p in CRIT.items():
            s = read(p + "example-builder-cloud/index.html", self.out)
            (d,) = of_type(s, "Dataset")
            self.assertEqual(d["name"], s.split("<h1>")[1].split("</h1>")[0])
            self.assertEqual(d["license"], build.CC_BY)
            self.assertEqual(d["dateModified"], "2026-11-01")
            self.assertEqual(d["about"], {"@type": "SoftwareApplication", "name": "Example Builder"})
            self.assertEqual([x["contentUrl"] for x in d["distribution"]],
                             ["https://rosmarops.com/observatory/minimum/example-builder-cloud/2026-11-01.json"])

    def test_no_dataset_for_an_unpublished_result(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            self.assertEqual(run_build(tmp / "o", "2026-11-15").returncode, 0)
            s = read(CRIT["en"] + "index.html", tmp / "o")
            urls = [x["contentUrl"] for x in of_type(s, "Dataset")[0].get("distribution", [])]
            self.assertNotIn("https://rosmarops.com/observatory/minimum/example-builder-cloud/latest.json", urls)
            self.assertFalse((tmp / "o" / CRIT["en"] / "example-builder-cloud").exists())
        finally:
            shutil.rmtree(tmp)


class Course(unittest.TestCase):
    def test_academy_course(self):
        data = academy.load()
        import course_pages
        lessons = course_pages.load_all()
        for lang in ("en", "es", "ca"):
            s = read(data["path"][lang].strip("/") + "/index.html")
            (c,) = of_type(s, "Course")
            self.assertEqual(c["name"], data[lang]["course.title"])
            self.assertEqual(c["description"], data[lang]["lead"])
            self.assertEqual(c["provider"]["@id"], "https://rosmarops.com/#org")
            self.assertEqual(c["inLanguage"], lang)
            self.assertIs(c["isAccessibleForFree"], True)
            self.assertEqual(c["hasPart"], [{"@type": "LearningResource", "name": lessons[n][lang]["title"],
                                             "url": "https://rosmarops.com" + lessons[n]["path"][lang]} for n in course_pages.LESSONS])


class Home(unittest.TestCase):
    def test_software_version_and_same_as(self):
        version = map_page.load()[0]["rosmarops_version"].lstrip("v")
        for rel in llms_full.HOMES:
            (app,) = of_type(read(rel), "SoftwareApplication")
            self.assertEqual(app["softwareVersion"], version)
            for u in ("https://github.com/qtorb/rosmarops", "https://apps.microsoft.com/detail/9P5WDLVWLN8R",
                      "https://github.com/qtorb/homebrew-rosmarops"):
                self.assertIn(u, app["sameAs"])
            self.assertFalse(any("youtube.com" in u for u in app["sameAs"]))  # not in the web's data: left out

    def test_youtube_channel_in_the_organization(self):
        """Block 237: the channel goes in the Organization's sameAs, next to what was there."""
        for rel in llms_full.HOMES:
            (org,) = of_type(read(rel), "Organization")
            self.assertEqual(org["sameAs"], ["https://github.com/qtorb/rosmarops", "https://x.com/RosmarOps",
                                             "https://www.youtube.com/@RosmarOps"])

    def test_fix_homes_is_idempotent(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for rel in llms_full.HOMES:
                (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(SITE / rel, tmp / rel)
            llms_full.fix_homes(tmp, "9.9.9")
            once = [read(r, tmp) for r in llms_full.HOMES]
            llms_full.fix_homes(tmp, "9.9.9")
            self.assertEqual(once, [read(r, tmp) for r in llms_full.HOMES])
            self.assertEqual(of_type(once[0], "SoftwareApplication")[0]["softwareVersion"], "9.9.9")
        finally:
            shutil.rmtree(tmp)


class ResultTable(unittest.TestCase):
    """§6, like GTM-224's test of the criterion page: 21, 15, 20 and 44 % from 700 px (§8) (the colgroup, which the CSS
    hides below 700 px)."""

    def test_widths(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            self.assertEqual(run_build(tmp / "o", "2026-12-01").returncode, 0)
            for lang, p in CRIT.items():
                s = read(p + "example-builder-cloud/index.html", tmp / "o")
                crit = s.split('id="criteria-h"')[1].split("</section>")[0]
                self.assertIn('<colgroup><col style="width:21%"><col style="width:15%"><col style="width:20%"><col style="width:44%"></colgroup>', crit)
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()


class SitemapHomesAndAbout(unittest.TestCase):
    """GTM-242 (second block, from the GTM-241 reading, vigil #871): the English home and the three About pages are
    static pages, so they are in sitemap-pages.xml, each once, with the alternates of its group, like the CA home. The
    Spanish home stays in the Spanish WordPress sitemap, as before."""
    B = "https://rosmarops.com"
    GROUPS = {"home": {"en": "/", "es": "/es/", "ca": "/ca/"},
              "about": {"en": "/blog/about/", "es": "/es/blog/que-es-rosmarops/", "ca": "/ca/blog/que-es-rosmarops/"}}
    WANT = [("home", "en"), ("home", "ca"), ("about", "en"), ("about", "es"), ("about", "ca")]

    def test_in_sitemap_pages_once_with_alternates(self):
        sm = (SITE / "sitemap-pages.xml").read_text(encoding="utf-8")
        for g, lang in self.WANT:
            group = self.GROUPS[g]
            loc = f"<loc>{self.B}{group[lang]}</loc>"
            self.assertEqual(sm.count(loc), 1, (g, lang))
            row = next(l for l in sm.split("\n") if loc in l)
            for l, p in group.items():
                self.assertIn(f'<xhtml:link rel="alternate" hreflang="{l}" href="{self.B}{p}"/>', row, (g, lang, l))
        self.assertNotIn(f"<loc>{self.B}/es/</loc>", sm)

    def test_the_pages_say_the_same_canonical_and_alternates(self):
        pages = {("home", "en"): SITE / "index.html", ("home", "ca"): SITE / "ca/index.html",
                 ("about", "en"): SITE / "_static/about-en.html", ("about", "es"): SITE / "_static/about-es.html",
                 ("about", "ca"): SITE / "_static/about-ca.html"}
        for (g, lang), f in pages.items():
            s = f.read_text(encoding="utf-8")
            self.assertIn(f'<link rel="canonical" href="{self.B}{self.GROUPS[g][lang]}">', s, (g, lang))
            self.assertNotIn("noindex", s, (g, lang))
            for l, p in self.GROUPS[g].items():
                self.assertIn(f'<link rel="alternate" hreflang="{l}" href="{self.B}{p}">', s, (g, lang, l))
