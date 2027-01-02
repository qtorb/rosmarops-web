"""The homes' two download blocks, in the served HTML and in Chromium with Windows, Mac and Linux agents.

- The download band at the end of the page (GTM-137, Albert, 12-11 17:49): the same for every visitor, with no system
  detection: the Microsoft Store badge (Windows), «Mac (preview)» and «Linux», at the same height, and under them the
  GitHub legend (T1) with the direct Windows download.
- The header (GTM-261, signed by Albert 01-12; block 306): a centred row with the Microsoft Store badge and the Mac and
  Linux buttons, each with its logo; under it the Mac preview line and the sample-report text link. The same for every
  system; no script.

Run from the repository root:  python3 -m unittest wp/tests/test_download_os.py   (Chromium part needs node playwright)
"""

import json
import os
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOMES = {"en": ROOT / "site" / "index.html", "es": ROOT / "site" / "es" / "index.html", "ca": ROOT / "site" / "ca" / "index.html"}
PATHS = {"en": "/", "es": "/es/", "ca": "/ca/"}
BASE = {"en": "", "es": "/es", "ca": "/ca"}
DL = {"en": "/download", "es": "/es/descargar", "ca": "/ca/descarregar"}
MAC = {"en": "Mac (preview)", "es": "Mac (vista previa)", "ca": "Mac (vista prèvia)"}
STORE = {"en": "Download from the Microsoft Store", "es": "Descargar desde Microsoft Store", "ca": "Descarrega del Microsoft Store"}
AUTH = {"en": "How to check it's authentic", "es": "Cómo comprobar que es auténtico", "ca": "Com comprovar que és autèntic"}
SRC = ("home", "home-band")
MACB = {"en": "Download for Mac", "es": "Descargar para Mac", "ca": "Descarregar per a Mac"}
LINUXB = {"en": "Download for Linux", "es": "Descargar para Linux", "ca": "Descarregar per a Linux"}
PREVIEW = {"en": "The Mac version is a preview, signed and notarised by Apple.",
           "es": "La versión para Mac es una vista previa, firmada y notarizada por Apple.",
           "ca": "La versió per a Mac és una vista prèvia, signada i notaritzada per Apple."}  # GTM-323, signed by Albert
REPORT_T = {"en": "See a sample report", "es": "Ver un informe de ejemplo", "ca": "Veure un informe d'exemple"}
REPORT = {"en": "/sample-report/sample-report.en.html", "es": "/sample-report/sample-report.es.html", "ca": "/sample-report/sample-report.es.html"}


class ServedHtml(unittest.TestCase):
    def rows(self, html):
        return re.findall(r'<div class="dlrow">(.*?)</div>\n<p class="gh">(.*?)</p>', html)

    def test_header_row(self):
        for lang, page in HOMES.items():
            html = page.read_text(encoding="utf-8")
            hero = re.search(r'<section class="hw hero" id="comprobar".*?</section>', html, re.S).group(0)
            row = re.search(r'<div class="dlrow" data-hero-row>(.*?)</div>\n<p class="gh">(.*?)</p></div>', hero)
            self.assertIsNotNone(row, lang)
            items = re.findall(r'<a class="([^"]*)" href="([^"]*)"[^>]*>(.*?)</a>', row.group(1))
            # the Mac preview line sits under the Mac button, inside the row (Albert, 01-12 18:31)
            self.assertIn(f'</a><span class="gh hmacn">{PREVIEW[lang]}</span></span>', row.group(1), lang)
            self.assertEqual([(c, h) for c, h, _ in items],
                             [("sbadge", f"{DL[lang]}?from=home&amp;os=store"), ("hbtn sec hos", f"{BASE[lang]}/macos/"),
                              ("hbtn sec hos", f"{BASE[lang]}/linux/")], lang)
            self.assertIn(f'src="/assets/store/microsoft-store-{lang}.svg" width="161" height="44"', items[0][2])
            for (_, _, inner), text in zip(items[1:], (MACB[lang], LINUXB[lang])):
                self.assertTrue(inner.startswith('<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"'), lang)
                self.assertTrue(inner.endswith("</svg>" + text), (lang, inner[-40:]))
                self.assertEqual(inner.count("<path "), 1)
            self.assertEqual(row.group(2), f'<a href="{REPORT[lang]}">{REPORT_T[lang]}</a>')
            for gone in ("trustline", "data-gh-line", 'class="diagram"', "data-os-btn", "data-os-note", "hmain", "<script>"):
                self.assertNotIn(gone, hero, (lang, gone))
            # Block 535: the map window capture, no link, lazy, with its caption (Catalan uses the Spanish image).
            img = re.search(r'<figure class="hshot"><picture><source ([^>]*)><img ([^>]*)></picture><figcaption class="gh">([^<]+)</figcaption></figure>', hero)
            self.assertIsNotNone(img, lang)
            # Block 536: on narrow screens, the right panel cut from the same capture.
            self.assertIn(f'media="(max-width: 600px)" srcset="/assets/home/map-window-fix-panel-{"en" if lang == "en" else "es"}@2x.png" width="368" height="680"', img.group(1))
            attrs = img.group(2)
            self.assertIn(f'src="/assets/home/map-window-fix-{"en" if lang == "en" else "es"}@2x.png"', attrs)
            self.assertIn('width="1200" height="760"', attrs)
            self.assertIn('loading="lazy"', attrs)
            self.assertNotIn("<a ", hero.split('<figure class="hshot">', 1)[1].split("</figure>", 1)[0])

    def test_header_assets_are_uploaded(self):
        # GTM-261 (block 306): the capture gave 404 in production because deploy.yml did not upload it.
        deploy = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
        for lang, page in HOMES.items():
            hero = re.search(r'<section class="hw hero" id="comprobar".*?</section>', page.read_text(encoding="utf-8"), re.S).group(0)
            assets = set(re.findall(r'(/assets/[^"\s,]+)', hero))
            self.assertTrue(assets, lang)
            for a in assets:
                self.assertIn(f"put site{a} {a[1:]}", deploy, a)

    def test_band_three_options_and_the_github_legend(self):
        for lang, page in HOMES.items():
            html = page.read_text(encoding="utf-8")
            rows = self.rows(html)
            self.assertEqual(len(rows), 1, lang)  # GTM-261: the header has its own row
            for (row, gh), src in zip(rows, ("home-band",)):
                links = re.findall(r'<a ([^>]*)>(.*?)</a>', row)
                self.assertEqual([re.search(r'href="([^"]*)"', a).group(1) for a, _ in links],
                                 [f"{DL[lang]}?from={src}&amp;os=store", f"{BASE[lang]}/macos/", f"{BASE[lang]}/linux/"], (lang, src))
                self.assertIn(f'alt="{STORE[lang]}"', links[0][1], (lang, src))
                self.assertEqual([t for _, t in links[1:]], [MAC[lang], "Linux"], (lang, src))
                gh_links = re.findall(r'<a [^>]*href="([^"]*)"[^>]*>(.*?)</a>', gh)
                self.assertEqual(gh_links[0], (f"{DL[lang]}?from={src}&amp;os=windows", "GitHub"), (lang, src))
                # «How to check it's authentic» only under the hero row.
                self.assertEqual(len(gh_links), 2 if src == "home" else 1, (lang, src))
                if src == "home":
                    self.assertEqual(gh_links[1][1], AUTH[lang].replace("'", "'"), lang)

    def test_no_external_detection_script(self):
        for lang, page in HOMES.items():
            html = page.read_text(encoding="utf-8")
            self.assertNotIn("os.js", html, lang)
            main = re.search(r"<main>.*</main>", html, re.S).group(0)
            # GTM-206: the GitHub star card is hidden until a download click, not by system; it is left out here.
            main = re.sub(r'<div class="star-card" id="star-card" role="status" hidden>', "", main)
            self.assertIsNone(re.search(r"<[^>]*\shidden[\s>=]", main), lang)  # nothing hidden in the HTML
        self.assertFalse((ROOT / "site" / "assets" / "download" / "os.js").exists())


