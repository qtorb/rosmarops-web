# rosmarops-web

Static pages of rosmarops.com that live outside WordPress: the English home (`/`), the Spanish home (`/es/`) and `llms.txt`.

## What answer engines read: `llms.txt`, `llms-full.txt` and structured data (GTM-238)

- **`llms.txt`:** edit `observatory/data/llms.txt`, never `site/llms.txt`. The source keeps the generators' markers (`<!-- agents:scored -->` for the agent lists, rewritten by `observatory/agent_lists.py render`, and `<!-- observatory agents:start -->`, rewritten by the build). The build writes `site/llms.txt` from it without the markers, because a reader of the served text would see them as text. A test fails if the served file contains `<!--`.
  - **To add or remove a line by hand:** edit the source outside the markers and run `python3 observatory/site_check.py --stage`.
  - Lines inside the markers come from the data: the agent files, the standing pages, the templates and the public videos.
- **`llms-full.txt`:** the main pages in one file, in English. Built at the end of `observatory/build.py` by `observatory/llms_full.py`, from the pages already built.
  - Order: home, methodology, FAQ, agent map, Control Baseline, the two family pages, each published result, the three question pages, Academy and the two lessons.
  - Each section has the page's `h1`, `Source:`, `Updated:` when the page has a date (its `dateModified` or `article:modified_time`), and its main text without header, menu, footer or scripts.
  - Elements that sit side by side on the page (buttons, links of the same row, the cells of a table row) are on lines of their own (GTM-238 §8).
  - The only text of its own is the header (vigil `docs/research/2026-11-28-geo-arreglos-web.md` §2).
  - A result that is not published yet has no page, so it is not in the file.
  - The deploy uploads it and sends it to IndexNow with the rest.
- **Structured data:**
  - The agent map, the Control Baseline page, each family page and each result page carry a schema.org `Dataset`, with the RosmarOps Organization as creator and CC BY 4.0 (the licence the Observatory already declares for its data).
  - The map's and the Control Baseline page's `dateModified` is the date the page shows. A family page shows no date, so it has none.
  - The `distribution` of the Control Baseline page and the families lists each published result's `latest.json`; a result page links its own JSON.
  - Academy carries a `Course` with its published lessons.
  - The homes' `SoftwareApplication` gets `softwareVersion` from the version the release workflow copies into `observatory/data/map/` (`rosmarops_version`), and the Microsoft Store and Homebrew addresses in `sameAs`.
  - The homes' `Organization` has the YouTube channel (`https://www.youtube.com/@RosmarOps`) in `sameAs` (block 237).
- **Tests:** `observatory/tests/test_geo.py`.
- **The old site's about page (13-12):** `/sobre-rosmarops/` and `/que-es-rosmarops/`, the previous site's «about» addresses, still listed by search engines, answer 301 to `/es/blog/que-es-rosmarops/` (`rosmarops_old_page_move` in `wp/mu-plugins/rosmarops-retired.php`, only on a 404). The old site was only in Spanish, so there are no other languages to redirect. The deploy checks the redirect from outside.
- **Pull request titles:** public pull requests carry no internal codes (GTM-…, BV-…, BA-…) in the title, because their titles show up in search results.

- Edit files under `site/`. A push to `main` starts the deploy workflow, which waits for Albert's approval in the `production` environment and then uploads only those three files to OVH over SFTP. Nothing else on the server is changed or deleted.
- Every public sentence is verified by the product advisor before it lands here.
- The blogs (`/blog/`, `/es/blog/`) are WordPress and are not managed from this repo.

## The site's own counters (`wp/mu-plugins/rosmarops-downloads.php`)

What the server keeps, with no IP address, cookie, browser data or identifier (the privacy policy in `site/privacy/`, `site/es/privacidad/` and `site/ca/privadesa/` says the same to visitors):

- **Download clicks:** one count per UTC day, source page, language and system (`rosmarops_downloads`). Kept with no time limit. Public at `/wp-json/rosmarops/v1/downloads` (last 400 days). Clicks from robots, the team, and prefetch or prerender requests (`Sec-Purpose`, `Purpose` or `X-Moz`) are redirected but not counted.
  - **People who download (GTM-200):** each row also has `people`. A counted click adds one to it when the visitor's fingerprint of the day (the same one as the visit counter) already has a visit counted today and no click counted today. A click with no visit before it counts as a click, not a person. The fingerprints of today's clicks are kept in `rosmarops_download_prints` (one column), which is emptied at the same day change as the visit fingerprints. The days before the change carry `people: 0`.
  - **Observatory agent pages (GTM-278):** each published page has the download button twice, at the top right below «In short» with `from=observatory-<id>-top` and at the bottom in the RosmarOps section with `from=observatory-<id>`, to measure which one is used. Both values are in the counter's closed list, generated by `observatory/build.py`. Since GTM-302 (B5), the bottom one is a sentence naming the agent («Use <agent>? See what it can do on your computer.») and the button «Download RosmarOps», same style and same `from`; review pages (noindex) keep the old button with no `from`.
- **Visits:** one count per UTC day, page, language, kind of referrer and channel (`rosmarops_visits`), and different people per UTC day, language, kind of referrer and channel (`rosmarops_people`, from a fingerprint that only exists that day). Kept with no time limit. Public at `/wp-json/rosmarops/v1/visits` (last 400 days).
  - **What is a page (GTM-314):** a visit is kept under its own address only when the counter recognises the address (`rosmarops_visits_page_exists`): an `index.html` at that address in the site folder, a blog home, a page served from `site/_static/` whose file is there, a page of the daily, or a published WordPress post or page. Blog listings count as the blog home of their language; anything else is `other`, which keeps no address. The pages served from `_static/` are the three «About» pages: their list in the plugin (`ROSMAROPS_VISITS_STATIC`, address and file) is generated by `observatory/build.py` from `ABOUT_PAGES`, not written by hand. From 18-11 (GTM-181 set their WordPress pages to draft) until GTM-314 was deployed, their visits were counted as `other` and cannot be recovered. For people, in Spanish: `docs/measure.md`.
  - **Channel, `via` (GTM-220):** which channel a shared link came through, when the link says so. Add `?via=` to a page address you share: `li` (LinkedIn), `x`, `yt` (YouTube), `mail`, `wa` (WhatsApp), `hn` (Hacker News), `reddit`, `lobsters`, `awesome` (an awesome list) or `qtorb` (qtorb.com), for example `https://rosmarops.com/?via=hn`. Without `via`, the page reads `utm_source=` instead, with the same values. Upper case is fine. Any other value is kept as `other`, and an address with neither as an empty `via`. It is a column of its own: the kind of referrer is kept as before. A person counts with the channel of their first visit of the day. Rows and people from before the change have `via` empty; the first visit or read after the change adds the column to the two tables. Download clicks do not keep the channel: see vigil `docs/research/2026-11-26-gtm-captacion-propuesta.md` and the GTM-220 PR.
  - **AI assistants (GTM-238, block 235):** the kinds of referrer include `chatgpt`, `perplexity`, `claude`, `gemini`, `deepseek` (chat.deepseek.com), `kimi` (kimi.com, kimi.moonshot.cn), `doubao` (doubao.com), `qwen` (chat.qwen.ai, tongyi.aliyun.com) and `copilot` (copilot.microsoft.com). The channels include `chatgpt` and `perplexity`: `utm_source=chatgpt.com` and `utm_source=perplexity.ai`, which those assistants add to their links, are kept under those names. Only the kind or the channel's name is kept, never a domain. The privacy texts list no values and did not change.
  - **Grok (13-12):** `grok` (grok.com) joins the kinds of referrer, because Grok is one of the assistants of the monthly GEO question panel. Same rule: only the kind is kept.
