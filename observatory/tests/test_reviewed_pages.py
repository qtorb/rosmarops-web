"""GTM-303: the «reviewed by RosmarOps» pages of Masover (observatory/reviewed_pages.py)."""

import functools
import html
import http.server
import re
import sys
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import reviewed_pages as rp  # noqa: E402

PATHS = {"en": "/reviewed/masover/", "es": "/es/revisado/masover/", "ca": "/ca/revisat/masover/"}
REVIEW = {"fingerprint": "c" * 64, "reviewed_on": "2026-12-20", "expires_on": "2027-03-20", "withdrawn_on": None}
WORDS = re.compile(r"\w*(certific|certifi|segur|secur|safe|garant|guarant|verific|verifi)\w*", re.I)


def visible(html_):
    html_ = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html_, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html_)))


class Pages(unittest.TestCase):
    def test_the_three_pages_answer_200(self):
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "site"))
        handler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        for lang, path in PATHS.items():
            with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_port}{path}") as r:
                self.assertEqual(r.status, 200, path)
                self.assertIn(f'<html lang="{lang}">', r.read().decode("utf-8"))

    def test_the_deploy_uploads_them(self):
        deploy = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
        for path in PATHS.values():
            p = path.strip("/") + "/index.html"
            self.assertIn(f"put site/{p} {p}", deploy)

    def test_no_forbidden_word(self):
        for path in PATHS.values():
            text = visible((ROOT / "site" / path.strip("/") / "index.html").read_text(encoding="utf-8"))
            self.assertIsNone(WORDS.search(text), (path, WORDS.search(text) and WORDS.search(text).group(0)))

    def test_the_check_stops_a_forbidden_word(self):
        texts = rp.load_texts()
        texts["masover"]["es"]["what_is"] += " Es segura."
        with self.assertRaises(SystemExit):
            rp.check(texts)

    def test_ownership_is_the_first_line_after_the_title(self):
        texts = rp.load_texts()["masover"]
        for lang, path in PATHS.items():
            html_ = (ROOT / "site" / path.strip("/") / "index.html").read_text(encoding="utf-8")
            after = visible(html_.split("</h1>", 1)[1]).strip()
            self.assertTrue(after.startswith(texts[lang]["owner"]), lang)

    def test_one_action_to_the_home_of_the_same_language(self):
        homes = {"en": "/", "es": "/es/", "ca": "/ca/"}
        for lang, path in PATHS.items():
            html_ = (ROOT / "site" / path.strip("/") / "index.html").read_text(encoding="utf-8")
            article = html_.split('<article class="doc">', 1)[1].split("</article>", 1)[0]
            self.assertEqual(re.findall(r'<a href="([^"]+)"', article), [homes[lang]], lang)

    def test_the_full_fingerprint_on_its_own_code_line(self):
        fp = rp.load_review("masover")["fingerprint"]
        for path in PATHS.values():
            html_ = (ROOT / "site" / path.strip("/") / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<p class="rv-fp"><code>{fp}</code></p>', html_)


class Indexable(unittest.TestCase):
    """Albert, 21-12: the three pages are indexable, in the sitemap with their hreflang and in llms.txt."""

    def test_in_the_sitemap_with_hreflang_and_no_noindex(self):
        xml = (ROOT / "site" / "sitemap-pages.xml").read_text(encoding="utf-8")
        for lang, path in PATHS.items():
            entry = re.search(r"<url><loc>https://rosmarops\.com%s</loc>.*?</url>" % re.escape(path), xml)
            self.assertIsNotNone(entry, path)
            for l, p in PATHS.items():
                self.assertIn(f'hreflang="{l}" href="https://rosmarops.com{p}"', entry.group(0), (path, l))
            self.assertIn('hreflang="x-default" href="https://rosmarops.com/reviewed/masover/"', entry.group(0))
            html_ = (ROOT / "site" / path.strip("/") / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("noindex", html_, path)
            self.assertIn(f'<link rel="canonical" href="https://rosmarops.com{path}">', html_)
            self.assertIn('<meta name="description" content="', html_)
            self.assertIn('<meta property="og:description" content="', html_)

    def test_robots_does_not_disallow_them(self):
        php = (ROOT / "wp" / "mu-plugins" / "rosmarops-seo.php").read_text(encoding="utf-8")
        for rule in re.findall(r"Disallow:\s*(\S+)", php):
            for path in PATHS.values():
                self.assertFalse(path.startswith(rule.rstrip("$")), (rule, path))

    def test_the_deploy_refuses_a_noindex_on_them(self):
        deploy = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")
        line = next(ln for ln in deploy.splitlines() if "grep -RIl 'noindex'" in ln)
        for d in ("site/reviewed", "site/es/revisado", "site/ca/revisat"):
            self.assertIn(" " + d, line)

    def test_llms_txt_has_the_english_url(self):
        self.assertIn("(https://rosmarops.com/reviewed/masover/)", (ROOT / "site" / "llms.txt").read_text(encoding="utf-8"))


class Status(unittest.TestCase):
    def line(self, review, day, lang="ca"):
        t = rp.load_texts()["masover"][lang]
        html_ = rp.body(lang, t, review, day)
        return re.search(r'<p class="rv-status" data-status="(\w+)">([^<]+)</p>', html_).groups()

    def test_before_on_and_after_expires_on(self):
        self.assertEqual(self.line(REVIEW, "2026-12-21"), ("valid", "Vigent fins al 20 de març de 2027"))
        self.assertEqual(self.line(REVIEW, "2027-03-20"), ("valid", "Vigent fins al 20 de març de 2027"))
        self.assertEqual(self.line(REVIEW, "2027-03-21"), ("expired", "Caducada el 20 de març de 2027"))
        self.assertEqual(self.line(REVIEW, "2027-03-21", "en"), ("expired", "Expired on 20 March 2027"))
        self.assertEqual(self.line(REVIEW, "2026-12-21", "es"), ("valid", "Vigente hasta el 20 de marzo de 2027"))

    def test_withdrawn(self):
        r = {**REVIEW, "withdrawn_on": "2027-01-04"}
        self.assertEqual(self.line(r, "2027-01-05"), ("withdrawn", "Retirada el 4 de gener de 2027"))
        self.assertEqual(self.line(r, "2027-04-01", "en"), ("withdrawn", "Withdrawn on 4 January 2027"))

    def test_dates_in_each_language(self):
        self.assertEqual(rp.fmt_date("2026-12-20", "ca"), "20 de desembre de 2026")
        self.assertEqual(rp.fmt_date("2026-10-02", "ca"), "2 d'octubre de 2026")
        self.assertEqual(rp.fmt_date("2026-12-20", "en"), "20 December 2026")
        self.assertEqual(rp.fmt_date("2026-12-20", "es"), "20 de diciembre de 2026")


if __name__ == "__main__":
    unittest.main()
