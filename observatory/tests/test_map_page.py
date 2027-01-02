"""GTM-138: the Observatory map page (observatory/map_page.py): phrases, rules, and its publication (Albert, 12-11).

Run from the repository root:  python3 -m unittest observatory/tests/test_map_page.py
"""

import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "observatory"))
import map_page as mp  # noqa: E402

PAGES = {l: ROOT / "site" / p.strip("/") / "index.html" for l, p in mp.MAP_PATH.items()}


class Phrases(unittest.TestCase):
    def test_every_inputs_code_of_the_release_has_a_phrase(self):
        # A new code without a row in the table makes this fail, so the advisor writes its phrase (GTM-138).
        ep, _, cat = mp.load()
        self.assertEqual(mp.missing_phrases(ep, cat["phrases"]), [])

    def test_a_code_without_phrase_is_reported_and_shown_without_one(self):
        ep, _, cat = mp.load()
        ep = copy.deepcopy(ep)
        a = ep["agents"][0]
        a["axes"]["autonomy"]["inputs"] = ["brand_new_code"] + a["axes"]["autonomy"]["inputs"]
        self.assertEqual(mp.missing_phrases(ep, cat["phrases"]), ["brand_new_code"])
        self.assertIsNone(mp.top_phrase(a, ep["weights"], "es", cat["phrases"]))


class Rules(unittest.TestCase):
    W = {"autonomy": 2, "reach": 2, "contagion": 2, "delegation": 1, "opacity": 1, "complexity": 1}
    P = {"x": {"es": "x"}, "y": {"es": "y"}, "z": {"es": "z"}}

    def agent(self, **levels):
        return {"product": "p", "evaluated": True,
                "axes": {k: ({"level": None, "no_data": "x"} if v is None else {"level": v[0], "inputs": v[1]}) for k, v in levels.items()}}

    def test_top_phrase_weight_times_level_then_tie_order(self):
        a = self.agent(autonomy=(1, ["x"]), delegation=(3, ["y"]), complexity=None)
        self.assertEqual(mp.top_phrase(a, self.W, "es", self.P), "y")  # 3x1 beats 1x2
        a = self.agent(reach=(2, ["x"]), autonomy=(2, ["y"]))
        self.assertEqual(mp.top_phrase(a, self.W, "es", self.P), "y")  # tie: autonomy before reach
        a = self.agent(autonomy=(0, []), reach=(0, []))
        self.assertIsNone(mp.top_phrase(a, self.W, "es", self.P))

    def test_who_decides(self):
        a = {"axes": {"autonomy": {"level": 3, "inputs": ["reads_files:machine", "writes_files"]},
                      "contagion": {"level": 3, "inputs": ["C3:instructions"]},
                      "delegation": {"level": 3, "inputs": ["writes_files:model"]}}}
        got = {act[0]: mp.decider(a, act) for act in mp.ACTIONS}
        self.assertEqual(got, {"reads_files": "nobody", "writes_files": "model", "runs_commands": "you",
                               "sends_out": "you", "changes_other_agents": "nobody"})


class PublishedPage(unittest.TestCase):
    def test_indexable_and_cta(self):
        for lang, f in PAGES.items():
            html = f.read_text(encoding="utf-8")
            self.assertNotIn('name="robots"', html, lang)
            self.assertIn(f'{mp.DOWNLOAD[lang]}?from=observatory-map"', html, lang)
            self.assertEqual(html.count('class="m-row"'), 16, lang)  # 16 agents with a factory score since 0.30.0 (+ Muse Code, Shannon, Strix: 0.28.0; ARTEX: 0.30.0)
            title = json.loads(mp.MAP_TEXTS.read_text(encoding="utf-8"))["texts"][lang]["title"]
            self.assertIn(f"<title>{title}</title>", html.replace("&#x27;", "'"), lang)
            self.assertIn(f'<meta property="og:title" content="{title}">', html.replace("&#x27;", "'"), lang)
            for l, p in mp.MAP_PATH.items():  # links between languages
                self.assertIn(f'<link rel="alternate" hreflang="{l}" href="https://rosmarops.com{p}">', html, (lang, l))

    def test_in_sitemap_llms_and_linked_from_home_and_observatory(self):
        sitemap = (ROOT / "site" / "sitemap-pages.xml").read_text(encoding="utf-8")
        for p in mp.MAP_PATH.values():
            self.assertIn(f"<loc>https://rosmarops.com{p}</loc>", sitemap)
        self.assertIn(mp.MAP_PATH["en"], (ROOT / "site" / "llms.txt").read_text(encoding="utf-8"))
        homes = {"en": "site/index.html", "es": "site/es/index.html", "ca": "site/ca/index.html"}
        obs = {"en": "site/observatory/index.html", "es": "site/es/observatorio/index.html", "ca": "site/ca/observatori/index.html"}
        for lang, p in mp.MAP_PATH.items():
            for f in (homes[lang], obs[lang]):
                self.assertIn(f'href="{p}"', (ROOT / f).read_text(encoding="utf-8"), (lang, f))

    def test_what_waits_for_the_engine_is_not_shown(self):
        cat = json.loads(mp.MAP_TEXTS.read_text(encoding="utf-8"))
        for lang, f in PAGES.items():
            html = f.read_text(encoding="utf-8")
            T = cat["texts"][lang]
            for k in ("b5.shares", "b5.fix", "b5.fix.after.label", "b5.fix.none", "b5.shares.none"):
                self.assertNotIn(T[k], html, (lang, k))
            self.assertNotIn(T["b5.sources"].split("{")[0].strip(), html, lang)


