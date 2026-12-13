#!/usr/bin/env python3
"""Decide whether a daily synopsis needs an alert to Albert, and write the Postmark message (GTM-23 §7).

  python3 observatory/daily_alert.py push FILE [FILE...]   alert if a file is invalid, incomplete or has held items
  python3 observatory/daily_alert.py missing YYYY-MM-DD    alert that the day's file does not exist
  python3 observatory/daily_alert.py repeat YYYY-MM-DD     alert if observatory/raw/D.json is missing, or if a source
                                                           has opened false in it and in the day before's (GTM-90),
                                                           or if a sandbox template's page lost a watched string (GTM-175)
  python3 observatory/daily_alert.py consistency YYYY-MM-DD FILE
                                                           alert with a FOCO line if FILE (the output of
                                                           agent_lists.py check) lists problems (GTM-99)
  python3 observatory/daily_alert.py deploys YYYY-MM-DD    alert if a «Deploy to OVH» run has waited for approval in
                                                           production for more than 2 hours, or if the last deploy
                                                           that finished well is older than 24 hours and main has
                                                           commits to deploy after it (reads the GitHub API with
                                                           $GH_TOKEN; GEO second reading, signed by Albert 13-12)

Writes one JSON message per alert to the folder in $ALERT_DIR (default: ./alerts) and prints how many.
Sending is done by the workflow with curl. The recipient is fixed here; nothing else is ever addressed.
"""

import datetime
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import daily_check  # noqa: E402

TO = "albert@rosmarops.com"
FROM = "RosmarOps Observatorio <observatorio@rosmarops.com>"
VIGIL = "https://github.com/qtorb/rosmarops-vigil/blob/master/"
OBS = Path(__file__).resolve().parent
RAW_DIR = OBS / "raw"
SOURCES = OBS / "sources.json"


def message(date, reason, lines, summary_ref=None):
    body = [f"Fecha: {date}", f"Motivo: {reason}", ""] + lines
    if summary_ref:
        body += ["", "Resumen interno: " + VIGIL + summary_ref]
    return {"From": FROM, "To": TO, "Subject": f"Sinopsis diaria {date}: {reason}",
            "TextBody": "\n".join(body) + "\n", "MessageStream": "outbound"}


