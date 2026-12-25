"""Control Baseline: the results still waiting for their day are announced on the criterion page (GTM-244, texts
signed by Albert 29-11 06:56)."""
import copy
import html
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import build  # noqa: E402
import minimum  # noqa: E402

INTRO = {
    "en": "The first results come out on {first}. Before that, each vendor sees its result and has 14 days to correct it. These are the vendors we have notified:",
    "es": "Los primeros resultados salen el {first}. Antes, cada fabricante ve su resultado y tiene 14 días para corregirlo. Estos son los fabricantes avisados:",
    "ca": "Els primers resultats surten el {first}. Abans, cada fabricant veu el seu resultat i té 14 dies per corregir-lo. Aquests són els fabricants avisats:",
}
# GTM-280: once results are out above the announcement, «the next results».
INTRO_NEXT = {
    "en": "The next results come out on {first}. Before that, each vendor sees its result and has 14 days to correct it. These are the vendors we have notified:",
    "es": "Los próximos resultados salen el {first}. Antes, cada fabricante ve su resultado y tiene 14 días para corregirlo. Estos son los fabricantes avisados:",
    "ca": "Els propers resultats surten el {first}. Abans, cada fabricant veu el seu resultat i té 14 dies per corregir-lo. Aquests són els fabricants avisats:",
}
ITEM = {
    "en": "{candidate}{plan} · notified on {notified} · published on {publish} · {notice}",
    "es": "{candidate}{plan} · avisado el {notified} · se publica el {publish} · {notice}",
    "ca": "{candidate}{plan} · avisat el {notified} · es publica el {publish} · {notice}",
}
NOTICE = {"en": ("public notice", "by email"), "es": ("aviso público", "por correo"), "ca": ("avís públic", "per correu")}


def cat(lang):
    return json.loads((ROOT / "observatory" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))


def result(rid, name, publish, plan="Pro", via="github_issue", url="https://example.org/issues/1", met=2, total=5,
           measured="2026-11-25", runs_on="vendor_cloud"):
    return {"candidate": {"id": rid, "name": name}, "tested_plan": plan, "measured_at": measured, "met": met,
            "applies": {"runs_on": {"value": runs_on}},
            "total": total, "passes": False, "criteria": [{"id": "M1", "answer": "no_answer"}],
            "vendor": {"notified_at": "2026-11-26", "notified_via": via, "notice_url": url, "publish_after": publish}}


PLAN = {"en": " · {plan} plan", "es": " · plan {plan}", "ca": " · pla {plan}"}


def waiting_today():
    """The ids still waiting for their day on the committed site (built for today, UTC)."""
    import datetime
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    return {r["candidate"]["id"] for r in minimum.pending(minimum.load(), today)}


def published_today():
    import datetime
    return minimum.published(minimum.load(), datetime.datetime.now(datetime.timezone.utc).date().isoformat())
NOTIFIED = {"en": "notified on", "es": "avisado el", "ca": "avisat el"}