class StableAnchors(unittest.TestCase):
    """GTM-145 (Albert, 12-11 23:50): each row has the agent's Observatory id as a stable anchor; the Claude Code and
    Hermes Agent pages link to it; three agents have their own title, none longer than 65 characters."""

    FICHAS = {"en": "site/observatory/{}/index.html", "es": "site/es/observatorio/{}/index.html",
              "ca": "site/ca/observatori/{}/index.html"}

    def test_rows_have_the_agent_id_and_it_does_not_depend_on_the_order(self):
        ep, _, _ = mp.load()
        want = sorted(mp.AGENT_FILE.get(a["product"], a["product"]) for a in ep["agents"] if a.get("evaluated"))
        for lang, f in PAGES.items():
            ids = re.findall(r'<button class="m-row" id="([^"]+)"', f.read_text(encoding="utf-8"))
            self.assertEqual(sorted(ids), want, lang)
            self.assertNotIn("m-d", "".join(ids), lang)

    def test_the_two_pages_link_to_their_row_and_the_others_do_not(self):
        for lang, tpl in self.FICHAS.items():
            map_html = PAGES[lang].read_text(encoding="utf-8")
            for agent in ("claude-code", "hermes-agent", "kanvas", "cursor"):
                html = (ROOT / tpl.format(agent)).read_text(encoding="utf-8")
                links = re.findall(r'href="' + re.escape(mp.MAP_PATH[lang]) + r'#([^"]+)"', html)
                if agent in ("claude-code", "hermes-agent"):
                    self.assertEqual(links, [agent], (lang, agent))
                    self.assertIn(f'<button class="m-row" id="{agent}"', map_html, (lang, agent))
                else:
                    self.assertEqual(links, [], (lang, agent))

    def test_signed_titles_fit(self):
        import html as h
        for lang, tpl in self.FICHAS.items():
            for agent in ("claude-code", "hermes-agent", "kanvas"):
                page = (ROOT / tpl.format(agent)).read_text(encoding="utf-8")
                title = h.unescape(re.search(r"<title>([^<]*)</title>", page).group(1))
                self.assertLessEqual(len(title), 65, (lang, agent, title))
                self.assertNotIn("RosmarOps", title, (lang, agent))


class ShareImage(unittest.TestCase):
    def test_each_language_shares_its_own_map_image(self):
        # GTM-152: observatory/map_social.py makes them; no agent data in them, so they don't go stale.
        for lang, f in PAGES.items():
            html = f.read_text(encoding="utf-8")
            self.assertIn(f'<meta property="og:image" content="https://rosmarops.com/assets/brand/observatory/map-social-{lang}.png">', html, lang)
            self.assertIn('<meta property="og:image:alt"', html, lang)
            self.assertTrue((ROOT / "site" / "assets" / "brand" / "observatory" / f"map-social-{lang}.png").is_file(), lang)
        other = (ROOT / "site" / "observatory" / "index.html").read_text(encoding="utf-8")
        self.assertIn("observatory-social.png", other)


if __name__ == "__main__":
    unittest.main()


