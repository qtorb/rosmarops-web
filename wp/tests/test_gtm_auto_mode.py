"""Tests for wp/mu-plugins/rosmarops-gtm-auto-mode.php: the auto mode post answers «what is auto mode»
(H1, Google title and description, and one opening paragraph; signed by Albert on 30-12-2026).

Run from the repository root:  python3 -m unittest wp/tests/test_gtm_auto_mode.py   (needs php on PATH)
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DOCS = "https://code.claude.com/docs/en/permission-modes"
SITES = {
    "en": ("https://rosmarops.com", "claude-code-auto-mode-what-it-can-read",
           "Claude Code\u2019s auto mode: what it changes about what your agent can read",
           "What is auto mode in Claude Code, and what can it read?", "Of what RosmarOps found on my machine",
           "permission mode"),
    "es": ("https://rosmarops.com/es", "modo-auto-claude-code-que-puede-leer",
           "El modo auto de Claude Code: qué cambia en lo que tu agente puede leer",
           "Qué es el modo auto de Claude Code y qué puede leer", "De lo que RosmarOps encontró en mi máquina",
           "modo de permisos"),
    "ca": ("https://rosmarops.com/ca", "mode-auto-claude-code-que-pot-llegir",
           "El mode auto de Claude Code: què canvia en el que el teu agent pot llegir",
           "Què és el mode auto de Claude Code i què pot llegir", "Del que RosmarOps va trobar a la meva màquina",
           "mode de permisos"),
}


def body(anchor):
    return ("<!-- wp:paragraph -->\n<p><em>Also in: …</em></p>\n<!-- /wp:paragraph -->\n\n"
            f"<!-- wp:paragraph -->\n<p>{anchor}: permissions.</p>\n<!-- /wp:paragraph -->\n\n"
            "<!-- wp:paragraph -->\n<p>Second.</p>\n<!-- /wp:paragraph -->")


class GtmAutoMode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.dbf = root / "db.json"
        self.content = root / "wp-content"
        self.content.mkdir()

    def db(self, lang, status="publish", title=None, content=None):
        _, slug, old, _, anchor, _ = SITES[lang]
        p = {"ID": 80, "post_name": slug, "post_type": "post", "post_status": status, "post_title": old if title is None else title,
             "post_content": body(anchor) if content is None else content,
             "post_date": "2026-10-29 10:00:00", "post_modified": "2026-10-27 10:00:00", "post_modified_gmt": "2026-10-27 09:00:00"}
        return {"options": {}, "posts": [p], "post_meta": {"80": {"_genesis_description": "old"}}, "cleaned": []}

    def run_once(self, home, data=None):
        if data is not None:
            self.dbf.write_text(json.dumps(data), encoding="utf-8")
        env = dict(os.environ, GTMAUTO_DB=str(self.dbf), GTMAUTO_CONTENT=str(self.content))
        p = subprocess.run(["php", str(TESTS / "gtmauto-stub.php"), home], env=env, capture_output=True, text=True, check=True)
        return json.loads(p.stdout), json.loads(self.dbf.read_text(encoding="utf-8"))

    def test_sets_h1_seo_and_opening_paragraph(self):
        for lang, (home, slug, old, new, anchor, link_text) in SITES.items():
            with self.subTest(lang=lang):
                log, out = self.run_once(home, self.db(lang))
                p = out["posts"][0]
                self.assertEqual(p["post_title"], new)
                self.assertEqual(p["post_name"], slug)
                self.assertGreater(p["post_modified"], p["post_date"])
                meta = out["post_meta"]["80"]
                self.assertEqual(meta["_genesis_title"], new)
                self.assertLessEqual(len(meta["_genesis_description"]), 155)
                html = p["post_content"]
                self.assertEqual(html.count(DOCS), 1)
                self.assertIn(f'<a href="{DOCS}">{link_text}</a>', html)
                # the new block sits right before the anchor paragraph, after the language note
                self.assertLess(html.index("Also in"), html.index(DOCS))
                self.assertLess(html.index(DOCS), html.index(anchor))
                self.assertTrue(html.replace(html[html.index("<!-- wp:paragraph -->\n<p>", 10):html.index("<!-- wp:paragraph -->\n<p>" + anchor)], "") == body(anchor))
                self.assertEqual(out["cleaned"], [80])
                self.assertTrue(log[-1].startswith("done:"), log)
                self.assertTrue((self.content / "rosmarops-private" / f"gtmauto-{lang}.log").is_file())

    def test_straight_apostrophe_title_matches(self):
        log, out = self.run_once(SITES["en"][0], self.db("en", title="Claude Code's auto mode: what it changes about what your agent can read"))
        self.assertTrue(log[-1].startswith("done:"), log)

    def test_runs_once(self):
        self.run_once(SITES["es"][0], self.db("es"))
        log, _ = self.run_once(SITES["es"][0])
        self.assertIsNone(log)

    def test_leaves_alone(self):
        log, out = self.run_once(SITES["ca"][0], self.db("ca", status="draft"))
        self.assertTrue(any(l.startswith("skipped:") for l in log))
        self.assertEqual(out["posts"][0]["post_title"], SITES["ca"][2])
        log, out = self.run_once(SITES["en"][0], self.db("en", title="Something else"))
        self.assertTrue(any("H1 is not" in l for l in log), log)
        log, out = self.run_once(SITES["es"][0], self.db("es", content="<p>No anchor here.</p>"))
        self.assertTrue(any("anchor paragraph" in l for l in log), log)
        self.assertNotIn("post_meta", [k for k in out if out["post_meta"]["80"].get("_genesis_title")])

    def test_other_site_does_nothing(self):
        log, _ = self.run_once("https://example.com", self.db("en"))
        self.assertIsNone(log)


if __name__ == "__main__":
    unittest.main()
