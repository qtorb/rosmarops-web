"""«In short» of the agent pages: the storage sentence names up to three paths (GTM-242, texts signed by Albert)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import build  # noqa: E402

PATHS_SENTENCE = {
    "en": "On Windows, {agent} keeps its configuration in {n} kinds of files, among them {paths}. In {k} of them, keys can be written as they are, unencrypted: any program running under your user can read them.",
    "es": "En Windows, {agent} guarda su configuración en {n} tipos de ficheros, entre ellos {paths}. En {k} de ellos pueden quedar claves escritas tal cual, sin cifrar: cualquier programa que se ejecute con tu usuario puede leerlas.",
    "ca": "A Windows, {agent} guarda la seva configuració en {n} tipus de fitxers, entre ells {paths}. En {k} d'ells hi poden quedar claus escrites tal qual, sense xifrar: qualsevol programa que s'executi amb el teu usuari les pot llegir.",
}
PATHS_NONE = {
    "en": "On Windows, {agent} keeps its configuration in {n} kinds of files, among them {paths}, none of them with keys.",
    "es": "En Windows, {agent} guarda su configuración en {n} tipos de ficheros, entre ellos {paths}, ninguno con claves.",
    "ca": "A Windows, {agent} guarda la seva configuració en {n} tipus de fitxers, entre ells {paths}, cap amb claus.",
}
CLAUDE_CODE = {
    "en": ROOT / "site/observatory/claude-code/index.html",
    "es": ROOT / "site/es/observatorio/claude-code/index.html",
    "ca": ROOT / "site/ca/observatori/claude-code/index.html",
}
CLAUDE_PATHS = [r"%USERPROFILE%\.claude\settings.json", r"%USERPROFILE%\.claude.json", r"%USERPROFILE%\.claude\.credentials.json"]


def entry(path):
    return {"path_windows": path, "secrets": "none"}


def cat(lang):
    return json.loads((ROOT / f"observatory/i18n/{lang}.json").read_text(encoding="utf-8"))


class SummaryPaths(unittest.TestCase):
    def test_zero_paths(self):
        items = [entry("<project>\\.agent\\settings.json"), entry("C:\\ProgramData\\Agent\\policy.json"),
                 entry("%USERPROFILE%\\.a\\x.json, <project>\\.a\\x.json")]
        self.assertEqual(build.summary_paths(items), [])

    def test_one_path(self):
        items = [entry("<project>\\.a\\mcp.json"), entry("%APPDATA%\\A\\settings.json"), entry("Vendor's backend")]
        self.assertEqual(build.summary_paths(items), ["%APPDATA%\\A\\settings.json"])

    def test_three_paths_in_data_order_at_most(self):
        items = [entry("%USERPROFILE%\\.a\\1.json"), entry("<project>\\.a\\x.json"), entry("%LOCALAPPDATA%\\a\\2.json"),
                 entry("%USERPROFILE%\\.a\\3.json"), entry("%USERPROFILE%\\.a\\4.json")]
        self.assertEqual(build.summary_paths(items), ["%USERPROFILE%\\.a\\1.json", "%LOCALAPPDATA%\\a\\2.json", "%USERPROFILE%\\.a\\3.json"])

    def test_only_files_and_folders_of_files(self):
        """GTM-242 (second block): a bare folder such as an install folder is not named; a folder ending in «\\» is."""
        self.assertEqual(build.summary_paths([entry("%LOCALAPPDATA%\\Programs")]), [])
        self.assertEqual(build.summary_paths([entry("%LOCALAPPDATA%\\hermes\\mcp-tokens\\")]), ["%LOCALAPPDATA%\\hermes\\mcp-tokens\\"])
        items = [entry("%LOCALAPPDATA%\\Programs"), entry("%USERPROFILE%\\.a\\settings.json"), entry("%APPDATA%\\A\\tokens\\")]
        self.assertEqual(build.summary_paths(items), ["%USERPROFILE%\\.a\\settings.json", "%APPDATA%\\A\\tokens\\"])

    def test_grok_bot_keeps_the_usual_sentence(self):
        a = json.loads((ROOT / "observatory/data/agents/grok-bot.json").read_text(encoding="utf-8"))
        self.assertEqual(build.summary_paths(a["storage"]), [])
        s = (ROOT / "site/observatory/grok-bot/index.html").read_text(encoding="utf-8")
        box = re.search(r'<div class="box panel summary">(.*?)</div>', s, re.S).group(1)
        self.assertNotIn("Programs", box)
        usual = build.esc(cat("en")["summary.storage_none"]).replace("{n}", "2")
        self.assertIn("<p>" + usual + "</p>", box)

    def test_catalog_texts_are_literal(self):
        for lang in ("en", "es", "ca"):
            c = cat(lang)
            self.assertEqual(c["summary.storage.paths"], PATHS_SENTENCE[lang], lang)
            self.assertEqual(c["summary.storage_none.paths"], PATHS_NONE[lang], lang)

    def test_claude_code_box_names_its_three_paths(self):
        for lang, page in CLAUDE_CODE.items():
            s = page.read_text(encoding="utf-8")
            box = re.search(r'<div class="box panel summary">(.*?)</div>', s, re.S).group(1)
            c = cat(lang)
            codes = ["<code>" + build.esc(p) + "</code>" for p in CLAUDE_PATHS]
            paths = c["common.list_sep"].join(codes[:2]) + c["summary.list_and"] + codes[2]
            want = build.esc(PATHS_SENTENCE[lang]).replace("{agent}", "Claude Code").replace("{paths}", paths)
            want = re.escape(want).replace(r"\{n\}", r"\d+").replace(r"\{k\}", r"\d+")
            self.assertRegex(box, "<p>" + want + "</p>", lang)


if __name__ == "__main__":
    unittest.main()