class Layout(unittest.TestCase):
    """In Chromium (wp/tests/download-os-layout.js); skipped where Playwright is not installed."""

    def layout(self, path, width, agent, font=None, click=False):
        if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], capture_output=True).returncode:
            self.skipTest("node playwright not installed")
        env = dict(os.environ, LAYOUT_FONT=font) if font else dict(os.environ)
        if click:
            env["LAYOUT_CLICK"] = click
        p = subprocess.run(["node", str(Path(__file__).parent / "download-os-layout.js"), str(ROOT / "site"), path, str(width), agent],
                           capture_output=True, text=True, check=True, timeout=120, env=env)
        return json.loads(p.stdout)

    def test_band_row_the_same_for_everyone(self):
        for lang, path in PATHS.items():
            for agent in ("windows", "mac", "linux"):
                r = self.layout(path, 1280, agent)
                self.assertEqual(len(r["rows"]), 1, lang)
                for row in r["rows"]:
                    self.assertEqual([t for t, _, _ in row], [STORE[lang], MAC[lang], "Linux"], (lang, agent))
                    self.assertEqual(len({h for _, _, h in row}), 1, row)  # the same height
                    self.assertEqual(len({top for _, top, _ in row}), 1, row)  # on one line
                self.assertEqual(r["others"], [["GitHub"]], (lang, agent))

    def test_header_row_the_same_for_every_system(self):
        for lang, path in PATHS.items():
            for agent in ("windows", "mac", "linux", "iphone", "android"):
                r = self.layout(path, 1280, agent)
                self.assertEqual([t for t, _, _ in r["hero"]], ["", MACB[lang], LINUXB[lang]], (lang, agent))
                self.assertEqual(len({top for _, top, _ in r["hero"]}), 1, (lang, agent))  # one row
                self.assertEqual({h for _, _, h in r["hero"]}, {44}, (lang, agent))
                self.assertFalse(r["overflow"], (lang, agent))

    def test_header_star_card_after_each_of_the_three(self):
        for lang, path in PATHS.items():
            for target in ("store", "mac", "linux"):
                r = self.layout(path, 1280, "windows", click=target)
                self.assertTrue(r["starShown"], (lang, target))
                self.assertTrue(r["starAfterLines"], (lang, target))

    def test_390_one_per_line_and_no_horizontal_scroll(self):
        for lang, path in PATHS.items():
            for agent in ("windows", "mac"):
                r = self.layout(path, 390, agent)
                self.assertFalse(r["overflow"], (lang, agent))
                for row in r["rows"]:
                    self.assertEqual(len({top for _, top, _ in row}), 3, row)
                # the header's three, in a column, centred, each at its natural width
                self.assertEqual(len({top for _, top, _ in r["hero"]}), 3, (lang, agent))
                self.assertEqual(len({round(c) for c in r["heroCentres"]}), 1, (lang, agent, r["heroCentres"]))
                self.assertTrue(all(w < 380 for w in r["heroWidths"]), (lang, agent, r["heroWidths"]))


if __name__ == "__main__":
    unittest.main()
