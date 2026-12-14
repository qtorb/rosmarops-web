"""Tests for wp/mu-plugins/rosmarops-gtm294-estadisticas.php: on the day of 0.24.0, the program's privacy policy, the
dated line of 18-11 and a few sentences in the posts say that usage statistics are on by default (texts signed by Albert
on 14-12, rosmarops-vigil docs/research/2026-12-14-gtm-294-textos.md §5, §10 and §11).

Run from the repository root:  python3 -m unittest wp/tests/test_gtm294_estadisticas.py   (needs php on PATH)
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
STUB = TESTS / "gtm294-stub.php"
HOME = {"en": "https://rosmarops.com", "es": "https://rosmarops.com/es", "ca": "https://rosmarops.com/ca"}
NEW_LINE = {"en": "Update, 16-12-2026: from version 0.24.0", "es": "Actualización del 16-12-2026: desde la versión 0.24.0",
            "ca": "Actualització del 16-12-2026: des de la versió 0.24.0"}
OLD_LINE = {"en": "Update, 18-11-2026", "es": "Actualización del 18-11-2026", "ca": "Actualització del 18-11-2026"}
PROMISE = {"en": "Your keys and the content of your files never leave your computer.",
           "es": "Tus claves y el contenido de tus ficheros nunca salen de tu ordenador.",
           "ca": "Les teves claus i el contingut dels teus fitxers mai no surten del teu ordinador."}


def fixture():
    out = subprocess.run(["php", str(STUB), HOME["en"], "fixture"], capture_output=True, text=True,
                         env={**os.environ, "GTM294_DB": os.devnull, "GTM294_CONTENT": "/nonexistent"})
    if out.returncode:
        raise RuntimeError(out.stdout + out.stderr)
    return json.loads(out.stdout)


def post(pid, slug, content, status="publish", ptype="post", excerpt="Excerpt.", path=None):
    p = {"ID": pid, "post_name": slug, "post_type": ptype, "post_status": status, "post_title": "Title",
         "post_content": content, "post_excerpt": excerpt, "post_date": "2026-11-01 08:00:00"}
    if path:
        p["path"] = path
    return p


BODY = "<!-- wp:paragraph -->\n<p>Body.</p>\n<!-- /wp:paragraph -->\n"


@unittest.skipUnless(subprocess.run(["which", "php"], capture_output=True).returncode == 0, "needs php")
class Gtm294(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = fixture()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "db.json"
        self.content = Path(self.tmp.name) / "content"
        os.mkdir(self.content)

    def tearDown(self):
        self.tmp.cleanup()

    def site(self, lang):
        """WordPress as it is on the day of 0.24.0: what GTM-181 wrote, and the posts the plan names."""
        f = self.f
        line = f["line"][lang]
        if lang == "en":
            posts = [post(1175, "app", f["policy"]["en"], ptype="page"),
                     post(990, "my-machine-scored-18-of-100", line + BODY),
                     post(1176, "rosmarops-is-out", line + BODY, excerpt="RosmarOps is out for Windows: a local, read-only map. No networking code, no telemetry."),
                     post(1184, "rosmarops-0-3-0", line + BODY, excerpt="RosmarOps 0.3.0 detects more. Still no networking code."),
                     post(1189, "rosmarops-0-4-0", line + BODY),
                     post(1202, "which-keys-can-your-ai-coding-agent-read", line + "<p>RosmarOps shows which keys each agent can read without asking you, and sends nothing.</p>"),
                     post(1300, "whats-new-in-rosmarops-november-2026", BODY),
                     post(1301, "a-git-worktree-is-not-a-sandbox", "<p>Run RosmarOps. Without anything leaving your computer.</p>"),
                     post(1302, "the-accept-everything-button", "<p>It tells you, without anything leaving your computer.</p>"),
                     post(1303, "before-cloning-subagents-skills-mcp", "<p>It only reads: it runs nothing it finds, and nothing leaves your computer.</p>", status="future")]
            meta = {"1189": {"_genesis_description": "RosmarOps 0.4.0 records where each MCP server sends data. Still no networking code."}}
        elif lang == "es":
            posts = [post(1162, "app", f["policy"]["es"], ptype="page"),
                     post(1144, "mi-maquina-saco-un-18-de-100", line + BODY),
                     post(1163, "rosmarops-ya-se-puede-descargar", line + BODY),
                     post(1172, "rosmarops-0-3-0", line + BODY, excerpt="RosmarOps 0.3.0 detecta más. Sigue sin código de red."),
                     post(1177, "rosmarops-0-4-0", line + BODY),
                     post(1191, "que-claves-puede-leer-tu-agente-de-ia", line + "<p>Cada agente que evalúa, y no envía nada.</p>"),
                     post(1250, "novedades-de-rosmarops-noviembre-2026", BODY),
                     post(1251, "servidores-mcp-de-markdown-que-buscaban-credenciales-en-la-nube", "<p>RosmarOps hace ese análisis en tu ordenador, y nada sale de tu equipo sin que tú lo apruebes.</p>"),
                     post(1252, "una-worktree-de-git-no-es-un-sandbox", "<p>Ejecuta RosmarOps. Sin que nada salga de tu ordenador.</p>"),
                     post(1253, "el-boton-de-aceptarlo-todo", "<p>Te lo dice, sin que nada salga de tu ordenador.</p>"),
                     post(1254, "antes-de-clonar-subagentes-skills-mcp", "<p>Solo lee: no ejecuta nada de lo que encuentra, y nada sale de tu ordenador.</p>")]
            meta = {"1163": {"_open_graph_description": "RosmarOps ya se puede descargar. Sin código de red y sin telemetría."},
                    "1177": {"_twitter_description": "RosmarOps 0.4.0 anota adónde envía datos. Sigue sin código de red."}}
        else:
            posts = [post(26, "privadesa", "", ptype="page"),
                     post(60, "app", f["policy"]["ca"], ptype="page", path="privadesa/app"),
                     post(20, "la-meva-maquina-va-treure-un-18-de-100", line + BODY),
                     post(24, "rosmarops-ja-es-pot-descarregar", line + BODY, excerpt="RosmarOps ja és públic. Sense codi de xarxa ni telemetria."),
                     post(37, "rosmarops-0-4-0", line + BODY),
                     post(47, "quines-claus-pot-llegir-el-teu-agent-dia", line + "<p>Cada agent que avalua, i no envia res.</p>"),
                     post(130, "novetats-de-rosmarops-novembre-2026", BODY),
                     post(131, "una-worktree-de-git-no-es-un-sandbox", "<p>Executa RosmarOps. Sense que res surti del teu ordinador.</p>"),
                     post(132, "el-boto-dacceptar-ho-tot", "<p>Te'l diu, sense que res surti del teu ordinador.</p>"),
                     post(133, "abans-de-clonar-subagents-skills-mcp", "<p>Només llegeix: no executa res del que troba, i res no surt del teu ordinador.</p>")]
            meta = {"37": {"_genesis_description": "RosmarOps 0.4.0 anota on envia dades. Continua sense codi de xarxa."}}
        self.db.write_text(json.dumps({"options": {}, "posts": posts, "meta": meta}), encoding="utf-8")

    def run_site(self, lang):
        out = subprocess.run(["php", str(STUB), HOME[lang]], capture_output=True, text=True,
                             env={**os.environ, "GTM294_DB": str(self.db), "GTM294_CONTENT": str(self.content)})
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return json.loads(out.stdout), json.loads(self.db.read_text(encoding="utf-8"))

    def posts(self, db):
        return {p["post_name"] if p["post_type"] == "post" else p["ID"]: p for p in db["posts"]}

    def test_every_site_does_its_whole_plan(self):
        for lang in HOME:
            with self.subTest(lang=lang):
                self.site(lang)
                log, db = self.run_site(lang)
                self.assertFalse([x for x in log if x.startswith(("skipped", "failed"))], log)
                for p in db["posts"]:
                    c = p["post_content"]
                    self.assertNotIn(OLD_LINE[lang], c, p["post_name"])
                    for gone in ("nothing leaves your computer", "anything leaving", "sends nothing", "no envía nada",
                                 "nada sale", "nada salga", "no envia res", "res no surt", "res surti",
                                 "only with your permission</h2>", "solo con tu permiso</h2>", "amb el teu permís</h2>"):
                        self.assertNotIn(gone, c, (p["post_name"], gone))
                    if p["post_type"] == "post" and p["post_name"] != "privadesa" and "Body." in c:
                        self.assertEqual(c.count(NEW_LINE[lang]), 1, p["post_name"])
                        self.assertTrue(c.startswith('<!-- wp:paragraph {"className":"rosmarops-gtm294"} -->'), p["post_name"])
                self.assertTrue((self.content / "rosmarops-private" / f"gtm294-{lang}.log").exists())

    def test_policy_gets_the_signed_sentences_and_a_new_date(self):
        expect = {"en": (1175, "Applies from version 0.24.0", "What it sends, and when", "If you said no before version 0.24.0, they stay off."),
                  "es": (1162, "Vale desde la versión 0.24.0", "Qué envía, y cuándo", "Si dijiste que no antes de la versión 0.24.0, siguen apagadas."),
                  "ca": (60, "Val des de la versió 0.24.0", "Què envia, i quan", "Si vas dir que no abans de la versió 0.24.0, continuen apagades.")}
        for lang, (pid, applies, heading, said_no) in expect.items():
            with self.subTest(lang=lang):
                self.site(lang)
                _, db = self.run_site(lang)
                page = {p["ID"]: p for p in db["posts"]}[pid]
                for s in (applies, heading, said_no, PROMISE[lang], "16"):
                    self.assertIn(s, page["post_content"])
                self.assertNotIn("0.15.0", page["post_content"])
                self.assertEqual(page["post_modified"], "2026-12-16 08:00:00")

    def test_an_edited_policy_is_left_alone(self):
        self.site("en")
        db = json.loads(self.db.read_text(encoding="utf-8"))
        db["posts"][0]["post_content"] = db["posts"][0]["post_content"].replace("Last updated: 18 November 2026.", "Last updated: 1 December 2026.")
        before = db["posts"][0]["post_content"]
        self.db.write_text(json.dumps(db), encoding="utf-8")
        log, db = self.run_site("en")
        self.assertIn("skipped: policy page 1175, sentence 1 found 0 times; nothing written", log)
        self.assertEqual(db["posts"][0]["post_content"], before)

    def test_descriptions_lose_their_last_sentence(self):
        self.site("en")
        _, db = self.run_site("en")
        p = self.posts(db)
        self.assertEqual(p["rosmarops-is-out"]["post_excerpt"], "RosmarOps is out for Windows: a local, read-only map.")
        self.assertEqual(p["rosmarops-0-3-0"]["post_excerpt"], "RosmarOps 0.3.0 detects more.")
        self.assertEqual(db["meta"]["1189"]["_genesis_description"], "RosmarOps 0.4.0 records where each MCP server sends data.")
        self.site("es")
        _, db = self.run_site("es")
        self.assertEqual(db["meta"]["1163"]["_open_graph_description"], "RosmarOps ya se puede descargar.")

    def test_sentences_follow_the_signed_pattern(self):
        self.site("en")
        _, db = self.run_site("en")
        p = self.posts(db)
        self.assertIn("Without your keys leaving your computer.", p["a-git-worktree-is-not-a-sandbox"]["post_content"])
        self.assertIn("without your keys leaving your computer", p["the-accept-everything-button"]["post_content"])
        self.assertIn(", and never sends your keys.", p["which-keys-can-your-ai-coding-agent-read"]["post_content"])
        self.assertIn("and your keys never leave your computer.", p["before-cloning-subagents-skills-mcp"]["post_content"])
        self.assertEqual(p["before-cloning-subagents-skills-mcp"]["post_status"], "future")
        self.site("es")
        _, db = self.run_site("es")
        self.assertIn("y tus claves nunca salen de tu equipo.", self.posts(db)["servidores-mcp-de-markdown-que-buscaban-credenciales-en-la-nube"]["post_content"])

    def test_runs_once(self):
        self.site("ca")
        self.run_site("ca")
        first = self.db.read_text(encoding="utf-8")
        log, _ = self.run_site("ca")
        self.assertIsNone(log)
        self.assertEqual(json.loads(self.db.read_text(encoding="utf-8"))["posts"], json.loads(first)["posts"])

    def test_a_post_that_differs_is_logged_not_written(self):
        self.site("en")
        db = json.loads(self.db.read_text(encoding="utf-8"))
        for p in db["posts"]:
            if p["post_name"] == "my-machine-scored-18-of-100":
                p["post_content"] = BODY  # someone removed the line of 18-11
        self.db.write_text(json.dumps(db), encoding="utf-8")
        log, db = self.run_site("en")
        self.assertIn("skipped: post 990 my-machine-scored-18-of-100 has the line of 18-11 0 times; nothing written", log)
        self.assertEqual(self.posts(db)["my-machine-scored-18-of-100"]["post_content"], BODY)

    def test_other_sites_do_nothing(self):
        self.site("en")
        out = subprocess.run(["php", str(STUB), "https://example.com"], capture_output=True, text=True,
                             env={**os.environ, "GTM294_DB": str(self.db), "GTM294_CONTENT": str(self.content)})
        self.assertEqual(out.stdout.strip(), "null")


if __name__ == "__main__":
    unittest.main()
