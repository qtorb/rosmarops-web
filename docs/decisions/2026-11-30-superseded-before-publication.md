# Control Baseline: a result corrected before its day never comes out

- Status: accepted. Option A, signed by Albert on 30-11-2026 at 17:47. Block 285, GTM-257. The brief is in vigil `docs/briefs/GTM-257.md`, «Continuación». It answers the stop raised while copying the results reviewed by CTO-81.

## Context
- A result is one file per measurement, and files are never deleted. A correction is a new file with `supersedes` set to the date of the file it replaces.
- The site published every file on its own `vendor.publish_after` and never looked at `supersedes`.
- Paperclip's file of 25-11 (5 of 7) was due on 10-12. Its corrected file of 30-11 (4 of 7) was notified again and is due on 14-12. So from 10-12 to 13-12 the site would have published the superseded result. That is four days before the real result, and it was not in the announcement of 10-12.
- The same gap showed results in the history that were never announced: for n8n, the files of 25-11 and 29-11.

## Decision
A file F of a candidate never comes out, neither in the tables nor in the history nor in the public JSON, if both hold:
- another file G of the same candidate has `G.supersedes == F.measured_at`;
- G was measured before F's `vendor.publish_after`.

Each file is judged on its own, so the rule applies along a chain. A file corrected on or after its publish day had come out, so it stays in the history.

The same filter applies to the announcement of the results still waiting. It names only the file that will come out, with that file's day.

## What this changes in what the product does, reads, writes or sends
- **The site:** it no longer shows, and no longer copies to `/observatory/minimum/<id>/`, a result corrected before its day.
- **Results already public:** none is hidden. On 30-11 no Control Baseline result is out yet; the first come out on 10-12.
- **Nothing else** is read or sent. The program (`qtorb/rosmarops`) does not change.

## Consequences
- With the results reviewed on 30-11 (CTO-81), built as if it were the 9, 10, 11, 13 and 14-12:
  - 10-12: Dify (cloud), Gumloop, Microsoft Copilot Autopilot, n8n and n8n (Cloud), each with its file of 30-11. n8n shows 4 of 6 with no earlier history.
  - 11-12: Meta Muse.
  - 13-12: Grok Bot (3 of 5) and Instinct (0 of 6).
  - 14-12: Paperclip (4 of 7), alone in its history.
  
  On each of those days, what the criterion page announces for the day is what comes out that day.
- **The superseded files** stay on disk and in the repository as the record of the measurement.
- **Tests:** `observatory/tests/test_minimum_superseded.py`.
