#!/usr/bin/env python3
"""Daily watch of the Control Baseline evidence (BV-338 part A): internal, never published.

For the latest result of each product in observatory/data/minimum/, it opens every evidence_url (of F1, F2 and the
criteria M1 to M7) and every test.evidence_url, and writes observatory/data/minimum-watch/<date>.json (date in Madrid,
like the collector) with, per product, criterion and address: the HTTP code, the final address after redirects, the
SHA-256 of the page's main text and its state against the previous reading of the same address:

- same: same final address, same main-text hash;
- changed: same final address, another main-text hash;
- moved: another final address (than the previous reading's, or than the address itself when there is no previous
  reading);
- gone: an HTTP 4xx/5xx or no answer from the domain today and also at the previous reading (two readings in a row);
- unreachable: the same failure, the first time (it becomes gone if it happens again at the next reading);
- blocked: the site refuses the robot (403, 429 or a challenge wall); not compared;
- new: first reading of the address, opened, at the address itself.

Nothing here changes a result or a page: the advisor reads the file and decides what goes «to review».

Pages are read the way the collector reads them (collect.py): its User-Agent, its timeout, its retries and pause, and
the system curl with the same User-Agent when Python's client gets a 403 (GTM-98). The main text is the one llms_full.py
extracts (inside <main>, without header, menu, footer, scripts, styles, forms or hidden parts); before hashing, every
date the collector recognises (collect.DATE_RES) and every clock time is replaced by a fixed mark, so a page that only
changes its «Last updated» date, or prints today's date, keeps its hash.

    python3 observatory/minimum_watch.py                # write observatory/data/minimum-watch/<today>.json
    python3 observatory/minimum_watch.py --out FILE     # write elsewhere (the previous reading is still taken from the
                                                        # watch folder)

Prints a summary in Markdown on standard output (also appended to $GITHUB_STEP_SUMMARY when set) and one ::warning::
line per changed, gone or moved address, so the run ends in yellow, never red, for them. Exit code 0 unless the script
itself breaks.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect  # noqa: E402
import llms_full  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MIN_DATA = ROOT / "observatory" / "data" / "minimum"
WATCH_DIR = ROOT / "observatory" / "data" / "minimum-watch"
WATCH_VERSION = 1
WORKERS = 8  # addresses read at the same time, as the collector reads its sources in parallel

WARN = ("changed", "gone", "moved")
FAILED = ("unreachable", "gone")
# Signs of a page that is a wall for robots, not the page asked for (Cloudflare's and similar challenges).
WALL = re.compile(r"cf-chl-|challenge-platform|<title>\s*(Just a moment|Attention Required|Access denied)", re.I)
CLOCK = re.compile(r"(?<!\d)\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp]\.?[Mm]\.?)?(?:\s*(?:UTC|GMT|CET|CEST|PST|PDT|EST|EDT))?")
DATE_MARK = "<date>"


class Fail(Exception):
    """A page that did not open: code is the HTTP status, or None when the domain did not answer."""

    def __init__(self, code, reason):
        super().__init__(reason)
        self.code, self.reason = code, reason


# ------------------------------------------------------------------------------------------------ reading a page

def _urllib(url):
    req = urllib.request.Request(url, headers={"User-Agent": collect.UA})
    try:
        with urllib.request.urlopen(req, timeout=collect.TIMEOUT) as r:
            return r.status, r.geturl(), r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 - the body of an error page is only looked at for a wall
            pass
        return e.code, e.geturl() or url, body


def _curl(url):
    p = subprocess.run(["curl", "-sS", "-L", "--max-time", str(collect.TIMEOUT), "-A", collect.UA, "-o", "-",
                        "-w", "\n%{http_code} %{url_effective}", url],
                       capture_output=True, timeout=collect.TIMEOUT + 10)
    body, _, tail = p.stdout.decode("utf-8", errors="replace").rpartition("\n")
    code, _, final = tail.partition(" ")
    if p.returncode or not code.isdigit() or code == "000":
        raise Fail(None, f"curl exit {p.returncode}")
    return int(code), final or url, body


def read(url):
    """(status, final address, body) of url, read like the collector reads its sources.

    A 2xx returns. A 403 (and 429) is read again with curl and the same User-Agent, as collect.http_get does for the
    sources that need it; still refused, or a challenge wall, raises Fail with that code. Any other failure is retried
    collect.RETRIES times with collect.PAUSE between tries and then raises Fail."""
    def once():
        try:
            code, final, body = _urllib(url)
        except Fail:
            raise
        except Exception as e:  # noqa: BLE001 - DNS, refused connection, timeout, TLS: the domain did not answer
            raise Fail(None, f"{type(e).__name__}: {e}")
        if code in (403, 429) or (code >= 400 and WALL.search(body[:20000])):
            try:
                code, final, body = _curl(url)
            except Exception:  # noqa: BLE001 - curl is a second try only; the first answer stands
                pass
        if 200 <= code < 300:
            return code, final, body
        raise Fail(code, f"HTTP {code}")

    last = None
    for attempt in range(collect.RETRIES + 1):
        if attempt:
            collect.sleep(collect.PAUSE)
        try:
            return once()
        except Fail as e:
            last = e
            if e.code in (403, 429) or (e.code is not None and 400 <= e.code < 500):
                break  # a refusal or a missing page answers the same at once: no retry
    raise last


def blocked(code, body=""):
    return code in (403, 429) or bool(WALL.search(body[:20000]))


def main_text(body):
    """The page's main text with its dates and clock times replaced by a fixed mark."""
    _h1, text = llms_full.page_text(body)
    if _h1:
        text = _h1 + "\n" + text
    for rx, _parts in collect.DATE_RES:
        text = rx.sub(DATE_MARK, text)
    return CLOCK.sub(DATE_MARK, text)


