"""The RosmarOps Control Baseline (GTM-223, block 206): results on disk, the rules the schema does not cover, and which
results are published.

A result is observatory/data/minimum/<id>/<measured_at>.json, valid against observatory/schema/minim-result.v2.schema.json
(a copy of vigil docs/research/minim/schema/, unchanged). The pages and the public copies are written by build.py.

Rules checked here (vigil docs/research/2026-11-25-minim-de-control-v4-canvis.md, signed 25-11; GTM-223 point 1):
- the folder is candidate.id and the file name is measured_at;
- the seven criteria, M1 to M7, once each and in that order;
- F1 (applies.third_party_agents) is yes or no, F2 (applies.runs_on) is user_machine, vendor_cloud or unknown;
  unknown when no public source says where its agents run (GTM-256, signed by Albert on 30-11 16:37; vigil
  docs/research/2026-11-30-cto-80-decisiones-y-correcciones.md §1 d);
- M2 is not_applicable exactly when F1 is no, M3 exactly when F2 is vendor_cloud (so with F2 unknown, M3 applies and
  stays unknown unless another source settles it), and no other criterion is;
- total = the criteria that apply, met = those with yes, passes = (met == total);
- schema_version 2 or 3 (each checked against its own schema, SCHEMAS);
- vendor.publish_after >= vendor.notified_at + 14 days, expires_at = measured_at + 90 days;
  except (P1, signed by Albert on 27-11; vigil docs/research/2026-11-27-familias-lanzamiento-y-agentes-en-el-ordenador-
  del-fabricante.md): when the vendor confirmed or corrected the result in public (reply received or changed_product,
  with reply_at and reply_url), publish_after may be earlier, but never before reply_at;
- a reply other than none has reply_at; a disputed reply has reply_url.
And what the page needs to say it with the signed texts (GTM-223 point 7: a missing text stops the build):
- installed by whoever uses it (F2 user_machine) needs tested_version, the vendor's cloud needs tested_plan, which is
  empty when the vendor has no named plan to cite (the page then names no plan); with F2 unknown, tested_plan must be
  there (it may be empty) and tested_version is not required;
- a criterion never has how = none (there is no text for it).
"""

import datetime
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "observatory" / "data" / "minimum"
SCHEMA = ROOT / "observatory" / "schema" / "minim-result.v2.schema.json"
SCHEMA_NAME = SCHEMA.name
# GTM-253 (schema v3, signed by Albert 30-11 15:32): v3 adds an optional «test» per criterion and «review_url»; a v2
# result stays valid as it is. Each result is checked against the schema of its schema_version.
SCHEMAS = {2: SCHEMA, 3: ROOT / "observatory" / "schema" / "minim-result.v3.schema.json"}


def schema_for(r):
    """The schema file of a result, by its schema_version."""
    v = r.get("schema_version")
    if v not in SCHEMAS:
        raise ValueError(f"schema_version {v!r} has no schema")
    return SCHEMAS[v]


def expired(r, today):
    """GTM-253: a result whose expires_at is before the day of the build is no longer shown as current. Its JSON stays
    published."""
    return day(r["expires_at"]) < day(today)
# GTM-232: the families, each with the kinds it groups and its address in each language (spec
# vigil docs/research/2026-11-27-minimo-de-control-fichas-de-familia.md §1).
FAMILIES = ROOT / "observatory" / "data" / "minimum-families.json"
# The criteria version the criterion page states (the v4 criteria, signed by Albert on 25-11).
CRITERIA_VERSION = 4
IDS = ["M1", "M2", "M3", "M4", "M5", "M6", "M7"]


def day(s):
    return datetime.date.fromisoformat(s)


def public_reply(v):
    """P1: the vendor answered in public, confirming or correcting the result. Only then may the result come out before
    the 14 days. «none» and «disputed» never qualify: a dispute is an answer, but not one that agrees on what to
    publish. A reply without a date or without a public link does not count either."""
    return v.get("reply") in ("received", "changed_product") and bool(v.get("reply_at")) and bool(v.get("reply_url"))