def for_file(path):
    path = Path(path)
    date = path.stem
    errs = daily_check.check(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    ref = data.get("summary_ref") if isinstance(data, dict) else None
    out = []
    if errs:
        out.append(message(date, "fichero no válido", ["Errores:"] + [f"- {e}" for e in errs], ref))
        return out
    if data.get("status") == "incomplete":
        out.append(message(date, "revisión incompleta", incomplete_lines(date, data), ref))
    elif data.get("held"):
        lines = ["Puntos retenidos:"]
        for h in data["held"]:
            rule = f"regla {h['rule']}" if h.get("rule") else "sin regla"
            lines += [f"- {h['text_en']}", f"  {rule}: {h['reason']}", f"  fuente: {h['source_url']}"]
        out.append(message(date, "retenidos", lines, ref))
    return out


def incomplete_lines(date, data, raw_dir=None):
    """GTM-155: since GTM-90 an incomplete day still publishes what came from the sources that opened. Say how many
    points went out, which sources could not be read and why, and what was held, grouped by reason."""
    items = data.get("items", [])
    lines = [f"Publicados: {len(items)} {'punto' if len(items) == 1 else 'puntos'} de las fuentes que se abrieron."]
    raw = read_raw(RAW_DIR if raw_dir is None else raw_dir, date) or {}
    reasons = {}
    try:
        names = {s["id"]: s["name"] for s in json.loads(SOURCES.read_text(encoding="utf-8"))["sources"]}
    except (OSError, ValueError, KeyError):
        names = {}
    for s in raw.get("sources", []) if isinstance(raw, dict) else []:
        if not s.get("opened"):
            reasons[names.get(s.get("id"), s.get("id"))] = s.get("reason") or "sin motivo"
    lines += ["", "Sin leer:"] + [f"- {n}: {reasons.get(n, 'sin motivo en el raw')}" for n in data.get("not_checked", [])]
    groups = {"Fuera por tope (R9):": [], "Fuera de alcance (R11):": [], "Otros retenidos:": []}
    for h in data.get("held", []):
        key = ("Fuera por tope (R9):" if "tope" in h.get("reason", "") else
               "Fuera de alcance (R11):" if h.get("rule") == 11 else "Otros retenidos:")
        groups[key].append(h)
    for title, hs in groups.items():
        if hs:
            lines += ["", title] + [f"- {h['source_url']}" + ("" if "tope" in h.get("reason", "") else f": {h['reason']}")
                                    for h in hs]
    return lines


def plain(subject, lines):
    return {"From": FROM, "To": TO, "Subject": subject, "TextBody": "\n".join(lines) + "\n", "MessageStream": "outbound"}


def read_raw(raw_dir, date):
    p = Path(raw_dir) / f"{date}.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def for_repeat(date, raw_dir=None, sources_file=SOURCES):
    """GTM-90: no collector data for D, or sources with opened false on D and on the day before."""
    raw_dir = RAW_DIR if raw_dir is None else raw_dir
    today = read_raw(raw_dir, date)
    if today is None:
        return [plain(f"Observatorio: sin datos del recolector ({date})",
                      [f"Fecha: {date}", f"No existe o no se puede leer observatory/raw/{date}.json en main.",
                       "El recolector (observatory-collect.yml) no ha escrito el fichero del día."])]
    prev_date = (datetime.date.fromisoformat(date) - datetime.timedelta(days=1)).isoformat()
    prev = read_raw(raw_dir, prev_date)
    if prev is None:
        return []
    names = {s["id"]: s["name"] for s in json.loads(Path(sources_file).read_text(encoding="utf-8"))["sources"]}
    closed_prev = {s["id"]: s for s in prev.get("sources", []) if s.get("opened") is False}
    lines = []
    for s in today.get("sources", []):
        if s.get("opened") is False and s.get("id") in closed_prev:
            lines.append(f"- {s['id']} {names.get(s['id'], '?')}: {prev_date}: {closed_prev[s['id']].get('reason')} | "
                         f"{date}: {s.get('reason')}")
    if not lines:
        return []
    return [plain(f"Observatorio: fuente que falla 2 días seguidos ({date})",
                  [f"Fecha: {date}", "Fuentes con opened false dos días seguidos:"] + lines)]


def for_templates(date, raw_dir=None, sources_file=SOURCES):
    """GTM-175: a sandbox template's official page no longer has a string its template rests on; /sandbox/ shows it as
    «Por revisar» after the next build."""
    today = read_raw(RAW_DIR if raw_dir is None else raw_dir, date)
    if not today:
        return []
    src = {s["id"]: s for s in json.loads(Path(sources_file).read_text(encoding="utf-8"))["sources"]}
    lines = []
    for s in today.get("sources", []):
        if s.get("missing"):
            info = src.get(s["id"], {})
            lines.append(f"- {s['id']} {info.get('name', '?')}: {info.get('public_url', '?')}")
            lines += [f"    falta: «{m}»" for m in s["missing"]]
    if not lines:
        return []
    return [plain(f"Observatorio: plantilla de sandbox por revisar ({date})",
                  [f"Fecha: {date}", "Estas páginas oficiales ya no dicen lo que sostiene su plantilla:"] + lines
                  + ["", "El recolector ya ha dejado /sandbox/ con «Por revisar» en main: sale en la web en el siguiente despliegue."])]


def for_consistency(date, report):
    """GTM-99: the web contradicts the agent files or the program's latest release. Same channel, one FOCO line first."""
    lines = [ln.removeprefix("::error::").removeprefix("FAIL ").removeprefix("::warning::").removeprefix("WARN ").strip()
             for ln in report.splitlines()]  # GTM-173: release lag is a warning, still reported
    problems = [ln for ln in lines if ln and not ln.startswith("agent lists:")]
    if not problems:
        return []
    return [plain(f"Observatorio: FOCO web incoherente con los agentes ({date})",
                  [f"FOCO: la web dice algo distinto de las fichas de agente o de la última versión publicada ({len(problems)}).",
                   f"Fecha: {date}", "Problemas:"] + [f"- {p}" for p in problems]
                  + ["", "Si es una versión nueva del programa, el PR automático de esa versión lo arregla al fusionarlo."])]


# GEO second reading (signed by Albert 13-12): from 10-12 to 13-12 nothing reached rosmarops.com, because every
# «Deploy to OVH» run waited for Albert's approval in the production environment and was then cancelled. The approval
# stays; this only tells him, by the same channel, when a run is waiting or when main has gone a day without a deploy.
REPO = "qtorb/rosmarops-web"
DEPLOY_WORKFLOW = "deploy.yml"
DEPLOY_PATHS = ("site/", "wp/", ".github/workflows/deploy.yml")  # the paths that trigger a deploy (deploy.yml «on: push»)
WAIT_LIMIT = datetime.timedelta(hours=2)
STALE_LIMIT = datetime.timedelta(hours=24)


def _when(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))


