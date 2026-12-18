"""Pages of the files «en observación» (rule E2.1 of observatory/rules/engine.md, GTM-301): their own page with the
mark, in EN, ES and CA, and nowhere else (index, data.json); off the web after 60 days (E3.3)."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = {"en": "observatory/obs-demo/index.html", "es": "es/observatorio/obs-demo/index.html", "ca": "ca/observatori/obs-demo/index.html"}
INDEX = {"en": "observatory/index.html", "es": "es/observatorio/index.html", "ca": "ca/observatori/index.html"}
SRC = "https://registry.npmjs.org/obs-demo"


class ObservationPages(unittest.TestCase):
    @classmethod
    def build(cls, off_web=False):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        agents = root / "observatory" / "data" / "agents"
        shutil.copytree(ROOT / "observatory" / "data" / "agents", agents)
        demo = json.loads((agents / "n8n.json").read_text(encoding="utf-8"))
        demo["agent"].update({"id": "obs-demo", "name": "Obs Demo", "status": "observation"})
        (agents / "obs-demo.json").write_text(json.dumps(demo, ensure_ascii=False, indent=2), encoding="utf-8")
        st = {"since": "2026-12-18", "source": SRC, "name": "Obs Demo", "streak": 3, "last": "2026-12-21"}
        if off_web:
            st["off_web"] = "2027-02-16"
        (root / "observatory" / "engine").mkdir(parents=True)
        (root / "observatory" / "engine" / "state.json").write_text(json.dumps({"observation": {"obs-demo": st}, "down": {}}))
        out = root / "site"
        subprocess.run([sys.executable, str(ROOT / "observatory" / "build.py"), "--data", str(agents), "--out", str(out),
                        "--today", "2026-12-21"], check=True, capture_output=True, text=True)
        return tmp, out

    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.out = cls.build()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_own_page_with_the_mark(self):
        cats = {l: json.loads((ROOT / f"observatory/i18n/{l}.json").read_text(encoding="utf-8")) for l in PAGE}
        for lang, rel in PAGE.items():
            page = (self.out / rel).read_text(encoding="utf-8")
            self.assertIn("data-observation", page, lang)
            self.assertIn(f'href="{SRC}"', page, lang)
            self.assertIn(cats[lang]["agent.observation"].split("{date}")[0].replace("'", "&#x27;"), page, lang)
            self.assertIn('name="robots" content="noindex', page, lang)  # not published: no index, as every unlisted page

    def test_counted_nowhere_else(self):
        for lang, rel in INDEX.items():
            self.assertNotIn("obs-demo", (self.out / rel).read_text(encoding="utf-8"), lang)
        data = json.loads((self.out / "observatory" / "data.json").read_text(encoding="utf-8"))
        self.assertNotIn("obs-demo", [a["agent"]["id"] for a in data["agents"]])
        self.assertTrue((self.out / "observatory" / "n8n" / "index.html").exists())
        self.assertNotIn("data-observation", (self.out / "observatory" / "n8n" / "index.html").read_text(encoding="utf-8"))

    def test_off_the_web_after_sixty_days(self):
        tmp, out = self.build(off_web=True)
        self.addCleanup(tmp.cleanup)
        for rel in PAGE.values():
            self.assertFalse((out / rel).exists(), rel)


if __name__ == "__main__":
    unittest.main()
