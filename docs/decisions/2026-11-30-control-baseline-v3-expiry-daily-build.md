# Control Baseline: schema v3, expired results and a daily build

- Status: accepted. Signed by Albert on 30-11-2026 at 15:32 (vigil `docs/research/2026-11-30-estandar-y-verificacion-moat.md` §8, points 2 and 4); texts decided by the advisor in the same section. Block 277, GTM-253, after the reading GTM-252 (vigil #903).

## Context
- «Verified» asks for a test of our own on each criterion, on top of the documentation. A v2 result keeps one `how` and one `evidence_url` per criterion, so it cannot hold both.
- A result expires 90 days after it was measured, but the site kept showing it as current: nothing looked at `expires_at`.
- The site only changed when someone committed to main, so a result did not come out on its own day unless someone rebuilt the site by hand.
- The page did not say that a result can come out before the 14 days (P1), nor how to appeal a published result.

## Decision
1. **Schema v3**, as v2 plus two optional fields:
   - `test` in a criterion: `procedure_url`, `run_at`, `evidence_url`, `by`;
   - `review_url` for the blind review's report.
   - A v2 result stays valid. Each result is checked against the schema of its own `schema_version`.
   - A criterion with a test shows «Own test · {date}» next to its source, linked to the test's evidence.
2. **Expired results:** from the day after `expires_at`, a result is shown as «Expired on {date}: being measured again.» in the tables and on its page, instead of its count and verdict. Its JSON is never deleted.
3. **P1 and the appeal** are explained on the page, in «If you are the vendor».
4. **Daily build:** a scheduled workflow builds the site every day at 05:30 UTC. If something changed, it commits to main and starts `deploy.yml`. The deploy still waits for Albert's approval in the `production` environment. The workflow has no deploy step and no deploy secret.

## What this changes in what the product does, reads, writes or sends
- **The site writes:** a second public schema file (`/observatory/minimum/minim-result.v3.schema.json`) and, for expired results, a different line.
- **The repository:** a GitHub workflow now writes to main once a day, when the build changes something. It uses the workflow's own token, as the hourly GitHub stats workflow already does. It can start `deploy.yml`, but cannot approve it.
- Nothing else is read or sent. The program (`qtorb/rosmarops`) does not change.

## Consequences
- A result comes out on its day, and an expired one is withdrawn, with one approval from Albert and no pull request.
- On a day with nothing to publish or withdraw, the build changes nothing and no deploy is asked for. Checked with builds for 2 and 3 December 2026.
- The schema v3 has no copy in vigil `docs/research/minim/schema/` yet. That folder holds the v2 one, so the copy is still to be made there.
- The line under a product on the Observatory index still shows the count of an expired result. That is left for later.
