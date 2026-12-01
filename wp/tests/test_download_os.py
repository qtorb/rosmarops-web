"""The homes' two download blocks, in the served HTML and in Chromium with Windows, Mac and Linux agents.

- The download band at the end of the page (GTM-137, Albert, 12-11 17:49): the same for every visitor, with no system
  detection: the Microsoft Store badge (Windows), «Mac (preview)» and «Linux», at the same height, and under them the
  GitHub legend (T1) with the direct Windows download.
- The header (GTM-261, signed by Albert 01-12): one main button that follows the visitor's system (Windows by default,
  in the HTML), the sample-report button, the line under the main button and «Other systems». An inline script
  changes only the main button's text and link and the line under it.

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
WIN = {"en": "Download for Windows", "es": "Descargar para Windows", "ca": "Descarregar per a Windows"}
BTN = {"windows": WIN,
       "mac": {"en": "Download for Mac", "es": "Descargar para Mac", "ca": "Descarregar per a Mac"},
       "linux": {"en": "Download for Linux", "es": "Descargar para Linux", "ca": "Descarregar per a Linux"}}
NOTES = {"windows": {"en": "From the Microsoft Store.", "es": "Desde la Microsoft Store.", "ca": "Des de la Microsoft Store."},
         "mac": {"en": "Preview.", "es": "Vista previa.", "ca": "Vista prèvia."}, "linux": None}
NOTE = NOTES["windows"]
OTHER = {"en": "Other systems:", "es": "Otros sistemas:", "ca": "Altres sistemes:"}
REPORT = {"en": "/sample-report/sample-report.en.html", "es": "/sample-report/sample-report.es.html", "ca": "/sample-report/sample-report.es.html"}


class ServedHtml(unittest.TestCase):
    def rows(self, html):
        return re.findall(r'<div class="dlrow">(.*?)</div>\n<p class="gh">(.*?)</p>', html)

    def test_header_defaults_to_windows(self):
        for lang, page in HOMES.items():
            html = page.read_text(encoding="utf-8")
            hero = re.search(r'<section class="hw hero" id="comprobar".*?</section>', html, re.S).group(0)
            btn = re.search(r'<a class="hbtn hmain" data-os-btn ([^>]*)>(.*?)</a>', hero)
            self.assertEqual(btn.group(2), WIN[lang], lang)
            self.assertIn(f'href="{DL[lang]}?from=home&amp;os=store"', btn.group(1), lang)
            self.assertIn(f'data-mac-href="{BASE[lang]}/macos/"', btn.group(1), lang)
            self.assertIn(f'data-linux-href="{BASE[lang]}/linux/"', btn.group(1), lang)
            self.assertIn(f'<a class="hbtn sec" href="{REPORT[lang]}">', hero, lang)
            self.assertRegex(hero, r'<p class="gh" data-os-note [^>]*>' + re.escape(NOTE[lang]) + "</p>")
            other = re.search(r'<p class="gh">([^<]*)<a href="([^"]*)"[^>]*>Windows</a> · <a href="([^"]*)">Mac</a> · <a href="([^"]*)">Linux</a></p>', hero)
            self.assertEqual(other.groups(), (OTHER[lang] + " ", f"{DL[lang]}?from=home&amp;os=store", f"{BASE[lang]}/macos/", f"{BASE[lang]}/linux/"), lang)
            for gone in ("trustline", "data-gh-line", 'class="diagram"', "sbadge"):
                self.assertNotIn(gone, hero, (lang, gone))
            img = re.search(r'<figure class="hshot"><a href="([^"]*)"><img ([^>]*)></a></figure>', hero)
            self.assertEqual(img.group(1), REPORT[lang], lang)
            self.assertIn('width="1280" height="800"', img.group(2))
            self.assertIn('fetchpriority="high"', img.group(2))
            self.assertNotIn("loading=", img.group(2))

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
            env["LAYOUT_CLICK"] = "1"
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

    def test_header_main_button_follows_the_system(self):
        for lang, path in PATHS.items():
            for agent in ("windows", "mac", "linux", "iphone", "android"):
                r = self.layout(path, 1280, agent)
                os_ = agent if agent in ("mac", "linux") else "windows"
                href = {"windows": f"{DL[lang]}?from=home&os=store", "mac": f"{BASE[lang]}/macos/", "linux": f"{BASE[lang]}/linux/"}[os_]
                self.assertEqual(r["main"], [BTN[os_][lang], href], (lang, agent))
                self.assertEqual(r["note"], NOTES[os_][lang] if NOTES[os_] else None, (lang, agent))
                self.assertFalse(r["overflow"], (lang, agent))

    def test_header_star_card_after_the_main_button(self):
        for lang, path in PATHS.items():
            r = self.layout(path, 1280, "windows", click=True)
            self.assertTrue(r["starShown"], lang)
            self.assertTrue(r["starAfterOthers"], lang)

    def test_390_one_per_line_and_no_horizontal_scroll(self):
        for lang, path in PATHS.items():
            for agent in ("windows", "mac"):
                r = self.layout(path, 390, agent)
                self.assertFalse(r["overflow"], (lang, agent))
                for row in r["rows"]:
                    self.assertEqual(len({top for _, top, _ in row}), 3, row)
                # the header's two buttons, one per line and the full width of the column
                self.assertEqual(len({b[0] for b in r["heroButtons"]}), 2, (lang, agent))
                self.assertEqual(len({b[1] for b in r["heroButtons"]}), 1, (lang, agent))
                # GTM-261 (block 304): main button, the line under it, the sample-report button, «Other systems»
                o = r["heroOrder"]
                self.assertTrue(o["main"] < o["note"] < o["sec"] < o["others"], (lang, agent, o))

    def test_header_buttons_same_height_and_order_above_700(self):
        # GTM-261 (block 304): both header buttons 52 px high; above 700 px the buttons share a row, then the lines.
        for lang, path in PATHS.items():
            for width in (1280, 390):
                r = self.layout(path, width, "windows")
                self.assertEqual({b[2] for b in r["heroButtons"]}, {52}, (lang, width))
            o = self.layout(path, 1280, "windows")["heroOrder"]
            self.assertTrue(o["main"] == o["sec"] < o["note"] < o["others"], (lang, o))


if __name__ == "__main__":
    unittest.main()