class Texts(unittest.TestCase):
    def test_plan_only_in_the_vendors_cloud(self):
        """Block 270: an installed result (user_machine) with a tested_plan shows no plan; one in the vendor's cloud does."""
        for lang in ("en", "es", "ca"):
            t = build.T(cat(lang))
            out = build.min_upcoming_html(lang, t, [result("s", "Selfhost", "2026-12-10", plan="self-hosted", runs_on="user_machine"),
                                                   result("c", "Cloudy", "2026-12-10", plan="Starter")])
            self.assertNotIn("self-hosted", out)
            self.assertIn("Selfhost · " + NOTIFIED[lang], out)
            self.assertIn("Cloudy" + PLAN[lang].replace("{plan}", "Starter") + " · ", out)

    def test_n8n_installed_has_no_plan_on_the_committed_page(self):
        pages = {"en": ("site/observatory/control-baseline/index.html", "n8n · notified on"),
                 "es": ("site/es/observatorio/minimo-de-control/index.html", "n8n · avisado el"),
                 "ca": ("site/ca/observatori/minim-de-control/index.html", "n8n · avisat el")}
        waiting = "n8n" in waiting_today()  # GTM-280: from its day on, n8n is in the table, not in the announcement
        for lang, (f, want) in pages.items():
            s = html.unescape((ROOT / f).read_text(encoding="utf-8"))
            (self.assertIn if waiting else self.assertNotIn)(want, s, lang)
            self.assertNotIn("self-hosted", s, lang)

    def test_candidate_names_with_brackets_get_no_second_pair(self):
        """Block 268: a candidate name that already has brackets is followed by « · plan …», never by «(…) (…)»."""
        want = {"es": ["Dify (cloud) · plan Professional", "n8n (Cloud) · plan Starter", "Microsoft Copilot Autopilot · plan Frontier (preview)"],
                "en": ["Dify (cloud) · Professional plan", "n8n (Cloud) · Starter plan", "Microsoft Copilot Autopilot · Frontier (preview) plan"],
                "ca": ["Dify (cloud) · pla Professional", "n8n (Cloud) · pla Starter", "Microsoft Copilot Autopilot · pla Frontier (preview)"]}
        # GTM-280: each line is in the announcement only while its result waits; the same order in the three languages.
        ids = ["dify-cloud", "n8n-cloud", "copilot-autopilot"]
        waiting = waiting_today()
        pages = {"en": "site/observatory/control-baseline/index.html", "es": "site/es/observatorio/minimo-de-control/index.html",
                 "ca": "site/ca/observatori/minim-de-control/index.html"}
        for lang, f in pages.items():
            s = html.unescape((ROOT / f).read_text(encoding="utf-8"))
            for rid, w in zip(ids, want[lang]):
                (self.assertIn if rid in waiting else self.assertNotIn)(w, s, lang)
            self.assertNotIn(") (", s, lang)

    def test_literal(self):
        for lang in ("en", "es", "ca"):
            c = cat(lang)
            self.assertEqual(c["minimum.upcoming.intro"], INTRO[lang])
            self.assertEqual(c["minimum.upcoming.intro.next"], INTRO_NEXT[lang])
            self.assertEqual(c["minimum.upcoming.item"], ITEM[lang])
            self.assertEqual(c["minimum.upcoming.plan"], PLAN[lang])  # block 268: no second pair of brackets
            self.assertEqual((c["minimum.upcoming.notice.public"], c["minimum.upcoming.notice.email"]), NOTICE[lang])


class Pending(unittest.TestCase):
    def test_only_later_than_today_latest_file_ordered(self):
        a_old = result("a", "Zeta", "2026-12-11", measured="2026-11-20")
        a_new = result("a", "Zeta", "2026-12-11", measured="2026-11-25")
        b = result("b", "alpha", "2026-12-11")
        c = result("c", "Beta", "2026-12-10")
        done = result("d", "Done", "2026-11-28")
        got = minimum.pending([(None, x) for x in (a_old, b, c, done, a_new)], "2026-11-29")
        self.assertEqual([r["candidate"]["id"] for r in got], ["c", "b", "a"])
        self.assertIs(got[2], a_new)
        # on its day it is no longer pending
        self.assertEqual(minimum.pending([(None, c)], "2026-12-10"), [])


