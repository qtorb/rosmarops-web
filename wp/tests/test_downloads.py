"""Tests for wp/mu-plugins/rosmarops-downloads.php against a real MySQL/MariaDB (wp-stub.php + php -S).

Run from the repository root, with a database the user can create tables in:
    DB_USER=wp DB_PASS=wp DB_NAME=wptest python3 -m unittest wp/tests/test_downloads.py
Skipped when no database is reachable.
"""

import json
import os
import socket
import subprocess
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "wp" / "tests"
PREFIX = "dltest_"
TABLE = PREFIX + "rosmarops_downloads"
LATEST = "https://github.com/qtorb/rosmarops/releases/latest"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
# GTM-178: what Playwright's and Puppeteer's Chromium sends by default.
HEADLESS = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/130.0.0.0 Safari/537.36"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def mysql(sql):
    args = ["mysql", "-h", "127.0.0.1", "-u", os.environ.get("DB_USER", "root"), "-N", "-B",
            os.environ.get("DB_NAME", "wptest"), "-e", sql]
    if os.environ.get("DB_PASS"):
        args.insert(5, "-p" + os.environ["DB_PASS"])
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def db_available():
    try:
        mysql("SELECT 1")
        return True
    except Exception:
        return False


@unittest.skipUnless(db_available(), "no MySQL/MariaDB reachable")
class Downloads(unittest.TestCase):
    def setUp(self):
        # A table from before the os column, with counts that must survive the migration.
        mysql(f"DROP TABLE IF EXISTS {TABLE}")
        mysql(f"CREATE TABLE {TABLE} (day DATE NOT NULL, src VARCHAR(40) NOT NULL, lang CHAR(2) NOT NULL,"
              f" count INT UNSIGNED NOT NULL DEFAULT 0, PRIMARY KEY (day, src, lang))")
        mysql(f"INSERT INTO {TABLE} VALUES (UTC_DATE(), 'home', 'en', 7), (UTC_DATE(), 'faq', 'es', 3)")
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        self.port = s.getsockname()[1]
        s.close()
        env = dict(os.environ, DB_PREFIX=PREFIX)
        self.srv = subprocess.Popen(["php", "-S", f"127.0.0.1:{self.port}", str(TESTS / "router.php")],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

    def tearDown(self):
        self.srv.terminate()
        self.srv.wait()
        mysql(f"DROP TABLE IF EXISTS {TABLE}")

    def get(self, path, method="GET", headers=None):
        # A person's browser following a link unless the test says otherwise (urllib's own agent is a robot; GTM-240:
        # a click counts only as a navigation).
        h = {"User-Agent": UA, "Sec-Fetch-Mode": "navigate"}
        h.update(headers or {})
        h = {k: v for k, v in h.items() if v is not None}
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method, headers=h)
        try:
            r = OPENER.open(req, timeout=5)
            return r.status, dict(r.headers), r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode()

    def rows(self):
        return mysql(f"SELECT src, lang, os, count FROM {TABLE} ORDER BY src, lang, os").splitlines()

    # GTM-240: a click counts only as a navigation; what is not counted for that or for being a robot adds one to that
    # reason's total of the day. The redirect is the same in every case.
    def discards(self):
        t = PREFIX + "rosmarops_discards"
        if mysql(f"SHOW TABLES LIKE '{t}'").strip() != t:
            return {}
        return {(k, r): int(n) for k, r, n in (l.split("\t") for l in mysql(f"SELECT kind, reason, count FROM {t} WHERE day = UTC_DATE()").splitlines())}

    def test_navigation_counts(self):
        mysql(f"DROP TABLE IF EXISTS {PREFIX}rosmarops_discards")
        st, h, _ = self.get("/download?from=home&os=windows")
        self.assertEqual((st, h["Location"]), (302, LATEST + "/download/rosmarops.exe"))
        self.assertIn("home\ten\twindows\t1", self.rows())
        self.assertEqual(self.discards(), {})

    def test_without_navigate_not_counted_and_added_to_its_reason(self):
        mysql(f"DROP TABLE IF EXISTS {PREFIX}rosmarops_discards")
        try:
            for mode in (None, "no-cors", "cors", "same-origin"):
                st, h, _ = self.get("/download?from=home&os=windows", headers={"Sec-Fetch-Mode": mode})
                self.assertEqual((st, h["Location"]), (302, LATEST + "/download/rosmarops.exe"))  # served the same
            # the table from setUp, untouched: still the two counts from before (a counted click would add one)
            self.assertEqual(mysql(f"SELECT SUM(count) FROM {TABLE}").strip(), "10")
            self.assertEqual(self.discards(), {("download", "not_navigate"): 4})
        finally:
            mysql(f"DROP TABLE IF EXISTS {PREFIX}rosmarops_discards")

    def test_robot_added_to_its_reason(self):
        mysql(f"DROP TABLE IF EXISTS {PREFIX}rosmarops_discards")
        try:
            self.get("/download?from=home", headers={"User-Agent": "curl/8.5.0"})
            self.get("/download?from=home", headers={"User-Agent": ""})
            self.get("/download?from=home", headers={"Sec-Purpose": "prefetch"})  # left out, as before: not a reason
            self.assertEqual(self.discards(), {("download", "robots"): 2})
            dump = mysql(f"SELECT * FROM {PREFIX}rosmarops_discards")
            self.assertNotIn("curl", dump)
            _, _, body = self.get("/wp-json/rosmarops/v1/downloads")
            d = json.loads(body)["discarded"]
            self.assertEqual(len(d), 1)
            self.assertEqual({k: v for k, v in d[0].items() if k != "day"}, {"robots": 2, "not_navigate": 0})
        finally:
            mysql(f"DROP TABLE IF EXISTS {PREFIX}rosmarops_discards")

    def test_targets(self):
        cases = {
            "/download?from=home&os=windows": LATEST + "/download/rosmarops.exe",
            "/es/descargar?from=macos-page&os=mac-arm": LATEST + "/download/rosmarops-macos-apple-silicon",
            "/ca/descarregar?from=macos-page&os=mac-intel": LATEST + "/download/rosmarops-macos-intel",
            "/es/descargar?from=linux-page&os=linux-amd64": LATEST + "/download/rosmarops-linux-amd64",
            "/download?from=linux-page&os=linux-arm64": LATEST + "/download/rosmarops-linux-arm64",
            "/es/descargar?from=home&os=store": "https://apps.microsoft.com/detail/9P5WDLVWLN8R?mode=direct",
            "/download?from=home": LATEST,
            "/download?from=home&os=linux": LATEST,
            "/download/?from=blog-v040": LATEST,
        }
        for path, target in cases.items():
            st, h, _ = self.get(path)
            self.assertEqual(st, 302, path)
            self.assertEqual(h["Location"], target, path)
            self.assertEqual(h["Cache-Control"], "no-store", path)

    def test_migration_keeps_counts_and_adds_os(self):
        self.get("/download?from=home&os=windows")
        self.get("/download?from=home")
        self.get("/download?from=macos-page&os=mac-arm")
        self.get("/download?from=nowhere&os=bogus")
        self.assertEqual(self.rows(), [
            "faq\tes\t\t3",
            "home\ten\t\t8",
            "home\ten\twindows\t1",
            "macos-page\ten\tmac-arm\t1",
            "other\ten\t\t1",
        ])
        key = mysql(f"SHOW KEYS FROM {TABLE} WHERE Key_name = 'PRIMARY'").splitlines()
        self.assertEqual([k.split("\t")[4] for k in key], ["day", "src", "lang", "os"])

    def test_linux_counts_with_its_source_and_os(self):
        mysql(f"DROP TABLE {TABLE}")
        self.get("/es/descargar?from=linux-page&os=linux-amd64")
        self.get("/ca/descarregar?from=linux-page&os=linux-arm64")
        self.assertEqual(self.rows(), ["linux-page\tca\tlinux-arm64\t1", "linux-page\tes\tlinux-amd64\t1"])

    def test_store_counts_as_a_download_with_os_store(self):
        # GTM-135: the Microsoft Store badge goes through the same counter, os = store, no new column.
        mysql(f"DROP TABLE {TABLE}")
        st, h, _ = self.get("/download?from=home-band&os=store")
        self.assertEqual(st, 302)
        self.assertEqual(h.get("Location"), "https://apps.microsoft.com/detail/9P5WDLVWLN8R?mode=direct")
        self.get("/es/descargar?from=home&os=store")
        self.assertEqual(self.rows(), ["home\tes\tstore\t1", "home-band\ten\tstore\t1"])

    def test_observatory_top_button_counts_as_its_own_source(self):
        # GTM-278: each published Observatory page has the button twice; the one below «In short» sends -top, and both
        # values are in the closed list (generated by observatory/build.py), so neither counts as "other".
        mysql(f"DROP TABLE {TABLE}")
        for lang_path in ("/download", "/es/descargar", "/ca/descarregar"):
            st, _, _ = self.get(f"{lang_path}?from=observatory-claude-code-top")
            self.assertEqual(st, 302)
        self.get("/download?from=observatory-claude-code")
        self.assertEqual(self.rows(), [
            "observatory-claude-code\ten\t\t1",
            "observatory-claude-code-top\tca\t\t1",
            "observatory-claude-code-top\ten\t\t1",
            "observatory-claude-code-top\tes\t\t1",
        ])

    def test_fresh_table(self):
        mysql(f"DROP TABLE {TABLE}")
        self.get("/ca/descarregar?from=home&os=windows")
        self.assertEqual(self.rows(), ["home\tca\twindows\t1"])

    def test_head_not_counted(self):
        st, h, _ = self.get("/download?from=home&os=windows", method="HEAD")
        self.assertEqual(st, 302)
        self.assertEqual(h["Location"], LATEST + "/download/rosmarops.exe")
        # Not counted, so the table is not touched either (still without the os column).
        self.assertEqual(mysql(f"SELECT SUM(count) FROM {TABLE}").strip(), "10")

    def test_team_not_counted(self):
        # GTM-111: the WordPress session cookie (someone on the team, signed in) redirects but does not count.
        st, h, _ = self.get("/download?from=home-band&os=windows", headers={"Cookie": "wordpress_logged_in_0a1b2c=albert%7C1"})
        self.assertEqual(st, 302)
        self.assertEqual(h["Location"], LATEST + "/download/rosmarops.exe")
        self.assertEqual(mysql(f"SELECT SUM(count) FROM {TABLE}").strip(), "10")
        self.get("/download?from=home-band&os=windows", headers={"Cookie": "cc_cookie=x"})
        self.assertIn("home-band\ten\twindows\t1", self.rows())

    def test_internal_cookie_redirected_but_not_counted(self):
        # GTM-126: the cookie rosmarops_internal (a team browser marked with ?rosmarops_internal=1) redirects but does not count.
        before = mysql(f"SELECT COALESCE(SUM(count), 0) FROM {TABLE}").strip()
        st, h, _ = self.get("/download?from=home-band&os=windows", headers={"Cookie": "rosmarops_internal=1"})
        self.assertEqual(st, 302)
        self.assertEqual(h["Location"], LATEST + "/download/rosmarops.exe")
        self.assertEqual(mysql(f"SELECT COALESCE(SUM(count), 0) FROM {TABLE}").strip(), before)
        self.get("/download?from=home-band&os=windows", headers={"Cookie": "rosmarops_internal_other=1"})
        self.assertEqual(int(mysql(f"SELECT COALESCE(SUM(count), 0) FROM {TABLE}").strip()), int(before) + 1)

    def test_robots_redirected_but_not_counted(self):
        # GTM-118: the same user-agent list as visits (ROSMAROPS_VISITS_BOTS); the user agent is never stored.
        bots = ["Googlebot/2.1 (+http://www.google.com/bot.html)", "LinkedInBot/1.0 (compatible; Mozilla/5.0)",
                "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)", "curl/8.5.0",
                "Python-urllib/3.12", "Mozilla/5.0 HeadlessChrome/130.0", "facebookexternalhit/1.1", None]
        for ua in bots:
            st, h, _ = self.get("/download?from=home&os=windows", headers={"User-Agent": ua})
            self.assertEqual(st, 302, ua)
            self.assertEqual(h["Location"], LATEST + "/download/rosmarops.exe", ua)
        self.assertEqual(mysql(f"SELECT SUM(count) FROM {TABLE}").strip(), "10")
        self.get("/download?from=home&os=windows", headers={"User-Agent": UA})
        self.assertIn("home\ten\twindows\t1", self.rows())
        cols = [c.split("\t")[0] for c in mysql(f"SHOW COLUMNS FROM {TABLE}").splitlines()]
        self.assertEqual(cols, ["day", "src", "lang", "os", "count", "people"])  # GTM-200: people, a number
        self.assertNotIn("Mozilla", mysql(f"SELECT * FROM {TABLE}"))

    def test_headless_chrome_redirected_but_not_counted(self):
        # GTM-178: an automated browser (HeadlessChrome) gets the same redirect and is not counted; a person's is.
        before = int(mysql(f"SELECT COALESCE(SUM(count), 0) FROM {TABLE}").strip())
        st, h, _ = self.get("/download?from=home&os=windows", headers={"User-Agent": HEADLESS})
        self.assertEqual((st, h["Location"]), (302, LATEST + "/download/rosmarops.exe"))
        self.assertEqual(int(mysql(f"SELECT COALESCE(SUM(count), 0) FROM {TABLE}").strip()), before)
        st, h, _ = self.get("/download?from=home&os=windows", headers={"User-Agent": UA})
        self.assertEqual((st, h["Location"]), (302, LATEST + "/download/rosmarops.exe"))
        self.assertEqual(int(mysql(f"SELECT COALESCE(SUM(count), 0) FROM {TABLE}").strip()), before + 1)
        self.assertNotIn("Headless", mysql(f"SELECT * FROM {TABLE}"))

    def test_endpoint_migrates_on_read_and_adds_os(self):
        st, _, body = self.get("/wp-json/rosmarops/v1/downloads")
        self.assertEqual(st, 200)
        d = json.loads(body)
        self.assertEqual(set(d), {"generated_at", "rows", "discarded"})  # GTM-240 adds discarded
        self.assertEqual(sorted((r["from"], r["lang"], r["os"], r["count"]) for r in d["rows"]),
                         [("faq", "es", "", 3), ("home", "en", "", 7)])
        # GTM-200: every row adds people; the rows from before the change carry 0
        self.assertEqual(set(d["rows"][0]), {"day", "from", "lang", "os", "count", "people"})
        self.assertEqual([r["people"] for r in d["rows"]], [0, 0])


if __name__ == "__main__":
    unittest.main()