class ChangesOtherAgents(unittest.TestCase):
    """GTM-247: the paragraph after b1.lead answers who can change other agents' settings or instructions, with the
    rule of the «Who decides» card (decider() for changes_other_agents) and the Observatory's «a, b and c»."""
    T = json.loads(mp.MAP_TEXTS.read_text(encoding="utf-8"))["texts"]
    SEP = {"en": (", ", " and "), "es": (", ", " y "), "ca": (", ", " i ")}

    def agent(self, product, contagion=(), delegation=()):
        return {"product": product, "evaluated": True,
                "axes": {"contagion": {"level": 1, "inputs": list(contagion)}, "delegation": {"level": 1, "inputs": list(delegation)}}}

    def line(self, agents, lang="en"):
        return mp.changes_line(agents, {a["product"]: a["product"].upper() for a in agents}, self.T[lang], *self.SEP[lang])

    def test_two_or_more_nobody_then_model(self):
        ags = [self.agent("a", ["C3:config"]), self.agent("b", ["C3:instructions"]), self.agent("c", ["C3:config"]),
               self.agent("m", ["C3:config"], ["changes_other_agents:model"]), self.agent("y", ["C1:x"])]
        for lang in ("en", "es", "ca"):
            T, (sep, last) = self.T[lang], self.SEP[lang]
            want = (T["b1.changes.nobody"].replace("{agents}", "A" + sep + "B" + last + "C") + " "
                    + T["b1.changes.model"].replace("{agents}", "M"))
            self.assertEqual(self.line(ags, lang), want)

    def test_one_nobody_uses_the_singular_and_no_model_says_nothing(self):
        ags = [self.agent("a", ["C3:instructions"]), self.agent("y")]
        for lang in ("en", "es", "ca"):
            self.assertEqual(self.line(ags, lang), self.T[lang]["b1.changes.nobody.one"].replace("{agent}", "A"))

    def test_no_nobody_leaves_only_model_and_none_leaves_no_paragraph(self):
        ags = [self.agent("m", delegation=["changes_other_agents:model"]), self.agent("n", ["C3:config"], ["changes_other_agents:model"])]
        self.assertEqual(self.line(ags), self.T["en"]["b1.changes.model"].replace("{agents}", "M and N"))
        self.assertIsNone(self.line([self.agent("y", ["C1:x"])]))

    def test_same_as_each_card(self):
        ep, fs, _ = mp.load()
        act = next(a for a in mp.ACTIONS if a[0] == "changes_other_agents")
        nobody, model = mp.changes_groups(ep["agents"])
        self.assertTrue(all(mp.decider(a, act) == "nobody" for a in nobody))
        self.assertTrue(all(mp.decider(a, act) == "model" for a in model))
        self.assertEqual(len(nobody) + len(model), sum(mp.decider(a, act) != "you" for a in ep["agents"]))

    def test_the_committed_page_has_it_after_the_lead(self):
        for lang, f in PAGES.items():
            s = f.read_text(encoding="utf-8")
            self.assertRegex(s, r'<p class="m-lead">[^<]*</p>\n<p class="m-lead m-changes">[^<]+</p>\n</div>', lang)

    def test_no_safe_in_the_notice(self):
        words = re.compile(r"\b(safe|seguro|segura|segur|protege|protects|protegeix)\b", re.I)
        for lang in ("en", "es", "ca"):
            self.assertIsNone(words.search(self.T[lang]["b1.notice"]), lang)
            self.assertIsNone(words.search(self.T[lang]["b2.agent2.i"]), lang)
            draft = (ROOT / "wp" / "drafts" / f"mapa-agentes-{lang}.html").read_text(encoding="utf-8").split("\n")
            self.assertEqual(draft[63], "<p>" + self.T[lang]["b1.notice"] + "</p>")


class AgentInPhrase(unittest.TestCase):
    """Block 539: reviewer_model_permits is a whole sentence that names the agent, as in the program's catalog."""

    def test_signed_texts_and_the_agent_name(self):
        cat = json.loads((ROOT / "observatory/i18n/map.json").read_text(encoding="utf-8"))
        ph = cat["phrases"]["reviewer_model_permits"]
        self.assertEqual(ph["en"], "Depends on {agent}'s reviewer allowing the step. The reviewer is another AI model, "
                                   "not a person, and RosmarOps cannot predict its decision.")
        self.assertEqual(ph["es"], "Depende de que el revisor de {agent} permita el paso. El revisor es otro modelo de IA, "
                                   "no una persona, y RosmarOps no puede prever qué decidirá.")
        self.assertEqual(ph["ca"], "Depèn que el revisor de {agent} permeti el pas. El revisor és un altre model d'IA, "
                                   "no una persona, i RosmarOps no pot preveure què decidirà.")
        got = mp.phrase("reviewer_model_permits", "en", cat["phrases"], "Antigravity CLI")
        self.assertTrue(got.startswith("Depends on Antigravity CLI's reviewer"))
        self.assertFalse(got.endswith("."))  # the page adds its own full stop
        self.assertNotIn("{agent}", got)
        self.assertEqual(mp.phrase("writes_files", "en", cat["phrases"], "X"), "writes files without asking you")

    def test_mid_sentence_lowers_only_the_first_letter(self):
        # Block 540: in «Example: {agent}, {phrase}.» a phrase that starts with a capital loses only that capital.
        cat = json.loads((ROOT / "observatory/i18n/map.json").read_text(encoding="utf-8"))
        es = mp.phrase("reviewer_model_permits", "es", cat["phrases"], "Antigravity CLI")
        self.assertEqual(mp.mid_sentence(es), "depende de que el revisor de Antigravity CLI permita el paso. El revisor es "
                                              "otro modelo de IA, no una persona, y RosmarOps no puede prever qué decidirá")
        self.assertEqual(mp.mid_sentence("writes files without asking you"), "writes files without asking you")
        ep = {"agents": [{"product": "antigravity-cli", "evaluated": True,
                          "axes": {"opacity": {"level": 3, "inputs": ["reviewer_model_permits"]}}}]}
        name, ph = mp.axis_example(ep["agents"], "opacity", {"antigravity-cli": "Antigravity CLI"}, "en", cat["phrases"])
        self.assertEqual(mp.mid_sentence(ph)[0], "d")