class Section(unittest.TestCase):
    def setUp(self):
        self.t = {lang: build.T(cat(lang)) for lang in ("en", "es", "ca")}

    def test_zero_pending_is_as_before(self):
        for lang, t in self.t.items():
            self.assertEqual(build.min_criterion_results(lang, t, [], []), build.min_results_html(lang, t, []))
            self.assertIn(html.escape(cat(lang)["minimum.r.empty"]), build.min_criterion_results(lang, t, [], []))

    def test_pending_without_published(self):
        pend = [result("x", "Xprod", "2026-12-10", plan="", via="email", url=None),
                result("y", "Yprod", "2026-12-11", plan=None)]
        for lang, t in self.t.items():
            out = build.min_criterion_results(lang, t, [], pend)
            c = cat(lang)
            self.assertNotIn(html.escape(c["minimum.r.empty"]), out)
            self.assertTrue(out.startswith("<p>" + html.escape(INTRO[lang]).replace("{first}", t.date("2026-12-10")) + "</p>"))
            items = re.findall(r"<li>(.*?)</li>", out)
            self.assertEqual(len(items), 2)
            self.assertTrue(items[0].startswith("Xprod · "), items[0])  # empty plan: no «()»
            self.assertTrue(items[0].endswith(" · " + html.escape(NOTICE[lang][1])))
            self.assertNotIn("()", out)
            self.assertIn('<ul class="plain">', out)
            self.assertNotIn("<table", out)

    def test_published_first_then_announcement(self):
        # a real result from the data, as if its day had come
        pub = copy.deepcopy(json.loads(sorted((ROOT / "observatory/data/minimum/paperclip").glob("*.json"))[-1].read_text(encoding="utf-8")))
        pend = [result("q", "Qprod", "2026-12-10", plan="Starter")]
        for lang, t in self.t.items():
            table = build.min_results_html(lang, t, [pub])
            out = build.min_criterion_results(lang, t, [pub], pend)
            self.assertTrue(out.startswith(table))
            # GTM-280: under a table of results, «the next results», never «the first results»
            self.assertIn("<p>" + html.escape(INTRO_NEXT[lang]).replace("{first}", t.date("2026-12-10")) + "</p>", out)
            self.assertNotIn(html.escape(INTRO[lang]).split("{first}")[0], out)
            self.assertLess(out.index("<table"), out.index(html.escape(INTRO_NEXT[lang])[:20]))
            self.assertIn("Qprod" + PLAN[lang].replace("{plan}", "Starter") + " · ", out)
            self.assertIn('<a href="https://example.org/issues/1">' + html.escape(NOTICE[lang][0]) + "</a>", out)

    def test_no_result_field_in_the_announcement(self):
        pend = [result("x", "Xprod", "2026-12-10", met=4, total=7)]
        for lang, t in self.t.items():
            out = build.min_upcoming_html(lang, t, pend)
            text = re.sub(r"<[^>]+>", "", out)
            for bad in ("4", "7", "M1", "no_answer", cat(lang)["minimum.r.count"].split("{")[0].strip() or "of"):
                if bad in ("4", "7"):
                    self.assertNotRegex(text, r"\b%s\b" % bad)
                else:
                    self.assertNotIn(bad, text)


class BuiltPage(unittest.TestCase):
    """The criterion page as built today (site/ is generated in the same PR)."""

    PAGES = {"en": "site/observatory/control-baseline/index.html", "es": "site/es/observatorio/minimo-de-control/index.html",
             "ca": "site/ca/observatori/minim-de-control/index.html"}

    def test_no_result_field_in_json_ld_or_llms(self):
        for lang, p in self.PAGES.items():
            s = (ROOT / p).read_text(encoding="utf-8")
            for ld in re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
                self.assertNotIn('"met"', ld)
                self.assertNotIn('"criteria"', ld)
        # GTM-280: a count is in the full text only from the day its result is out; llms.txt never carries one.
        self.assertNotRegex((ROOT / "site/llms.txt").read_text(encoding="utf-8"), r"\d of \d criteria")
        s = (ROOT / "site/llms-full.txt").read_text(encoding="utf-8")
        if not published_today():
            self.assertNotRegex(s, r"\d of \d criteria")
        # GTM-308: a product measured again already has its page, with the result that is out; only a product with
        # nothing published yet has no address in the full text.
        for rid in waiting_today() - set(published_today()):
            self.assertNotIn(f"/control-baseline/{rid}/", s)


if __name__ == "__main__":
    unittest.main()
