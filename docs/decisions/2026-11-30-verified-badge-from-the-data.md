# Control Baseline: «Verified», its badge generated from the data, and no «Measured» badge

- Status: accepted. The five points signed by Albert on 30-11-2026 at 21:41 (vigil `docs/research/2026-11-30-kit-fabricantes-verificado.md`). Texts signed with block 288, GTM-259.

## Context
- Most of what keeps a product from passing the Control Baseline is not a «no» but a «no answer»: its public documentation does not say it. A vendor can often close the gap with one documentation page.
- To give vendors a reason to do it, and to link the result from their documentation, the Observatory offers «Verified»: a product passes every criterion that applies, each one checked with a test of our own, for 90 days.
- A badge that someone pastes into a README stays there for years. If it were a fixed image, it would keep saying «Verified» after the result expired or the product stopped meeting a criterion.

## Decision
1. **When a result is Verified.** The latest published result of a product is Verified when three things hold:
   - it passes;
   - every criterion that applies has `test` (schema v3);
   - it has not expired.
2. **The badge is generated every day from the data.** For each product with a published result, the build writes `observatory/control-baseline/badge/<id>.svg`, and for no other product. The badge has two parts:
   - «RosmarOps» on the left;
   - on the right, «Verified · {date}» on the brand blue while the result is Verified, or «Not verified · see result» in grey otherwise.
   
   Because the daily build rewrites it, the badge changes on its own the day a result expires or is withdrawn. Text widths come from a table of Verdana 11 px widths in `observatory/badge.py`, so there is no dependency and no font is needed on the build machine. The SVG names no address except the SVG namespace.
3. **The rules are public,** on `/observatory/control-baseline/verified/` and its ES and CA pages, linked from «How it is measured» on the criterion page.
4. **Each result page says what is missing,** in «What's missing for Verified»:
   - each criterion without a «yes», saying whether the documentation has to say it («no answer») or the product has to change («no»);
   - the criteria met still without a test of our own.
   
   A Verified result shows instead until when it is Verified, and the Markdown of its badge.
5. **There is no «Measured» badge.** No vendor wants to show a «3 of 5», and a badge nobody puts up does nothing. The only badge says «Verified» or «Not verified».

## What this changes in what the product does, reads, writes or sends
- **The site writes:**
  - one SVG per product with a published result;
  - three rules pages;
  - a link and a section on existing pages.
- **The deploy** uploads the SVG files. The server already sends `.svg` as `image/svg+xml`.
- **The build stops** if a product id would take the address of the badges or of the rules page (`badge`, `verified`, `verificado`, `verificat`).
- **Nothing else** is read or sent. The program (`qtorb/rosmarops`) does not change.

## Consequences
- **Today** no product is Verified: no result has a test of our own yet. On 10-12 the five products published that day get a «Not verified · see result» badge.
- **A vendor** sees on its result page exactly what is missing, in the words of the criterion.
- **Tests:** `observatory/tests/test_minimum_verified.py`.
