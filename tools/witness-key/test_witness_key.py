"""Tests for the witness key on rosmarops.com (GTM-295): /witness-key/ in EN, ES and CA and
/.well-known/rosmarops-witness-key.txt say the same key as tools/witness-key/key.json, and that key is the one
https://app.rosmarops.com/api/v1/witness/keys serves.

Run from the repository root:  python3 -m unittest tools/witness-key/test_witness_key.py
The last test reads the app over the network; only an unreachable network skips it, never a different key.
"""

import importlib.util
import json
import re
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SITE = ROOT / "site"
spec = importlib.util.spec_from_file_location("witness_build", HERE / "build.py")
wk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wk)
KEY = wk.load()


class WitnessKey(unittest.TestCase):
    def test_the_key_is_a_32_byte_ed25519_key_whose_id_is_its_sha256(self):
        self.assertEqual(KEY["alg"], "Ed25519")
        self.assertEqual(len(wk.raw(KEY["public_key"])), 32)
        self.assertTrue(wk.fingerprint(KEY["public_key"]).startswith(KEY["key_id"]))

    def test_well_known_file_is_the_key_and_nothing_else(self):
        text = (SITE / ".well-known" / "rosmarops-witness-key.txt").read_text(encoding="utf-8")
        self.assertEqual(text, KEY["public_key"] + "\n")

    def test_every_page_says_the_same_key_as_the_file(self):
        file_key = (SITE / ".well-known" / "rosmarops-witness-key.txt").read_text(encoding="utf-8").strip()
        for lang, path in wk.PATHS.items():
            with self.subTest(lang=lang):
                page = (SITE / path.strip("/") / "index.html").read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"<code data-witness-key>([^<]+)</code>", page), [file_key])
                self.assertEqual(re.findall(r"<code data-witness-sha256>([0-9a-f]{64})</code>", page), [wk.fingerprint(file_key)])
                self.assertIn(f'<html lang="{lang}">', page)
                self.assertIn(f'<link rel="canonical" href="https://rosmarops.com{path}">', page)
                for p in wk.PATHS.values():
                    self.assertIn(f'href="https://rosmarops.com{p}"', page)

    def test_pages_are_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for shell in wk.SHELL.values():
                (out / shell).mkdir(parents=True)
                (out / shell / "index.html").write_text((SITE / shell / "index.html").read_text(encoding="utf-8"), encoding="utf-8")
            for rel, text in wk.build(site=out).items():
                self.assertEqual((SITE / rel).read_text(encoding="utf-8"), text, f"site/{rel}: run python3 tools/witness-key/build.py")

    def test_pages_are_in_the_sitemap(self):
        sm = (SITE / "sitemap-pages.xml").read_text(encoding="utf-8")
        for path in wk.PATHS.values():
            self.assertIn(f"<loc>https://rosmarops.com{path}</loc>", sm)

    def test_the_app_serves_the_same_key(self):
        try:
            with urllib.request.urlopen(wk.APP, timeout=20) as r:
                served = json.load(r)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            self.skipTest(f"app.rosmarops.com not reachable from here: {e}")
        keys = {k["key_id"]: k for k in served["keys"]}
        self.assertIn(KEY["key_id"], keys, "the app no longer serves this key")
        k = keys[KEY["key_id"]]
        for field in ("alg", "public_key", "valid_from"):
            self.assertEqual(k[field], KEY[field], field)


if __name__ == "__main__":
    unittest.main()
