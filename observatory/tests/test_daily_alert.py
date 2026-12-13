"""Tests for observatory/daily_alert.py (GTM-23 §7). Run: python3 -m unittest observatory/tests/test_daily_alert.py"""

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import daily_alert  # noqa: E402

VALID = ROOT / "observatory" / "tests" / "daily" / "2026-01-15.json"


class Alert(unittest.TestCase):
    def msgs(self, data):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "2026-01-15.json"
            p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return daily_alert.for_file(p)

    def setUp(self):
        self.d = json.loads(VALID.read_text(encoding="utf-8"))

    def test_held(self):
        m = self.msgs(self.d)
        self.assertEqual([x["Subject"] for x in m], ["Sinopsis diaria 2026-01-15: retenidos"])
        self.assertEqual(m[0]["To"], "albert@rosmarops.com")

    def test_clean_day_no_alert(self):
        d = copy.deepcopy(self.d)
        d["held"] = []
        self.assertEqual(self.msgs(d), [])

    def test_incomplete(self):
        d = copy.deepcopy(self.d)
        d.update(status="incomplete", items=[], not_checked=["F3 OpenAI Codex"])
        m = self.msgs(d)[0]
        self.assertIn("revisión incompleta", m["Subject"])
        # GTM-155: an incomplete day still publishes; the alert never says it doesn't
        self.assertNotIn("no se publica nada", m["TextBody"])
        self.assertIn("Publicados: 0 puntos", m["TextBody"])
        self.assertIn("Sin leer:\n- F3 OpenAI Codex", m["TextBody"])

    def test_incomplete_groups_held_by_reason(self):
        d = copy.deepcopy(self.d)
        d.update(status="incomplete", not_checked=["Comet"])
        d["held"] = [{"text_en": "", "source_url": "https://kiro.dev/changelog/", "rule": 9, "reason": "fuera por tope"},
                     {"text_en": "", "source_url": "https://nvd.nist.gov/vuln/detail/CVE-2026-1", "rule": 11,
                      "reason": "PostgreSQL, matched by the word cursor"}]
        body = self.msgs(d)[0]["TextBody"]
        self.assertIn(f"Publicados: {len(d['items'])}", body)
        self.assertIn("Fuera por tope (R9):\n- https://kiro.dev/changelog/\n", body)
        self.assertIn("Fuera de alcance (R11):\n- https://nvd.nist.gov/vuln/detail/CVE-2026-1: PostgreSQL", body)

    def test_invalid(self):
        d = copy.deepcopy(self.d)
        d["items"][0]["source_url"] = "https://evil.example/x"
        self.assertIn("fichero no válido", self.msgs(d)[0]["Subject"])

    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["ALERT_DIR"] = d
            daily_alert.main(["missing", "2026-10-30"])
            m = json.loads((Path(d) / "missing-0.json").read_text(encoding="utf-8"))
        self.assertEqual(m["Subject"], "Sinopsis diaria 2026-10-30: sin fichero a las 15:30")


def raw_file(folder, date, closed):
    """A raw file with F1 and F22; `closed` maps a source id to its reason."""
    srcs = [{"id": i, "opened": i not in closed, "reason": closed.get(i), "latest": None, "latest_date": None,
             "new": [], "ids": [], "read_with": "git"} for i in ("F1", "F22")]
    (Path(folder) / f"{date}.json").write_text(json.dumps({"date": date, "sources": srcs}), encoding="utf-8")


