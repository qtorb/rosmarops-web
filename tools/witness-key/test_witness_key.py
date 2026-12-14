"""Tests for the witness keys on rosmarops.com (GTM-295 and its addendum 1): /.well-known/rosmarops-witness-keys.json
(contract witness.v1 §2) is, byte for byte, what https://app.rosmarops.com/api/v1/witness/keys serves, and
/witness-key/ in EN, ES and CA shows the same keys to people.

Run from the repository root:  python3 -m unittest tools/witness-key/test_witness_key.py
The last test reads the app over the network; only an unreachable network skips it, never different bytes.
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
FILE = SITE / wk.WELL_KNOWN.lstrip("/")


class WitnessKeys(unittest.TestCase):
    def test_well_known_file_is_the_apps_bytes(self):
        self.assertEqual(FILE.read_bytes(), wk.load_bytes())

    def test_no_txt_file(self):
        self.assertFalse((SITE / ".well-known" / "rosmarops-witness-key.txt").exists())

    def test_every_key_is_a_32_byte_ed25519_key_whose_id_is_its_sha256(self):
        keys = json.loads(FILE.read_bytes())["keys"]
        self.assertTrue(keys)
        for k in keys:
            self.assertEqual(k["alg"], "Ed25519")
            self.assertEqual(len(wk.raw(k["public_key"])), 32)
            self.assertTrue(wk.fingerprint(k["public_key"]).startswith(k["key_id"]))

    def test_every_page_shows_the_keys_of_the_file(self):
        keys = [k["public_key"] for k in json.loads(FILE.read_bytes())["keys"]]
        for lang, path in wk.PATHS.items():
            with self.subTest(lang=lang):
                page = (SITE / path.strip("/") / "index.html").read_text(encoding="utf-8")
                self.assertEqual(re.findall(r"<code data-witness-key>([^<]+)</code>", page), keys)
                self.assertEqual(re.findall(r"<code data-witness-sha256>([0-9a-f]{64})</code>", page), [wk.fingerprint(k) for k in keys])
                self.assertIn(f'href="{wk.WELL_KNOWN}"', page)
                self.assertIn(f'<link rel="canonical" href="https://rosmarops.com{path}">', page)

    def test_pages_and_file_are_up_to_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for shell in wk.SHELL.values():
                (out / shell).mkdir(parents=True)
                (out / shell / "index.html").write_bytes((SITE / shell / "index.html").read_bytes())
            for rel, b in wk.build(site=out).items():
                self.assertEqual((SITE / rel).read_bytes(), b, f"site/{rel}: run python3 tools/witness-key/build.py")

    def test_pages_are_in_the_sitemap(self):
        sm = (SITE / "sitemap-pages.xml").read_text(encoding="utf-8")
        for path in wk.PATHS.values():
            self.assertIn(f"<loc>https://rosmarops.com{path}</loc>", sm)

    def test_the_app_serves_the_same_bytes(self):
        try:
            with urllib.request.urlopen(wk.APP, timeout=20) as r:
                served = r.read()
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            self.skipTest(f"app.rosmarops.com not reachable from here: {e}")
        self.assertEqual(served, FILE.read_bytes(), "the app serves other keys: copy them into tools/witness-key/keys.json and rebuild")


if __name__ == "__main__":
    unittest.main()