def for_deploys(date, now, waiting, last_success, undeployed):
    """waiting: [{"url", "created_at", "environments": [...]}] for the deploy runs that are not completed;
    last_success: {"url", "updated_at", "head_sha"} of the latest deploy run that finished with success, or None;
    undeployed: [{"sha", "date", "message"}], the commits on main after it that touch the deploy paths."""
    now = _when(now) if isinstance(now, str) else now
    lines = []
    for r in waiting:
        if "production" in r.get("environments", []) and now - _when(r["created_at"]) > WAIT_LIMIT:
            hours = int((now - _when(r["created_at"])).total_seconds() // 3600)
            lines.append(f"- Esperando tu aprobación en production desde hace {hours} h: {r['url']}")
    if last_success is not None and undeployed and now - _when(last_success["updated_at"]) > STALE_LIMIT:
        hours = int((now - _when(last_success["updated_at"])).total_seconds() // 3600)
        lines.append(f"- El último despliegue que acabó bien es de hace {hours} h ({last_success['updated_at']}): "
                     f"{last_success['url']}")
        lines.append(f"  Después hay {len(undeployed)} commit(s) en main que tocan lo que se despliega, por ejemplo:")
        for c in undeployed[:5]:
            lines.append(f"  · {c['date']} {c['sha'][:7]} {c['message']}")
    if not lines:
        return []
    return [plain(f"Web: despliegue pendiente ({date})",
                  [f"Fecha: {date}", "rosmarops.com no tiene lo último de main:"] + lines
                  + ["", "Lo que no se despliega no está en línea, aunque esté fusionado: páginas, resultados del mínimo "
                         "de control y portadas."])]


def _api(path):
    req = urllib.request.Request("https://api.github.com/repos/" + REPO + path,
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "RosmarOps-daily-alert"})
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def deploy_state():
    """Read from the GitHub API what for_deploys needs."""
    runs = _api(f"/actions/workflows/{DEPLOY_WORKFLOW}/runs?per_page=30")["workflow_runs"]
    waiting = []
    for r in runs:
        if r["status"] != "completed":
            envs = [d["environment"]["name"] for d in _api(f"/actions/runs/{r['id']}/pending_deployments")]
            waiting.append({"url": r["html_url"], "created_at": r["created_at"], "environments": envs})
    ok = _api(f"/actions/workflows/{DEPLOY_WORKFLOW}/runs?status=success&per_page=1")["workflow_runs"]
    if not ok:
        return waiting, None, []
    last = {"url": ok[0]["html_url"], "updated_at": ok[0]["updated_at"], "head_sha": ok[0]["head_sha"]}
    cmp = _api(f"/compare/{last['head_sha']}...main")
    undeployed = []
    for c in cmp.get("commits", []):
        files = _api(f"/commits/{c['sha']}").get("files", [])
        if any(f["filename"].startswith(DEPLOY_PATHS) for f in files):
            undeployed.append({"sha": c["sha"], "date": c["commit"]["committer"]["date"],
                               "message": c["commit"]["message"].splitlines()[0][:100]})
    return waiting, last, undeployed[::-1]  # newest first


def main(argv):
    if len(argv) < 2 or argv[0] not in ("push", "missing", "repeat", "consistency", "deploys"):
        sys.exit(__doc__)
    msgs = []
    if argv[0] == "push":
        for f in argv[1:]:
            msgs += for_file(f)
    elif argv[0] == "repeat":
        msgs += for_repeat(argv[1])
        msgs += for_templates(argv[1])
    elif argv[0] == "deploys":
        waiting, last, undeployed = deploy_state()
        msgs += for_deploys(argv[1], datetime.datetime.now(datetime.timezone.utc), waiting, last, undeployed)
    elif argv[0] == "consistency":
        msgs += for_consistency(argv[1], Path(argv[2]).read_text(encoding="utf-8") if len(argv) > 2 else "")
    else:
        date = argv[1]
        msgs.append(message(date, "sin fichero a las 15:30",
                            [f"No existe observatory/daily/{date}.json en main.", "Las revisiones de las 08:13 y de las 14:13 no han terminado o no han escrito el fichero."]))
    out = Path(os.environ.get("ALERT_DIR", "alerts"))
    out.mkdir(parents=True, exist_ok=True)
    for i, m in enumerate(msgs):
        (out / f"{argv[0]}-{i}.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")
    print(len(msgs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