def problems(r, path=None):
    """What breaks the rules in one result (an empty list if nothing)."""
    out = []
    path = Path(path) if path else None
    if path is not None:
        if path.parent.name != r["candidate"]["id"]:
            out.append(f"folder {path.parent.name!r} is not candidate.id {r['candidate']['id']!r}")
        if path.stem != r["measured_at"]:
            out.append(f"file name {path.stem!r} is not measured_at {r['measured_at']!r}")
    if r.get("schema_version") not in SCHEMAS:
        out.append(f"schema_version {r.get('schema_version')!r} has no schema")
    crit = r["criteria"]
    if [c["id"] for c in crit] != IDS:
        out.append("criteria are not M1 to M7, once each and in order")
    f1 = r["applies"]["third_party_agents"]["value"]
    f2 = r["applies"]["runs_on"]["value"]
    if f1 not in ("yes", "no"):
        out.append(f"applies.third_party_agents is {f1!r}, not yes or no")
    if f2 not in ("user_machine", "vendor_cloud", "unknown"):
        out.append(f"applies.runs_on is {f2!r}, not user_machine, vendor_cloud or unknown")
    na = {"M2": f1 == "no", "M3": f2 == "vendor_cloud"}
    for c in crit:
        should = na.get(c["id"], False)
        if (c["result"] == "not_applicable") != should:
            out.append(f"{c['id']} is {c['result']!r}; it {'must' if should else 'must not'} be not_applicable")
        if c["how"] == "none":
            out.append(f"{c['id']}: how is none, and the page has no text for it")
    applicable = [c for c in crit if c["result"] != "not_applicable"]
    met = sum(1 for c in applicable if c["result"] == "yes")
    if r["total"] != len(applicable):
        out.append(f"total is {r['total']}, the criteria that apply are {len(applicable)}")
    if r["met"] != met:
        out.append(f"met is {r['met']}, the criteria with yes are {met}")
    if r["passes"] != (met == len(applicable)):
        out.append(f"passes is {r['passes']}, it should be {met == len(applicable)}")
    v = r["vendor"]
    if day(v["publish_after"]) < day(v["notified_at"]) + datetime.timedelta(days=14) and not public_reply(v):
        out.append("vendor.publish_after is less than 14 days after vendor.notified_at")
    if public_reply(v) and day(v["publish_after"]) < day(v["reply_at"]):
        out.append("vendor.publish_after is earlier than vendor.reply_at")
    if day(r["expires_at"]) != day(r["measured_at"]) + datetime.timedelta(days=90):
        out.append("expires_at is not measured_at + 90 days")
    if v["reply"] != "none" and not v.get("reply_at"):
        out.append(f"vendor.reply is {v['reply']!r} without reply_at")
    if v["reply"] == "disputed" and not v.get("reply_url"):
        out.append("vendor.reply is disputed without reply_url")
    if f2 == "user_machine" and not r.get("tested_version"):
        out.append("installed by whoever uses it, without tested_version")
    if f2 == "vendor_cloud" and "tested_plan" not in r:  # empty when the vendor has no named plan to cite
        out.append("in the vendor's cloud, without tested_plan")
    if f2 == "unknown" and "tested_plan" not in r:  # GTM-256: may be empty; tested_version is not required
        out.append("where it runs is unknown, without tested_plan")
    return out


def files(data=DATA):
    return sorted(Path(data).glob("*/*.json"))


def load(data=DATA):
    """Every result on disk, as (path, result). Stops on a broken rule."""
    out = []
    for f in files(data):
        r = json.loads(f.read_text(encoding="utf-8"))
        bad = problems(r, f)
        if bad:
            raise SystemExit(f"{f}: " + "; ".join(bad))
        out.append((f, r))
    return out


