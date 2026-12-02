"""Tests for observatory/daily_check.py: one valid fixture and one broken variant per check (GTM-23 §2).

Run from the repository root:  python3 -m unittest observatory/tests/test_daily_check.py
"""

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import daily_check  # noqa: E402

VALID = ROOT / "observatory" / "tests" / "daily" / "2026-01-15.json"


def run(data, name="2026-01-15.json"):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / name
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return daily_check.check(p)


class DailyCheck(unittest.TestCase):
    def setUp(self):
        self.d = json.loads(VALID.read_text(encoding="utf-8"))

    def broken(self, mutate, expect, name="2026-01-15.json"):
        d = copy.deepcopy(self.d)
        mutate(d)
        errs = run(d, name)
        self.assertTrue(any(expect in e for e in errs), f"expected {expect!r} in {errs}")

    def test_valid(self):
        self.assertEqual(daily_check.check(VALID), [])

    def test_schema(self):
        self.broken(lambda d: d.update(status="maybe"), "schema:")

    def test_nine_items(self):  # R9: 8 points at most (GTM-264)
        self.broken(lambda d: d.update(items=(d["items"] * 9)[:9]), "schema: items")

    def test_published_needs_items(self):
        self.broken(lambda d: d.update(items=[]), "schema:")

    def test_bad_identifier(self):
        self.broken(lambda d: d["items"][0].update(identifier="MAL-1"), "schema: items/0/identifier")

    def test_date_mismatch(self):
        self.broken(lambda d: None, "does not match the file name", name="2026-01-16.json")

    def test_file_name(self):
        self.broken(lambda d: None, "file name", name="daily.json")

    def test_words_en(self):
        self.broken(lambda d: d["items"][1]["text"].update(en=" ".join(["word"] * 31)), "words (max 30)")

    def test_words_es(self):
        self.broken(lambda d: d["items"][1]["text"].update(es=" ".join(["palabra"] * 41)), "words (max 40)")

    def test_forbidden_word(self):
        self.broken(lambda d: d["items"][1]["text"].update(en="Example Agent 2.4.0 is now secure, released 14 January 2026."), "forbidden word 'secure'")

    def test_forbidden_word_accents(self):
        self.broken(lambda d: d["items"][1]["text"].update(es="Fallo Crítico en Example Agent 2.4.0, 14 de enero de 2026."), "forbidden word 'critico'")

    def test_severity_quote_allowed(self):
        d = copy.deepcopy(self.d)
        d["items"][0]["text"] = {
            "en": "MAL-2026-1 in example-mcp-package 1.0.2, severity critical according to OSV, 14 January 2026.",
            "es": "MAL-2026-1 en example-mcp-package 1.0.2, severidad crítica según OSV, 14 de enero de 2026.",
            "ca": "MAL-2026-1 a example-mcp-package 1.0.2, severitat crítica segons OSV, 14 de gener de 2026.",
        }
        self.assertEqual(run(d), [])

    def test_tokens_differ(self):
        self.broken(lambda d: d["items"][1]["text"].update(ca="Example Agent 2.4.1, publicat el 14 de gener de 2026."), "differ between languages")

    def test_link_in_text(self):
        self.broken(lambda d: d["items"][1]["text"].update(en="See https://x 2.4.0 14 2026"), "link, code or markup")

    def test_markup_in_text(self):
        self.broken(lambda d: d["items"][1]["text"].update(en="<b>Example Agent</b> 2.4.0 14 2026"), "link, code or markup")

    def test_host_not_allowed(self):
        self.broken(lambda d: d["items"][1].update(source_url="https://blog.example.net/x"), "is not in the allowed list")

    def test_http(self):
        self.broken(lambda d: d["items"][1].update(source_url="http://github.com/example"), "schema: items/1/source_url")

    def test_tracking(self):
        self.broken(lambda d: d["items"][1].update(source_url="https://github.com/example?utm_source=x"), "tracking parameter")

    def test_empty_fragment(self):
        self.broken(lambda d: d["checked"][0].update(url="https://github.com/example#"), "empty fragment")

    def test_no_changes_but_incomplete(self):
        def m(d):
            d.update(status="no_changes", items=[])
            d["held"].append({"text_en": "", "source_url": "", "rule": 10, "reason": "osv.dev did not open"})
        self.broken(m, "review is incomplete")

    # GTM-48: an incomplete day is published too, with what was checked and what was not.
    def test_incomplete_with_items(self):
        d = copy.deepcopy(self.d)
        d.update(status="incomplete", not_checked=["F3 OpenAI Codex"])
        self.assertEqual(run(d), [])

    def test_incomplete_without_items(self):
        d = copy.deepcopy(self.d)
        d.update(status="incomplete", items=[], not_checked=["F3 OpenAI Codex", "F15 NVD"])
        self.assertEqual(run(d), [])

    def test_incomplete_nothing_checked(self):
        d = copy.deepcopy(self.d)
        d.update(status="incomplete", items=[], checked=[], not_checked=["F1 Claude Code"])
        self.assertEqual(run(d), [])

    def test_incomplete_needs_not_checked(self):
        self.broken(lambda d: d.update(status="incomplete", items=[], not_checked=[]), "status incomplete needs not_checked")

    def test_incomplete_without_not_checked_key(self):
        self.broken(lambda d: d.update(status="incomplete", items=[]), "status incomplete needs not_checked")

    # GTM-70: the four hosts of the 28-source review are allowed; any other host still fails.
    def test_new_hosts_allowed(self):
        d = copy.deepcopy(self.d)
        d["checked"] = d["checked"] + [
            {"name": "Kiro", "url": "https://kiro.dev/changelog/", "latest_seen": "", "latest_date": None},
            {"name": "Devin", "url": "https://docs.devin.ai/release-notes", "latest_seen": "", "latest_date": None},
            {"name": "VS Code", "url": "https://code.visualstudio.com/updates", "latest_seen": "", "latest_date": None},
            {"name": "CISA KEV", "url": "https://www.cisa.gov/known-exploited-vulnerabilities-catalog", "latest_seen": "", "latest_date": None},
        ]
        self.assertEqual(run(d), [])

    def test_unlisted_host_in_checked(self):
        self.broken(lambda d: d["checked"].append({"name": "Other", "url": "https://example.org/changelog", "latest_seen": "", "latest_date": None}), "is not in the allowed list")

    def test_published_needs_checked(self):
        self.broken(lambda d: d.update(checked=[]), "schema: checked")


class HostListsInSync(unittest.TestCase):
    """GTM-70: the checker and the WordPress plugin that renders the daily must allow the same hosts."""

    def test_same_hosts_as_the_mu_plugin(self):
        import re
        php = (ROOT / "wp" / "mu-plugins" / "rosmarops-daily.php").read_text(encoding="utf-8")
        m = re.search(r"const ROSMAROPS_DAILY_HOSTS\s*=\s*\[(.*?)\];", php, re.S)
        self.assertIsNotNone(m, "ROSMAROPS_DAILY_HOSTS not found in rosmarops-daily.php")
        php_hosts = re.findall(r"'([^']+)'", m.group(1))
        self.assertEqual(sorted(php_hosts), sorted(daily_check.ALLOWED_HOSTS))


if __name__ == "__main__":
    unittest.main()
