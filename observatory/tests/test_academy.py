"""GTM-230: RosmarOps Academy (observatory/academy.py), its page and its place in the menu, behind one switch.

Run from the repository root:  python3 -m unittest observatory/tests/test_academy.py
(The 390 px layout test needs node and playwright; it is skipped without them.)
"""

import copy
import json
import os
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
import course_pages  # noqa: E402
import sandbox_section  # noqa: E402
import videos_pages  # noqa: E402

SITE = ROOT / "site"
LANGS = ("en", "es", "ca")
DATA = academy.load()
# Both states of the switch, whatever the repository says; the committed site is checked against DATA (class Committed).
OPEN = dict(copy.deepcopy(DATA), open=True)
CLOSED = dict(copy.deepcopy(DATA), open=False)
LESSONS = course_pages.load_all()
LESSON_PATHS = [LESSONS[n]["path"] for n in course_pages.LESSONS]

# Spec §1.3: the header menus, closed (today) and open.
INNER = {
    "en": ["Blog", "About", "Observatory", "Sandbox", "Methodology", "FAQ", "ES", "CA"],
    "es": ["Blog", "Acerca de", "Observatorio", "Sandbox", "Metodología", "Preguntas", "EN", "CA"],
    "ca": ["Bloc", "Quant a", "Observatori", "Sandbox", "Metodologia", "Preguntes", "EN", "ES"],
}
INNER_OPEN = {
    "en": ["Blog", "About", "Observatory", "Sandbox", "Academy", "Methodology", "ES", "CA"],
    "es": ["Blog", "Acerca de", "Observatorio", "Sandbox", "Academy", "Metodología", "EN", "CA"],
    "ca": ["Bloc", "Quant a", "Observatori", "Sandbox", "Academy", "Metodologia", "EN", "ES"],
}
HOME = {
    "en": ["Blog", "About", "Observatory", "Sandbox", "Your space", "ES", "CA"],
    "es": ["Blog", "Acerca de", "Observatorio", "Sandbox", "Tu espacio", "EN", "CA"],
    "ca": ["Bloc", "Quant a", "Observatori", "Sandbox", "El teu espai", "EN", "ES"],
}
HOME_OPEN = {l: e[:4] + ["Academy"] + e[4:] for l, e in HOME.items()}
HOMES = {"en": "index.html", "es": "es/index.html", "ca": "ca/index.html"}
INNER_PAGE = {"en": "methodology/index.html", "es": "es/metodologia/index.html", "ca": "ca/metodologia/index.html"}
OBS_PAGE = {"en": "observatory/index.html", "es": "es/observatorio/index.html", "ca": "ca/observatori/index.html"}


def site_pages():
    """Every page in site/ with the site menu, and the daily shells: (name, lang, html with the switch closed, html as
    committed). The closed form is computed with academy.nav(), so the tests of both states work whichever state the
    repository is in. The Academy pages themselves are left out: they exist only while open (class Open, and
    Committed.test_committed_pages_are_the_open_ones)."""
    own = {(SITE / p.strip("/") / "index.html").resolve() for p in OPEN["path"].values()}
    # A lesson also changes outside the menu (noindex and «Back to Academy»): its closed form is rendered closed.
    lessons = {(SITE / p.strip("/") / "index.html").resolve(): p for p in course_pages.pages(academy=CLOSED)}
    closed_lessons = course_pages.pages(academy=CLOSED)
    out = []
    for f in sorted(list(SITE.rglob("*.html")) + sorted((ROOT / "wp" / "daily").glob("shell-*.html"))):
        if f.resolve() in own:
            continue
        s = f.read_text(encoding="utf-8")
        lang = academy.page_lang(s) or (f.stem[-2:] if f.stem.startswith("shell-") else None)
        if lang and "<header" in s:
            closed = academy.nav(closed_lessons[lessons[f.resolve()]] if f.resolve() in lessons else s, lang, False, CLOSED)
            if academy.nav(closed, lang, True, OPEN) != closed:
                out.append((str(f.relative_to(ROOT)), lang, closed, s))
    return out


PAGES = site_pages()


