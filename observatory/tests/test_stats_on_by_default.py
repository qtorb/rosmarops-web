"""From 0.24.0 RosmarOps sends usage statistics by default (texts signed by Albert on 14-12, rosmarops-vigil
docs/research/2026-12-14-gtm-294-textos.md). No page the site serves may still say that nothing leaves the computer
without permission, or that usage statistics are only sent if you turn them on.

Run from the repository root:  python3 -m unittest observatory/tests/test_stats_on_by_default.py
"""

import re
import unittest
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
GONE = [
    "Nothing leaves without your permission", "Nada sale sin tu permiso", "Res no surt sense el teu permís",
    "Nothing leaves your devices unless you approve it", "Nada sale de tus dispositivos", "Res no surt dels teus dispositius",
    "nothing leaves your computer unless you approve it", "nada sale de tu ordenador sin tu aprobación",
    "res no surt del teu ordinador sense la teva aprovació",
    "What it reads from your computer doesn't leave", "Nothing it reads on your computer leaves",
    "Lo que lee de tu ordenador no sale", "El que llegeix del teu ordinador no surt",
    "It sends nothing unless you approve it", "No envía nada sin que tú lo apruebes", "No envia res sense que tu ho aprovis",
    "the program sends nothing unless", "el programa no envía nada sin", "el programa no envia res sense",
    "connects to nothing", "no se conecta a nada", "no es connecta a res",
    "doesn't connect to anything without your permission", "no se conecta a nada sin tu permiso",
    "if you say yes when it asks", "si dices que sí cuando te lo pregunta", "si dius que sí quan t'ho pregunta",
    "Usage statistics, if you turn them on", "Estadísticas de uso, si las activas", "Estadístiques d'ús, si les actives",
    "y estadísticas de uso, si las activas", "i estadístiques d’ús, si les actives",
    "if the person accepts usage statistics", "si la persona acepta las estadísticas", "si la persona accepta les estadístiques",
    "By default, never.", "Por defecto, nunca.", "Per defecte, mai.",
    "only with permission: results to your space, problem reports, usage statistics",
]
# Pages that may quote an old sentence on purpose: none today. The video transcripts keep the narration as recorded,
# and their pages say so with the dated line (videos_pages.STATS_UPDATE).
TRANSCRIPT = re.compile(r"<details><summary>(Transcript|Transcripción|Transcripció)</summary>.*?</details>", re.S)


class StatsOnByDefault(unittest.TestCase):
    def test_no_page_keeps_an_old_sentence(self):
        bad = []
        for f in list(SITE.rglob("*.html")) + list(SITE.rglob("*.txt")) + list(SITE.rglob("*.svg")):
            if "observatory/raw" in str(f) or "sample-report" in f.name:
                continue  # the sample report is the program's own output: it changes when 0.24.0 regenerates it
            text = TRANSCRIPT.sub("", f.read_text(encoding="utf-8", errors="replace"))
            if f.name == "llms-full.txt":
                text = re.sub(r"Hi, I'm Rosmary.*?See you next week\.", "", text, flags=re.S)
            for s in GONE:
                if s in text:
                    bad.append((str(f.relative_to(SITE)), s))
        self.assertEqual(bad, [])

    def test_the_new_promise_is_on_the_homes(self):
        for path, s in [("index.html", "Your keys never leave"), ("es/index.html", "Tus claves no salen nunca"),
                        ("ca/index.html", "Les teves claus no surten mai")]:
            html = (SITE / path).read_text(encoding="utf-8")
            self.assertIn(s, html)
            self.assertIn("<code>rosmarops usage off</code>", html)


if __name__ == "__main__":
    unittest.main()
