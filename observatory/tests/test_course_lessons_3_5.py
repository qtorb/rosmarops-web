"""GTM-274 (signed by Albert, 5-12 14:19; vigil docs/research/2026-12-06-curso-lecciones-3-4-5.md; the advisor's answer
to the stop, 5-12 18:15): lessons 3, 4 and 5 of the course, lesson 2's new step 5 sentence and button, and Academy.

    python3 -m unittest observatory/tests/test_course_lessons_3_5.py
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import academy  # noqa: E402
import course_pages  # noqa: E402

ALL = course_pages.load_all()
NEW = ("what-can-be-known", "how-its-measured", "why-trust-it")
LANGS = ("en", "es", "ca")
SITE = ROOT / "site"


def served(path):
    return (SITE / path.strip("/") / "index.html").read_text(encoding="utf-8")


class Lessons(unittest.TestCase):
    def test_five_lessons_in_order_with_their_addresses(self):
        self.assertEqual(course_pages.LESSONS[2:], NEW)
        self.assertEqual(ALL["what-can-be-known"]["path"]["es"], "/es/curso/lo-que-se-puede-saber/")
        self.assertEqual(ALL["how-its-measured"]["path"]["en"], "/course/how-its-measured/")
        self.assertEqual(ALL["why-trust-it"]["path"]["ca"], "/ca/curs/per-que-fiar-te/")

    def test_same_shape_in_three_languages(self):
        def shape(x):
            return {k: shape(v) for k, v in x.items()} if isinstance(x, dict) else [shape(v) for v in x] if isinstance(x, list) else type(x).__name__
        for n in NEW:
            self.assertEqual(shape(ALL[n]["es"]), shape(ALL[n]["en"]), n)
            self.assertEqual(shape(ALL[n]["es"]), shape(ALL[n]["ca"]), n)

    def test_still_images_are_stacked_cards_without_img(self):
        for n in NEW:
            for lang in LANGS:
                s = served(ALL[n]["path"][lang])
                main = s[s.index("<main"):s.index("</main>")]
                self.assertNotIn("<img", main.split('class="cs-step" id="p3"')[1].split('id="p4"')[0])
                self.assertIn('<div class="cs-cards cs-stack">', main)
                for c in ALL[n][lang]["try"]["still"]["cards"]:
                    self.assertIn(f'<span class="cs-l">{course_pages.esc(c[0])}</span><h3>{course_pages.esc(c[1])}</h3>', main)
                for note in ALL[n][lang]["try"]["still"]["notes"]:
                    self.assertIn(f'<p class="cs-note">{course_pages.fmt(note)}</p>', main)

    def test_the_game_is_one_answer_per_card(self):
        for n in NEW:
            for lang in LANGS:
                G = ALL[n][lang]["check"]["game"]
                self.assertEqual(G["exclusive"], list(range(len(G["options"]))))
                self.assertEqual(len(G["items"]), 6)
                self.assertTrue(all(len(i["answer"]) == 1 for i in G["items"]))
                self.assertIn("{source}", G["source"])
                self.assertEqual(len(ALL[n][lang]["check"]["test"]["items"]), 4)

    def test_english_uses_english_quotes_and_the_points_sentence(self):
        for n in NEW:
            self.assertNotIn("«", json.dumps(ALL[n]["en"], ensure_ascii=False))
        self.assertTrue(ALL["how-its-measured"]["en"]["idea"]["para"][0].startswith(
            "Think of a driving licence with points, as in Spain or France: you start with a set of points, each offence takes "
            "some away, and serious ones take more."))

    def test_lesson_5_lead_is_the_reviewed_one(self):
        self.assertIn("Para hacer su trabajo, lee lo mismo que buscaría quien quiere robarte las claves.", ALL["why-trust-it"]["es"]["lead"])

    def test_lesson_2(self):
        btn = {"es": "Siguiente: Lección 3 · Lo que se puede saber y lo que no",
               "en": "Next: Lesson 3 · What can be known and what can't",
               "ca": "Següent: Lliçó 3 · El que es pot saber i el que no"}
        for lang in LANGS:
            T = ALL["the-chain"][lang]
            self.assertEqual(T["take"]["button"], btn[lang])
            self.assertIn("Supuestos del análisis ›" if lang != "en" else "Analysis assumptions ›", T["computer"]["none"])
            s = served(ALL["the-chain"]["path"][lang])
            self.assertIn(f'href="{ALL["what-can-be-known"]["path"][lang]}">{course_pages.esc(btn[lang])}</a>', s)

    def test_academy_lists_five_lessons(self):
        a = academy.load()
        for lang in LANGS:
            s = served(a["path"][lang])
            self.assertNotIn("cs-pill-soon", s)
            for n in course_pages.LESSONS:
                self.assertIn(f'<a class="cs-lesson" href="{ALL[n]["path"][lang]}">', s)
            self.assertTrue(a[lang]["course.meta"].startswith(("5 lessons", "5 lecciones", "5 lliçons")))

    def test_no_horizontal_scroll_rules(self):
        css = (SITE / "assets" / "course" / "chain.css").read_text(encoding="utf-8")
        self.assertIn(".cs-cards.cs-stack{grid-template-columns:1fr", css)
        self.assertIn(".course .cs-see-list code{white-space:normal}", css)


if __name__ == "__main__":
    unittest.main()