class Committed(unittest.TestCase):
    """The repository as it is: Academy opened by Albert on 27-11 (GTM-234), and site/ matches the switch."""

    def test_delivered_open(self):
        self.assertIs(DATA["open"], True)
        self.assertEqual(academy.pages(), academy.pages(OPEN))
        self.assertEqual(academy.sitemap_urls(), academy.sitemap_urls(OPEN))

    def test_site_matches_the_switch(self):
        self.assertEqual(academy.check_site(), [])

    def test_committed_pages_are_the_open_ones(self):
        lessons = {"site" + p + "index.html" for p in course_pages.pages()}  # compared in test_course_pages.py
        for name, lang, closed, s in PAGES:
            if name not in lessons:
                self.assertEqual(s, academy.nav(closed, lang, DATA["open"], DATA), name)
        for path, text in academy.pages().items():
            self.assertEqual((SITE / path.strip("/") / "index.html").read_text(encoding="utf-8"), text, path)

    def test_lessons_follow_the_switch(self):
        sm = (SITE / "sitemap-pages.xml").read_text(encoding="utf-8")
        open_ = DATA["open"]
        for paths in LESSON_PATHS:
            for lang, p in paths.items():
                s = (SITE / p.strip("/") / "index.html").read_text(encoding="utf-8")
                self.assertEqual('<meta name="robots" content="noindex">' in s, not open_, p)
                self.assertEqual(f"<loc>https://rosmarops.com{p}</loc>" in sm, open_, p)
                self.assertEqual(DATA[lang]["back"] in s, open_, p)


class Closed(unittest.TestCase):
    """The switch closed, in memory: nothing of Academy shows (the state before 27-11, and the one closing gives back)."""

    def test_closed_writes_nothing(self):
        self.assertEqual(academy.pages(CLOSED), {})
        self.assertEqual(academy.sitemap_urls(CLOSED), [])

    def test_no_link_to_academy(self):
        for name, lang, closed, _ in PAGES:
            for p in CLOSED["path"].values():
                self.assertNotIn(f'href="{p}"', closed, name)

    def test_menus_are_the_ones_of_before(self):
        for name, lang, closed, _ in PAGES:
            want = HOME[lang] if name == "site/" + HOMES[lang] else INNER[lang]
            self.assertEqual(academy.menu_entries(closed), want, name)

    def test_lessons_noindex_and_no_back_button(self):
        built = course_pages.pages(academy=CLOSED)
        for paths in LESSON_PATHS:
            for lang, p in paths.items():
                s = built[p]
                self.assertIn('<meta name="robots" content="noindex">', s)
                self.assertNotIn(CLOSED[lang]["back"], s)

    def test_no_course_entry_page(self):
        for p in ("course", "es/curso", "ca/curs"):
            self.assertFalse((SITE / p / "index.html").exists(), p)
        self.assertFalse((ROOT / "observatory" / "data" / "course" / "course.json").exists())
        self.assertFalse(hasattr(course_pages, "entry_html"))