- **What counts as a download click (GTM-240):** a request to `/download` counts only when the browser says it is following a link, opening the address as a page: the request carries the header `Sec-Fetch-Mode: navigate`. Every other request gets the same redirect to the same file; it is just not counted. Browsers that do not send that header (Safari before 16.4, for example) are not counted either.
- **What is not counted, as totals (GTM-240):** one total per UTC day, kind (`visit` or `download`) and reason (`rosmarops_discards`), and nothing else: no page, language, address, fingerprint or browser data. The reasons:
  - visits: `origin` (sent from another site), `robots` (a robot's user agent, or none), `webdriver` (a browser driven by automation: `site/assets/visits/visits.js` then sends only `{"d": "webdriver"}`, with no page, referrer or channel);
  - download clicks: `robots`, `not_navigate` (no `Sec-Fetch-Mode: navigate`).
  The team (`?rosmarops_internal=1`, GTM-126) and prefetch or prerender requests are left out as before and add to no total. Public in the same readings, as a new field `discarded` next to the existing ones, which did not change: `/wp-json/rosmarops/v1/visits` and `/downloads` carry `"discarded": [{"day": "2026-11-29", "origin": n, "robots": n, "webdriver": n}, …]` and `[{"day": …, "robots": n, "not_navigate": n}, …]`, one object per day that has any (last 400 days), every reason at 0 when none. The table is created by the first total written.
- **Hourly totals (GTM-186):** one total per UTC hour for visits and one for download clicks (`rosmarops_hourly`: the hour, `visit` or `download`, and the count; no page, language, referrer, system or anything about the person). Every visit and click counted above also adds one here. Rows older than 48 hours are deleted when a count is written and when the totals are read; there is no scheduled job for it. Public at `/wp-json/rosmarops/v1/hours`: the last 48 hours, oldest first, `[{"hour": "2026-11-19T10:00:00Z", "visits": n, "downloads": n}, …]`, with an hour at 0 when nothing was counted, and `Cache-Control: max-age=60`.

Tests: `wp/tests/test_downloads.py`, `test_visits.py`, `test_hourly.py` and `test_download_people.py` (see `wp/tests/README.md`).

## The glossary (`tools/glossary/`)

The glossary pages (`/glossary/`, `/es/glosario/`, `/ca/glossari/`), the «i» help next to terms and `site/assets/help/glossary.json` all come from one file, `tools/glossary/terms.json`. To add or change a term, edit that file with the signed texts and run `python3 tools/glossary/build.py` by hand, then commit what it changes under `site/`.

- Each term is listed under its `id`. A term can carry `anchors` with its own address per language (for example `#huella-de-una-clave` in Spanish); without it, the address is the `id` in every language.
- The «i» next to a term on a page links to that same address (GTM-206: before, it always used the `id`, so in Spanish and Catalan it could point to a place that does not exist on the page).
- Tests: `tools/glossary/test_build.py` checks that the «i» uses the term's own address, and that every glossary link on the site points to an address that exists.

## The course (`observatory/course_pages.py`)

The public course has five lessons (GTM-206, GTM-227; lessons 3 to 5 in GTM-274), each in six steps: before you start, the idea, try it, check it (a game and a test), on your computer, and what you take away.

- Lesson 1, «The inspector»: `/course/the-inspector/`, `/es/curso/el-inspector/`, `/ca/curs/linspector/`. Its piece «Who decides?» shows the same agent (Claude Code) in three modes, Manual, Auto and Bypass permissions, and who gives permission for four actions in each.
- Lesson 2, «The chain»: `/course/the-chain/`, `/es/curso/la-cadena/`, `/ca/curs/la-cadena/`. Its piece is «Break the chain».
- Lessons 3 to 5 (GTM-274, signed by Albert on 5-12):
  - «What can be known and what can't»: `/course/what-can-be-known/`, `/es/curso/lo-que-se-puede-saber/`, `/ca/curs/el-que-es-pot-saber/`;
  - «How it's measured»: `/course/how-its-measured/`, `/es/curso/como-se-mide/`, `/ca/curs/com-es-mesura/`;
  - «Why trust a tool that reads your keys»: `/course/why-trust-it/`, `/es/curso/por-que-fiarte/`, `/ca/curs/per-que-fiar-te/`.

  They have no piece of their own. Step 3's still image is cards like those of step 2, one under another in the text column (`.cs-cards.cs-stack`), with the lines that go under the image in the footer style. The game in step 4 is lesson 1's, with one answer per card. Lesson 5 ends the course: its title and paragraph, «Download RosmarOps», and the Control Baseline as a text link.
- The course has no entry page of its own (GTM-230): the RosmarOps Academy page presents it (see the next section). Nothing is written at `/course/`, `/es/curso/` or `/ca/curs/`.
- Texts: `observatory/data/course/<lesson>.json` (one per lesson), copied literally from the signed documents in rosmarops-vigil (see each file's `_source`). Change the signed document first, then these files. `**x**` is bold and `` `x` `` is code. In English pages the quotes are “ ” (the build stops on a « »). To check that every text is still literal, run `python3 tools/course/check_signed.py <path to a copy of rosmarops-vigil>` by hand (CI cannot read that repository). It compares every text with `docs/research/2026-11-26-curso-publico-textos-finales.md` and `docs/research/2026-12-06-curso-lecciones-3-4-5.md` (and the design document for the step list label), and keeps the retouches of `docs/briefs/GTM-217.md` and the two sentences corrected in GTM-219.
- `observatory/build.py` writes the pages (or run `python3 observatory/course_pages.py`). Their styles and script are `site/assets/course/chain.css` and `chain.js`, which read the texts from the page itself.
- What a visitor does in a lesson (the mode or permissions they try, their answers in the game and the test) stays in the page: nothing goes into the address, the browser's storage or cookies, and nothing is sent. The page still counts a visit like every page of the site.
- The download buttons in step 5 send `from=course`, which the counter keeps as its own source, `course`. In lesson 1, step 5 also links to the sample report of each language.
- Open since 27-11-2026, with RosmarOps Academy (next section): the Academy page links to them, they are in `sitemap-pages.xml` without `noindex`, and each lesson ends with its button to the next one (lesson 5: the end of the course) and «Back to Academy» under it as a text link. No other page links to them, and they are not in `llms.txt`. If Academy is closed again, they go back to `noindex`, out of the sitemap, and linked only from each lesson to the next.
- Tests: `observatory/tests/test_course_pages.py` and `test_course_lessons_3_5.py`. Captures: `docs/captures/gtm-206-leccion-2/` and `docs/captures/gtm-227-curso/`.

## RosmarOps Academy (`observatory/academy.py`)

RosmarOps Academy gathers the course and the videos (GTM-230). Its page is `/academy/`, `/es/academy/` and `/ca/academy/`, and «Academy» goes in the header menu. Everything is behind **one switch**: `"open"` in `observatory/data/academy.json`.

- **Closed** (until 27-11-2026): no Academy page is written, every menu is the one of before, the two lessons keep `noindex`, stay out of the sitemap and show no «Back to Academy» button, and the blog menu is not touched.
- **Open** (since 27-11-2026, Albert's decision, GTM-234): the page exists; «Academy» is in every header menu, marked as the current entry on the Academy page and the lessons; the page and the lessons are in `sitemap-pages.xml` and lose `noindex`; lesson 2 ends with the «Back to Academy» button, and lesson 1 keeps «Next: Lesson 2» with «Back to Academy» as a text link under it; and the next deploy adds «Academy» to the three blog menus.
- **To open it** (Albert's decision): set `"open": true`, run `python3 observatory/site_check.py --stage`, commit and deploy. Closing it again is the same with `false`: the build puts every menu back as it was. The blog menu is the exception: the patch runs once and is then removed from the server, so closing does not take «Academy» out of the blog menu; that has to be done by hand in WordPress.
- **The menu**: «Academy» goes right after «Sandbox». On inner pages it takes the place of «FAQ»/«Preguntas»/«Preguntes», which stays in the footer. On the homes and the blog it is added. Only the header menu changes. The five places the menu comes from all follow the switch:
  - the hand-written pages and the glossary: the build rewrites their header menu in place;
  - the Observatory pages and the daily shells: `build.page()`;
  - the Sandbox section, topic, video and course pages: through the guide's header;
  - the static About pages;
  - the blog: `wp/mu-plugins/rosmarops-menu10-academy.php`. Its `ROSMAROPS_MENU10_OPEN` line is written by the build from the switch. It acts once per site and only on the blog menu as it was on 27-11; the deploy reads its logs and removes it.
- **Texts**: `observatory/data/academy.json`, literal from vigil `docs/research/2026-11-27-academy-portada-y-menu.md` (the painter paragraph and the five lesson lines from the course's final texts). `tools/course/check_signed.py` checks them too. The video cards are the ones of the videos index (`videos_pages.cards`).
- **Checks**:
  - the deploy runs `python3 observatory/academy.py --check-site` and stops if `site/` does not match the switch;
  - `observatory/tests/test_academy.py` tests both states in memory, whichever state the repository is in, and checks that the committed site is the one the switch gives. It also checks that every inner page and every home has the same header menu, hand-written or generated;
  - the menu at 390 px (`Layout390`, in Chromium with `observatory/tests/academy-nav-layout.js`, spec §6.2 and block 219). At 390 px the visitor is on a phone, so the test measures the menu with «Academy» with fonts a phone would use, asked for by name: **Liberation Sans** (the metrics of Windows' Arial) and **Roboto** (Android). With both it must stay on **two lines**, in EN, ES and CA, on an inner page, a home and an Observatory page. Chromium's default font is not measured: it is not a named font and depends on the machine (on the CI runner it is DejaVu Sans). **DejaVu Sans** (desktop Linux) is measured too, pinned to what was measured on 27-11 so it does not get worse: Spanish inner page and home up to three lines, everything else two. CI installs the fonts as system packages (`fonts-roboto`, `fonts-liberation`, `fonts-dejavu-core`); no font file is in the repository;
  - `wp/tests/test_menu10_academy.py` tests the blog patch, closed and open;
  - captures with the switch open: `docs/captures/gtm-230-academy/`.

## The GitHub star card (`observatory/star_card.py`)

After a click on a download button, a small card appears under that block: «Thanks for trying it. If you find it useful, a star on GitHub helps others find it.» with a button to https://github.com/qtorb/rosmarops (GTM-206; texts in EN, ES and CA in `star_card.py`, signed by Albert). No star count, no GitHub badge or icon from outside, nothing stored in the browser and nothing sent. Without JavaScript it never appears.

- Pages that take part: the homes (both download blocks), the macOS and Linux pages, the Observatory agent pages, the map, the Sandbox section and the course lesson, in the three languages. Not the FAQ (its download links are inside an answer) or the topic and video pages (a plain link in a list).
- A download block takes part when it carries `data-star-block` (on the map, the whole call-to-action row `.m-cta`, so the card goes under the row; `data-star-block="inside"` would put it inside the block, and no page uses it today). Each page then has one hidden card, `site/assets/star/star.css` and `star.js`; the script moves the card under the block that was clicked and shows it, once per visit to the page.
- Generated pages get it from the generators. For the hand-written pages (homes, macOS, Linux), run `python3 observatory/star_card.py` after editing them; the tests fail if one is missing it.
- Tests: `observatory/tests/test_star_card.py`. Before and after captures: `docs/captures/gtm-206-estrella/`.

## The line to the GitHub repository (`observatory/github_line.py`)

A visible line, always shown, that links the program's repository: «RosmarOps is open source. If it's useful, give it a star on GitHub.», with «on GitHub» linked to https://github.com/qtorb/rosmarops (GTM-254, signed by Albert). The text is in the catalogs: `common.github` and, for the linked words, `common.github.link` (EN, ES, CA). No icon, no button, no star count: the line takes the style of the page's own secondary text.

- Where it shows, in the three languages: under the results of the Control Baseline page and of each family page (class `note`); at the end of each result page (class `disclaimer`); under the download buttons of the homes' download band at the end of the page (class `gh`, as the last line of the block; since GTM-261 the header has no line) and of the macOS and Linux pages (class `meta`, after the buttons and the star card).
- The Observatory pages get it from `observatory/build.py`. The hand-written pages (homes, macOS, Linux) get it from `github_line.apply_hand()`, which the build runs: `python3 observatory/site_check.py --stage` adds it or rebuilds it from the catalogs, so a text change reaches every page and it cannot be left out.
- Each line carries `data-gh-line`. The download-row layout test (`wp/tests/download-os-layout.js`) leaves it out of the Windows legend it measures.
- The program's own report does not get it: the report never links outside.
- Tests: `observatory/tests/test_github_line.py`. Captures in ES at 390 and 1280 px: `docs/captures/gtm-254-github/` (the result page is the test fixture, as no result is published yet).

## The Control Baseline (`observatory/minimum.py`)

The RosmarOps Control Baseline: seven yes-or-no criteria about a product that puts AI agents to work, and one result per product measured against them (GTM-223; specification in vigil `docs/research/2026-11-26-minimo-de-control-pagina-publica.md`, texts signed by Albert on 26-11).

- **Results:** `observatory/data/minimum/<id>/<measured_at>.json`, one file per measurement, never deleted. `<id>` is the result's `candidate.id`; a product measured in two ways of use has two ids (`n8n` and `n8n-cloud`). A correction is a new file whose `supersedes` names the file it replaces; a file corrected before its `publish_after` never comes out, while one corrected after it came out stays in the history (GTM-257, `docs/decisions/2026-11-30-superseded-before-publication.md`). Each file must be valid against the schema of its `schema_version`, `observatory/schema/minim-result.v2.schema.json` or `minim-result.v3.schema.json` (GTM-253), an unchanged copy of the schema in vigil `docs/research/minim/schema/` (checked in CI), and follow the rules the schema does not cover, which `observatory/minimum.py` checks and the build stops on: the folder and the file name, M1 to M7 in order, F1 yes or no and F2 `user_machine`, `vendor_cloud` or `unknown`, M2 not applicable exactly when F1 is no and M3 exactly when F2 is `vendor_cloud`, `total`, `met` and `passes` counted from the criteria, `publish_after` at least 14 days after `notified_at` (with one exception, below), `expires_at` 90 days after `measured_at`, and what the page needs to say it (`tested_version` when installed by whoever uses it, `tested_plan` in the vendor's cloud and when F2 is `unknown`, never `how: none`). `tested_plan` holds only the name of a plan. When the vendor has no named plan we can cite, it is empty, and the page says «In the vendor's cloud» with no plan (`use.cloud.noplan` and `x.meta.cloud.noplan`, vigil `docs/research/2026-11-27-minimo-de-control-fichas-de-familia.md` §5). F2 is `unknown` when no public source says where the product's agents run (GTM-256, signed by Albert on 30-11; vigil `docs/research/2026-11-30-cto-80-decisiones-y-correcciones.md` §1 d). Then M3 applies, and stays «no answer» unless another source settles it; `tested_plan` must be there (it may be empty) and `tested_version` is not needed. The pages say «Where it runs is not stated»: `use.unknown` in the results tables, `x.meta.unknown` (no version, no plan) and `a.f2.unknown` on the result page, `row.use.unknown` in the Observatory index when a product has two results.
- **Publishing before the 14 days (P1, signed by Albert on 27-11, vigil `docs/research/2026-11-27-familias-lanzamiento-y-agentes-en-el-ordenador-del-fabricante.md`; in the validator since GTM-250):** if the vendor confirmed or corrected the result in public, its result may come out before the 14 days are up. In the data that means:
  - `vendor.reply` is `received` or `changed_product`;
  - `reply_at` is not empty;
  - and there is a `reply_url`.
  - Even then, `publish_after` is never earlier than `reply_at`; the validator says «vendor.publish_after is earlier than vendor.reply_at».
  - With `reply` `none` or `disputed`, or a reply without a date or a link, the 14 days hold as before.
  - Whether a reply qualifies (a person, not a bot) is decided by the advisor and Albert when they sign the data; the validator only checks the fields.
  - The result page already links the reply («Read its reply», `y.link`) in «The vendor's reply». In the results tables, only a `disputed` reply is linked.
- **When a result is published:** only from its `vendor.publish_after` on, compared with the day of the build (UTC; `--today YYYY-MM-DD` to try another day). A result waiting for its date is not copied, has no page and is not counted anywhere. A result appears with the first site build committed to main and deployed on or after that day. Since GTM-253 the daily build (below) does that every morning; the deploy still waits for Albert.
- **Publication days:** the results in the data today are published on these days, with the same steps:
  - **10-12-2026:** n8n, n8n (Cloud), Gumloop and Dify (cloud), measured on 25-11 (GTM-225), and Microsoft Copilot Autopilot, measured on 27-11: Microsoft replied in public on 30-11, so by P1 it comes out with these (GTM-250). Each comes out with its file of 30-11, reviewed by CTO-81 (GTM-257).
  - **11-12-2026:** Meta Muse, measured on 27-11, in «Agents on the vendor's computer» (GTM-233).
  - **13-12-2026:** Grok Bot and Instinct, measured on 29-11, in «Agents on the vendor's computer» (GTM-249), each with its file of 30-11 (GTM-257).
  - **14-12-2026:** Paperclip, corrected on 30-11 and notified again that day (GTM-257).
  - **15-12-2026:** OpenBot, measured on 30-11 and notified on 1-12 (issue CopilotKit/OpenBot#2628), in «Orchestrators and automation» (GTM-311). It went into the data on 27-12, so it comes out with the merge.
  - **24-12-2026:** the Gemini agent minis of Google Workspace, measured on 10-12 (GTM-284).
  - **26-12-2026:** Claude Duet, measured on 11-12 and notified on 12-12 (issue qtorb/rosmarops#216), in «Agents on the vendor's computer» (GTM-287).
  - On each of those days the daily build (below) rebuilds the site at 05:30 UTC, commits it to main and starts `deploy.yml`; Albert approves the deploy (`production` environment). The same can still be done by hand: `python3 observatory/site_check.py --stage`, a pull request, and the deploy.
  - Until the rebuilt site is on main, the «Generated pages are up to date» check fails on every pull request; with the daily build that is the first hours of the day at most.
- **Schema v3 and the own test (GTM-253, signed by Albert on 30-11 15:32; decision in `docs/decisions/2026-11-30-control-baseline-v3-expiry-daily-build.md`):**
  - `observatory/schema/minim-result.v3.schema.json` is v2 plus two optional fields: `test` in a criterion (`procedure_url`, `run_at`, `evidence_url`, `by`, all four required when there is a test) and `review_url` next to `reviewed_by` and `reviewed_at`. Without them a v3 result reads like a v2 one.
  - Each result is checked against the schema of its `schema_version` (`minimum.SCHEMAS`, `minimum.schema_for`; the CI step does the same). The results of 30-11 are v2 and stay valid. Both schemas are published in `site/observatory/minimum/`.
  - On a result page, a criterion with `test` shows «Own test · {date}» (`minimum.test.own`) next to its source, linked to the test's `evidence_url`.
- **P1 and how to appeal on the page (GTM-253):** in «If you are the vendor», `minimum.p1` closes the item about the 14 days (`f.1`), and `minimum.appeal` follows the item about a public reply (`f.3`). The same section is on the criterion page and on each family page.
- **Expired results (GTM-253):** a result whose `expires_at` is before the day of the build (`minimum.expired()`) is no longer shown as current: in the results tables its count becomes «Expired on {date}: being measured again.» (`minimum.expired`), and its page shows that line instead of the count and the verdict. Its JSON stays published and nothing is deleted. On its `expires_at` it is still current. The line under a product on the Observatory index does not change yet.
- **The index (GTM-311, signed by Albert with block 564):** from the date of its edition, the three criterion pages open with the index: «Edition N · date», the count of products that meet the baseline («1 of 12»), a sentence naming the best-known products with their counts, one row per product with its seven criteria (yes, no, no answer, does not apply), a legend, the order note and a box «What has changed since the first results» with the date of the next edition. The lead moves to its own section under the index, and the «Results» section (its heading, its table and its order note) is no longer shown; the upcoming results, the download line and the GitHub line stay where they were. Before the date, the pages are as they were. Family pages and result pages do not change.
  - **The data:** `observatory/data/minimum-index.json`: `edition` (a number), `date` (the day it comes out), `expects` (the `met` of `total` the edition's texts were written for) and, for each language, `names` (each `{product id}` becomes that product's count; if one of them has no published result in force that day, the sentence is left out), `changes` (the items of the box) and `next` (the line about the next edition). Its texts are signed by Albert like any other.
  - **The count:** products with a published result that has not expired, and how many of them meet the baseline. An expired result does not count and its row goes last, with «Expired on …» instead of its criteria. The list: those that meet it first, then the rest, by name (case ignored).
  - **Safeguard:** if on the day of the build the data does not give the count in `expects`, the build does not stop: it leaves out the box (and its next-edition line) and prints `minimum index: edition N expects A of B, the data says n of t`. The rest of the index is drawn from the data.
  - **Preparing a new edition:** write the new texts for signing (names, changes, next, in the three languages), then change `edition`, `date`, `expects` and the texts in `minimum-index.json` in one pull request. Check it with `python3 observatory/build.py --out /tmp/x --today <date>`: no `minimum index:` line should come out. The previous edition is not kept on the page; it stays in the history of the file.
  - Code: `min_index_*` and `MIN_INDEX_CSS` in `observatory/build.py` (the CSS goes only into the criterion pages, only from the date); `--minimum-index` builds with another file (tests). Texts: `minimum.index.*` in the catalogs. Tests: `observatory/tests/test_minimum_index.py`.
  - «Who does this» (`minimum.w.text`) also says, since GTM-311, that RosmarOps is built with Claude Code and the results are read with Anthropic's models, Claude Duet's included.
- **Conflict of interest per product (GTM-287, signed by Albert on 12-12):** when the catalog has the key `minimum.x.conflict.<candidate id>`, that product's result page shows it as one more `disclaimer` line, right after the owner sentence (`minimum.x.owner`). There is no field for it in the result file and no schema change; a product without the key keeps its page as it was. Today only Claude Duet has one: RosmarOps is built with Claude, and its result was read with Claude models and checked by a person. The texts are signed by Albert, like every other. Code: `min_conflict()` in `observatory/build.py`; tests: `observatory/tests/test_minimum_conflict.py`.
- **Daily build (`.github/workflows/daily-build.yml`, GTM-253):** every day at 05:30 UTC it runs `python3 observatory/site_check.py --stage`. If nothing changed, it stops. If something did (a result whose day has come, an expired one), it commits the regenerated files to main and starts `deploy.yml` with `workflow_dispatch`. It has no deploy step and no deploy secret: the deploy is the same job as always, in the `production` environment, and waits for Albert's approval. A push made with the workflow's own token starts no workflow, which is why it asks for the deploy explicitly.
- **What the build writes:** in `site/observatory/minimum/`, every published result as it is on disk, `latest.json` of each id (a copy of its most recent published file) and the schemas (v2 and v3); the criterion page at `/observatory/control-baseline/`, `/es/observatorio/minimo-de-control/` and `/ca/observatori/minim-de-control/`, published even with no results; one page per id with a published result under those paths (`…/<id>/`), with its history; both in the sitemap. On the Observatory index, the row of a product with a published result gets one more line linking to it (`row.line`, or `row.line.use` with «installed» or «cloud» when it has two results). A result belongs to the product with the same id, or with the id without `-cloud` at the end. Products with no row (the «other companies» line) do not change.
- **Results still waiting for their day (GTM-244):** the «Results» section of the criterion page also announces the results whose `vendor.publish_after` is later than the day of the build (the latest file of each id). It says the earliest of those days (`minimum.upcoming.intro`, «The first results come out on…»; once results are out in the table above it, `minimum.upcoming.intro.next`, «The next results come out on…», GTM-280) and lists one line per result (`minimum.upcoming.item`), by `publish_after` and then by name: the product, its plan in brackets when `tested_plan` is not empty, the day the vendor was told, the day it comes out, and a link to the public notice (`vendor.notice_url`) or «by email». Nothing of the result itself (count, criteria, answers) is shown, and the JSON-LD does not change. With published results too, their table comes first and the announcement after it; with nothing waiting, the section is as before. The family pages do not change. A waiting result with neither `notice_url` nor `notified_via: email` stops the build.
- **Families** (GTM-232; specification in vigil `docs/research/2026-11-27-minimo-de-control-fichas-de-familia.md`, texts signed by Albert on 27-11):
  - The families are listed in `observatory/data/minimum-families.json`, each with:
    - the `kind` values it groups;
    - its address in each language, one folder under the criterion page;
    - its own texts in the three languages.
  - Today there are two:
    - «Orchestrators and automation»: `orchestrator`, `workflow_automation` and `agent_builder`;
    - «Agents on the vendor's computer»: `hosted_agent`, a value of the schema's `kind` since 27-11.
  - `agent_framework` has no family.
  - Each family has its own page in the three languages, published even with no results and in the sitemap. It shows only the published results whose `kind` is in the family, with the same table as the criterion page, so a result waiting for its `publish_after` is not on any family page either.
  - The criterion page lists the families in its «Families» block, and a result page's breadcrumbs go Observatory › Control Baseline › family › product.
  - The build stops if two families share a `kind` or an address, or if a family's folder is the `candidate.id` of a result on disk. A family and a product never share an address.
  - Adding a family is adding it to the data file with its signed texts; adding a product to a family is giving its result that `kind`.
- **Texts:** all in `observatory/i18n/{en,es,ca}.json` under `minimum.` (the family pages' common headings under `minimum.family.`), literal from the specification (English quotes as “ ”). The contact address in «If you are the vendor» is `MIN_CONTACT` in `observatory/build.py`, shown as plain text. The criteria version on the criterion page is `CRITERIA_VERSION` in `observatory/minimum.py` (4).
- **Deploy:** `deploy.yml` uploads `site/observatory/minimum/` with its subfolders, and the pages with the other published Observatory pages; after deploying it checks the three criterion pages and the schema.
- **Tests:** `observatory/tests/test_minimum.py`, with test results in `observatory/tests/fixture/minimum/` (invented products, never published). Captures: in the GTM-223 pull request. GTM-253: `observatory/tests/test_minimum_v3.py` (a v3 result with a test, v2 still valid, expired the day after `expires_at`, P1 and how to appeal on the page in the three languages, and the daily build that never deploys without approval).
- **The vendor's notice issue (13-12, signed by Albert):** the day a result is online, a comment on its notice issue in qtorb/rosmarops gives the published address («The result is now published: <URL>»), after checking that the address answers 200. Answer engines reach the Control Baseline through those issues today, so each one should lead to the result.

## Ownership files at the root of the site

Two files at the root of `site/` prove to search engines that the site is ours. They are not linked from any page, are not in the sitemap, carry no script and are not counted as visits. Each has its own `put` line in `.github/workflows/deploy.yml`. Do not delete them: the search engines check them again.

- `google5cd09a19ba35efb6.html`: verification of the property https://rosmarops.com/ in Google Search Console (GTM-116, 23-11-2026). Its whole content is the line `google-site-verification: google5cd09a19ba35efb6.html`.
- `24a8c2078ff9b0ee590acf6cd5901e32.txt`: the IndexNow key, used by `wp/mu-plugins/rosmarops-seo.php`.

## «About RosmarOps» (GTM-114; description since GTM-313, 27-12)

`/blog/about/`, `/es/blog/que-es-rosmarops/` and `/ca/blog/que-es-rosmarops/` are served from the repository, not from WordPress: `build_static_about()` in `observatory/build.py` turns `wp/pages/about-en.html`, `que-es-rosmarops-es.html` and `que-es-rosmarops-ca.html` into `site/_static/about-{en,es,ca}.html`, and `wp/htaccess-static.txt` maps each address to its file. The agent lists inside the pages are kept current by `observatory/agent_lists.py render`; sentences that name agents without being one of those lists go in `observatory/data/agent-list-exclusions.json`.

The three pages are built in layers (GTM-322, UXR-14): a short first screen (the definition as the `h1`, who it is for, three blocks with a drawing, one button to the home page and the line about the public measurement), then an index and the ten sections, folded in `<details>` inside three groups. All the text is in the HTML, with no script of their own: a link to a section (`#que-revisa`, `#workspace`…) opens it, and the ids are the same in the three languages. The `<title>`, the addresses and the structured data are the page's title (`ABOUT_PAGES`); the `h1` is in the page's source. The drawings and the page's styles are `ABOUT_DRAWINGS` and `ABOUT_CSS` in `observatory/build.py`; `<!-- about:drawing-N -->` in the source marks where each drawing goes. Printed, every section prints open.

- **The description** (`meta description` and `og:description`) is written by hand, one per language, as the sixth element of each entry of `ABOUT_PAGES` in `observatory/build.py`. It is no longer taken from the page's first sentence. Changing it is changing that text, signed like any other; `wp/tests/test_static_about.py` checks each page carries its own.
- **Visits (GTM-314):** the visit counter looks for an `index.html` at a page's address, and these pages have none. It knows them from `ROSMAROPS_VISITS_STATIC` in `wp/mu-plugins/rosmarops-downloads.php`, which the build writes from `ABOUT_PAGES`. `wp/tests/test_visits.py` (`ServedFromStatic`) fails if an address that `wp/htaccess-static.txt` serves from `_static/` loads the visit script and is not a page for the counter.
- **No link to Academy in the text:** Academy is behind its switch and only the header menu links to it (`observatory/tests/test_academy.py`, `test_course_pages.py`).

## The homes' header (GTM-261)

Signed by Albert on 01-12, with the second adjustment from block 306; brief in vigil `docs/briefs/GTM-261.md`. Only the section `<section class="hw hero" id="comprobar">` of `site/index.html`, `site/es/index.html` and `site/ca/index.html` changed. The download band at the end of the page is as before.

- **One centred column, in this order:**
  - the eyebrow, the h1 and the line under it (`.facts`);
  - the download row;
  - «The Mac version is a preview.», 8 px under the Mac button and centred on it (below 700 px, between the Mac and Linux buttons), then «See a sample report» (a text link, class `gh`);
  - the GitHub star card, hidden until someone clicks one of the three;
  - the capture of the sample report.
- **The download row (`data-hero-row`):** it is the same for every system, with no script. Its three items are 12 px apart:
  - the official Microsoft Store badge of each language, 44 px high, which goes to `descargar?from=home&os=store`;
  - «Download for Mac» and «Download for Linux», `.hbtn.sec` 44 px high, each with its logo.
  - The logos are one-ink inline SVG paths from Simple Icons 16.39.0 («apple» and «linux», CC0 1.0), 20 px, `var(--ink)`, `aria-hidden`. Nothing is loaded from outside.
  - Below 700 px the three stack in a column, centred, each at its natural width.
  - Above 700 px the block takes the row's width (up to the page's), so the row stays on one line wherever it fits.
- **The star card:** the Mac and Linux buttons carry `data-star`, so `site/assets/star/star.js` (v=2) shows the card for them too.
- **The capture:**
  - `site/assets/sample/sample-hero.{en,es}.png` and `@2x` are the first 800 px (1600 px at 2x) of `sample-desktop.{en,es}.png`. Catalan uses the Spanish one.
  - It is shown at 760 px at most, centred, and links to the sample report. Between the link and the image there is only the background's 48 px.
  - It sits on a background from side to side of the screen (border-image outset, so there is no horizontal scroll): a vertical gradient from `var(--bg)` to `#ECE7DF` at the centre of the image and back to `var(--bg)`, with 48 px above and below (block 308).
  - The image has a 12 px radius, a 1 px `var(--line)` border and a two-layer shadow (block 307). The page has no dark mode.
  - `deploy.yml` uploads the four images and checks after the deploy that they answer 200.
- **Styles:** the `GTM-261` block in each home's stylesheet, scoped to `.hero`.
- **The repository line:** `observatory/github_line.py` leaves the header out. The block with `data-hero-row` gets no line; the band gets the full one.
- **Agent lists:** the h1 names four agents as examples, so each h1 is in `observatory/data/agent-list-exclusions.json`.
- **A more direct message (GTM-286, signed by Albert on 12-12):** the homes' title, h1, first line under it and description now say that, as they come, Claude Code, Codex, Grok Build and Gemini CLI read the files in your projects without asking (Codex and Grok Build, any file), and that RosmarOps tells you which keys they reach, who decides what they send out and what to fix first. The same texts are in `og:title`, `og:description` and the page's JSON-LD; `site/llms-full.txt` picks them up when it is rebuilt. The description also names the four agents, so it is in `agent-list-exclusions.json` too.
- **«Cursor» in block 2 (GTM-288, signed by Albert on 12-12):** in «A model decides, not you» and «The file they all read», the editor is now named Grok Build (ex Cursor), and the command line Grok Build CLI, as in the Observatory. Before the change, the editor's official run-modes page was checked again on 12-12: Auto-review is still the recommended default, so the sentence keeps it. The new strings are in `agent-list-exclusions.json`, and `cursor.json` has the page's new address and the date of the check.
- **GTM-288 addendum (signed by Albert on 12-12):** the line about the RosmarOps templates now names the three of them as «Claude Code, Grok Build CLI or Grok Build (ex Cursor)», and the «Goes online» card says «Gemini CLI · Grok Build CLI», the command line whose Observatory file says web search runs without asking. Both strings follow in `agent-list-exclusions.json`.
- **Tests:**
  - `wp/tests/test_download_os.py`, with `download-os-layout.js` in Chromium, checks the header's HTML and that every asset it uses is uploaded by `deploy.yml`.
  - In Chromium it checks the row with five systems, the star card after each of the three, the column at 390 px and the band.
  - `observatory/tests/test_github_line.py` checks that the header has no line.

## The founder as one person in the blog's structured data (01-12)

Each post carries two blocks of structured data: the one from The SEO Framework and the `BlogPosting` from `wp/mu-plugins/rosmarops-seo.php`. The SEO Framework gave the author its own id (`#/schema/Person/<hash>`), without his profiles, so Google and AI assistants saw two people.

`rosmarops_tsf_founder()`, on the filter `the_seo_framework_schema_graph_data`, now replaces Albert in that graph with the same `#founder` Person used everywhere else: his site, LinkedIn and X. It replaces him both as the WebPage author and as an entity. Other people and entities are not touched. `wp/tests/seo-check.php` checks it.

The same day, `observatory/data/llms.txt` gained the OpenBot guide (title and excerpt as published, with its Spanish and Catalan addresses).

## The payment-keys guide and the Claude Code plugin on the homes (12-12)

- **The guide** «Built your SaaS with an agent? Check which payment keys it can read» comes out on 16-12 at 11:00 Madrid, in EN, ES and CA. It is in `wp/drafts/saas-agent-payment-keys-{en,es,ca}`, with its featured images, and `observatory/data/llms.txt` lists it like the OpenBot guide. The texts are literal from vigil `docs/research/guia-claves-pago/`. In the body, file names, variables and key prefixes are in `<code>`.
- **The guide** «Before you clone third-party subagents, skills and MCP servers: what they can do without asking» comes out on 15-12 at 11:00 Madrid, in EN, ES and CA. On 14-12 Albert changed one sentence: «and nothing leaves your computer» became «and nothing leaves your computer without your permission» (ES «y nada sale de tu ordenador sin tu permiso», CA «i res no surt del teu ordinador sense el teu permís»), so that it says the same as the program's promise. The post was already scheduled in WordPress, which the drafts plugin never updates, so the one-time `wp/mu-plugins/rosmarops-guias-14-12.php` changes that sentence in the scheduled post (only if it is there once; it stays scheduled), and the deploy reads its logs and then removes it. Tests: `wp/tests/test_guias_14_12.py`. It is in `wp/drafts/before-cloning-subagents-skills-mcp-{en,es,ca}`, with its featured images, and `observatory/data/llms.txt` lists it. The texts are literal from vigil `docs/research/guia-clonar-terceros/`. In the body, folder, file, field, setting and command names are in `<code>`. Like the payment-keys guide, it has no download button.
- **The guide** «Claude Desktop ran a device check nobody announced: what is known and what not to install» comes out on 29-12 at 09:00 Madrid, in EN, ES and CA. It is in `wp/drafts/claude-desktop-device-check-umber-finch-{en,es,ca}`, with its featured images (named after each language's slug), and `observatory/data/llms.txt` lists it. The texts are literal from vigil `docs/research/guia-umber-finch/`. In the body, `umber-finch.bin` is in `<code>`. No download button. GTM-316: if v0.27.0 is out before the guide, its two sentences about «the next version» say «since 0.27» instead. The drafts plugin never updates a post it has created, so the change reaches the scheduled post through a one-time plugin, `wp/mu-plugins/rosmarops-gtm316-desde-0-27.php`, which writes only `post_content` and logs to `gtm316-<lang>.log`.
- **The guide** «Before you connect an agent to your home: what Home Assistant gives it out of the box» comes out on 22-12 at 11:00 Madrid, in EN, ES and CA. It is in `wp/drafts/before-connecting-an-agent-to-your-home-{en,es,ca}`, with its featured images (named after each language's slug), and `observatory/data/llms.txt` lists it. The texts are literal from vigil `docs/research/guia-agente-casa/`. In the body, `/api/mcp` and `/api/mcp/assist` are in `<code>`. No download button. On 15-12 Albert signed a corrected step 2 (what a user that is not an administrator does and does not limit) and two more sources, user permissions and exposing entities (GTM-296). The post was already scheduled in WordPress, so the one-time `wp/mu-plugins/rosmarops-gtm296-casa.php` makes the same two changes there (both or none; it stays scheduled), and the deploy reads its logs and then removes it. Tests: `wp/tests/test_gtm296_casa.py`.
- **The guide** «Agents that work on the vendor's computer: what to ask before you turn them on» comes out on 17-12 at 11:00 Madrid, in EN, ES and CA. It is in `wp/drafts/agents-on-the-vendors-computer-{en,es,ca}`, with its featured images (named after each language's slug), and `observatory/data/llms.txt` lists it. The texts are literal from vigil `docs/research/guia-agentes-fabricante/`. Until 24-12 its last paragraph gives the Control Baseline figures of Copilot Autopilot and Muse only; on 24-12, once the Gemini minis' result is published, a second pull request adds theirs. No download button. Its sources keep one Google entry, `about-custom-agents` with the page's title of 14-12, because `gemini-agent-beta` now answers 301 to it (GTM-293 addendum 3); the post was already scheduled, so `rosmarops-guias-14-12.php` makes the same change in WordPress.
- **The guide** «Your dev server can hand over your agent's session» comes out on 16-12 at 18:00 Madrid, in EN, ES and CA (GTM-297). It is in `wp/drafts/vite-dev-server-agent-sessions-{en,es,ca}`, with its featured images (named after each language's slug), and `observatory/data/llms.txt` lists it. The texts are literal from vigil `docs/research/guia-vite/`. In the body, paths, files, commands and option names are in `<code>`. No download button. On 15-12 Albert corrected one sentence: Lupovis, the security company, described the malware (it did not publish it). The post was already scheduled, so the one-time `wp/mu-plugins/rosmarops-gtm297-vite.php` changes it in WordPress too, and the deploy reads its logs and then removes it. Tests: `wp/tests/test_gtm297_vite.py`. Its log said that the English post differed from its draft elsewhere, so the one-time `wp/mu-plugins/rosmarops-gtm297b-vite-en.php` compares them, logs each difference and, only if the visible text, a link or code differs, makes the post's content the draft's, keeping the previous one. Tests: `wp/tests/test_gtm297b_vite_en.py`.
- **The homes:** in the section after the sample report (`h-3`, list `ul.got`), a last point says what the Claude Code plugin does, with a link to its repository, https://github.com/qtorb/rosmarops-claude-code.

## Pending deploys in the daily alerts (13-12)

Signed by Albert on 13-12, after three days in which nothing reached rosmarops.com. Every day at 15:30 Madrid, the «Daily synopsis (checks and alerts)» workflow (`.github/workflows/daily.yml`) also runs `python3 observatory/daily_alert.py deploys <today>`, and sends Albert one email, through the same Postmark channel, when either of these holds:
- a «Deploy to OVH» run has been waiting for approval in the `production` environment for more than 2 hours (the email links it);
- the last deploy that finished well is more than 24 hours old, and main has commits after it that touch what is deployed (`site/`, `wp/` or `deploy.yml`). The email gives the age, the link to that deploy and up to five of those commits.

It reads the GitHub API with the workflow's token (`actions: read`). It changes nothing: the approval in `production` stays as it is. Tests: `observatory/tests/test_daily_alert.py` (`Deploys`).

## The witness keys (14-12)

The public keys that sign the receipts app.rosmarops.com gives the RosmarOps mediator, published so that anyone can check a receipt (vigil `docs/briefs/GTM-295.md` and its addendum 1; CTO-88 F2, signed by Albert on 13-12).

- **For the mediator:** `/.well-known/rosmarops-witness-keys.json` (contract witness.v1 §2). It holds, byte for byte, what `https://app.rosmarops.com/api/v1/witness/keys` serves, and is served as `application/json` with no redirect.
- **For people:** `/witness-key/`, `/es/clave-del-testigo/` and `/ca/clau-del-testimoni/` show each key as the app serves it (unpadded base64url), its algorithm, key id, the SHA-256 of its 32 bytes and the dates it is valid from and, once it has one, until.
- **Source:** `tools/witness-key/keys.json`, the app's answer saved as it is (`curl -s https://app.rosmarops.com/api/v1/witness/keys > tools/witness-key/keys.json`). Then run `python3 tools/witness-key/build.py`, which copies it to `.well-known` and writes the three pages, each with the legal notice's shell of its language.
- **Rotation (contract §2):** the app adds a new key and gives the old one a `valid_to`. Save its new answer and rebuild. A published key is never removed.
- **Checks:**
  - `tools/witness-key/test_witness_key.py` checks that the `.well-known` file is the bytes of `keys.json` and of the app, that the three pages show its keys, and that pages and file are up to date and in `sitemap-pages.xml`. Only an unreachable network skips the app check.
  - After uploading, the deploy checks 200 with no redirect, `application/json`, the same bytes as the repository and the app, and every key on the three pages.

## The agent map's texts for each case (`observatory/i18n/map.json`, 20-12)

Each input code of the release's map files (`observatory/data/map/exposure-potential.json`) has a text in `phrases`, in EN, ES and CA; a code without one fails `test_map_page`. Most are lowercase fragments. Some are whole sentences that name the agent, as in the program's catalog (`reviewer_model_permits`, signed by Albert with block 539): the page puts the agent's name in `{agent}` and drops their final full stop where it adds its own. When a text that starts with a capital goes in the middle of a sentence («Example: {agent}, {phrase}.»), only its first letter goes to lower case.

## «Reviewed by RosmarOps» pages (GTM-303, 21-12)

`/reviewed/masover/`, `/es/revisado/masover/` and `/ca/revisat/masover/`: what RosmarOps reviewed of Masover's view, what it did not, and until when the review applies. Built by `observatory/reviewed_pages.py` from the texts in `observatory/i18n/reviewed.json` (signed by Albert on 21-12) and the review in `observatory/data/reviews/masover.json` (`fingerprint`, `reviewed_on`, `expires_on`, `withdrawn_on`, `review_doc`).

- **The status is computed on every build**, so the daily build changes it by itself: «Valid until …» while the day is on or before `expires_on`; «Expired on …» from the day after; «Withdrawn on …» as soon as `withdrawn_on` is set. To withdraw the review, the advisor fills `withdrawn_on` in a pull request.
- **Nothing reads masover.tech.** The page says which version was reviewed, with its full fingerprint, and never «reviewed, today».
- **The first line after the title** says that RosmarOps and Masover both belong to Albert Garcia Pujadas. The only action is the link to the RosmarOps home in the same language.
- **Indexable** (Albert, 21-12): no noindex (the deploy refuses one), canonical, description and Open Graph in each language, the three addresses in `sitemap-pages.xml` with their hreflang and the English one in `llms.txt`.
- **Words these pages never say:** certified, secure or safe, guaranteed, verified, in any of the three languages. The build stops, and a test fails, if one appears.

## The Observatory's knowledge engine (GTM-301, 18-12)

Signed by Albert on 18-12 at 12:18. The rules are in `observatory/rules/engine.md` (E1–E8). Changing them, or the caps and keywords in `observatory/discovery.json`, is changing a rule. The engine runs every day at 06:50 UTC (`.github/workflows/observatory-engine.yml`), after the collector, without a model, and commits to main. It does not ask for a deploy.

- **E1, discovery (`observatory/discover.py`).** It reads:
  - D1, the official MCP registry;
  - D2, npm, with the signed keywords;
  - D4, the advisories already in today's `observatory/raw/`;
  - D5, the official pages of the agents with a file.

  D3, PyPI, is paused: PyPI has no keyword search without a browser. The engine writes `observatory/candidates/<date>.json`, with at most 40 candidates a day and at most 10 from each source (signed by Albert on 18-12 at 22:31). Within the cap, it takes first the candidates with an advisory (GHSA, OSV, CVE or MAL), then the ones an official page of an agent with a file cites, then the rest, most recent first. Every entry of the MCP registry, and an npm package with the keyword `mcp-server`, is of kind `mcp_server`. The rest are listed as «fuera por tope». It only opens the hosts in `discovery.json`. Every agent file has its entry in `official_prefixes`: when a file enters «en observación», the engine adds `"<id>": []` (it has no official page yet) and commits `discovery.json` with it.
- **E2, the mechanical checks (`observatory/engine.py check`).** A candidate enters as a file «en observación» (`agent.status: observation`) only if it passes C1–C7, at most 5 a day. Everything else goes to `observatory/queue/<date>.json`, with the reason. Since schema v1.18, a file «en observación» may lack `vendor`, `platforms` and `local_footprint`; its page says «Sin fuente todavía» for each, never a guessed value, and its JSON-LD publishes no author. The MCP registry's namespace and npm's publisher are never taken as the vendor.
- **C4 for MCP servers and packages (signed by Albert on 18-12 at 23:24).** A candidate from D1 or D2 needs one of four conditions:
  - a: an advisory in an advisory source that names it;
  - b: an official page of an agent with a file cites it;
  - c: the maker of an agent with a file publishes it (its MCP registry namespace matches an official domain, or its npm scope is in `official_npm_scopes`, empty for now);
  - d: 5,000 weekly downloads or more, read that day from `api.npmjs.org/downloads`, the engine's only new network. The reading is kept with its day.

  An npm package that meets C4 and that its source does not declare an MCP server is of kind `package` (schema v1.19, point 9). Otherwise it goes to the queue as «sin relevancia demostrada», never discarded. `observatory/engine/relevance-queue.json` lists, for the Monday review, the 10 of that queue with the most downloads in the last 7 days, and in `relevant_blocked` every candidate that met C4 but failed another check, with that check as its reason (point 10).
- **E3, complete after 14 days (`promote`).** A file becomes complete after 14 days in a row with its source open and its name in it, with one fact beyond the name, and with `vendor`, `platforms` and `local_footprint`, each with an official source in `agent.sources`. A day that fails starts the count again. After 60 days without getting there, it leaves the web; its file stays.
- **E4, revalidation (`revalidate`).** Each day it opens 1/30 of the sourced facts again, oldest first. A fact passes only if it is found in its source: its version (a change or a release), or every string of `source.watch` (schema v1.20), the literal strings of the source the fact rests on. A page that opens is not enough. A fact with neither is left alone: it gets no revalidation date and does not go to the queue, until it is given its strings. Only `revalidated_at` is written, in `source`. A source that fails 3 days in a row goes to the queue. Nothing is ever deleted.
- **E5, the weekly sample (`sample`).**
  - On Mondays it draws 10 % of the previous week's automatic entries, at least 5, into `observatory/engine/sample/<week>.json`. The week is the seed, so the draw is always the same.
  - The advisor writes each `verdict` («ok» or «error»).
  - If a reviewed sample is over 5 %, the engine only proposes: nothing enters by itself.
  - A sample counts once every item has its verdict. It counts earlier if the errors already marked are over 5 % of the whole sample, because the missing verdicts cannot bring it back under the cut.
  - It writes by itself again after the advisor sets `cause_fixed: true` on that sample and a later sample is at 5 % or less.
  - `python3 observatory/engine.py mode` prints the mode.
- **On the web.** A file «en observación» has its own page in EN, ES and CA, with the mark of E2.1. It is noindex, like every page not yet published. It is not in the index, the families, `data.json`, the sitemap, `llms.txt` or the agent lists. Its history is the one built with the page: it does not ask the daily plugin for a live one (`data-live`), because the plugin serves only complete files (`_agents` in `wp/daily/i18n.json`); `test_daily` checks the live history only of the pages that ask for it. The EN and CA texts of the mark (`agent.observation`) are pending Albert's signature; the ES text is the one in the rule.
- **Schema.** `observatory.v1` v1.18: with `agent.status: observation`, `vendor`, `platforms` and `local_footprint` are optional; `kinds` gains `mcp_server`. v1.17 gains the optional `agent.status` (missing means complete) and `revalidated_at` in `source` and `template_source`. The 53 files validate unchanged.
- **Tests:** `observatory/tests/test_discover.py`, `test_engine.py` and `test_engine_pages.py`, with no network.

## The logo (27-12)

Signed by Albert on 27-12 («reforçat, en caixa»). It replaces the logo of 24-10. The favicon, the sprig alone on the homes' dark band (`rosmarops-sprig-on-dark.svg`) and the Observatory mark do not change.

- **Files,** cut to the drawing with no margin:
  - `site/assets/brand/rosmarops-logo.svg` and `rosmarops-logo.png`, 542×90;
  - `rosmarops-logo@2x.png`, 1084×180;
  - `rosmarops-social.png`, 1200×630, with the same logo centred and capitals 72 px high.
- **Construction** (C is the height of the capitals):
  - the name is the same outlines as before (IBM Plex Sans Bold), with the letters 14 units of 1000 closer;
  - the sprig keeps its shape and its five leaves, with the stem at 56 (it was 40) and the leaves 42 wide (they were 30), and no flowers;
  - the sprig is 9/7 C high and centred on the capitals: it goes C/7 above them and C/7 below the baseline;
  - 0.20 C between the tip of the leaf and the R.
- **Header:** `header img{height:30px}` (it was 40px). The image is 180.7×30 px and the capitals 21 px (they were 13.4). The homes' header goes from 88 to 86 px; a page whose menu has no «Your space» button, from 88 to 78 px.
- **`?v=2` on the image's addresses:** the files keep their names and the server caches them for 15 minutes, so a new page never shows the old image.
- **Where:** the 286 pages with a header, and `observatory/build.py` (the header's style and its two `<img>`).
- **Not here:** the blogs' header is an image in each WordPress media library (three sites, shown with `.site-header .header-image{width:180px}`). It is changed from WordPress.