def superseded_before_publication(results):
    """GTM-257 (rule signed by Albert, 30-11 17:47; ADR docs/decisions/2026-11-30-superseded-before-publication.md):
    the results that never come out. A file F of a candidate never comes out, neither in the tables nor in the history,
    when another file G of the same candidate has G.supersedes == F.measured_at and G.measured_at earlier than
    F.vendor.publish_after: it was corrected before its day. Each file is judged on its own, so it applies along a
    chain (25-11 corrected by 29-11, corrected by 30-11: neither 25-11 nor 29-11 comes out). A file corrected on or after
    its publish_after was public, so it stays in the history. Returns the set of (candidate id, measured_at)."""
    out = set()
    for _, g in results:
        sup = g.get("supersedes")
        if not sup:
            continue
        for _, f in results:
            if (f["candidate"]["id"] == g["candidate"]["id"] and f["measured_at"] == sup
                    and day(g["measured_at"]) < day(f["vendor"]["publish_after"])):
                out.add((f["candidate"]["id"], f["measured_at"]))
    return out


def shown(results):
    """The results without those superseded before their publication (GTM-257)."""
    gone = superseded_before_publication(results)
    return [(f, r) for f, r in results if (r["candidate"]["id"], r["measured_at"]) not in gone]


def published(results, today):
    """Only the results whose vendor.publish_after is today or earlier, by id, oldest first; never one superseded
    before its publication (GTM-257)."""
    by = {}
    for f, r in shown(results):
        if day(r["vendor"]["publish_after"]) <= day(today):
            by.setdefault(r["candidate"]["id"], []).append(r)
    return {k: sorted(v, key=lambda r: r["measured_at"]) for k, v in sorted(by.items())}


def pending(results, today):
    """The results still waiting for their vendor.publish_after (later than today): the latest file of each product,
    in the order of publish_after and then of the product's name (GTM-244)."""
    by = {}
    for f, r in shown(results):  # GTM-257: a result superseded before its publication is never announced either
        rid = r["candidate"]["id"]
        if rid not in by or r["measured_at"] >= by[rid]["measured_at"]:
            by[rid] = r
    out = [r for r in by.values() if day(r["vendor"]["publish_after"]) > day(today)]
    return sorted(out, key=lambda r: (r["vendor"]["publish_after"], r["candidate"]["name"].lower(), r["candidate"]["id"]))


def owner_agent(rid, agent_ids):
    """Which Observatory product a result belongs to: the same id, or the id with «-cloud» at the end (n8n-cloud is
    n8n in the vendor's cloud; GTM-221 §4). None if there is no such product."""
    if rid in agent_ids:
        return rid
    if rid.endswith("-cloud") and rid[: -len("-cloud")] in agent_ids:
        return rid[: -len("-cloud")]
    return None


def families(path=FAMILIES):
    """The families, in their order. Stops if two families share a kind or an address."""
    fams = json.loads(Path(path).read_text(encoding="utf-8"))["families"]
    kinds = [k for f in fams for k in f["kinds"]]
    if len(kinds) != len(set(kinds)):
        raise SystemExit(f"{path}: a kind is in two families")
    paths = [p for f in fams for p in f["path"].values()]
    if len(paths) != len(set(paths)):
        raise SystemExit(f"{path}: two families share an address")
    return fams


def family_of(r, fams):
    """The family a result belongs to, by its kind; None for a kind no family groups (agent_framework)."""
    return next((f for f in fams if r["kind"] in f["kinds"]), None)


def clashes(fams, results, crit_path):
    """Addresses a family page and a result page would share: a family's folder under the criterion page that is the
    candidate.id of some result on disk (published or not). Empty when there is none."""
    ids = {r["candidate"]["id"] for _, r in results}
    out = []
    for f in fams:
        for lang, p in f["path"].items():
            slug = p[len(crit_path[lang]):].strip("/")
            if not p.startswith(crit_path[lang]) or "/" in slug or not slug:
                out.append(f"{p} is not one folder under {crit_path[lang]}")
            elif slug in ids:
                out.append(f"{p} is also the page of the result {slug!r}")
    return out