class Open(unittest.TestCase):
    """The switch open, in memory: the page, the menu, the lessons and the sitemap."""

    @classmethod
    def setUpClass(cls):
        cls.pages = academy.pages(OPEN)
        cls.lessons = course_pages.pages(academy=OPEN)

    def test_three_pages(self):
        self.assertEqual(sorted(self.pages), sorted(OPEN["path"].values()))
        for lang in LANGS:
            s = self.pages[OPEN["path"][lang]]
            t = OPEN[lang]
            self.assertIn("<title>RosmarOps Academy</title>", s)
            self.assertIn(f'<meta name="description" content="{academy.esc(t["lead"])}">', s)
            self.assertNotIn('name="robots"', s)
            self.assertIn(f'<link rel="canonical" href="https://rosmarops.com{OPEN["path"][lang]}">', s)
            for k in ("eyebrow", "h1", "lead", "what.h2", "what.p", "why.h2", "why.1", "why.2", "why.3", "who.h2", "who.p", "ex.h2",
                      "ex.p", "course.h2", "course.title", "course.meta", "course.need", "course.cta", "videos.h2", "videos.p",
                      "videos.all", "foot"):
                self.assertIn(academy.esc(t[k]), s, (lang, k))
            self.assertEqual(academy.menu_entries(s), INNER_OPEN[lang])
            self.assertIn(f'<a href="{OPEN["path"][lang]}" aria-current="page">Academy</a>', s)

    def test_five_lessons_all_linked(self):
        """GTM-274: the five lessons are published: each one linked, with its line, and no «Coming soon» pill."""
        self.assertEqual(len(LESSON_PATHS), 5)
        for lang in LANGS:
            s = self.pages[OPEN["path"][lang]]
            self.assertEqual(s.count('class="cs-lesson"'), 5)
            for paths in LESSON_PATHS:
                self.assertIn(f'<a class="cs-lesson" href="{paths[lang]}">', s)
            self.assertNotIn('class="cs-pill-soon"', s)
            for h, txt in OPEN[lang]["course.lessons"]:
                self.assertIn(f"<b>{academy.esc(h)}</b><span>{academy.esc(txt)}</span>", s)
                self.assertTrue(txt)
            self.assertIn(f'<a class="cs-btn primary" href="{LESSON_PATHS[0][lang]}">{academy.esc(OPEN[lang]["course.cta"])}</a>', s)

    def test_videos_as_on_the_videos_index(self):
        videos = videos_pages.load()
        for lang in LANGS:
            s = self.pages[OPEN["path"][lang]]
            self.assertIn(f'<ul class="vl" style="margin-top:28px">{videos_pages.cards(videos, lang)}</ul>', s)
            index = (SITE / videos_pages.INDEX[lang].strip("/") / "index.html").read_text(encoding="utf-8")
            self.assertIn(videos_pages.cards(videos, lang), index)
            self.assertIn(f'<a href="{videos_pages.INDEX[lang]}">{academy.esc(OPEN[lang]["videos.all"])}</a>', s)

    def test_lessons_open(self):
        for paths in LESSON_PATHS:
            for lang in LANGS:
                s = self.lessons[paths[lang]]
                self.assertNotIn('name="robots"', s)
                self.assertEqual(academy.menu_entries(s), INNER_OPEN[lang])
                self.assertIn(f'<a href="{OPEN["path"][lang]}" aria-current="page">Academy</a>', s)
        for lang in LANGS:
            # GTM-274: «Back to Academy» is a text link under the end of every lesson
            for paths in LESSON_PATHS:
                s = self.lessons[paths[lang]]
                self.assertIn(f'<p class="cs-back"><a href="{OPEN["path"][lang]}">{academy.esc(OPEN[lang]["back"])}</a></p>', s)

    def test_sitemap(self):
        urls = academy.sitemap_urls(OPEN)
        self.assertEqual(sorted(p for p, _ in urls), sorted([OPEN["path"][l] for l in LANGS] + [p[l] for p in LESSON_PATHS for l in LANGS]))

    def test_every_menu_open_and_back(self):
        """Every page of the site and the daily shells: open gives the menus of spec §1.3, and closing gives back the
        closed page byte for byte. Only the header menu changes: the footer keeps «FAQ»."""
        for name, lang, s, _ in PAGES:
            o = academy.nav(s, lang, True, OPEN)
            home = name == "site/" + HOMES[lang]
            self.assertEqual(academy.menu_entries(o), (HOME_OPEN if home else INNER_OPEN)[lang], name)
            self.assertEqual(academy.nav(o, lang, True, OPEN), o, name)  # idempotent
            self.assertEqual(academy.nav(o, lang, False, OPEN), s, name)
            foot = re.search(r"<footer\b.*?</footer>", s, re.S)
            if foot:
                self.assertIn(foot.group(0), o, name)

    def test_generated_headers_open(self):
        """The generated sources follow the switch through academy.nav(): the guide shell and the Observatory header."""
        for lang in LANGS:
            header = sandbox_section.shell_parts(lang)[1]
            self.assertEqual(academy.menu_entries(academy.nav(header, lang, True, OPEN)), INNER_OPEN[lang])


class MenuAcrossPages(unittest.TestCase):
    """GTM-230 point 7: the header menu of the hand-written pages and of the generated ones must not drift apart. Every
    inner page of a language has the same entries, every home the same, in both states of the switch."""

    def test_same_entries_everywhere(self):
        kinds = {}
        for name, lang, s, _ in PAGES:
            home = name == "site/" + HOMES[lang]
            for state, data in (("closed", CLOSED), ("open", OPEN)):
                kinds.setdefault((lang, home, state), {}).setdefault(
                    tuple(academy.menu_entries(academy.nav(s, lang, data["open"], data))), []).append(name)
        for key, groups in kinds.items():
            self.assertEqual(len(groups), 1, (key, {k: v[:3] for k, v in groups.items()}))
        # Both kinds of source are in the comparison.
        names = [n for n, _, _, _ in PAGES]
        for must in ("site/es/metodologia/index.html", "site/es/observatorio/index.html", "site/es/sandbox/index.html",
                     "site/es/videos/index.html", "site/es/curso/la-cadena/index.html", "site/es/glosario/index.html",
                     "site/_static/about-en.html", "wp/daily/shell-es.html", "site/es/index.html"):
            self.assertIn(must, names)