class Repeat(unittest.TestCase):
    """GTM-90: a source closed two days in a row, and a day without collector data."""

    def run_repeat(self, days):
        with tempfile.TemporaryDirectory() as d:
            for date, closed in days.items():
                raw_file(d, date, closed)
            return daily_alert.for_repeat("2026-11-05", raw_dir=d)

    def test_two_days_in_a_row(self):
        m = self.run_repeat({"2026-11-04": {"F22": "HTTP 502"}, "2026-11-05": {"F22": "new version without notes"}})
        self.assertEqual([x["Subject"] for x in m], ["Observatorio: fuente que falla 2 días seguidos (2026-11-05)"])
        self.assertEqual(m[0]["To"], "albert@rosmarops.com")
        self.assertIn("- F22 OpenClaw: 2026-11-04: HTTP 502 | 2026-11-05: new version without notes", m[0]["TextBody"])
        self.assertNotIn("F1 ", m[0]["TextBody"])

    def test_one_day_only(self):
        self.assertEqual(self.run_repeat({"2026-11-04": {}, "2026-11-05": {"F22": "HTTP 502"}}), [])
        self.assertEqual(self.run_repeat({"2026-11-04": {"F22": "HTTP 502"}, "2026-11-05": {}}), [])

    def test_different_sources(self):
        self.assertEqual(self.run_repeat({"2026-11-04": {"F1": "x"}, "2026-11-05": {"F22": "y"}}), [])

    def test_no_previous_day(self):
        self.assertEqual(self.run_repeat({"2026-11-05": {"F22": "HTTP 502"}}), [])

    def test_raw_missing(self):
        m = self.run_repeat({"2026-11-04": {"F22": "HTTP 502"}})
        self.assertEqual([x["Subject"] for x in m], ["Observatorio: sin datos del recolector (2026-11-05)"])
        self.assertEqual(m[0]["To"], "albert@rosmarops.com")

    def test_cli_missing_and_repeat_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as raw, tempfile.TemporaryDirectory() as out:
            old = daily_alert.RAW_DIR
            daily_alert.RAW_DIR = Path(raw)
            os.environ["ALERT_DIR"] = out
            try:
                daily_alert.main(["missing", "2026-11-05"])
                daily_alert.main(["repeat", "2026-11-05"])
            finally:
                daily_alert.RAW_DIR = old
            self.assertEqual(sorted(p.name for p in Path(out).iterdir()), ["missing-0.json", "repeat-0.json"])
            m = json.loads((Path(out) / "repeat-0.json").read_text(encoding="utf-8"))
        self.assertEqual(m["Subject"], "Observatorio: sin datos del recolector (2026-11-05)")


class Deploys(unittest.TestCase):
    """GEO second reading (13-12): a deploy waiting for approval, or main a day ahead of the last deploy."""
    NOW = "2026-12-13T14:30:00Z"
    LAST = {"url": "https://github.com/qtorb/rosmarops-web/actions/runs/1", "updated_at": "2026-12-10T22:50:00Z",
            "head_sha": "a" * 40}
    COMMIT = [{"sha": "b" * 40, "date": "2026-12-12T09:32:44Z", "message": "Merge pull request #303"}]

    def test_waiting_more_than_two_hours(self):
        w = [{"url": "https://github.com/qtorb/rosmarops-web/actions/runs/2", "created_at": "2026-12-13T07:17:21Z",
              "environments": ["production"]}]
        m = daily_alert.for_deploys("2026-12-13", self.NOW, w, None, [])
        self.assertEqual([x["Subject"] for x in m], ["Web: despliegue pendiente (2026-12-13)"])
        self.assertIn("desde hace 7 h: https://github.com/qtorb/rosmarops-web/actions/runs/2", m[0]["TextBody"])
        self.assertEqual(m[0]["To"], "albert@rosmarops.com")

    def test_waiting_less_than_two_hours_or_not_production(self):
        w = [{"url": "u1", "created_at": "2026-12-13T13:00:00Z", "environments": ["production"]},
             {"url": "u2", "created_at": "2026-12-13T07:00:00Z", "environments": []}]
        self.assertEqual(daily_alert.for_deploys("2026-12-13", self.NOW, w, None, []), [])

    def test_last_deploy_old_with_commits_after(self):
        m = daily_alert.for_deploys("2026-12-13", self.NOW, [], self.LAST, self.COMMIT)
        self.assertEqual(len(m), 1)
        self.assertIn("hace 63 h", m[0]["TextBody"])
        self.assertIn("bbbbbbb Merge pull request #303", m[0]["TextBody"])

    def test_last_deploy_old_without_commits_or_recent(self):
        self.assertEqual(daily_alert.for_deploys("2026-12-13", self.NOW, [], self.LAST, []), [])
        recent = dict(self.LAST, updated_at="2026-12-13T08:00:00Z")
        self.assertEqual(daily_alert.for_deploys("2026-12-13", self.NOW, [], recent, self.COMMIT), [])

    def test_both_in_one_message(self):
        w = [{"url": "u", "created_at": "2026-12-13T07:17:21Z", "environments": ["production"]}]
        m = daily_alert.for_deploys("2026-12-13", self.NOW, w, self.LAST, self.COMMIT)
        self.assertEqual(len(m), 1)
        self.assertEqual(m[0]["TextBody"].count("\n- "), 2)


if __name__ == "__main__":
    unittest.main()