def text_hash(body):
    return hashlib.sha256(main_text(body).encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ what to watch

def latest_results(data=MIN_DATA):
    """The latest result of each product (by measured_at, the file name), sorted by product id."""
    by = {}
    for f in sorted(Path(data).glob("*/*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        pid = r["candidate"]["id"]
        if pid not in by or r["measured_at"] > by[pid]["measured_at"]:
            by[pid] = r
    return [by[k] for k in sorted(by)]


def targets(results):
    """(product, measured_at, criterion, field, url) of every evidence address, in file order."""
    out = []
    for r in results:
        pid, m = r["candidate"]["id"], r["measured_at"]
        for crit, key in (("F1", "third_party_agents"), ("F2", "runs_on")):
            u = r.get("applies", {}).get(key, {}).get("evidence_url")
            if u:
                out.append((pid, m, crit, "evidence_url", u))
        for c in r.get("criteria", []):
            if c.get("evidence_url"):
                out.append((pid, m, c["id"], "evidence_url", c["evidence_url"]))
            t = c.get("test") or {}
            if t.get("evidence_url"):
                out.append((pid, m, c["id"], "test.evidence_url", t["evidence_url"]))
    return out


def previous_readings(day, watch_dir=WATCH_DIR):
    """{url: entry} of the latest watch file before day, and its date (None when there is none)."""
    earlier = sorted(f for f in Path(watch_dir).glob("*.json") if f.stem < day)
    if not earlier:
        return {}, None
    d = json.loads(earlier[-1].read_text(encoding="utf-8"))
    return {e["url"]: e for e in d.get("entries", [])}, d.get("date")


# ------------------------------------------------------------------------------------------------ comparing

def judge(url, now, prev):
    """The state of one address. now: {status, final_url, sha256, failure}; prev: the previous entry or None."""
    if now["failure"] == "blocked":
        return "blocked"
    if now["failure"]:
        return "gone" if prev and prev.get("state") in FAILED else "unreachable"
    expected = prev["final_url"] if prev and prev.get("final_url") else url
    if now["final_url"] != expected:
        return "moved"
    if not prev or not prev.get("sha256"):
        return "new"
    return "same" if now["sha256"] == prev["sha256"] else "changed"


def watch(day, results, prev, prev_date, reader=read):
    def one(url):
        try:
            code, final, body = reader(url)
            return {"status": code, "final_url": final, "sha256": text_hash(body), "failure": None, "reason": ""}
        except Fail as e:
            kind = "blocked" if e.code is not None and blocked(e.code) else "error"
            return {"status": e.code, "final_url": None, "sha256": None, "failure": kind, "reason": e.reason}

    urls = list(dict.fromkeys(t[-1] for t in targets(results)))  # each address once, in file order
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        pages = dict(zip(urls, ex.map(one, urls)))
    entries = []
    for pid, m, crit, field, url in targets(results):
        now, p = pages[url], prev.get(url)
        entries.append({
            "product": pid,
            "measured_at": m,
            "criterion": crit,
            "field": field,
            "url": url,
            "state": judge(url, now, p),
            "status": now["status"],
            "final_url": now["final_url"],
            "sha256": now["sha256"],
            "previous_status": p.get("status") if p else None,
            "previous_final_url": p.get("final_url") if p else None,
            "previous_sha256": p.get("sha256") if p else None,
            "reason": now["reason"],
        })
    counts = {}
    for e in entries:
        counts[e["state"]] = counts.get(e["state"], 0) + 1
    return {
        "watch_version": WATCH_VERSION,
        "date": day,
        "previous_date": prev_date,
        "user_agent": collect.UA,
        "counts": dict(sorted(counts.items())),
        "entries": entries,
    }


def summary(out):
    """(Markdown summary, warning lines) of a watch file."""
    warn = [e for e in out["entries"] if e["state"] in WARN]
    blocked_urls = sorted({e["url"] for e in out["entries"] if e["state"] == "blocked"})
    lines = [f"## Control Baseline evidence watch, {out['date']}", "",
             f"Previous reading: {out['previous_date'] or 'none'}. "
             + ", ".join(f"{k}: {v}" for k, v in out["counts"].items()), ""]
    if warn:
        lines += ["### To look at (changed, gone, moved)", "",
                  "| product | criterion | state | HTTP | address | final address |", "|---|---|---|---|---|---|"]
        lines += [f"| {e['product']} | {e['criterion']} | {e['state']} | {e.get('status') or ''} | {e['url']} | "
                  f"{e.get('final_url') or ''} |" for e in warn]
        lines.append("")
    else:
        lines += ["Nothing changed, gone or moved.", ""]
    if blocked_urls:
        lines += [f"### Blocked for the robot ({len(blocked_urls)})", ""] + [f"- {u}" for u in blocked_urls] + [""]
    warnings = [f"::warning::{e['product']} {e['criterion']} {e['state']}: {e['url']}" for e in warn]
    if len(blocked_urls) > 3:
        warnings.append(f"::warning::{len(blocked_urls)} evidence addresses block the robot (more than three)")
    return "\n".join(lines), warnings


def write(path, out):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", help="write the file here instead of observatory/data/minimum-watch/<date>.json")
    ap.add_argument("--date", help="the reading's date (default: today in Madrid)")
    a = ap.parse_args(argv)
    day = a.date or datetime.datetime.now(collect.MADRID).date().isoformat()
    prev, prev_date = previous_readings(day)
    out = watch(day, latest_results(), prev, prev_date)
    write(a.out or WATCH_DIR / f"{day}.json", out)
    text, warnings = summary(out)
    print(text)
    for w in warnings:
        print(w)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