class Safe(unittest.TestCase):
    def test_no_outside_resources_and_no_braces(self):
        for lang in LANGS:
            s = academy.pages(OPEN)[OPEN["path"][lang]]
            for u in re.findall(r'(?:src|href)="((?:https?:)?//[^"]+)"', s):
                self.assertTrue(u.startswith("https://rosmarops.com/"), u)
            self.assertNotRegex(s, r"<link [^>]*href=\"(?:https?:)?//(?!rosmarops\.com)")
            body = s[s.index("<main"):s.index("</main>")]
            text = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)\b.*?</\1>", " ", body, flags=re.S))
            m = re.search(r".{0,40}[{}].{0,40}", text)
            self.assertIsNone(m, (lang, m and m.group(0)))

    def test_english_quotes(self):
        for k, v in DATA["en"].items():
            for s in ([v] if isinstance(v, str) else sum(v, [])):
                self.assertNotIn("«", s, k)


# Spec §6.2 as changed by block 219: at 390 px the visitor is a phone. The menu with «Academy» must stay on two lines
# with two fonts asked for by name: Liberation Sans (Windows metrics) and Roboto (Android). Chromium's default is not
# measured: it is not a named font and depends on the machine (on the CI runner it is DejaVu Sans). With DejaVu Sans
# (desktop Linux) the lines measured on 27-11 are pinned so they do not get worse: Spanish inner page and home up to
# three, everything else two.
PHONE_FONTS = ("Liberation Sans", "Roboto")
DEJAVU_MAX = {"es": {"inner": 3, "home": 3, "obs": 2}, "en": {"inner": 2, "home": 2, "obs": 2}, "ca": {"inner": 2, "home": 2, "obs": 2}}


def font_installed(name):
    out = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True).stdout
    return any(name in line.split(",") for line in out.splitlines())


class Layout390(unittest.TestCase):
    """Spec §4 and §6.2: the header menu at 390 px with the switch open, in the three languages, on an inner page, a home
    and an Observatory page. Measured in Chromium (observatory/tests/academy-nav-layout.js) on copies of the pages;
    skipped where node playwright is not installed. CI installs Roboto as the system package fonts-roboto."""

    def measure(self, tmp, paths, font):
        env = dict(os.environ, LAYOUT_FONT=font) if font else None
        p = subprocess.run(["node", str(Path(__file__).parent / "academy-nav-layout.js"), tmp, "390", *paths],
                           capture_output=True, text=True, check=True, timeout=180, env=env)
        return json.loads(p.stdout)

    def test_lines_at_390(self):
        if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
            self.skipTest("node playwright not installed")
        for f in ("Liberation Sans", "Roboto", "DejaVu Sans"):
            self.assertTrue(font_installed(f), f"font {f} is not installed (CI: fonts-liberation, fonts-roboto, fonts-dejavu-core)")
        with tempfile.TemporaryDirectory() as tmp:
            os.symlink(SITE / "assets", Path(tmp) / "assets")
            kind = {}
            for lang in LANGS:
                for k, rel in (("inner", INNER_PAGE[lang]), ("home", HOMES[lang]), ("obs", OBS_PAGE[lang])):
                    s = (SITE / rel).read_text(encoding="utf-8")
                    f = Path(tmp) / rel
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(academy.nav(s, lang, True, OPEN), encoding="utf-8")
                    kind["/" + rel.replace("index.html", "")] = (lang, k)
            # Every font is measured before anything is asserted, so a failure reports all the measurements at once.
            seen, bad = {}, []
            for font in PHONE_FONTS + ("DejaVu Sans",):
                name = font
                for path, r in self.measure(tmp, list(kind), font).items():
                    lang, k = kind[path]
                    seen.setdefault(name, {})[path] = r["lines"]
                    most = DEJAVU_MAX[lang][k] if font == "DejaVu Sans" else 2
                    if "Academy" not in r["entries"] or r["lines"] > most or r["overflow"]:
                        bad.append((name, path, r))
            print("lines at 390 px:", json.dumps(seen))
            self.assertEqual(bad, [], json.dumps(seen))


if __name__ == "__main__":
    unittest.main()
