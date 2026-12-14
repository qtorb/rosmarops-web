#!/usr/bin/env python3
"""The witness keys on rosmarops.com: /witness-key/ (EN, ES, CA) for people and
/.well-known/rosmarops-witness-keys.json for the mediator (contract witness.v1 §2).

tools/witness-key/keys.json holds the bytes https://app.rosmarops.com/api/v1/witness/keys serves, exactly. The
.well-known file is a byte-for-byte copy of it. The pages show each key as served (unpadded base64url), its key id, the
SHA-256 of its 32 bytes (in hex), the date it is valid from and, once it has one, the date it stops being valid. Keys
are rotated by adding a new one and giving the old one a valid_to; a published key is never removed.

The page shell (head styles, header, footer) is the legal notice's of each language, so the pages look like the rest.

Run from the repository root:  python3 tools/witness-key/build.py   (standard library only)
"""

import base64
import datetime
import hashlib
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
KEYS = Path(__file__).resolve().parent / "keys.json"
BASE = "https://rosmarops.com"
APP = "https://app.rosmarops.com/api/v1/witness/keys"
WELL_KNOWN = "/.well-known/rosmarops-witness-keys.json"
PATHS = {"en": "/witness-key/", "es": "/es/clave-del-testigo/", "ca": "/ca/clau-del-testimoni/"}
SHELL = {"en": "legal-notice", "es": "es/aviso-legal", "ca": "ca/avis-legal"}
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
          "es": ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"],
          "ca": ["de gener", "de febrer", "de març", "d'abril", "de maig", "de juny", "de juliol", "d'agost", "de setembre", "d'octubre", "de novembre", "de desembre"]}
T = {
    "en": {"title": "RosmarOps witness key", "lang": "en_US",
           "desc": "The public key that signs the receipts app.rosmarops.com gives the RosmarOps mediator, so anyone can check a receipt.",
           "what": "This key signs the receipts that app.rosmarops.com gives the RosmarOps mediator. With it, anyone can check that a receipt is genuine.",
           "key": "Public key", "alg": "Algorithm", "id": "Key id", "fp": "SHA-256 of the key's 32 bytes",
           "from": "Valid from", "to": "Valid until", "where": "The same keys, as a file and as the app serves them:",
           "id_note": "The key id is the first 16 characters of that SHA-256."},
    "es": {"title": "Clave del testigo de RosmarOps", "lang": "es_ES",
           "desc": "La clave pública que firma los recibos que app.rosmarops.com da al mediador de RosmarOps, para que cualquiera pueda comprobar un recibo.",
           "what": "Esta clave firma los recibos que app.rosmarops.com da al mediador de RosmarOps. Con ella, cualquiera puede comprobar que un recibo es auténtico.",
           "key": "Clave pública", "alg": "Algoritmo", "id": "Identificador de la clave", "fp": "SHA-256 de los 32 bytes de la clave",
           "from": "Válida desde", "to": "Válida hasta", "where": "Las mismas claves, como fichero y tal como las sirve la app:",
           "id_note": "El identificador de la clave son los 16 primeros caracteres de ese SHA-256."},
    "ca": {"title": "Clau del testimoni de RosmarOps", "lang": "ca_ES",
           "desc": "La clau pública que signa els rebuts que app.rosmarops.com dona al mediador de RosmarOps, perquè qualsevol pugui comprovar un rebut.",
           "what": "Aquesta clau signa els rebuts que app.rosmarops.com dona al mediador de RosmarOps. Amb ella, qualsevol pot comprovar que un rebut és autèntic.",
           "key": "Clau pública", "alg": "Algorisme", "id": "Identificador de la clau", "fp": "SHA-256 dels 32 bytes de la clau",
           "from": "Vàlida des de", "to": "Vàlida fins a", "where": "Les mateixes claus, com a fitxer i tal com les serveix l'app:",
           "id_note": "L'identificador de la clau són els 16 primers caràcters d'aquest SHA-256."},
}


def load_bytes(path=KEYS):
    return path.read_bytes()


def load(path=KEYS):
    """The list of keys, oldest first as the app gives them."""
    return json.loads(load_bytes(path))["keys"]


def raw(public_key):
    """The key's bytes: the app serves unpadded base64url."""
    return base64.urlsafe_b64decode(public_key + "=" * (-len(public_key) % 4))


def fingerprint(public_key):
    return hashlib.sha256(raw(public_key)).hexdigest()


def when(ms, lang):
    d = datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
    if lang == "en":
        return f"{d.day} {MONTHS['en'][d.month - 1]} {d.year}, {d:%H:%M} UTC"
    sep = " " if lang == "ca" else " de "
    return f"{d.day}{sep}{MONTHS[lang][d.month - 1]} de {d.year}, {d:%H:%M} UTC"


def page(lang, keys, site=SITE):
    t = T[lang]
    url = BASE + PATHS[lang]
    shell = (site / SHELL[lang] / "index.html").read_text(encoding="utf-8")
    style = re.search(r"<style>.*?</style>", shell, re.S).group(0)
    header = re.search(r"<header>.*?</header>", shell, re.S).group(0)
    footer = re.search(r"<footer>.*?</footer>", shell, re.S).group(0)
    # the language links in the header and footer point to this page's other languages
    for lang2, shell2 in SHELL.items():
        header = header.replace(f'href="/{shell2}/"', f'href="{PATHS[lang2]}"')
        footer = footer.replace(f'href="/{shell2}/" hreflang', f'href="{PATHS[lang2]}" hreflang')
    alts = "".join(f'<link rel="alternate" hreflang="{l}" href="{BASE}{p}">\n' for l, p in PATHS.items())
    ld = json.dumps({"@context": "https://schema.org", "@type": "WebPage", "@id": url + "#page", "url": url, "name": t["title"],
                     "inLanguage": lang, "isPartOf": {"@id": BASE + "/#website"}}, ensure_ascii=False)
    e = html.escape
    blocks = []
    for k in keys:
        fp = fingerprint(k["public_key"])
        to = f"<li><strong>{e(t['to'])}:</strong> {e(when(k['valid_to'], lang))}</li>" if k.get("valid_to") else ""
        blocks.append(f"""<ul><li><strong>{e(t['key'])}:</strong> <code data-witness-key>{e(k['public_key'])}</code></li><li><strong>{e(t['alg'])}:</strong> {e(k['alg'])}</li><li><strong>{e(t['id'])}:</strong> <code>{e(k['key_id'])}</code></li><li><strong>{e(t['fp'])}:</strong> <code data-witness-sha256>{fp}</code></li><li><strong>{e(t['from'])}:</strong> {e(when(k['valid_from'], lang))}</li>{to}</ul>""")
    body = f"""<article class="doc"><h1>{e(t['title'])}</h1>
<p>{e(t['what'])}</p>
{chr(10).join(blocks)}
<p>{e(t['id_note'])}</p>
<p>{e(t['where'])}</p>
<ul><li><a href="{WELL_KNOWN}">{BASE}{WELL_KNOWN}</a></li><li><a href="{APP}" rel="noopener">{APP}</a></li></ul>
</article>"""
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(t['title'])} · RosmarOps</title>
<meta name="description" content="{e(t['desc'])}">
<link rel="canonical" href="{url}">
{alts}<link rel="alternate" hreflang="x-default" href="{BASE}{PATHS['en']}">
<meta property="og:type" content="article">
<meta property="og:site_name" content="RosmarOps">
<meta property="og:title" content="{e(t['title'])} · RosmarOps">
<meta property="og:description" content="{e(t['desc'])}">
<meta property="og:url" content="{url}">
<meta property="og:locale" content="{t['lang']}">
<meta property="og:image" content="{BASE}/assets/brand/rosmarops-social.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="RosmarOps logo">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{ld}</script>
<link rel="stylesheet" href="/assets/consent/cookieconsent.css?v=3.1.0">
<link rel="icon" href="/wp-content/uploads/2026/10/image-1.png">
{style}
</head>
<body>
{header}

<main><div class="wrap">
{body}
</div></main>

{footer}
<script src="/assets/consent/cookieconsent.umd.js?v=3.1.0" defer></script>
<script src="/assets/consent/consent.js?v=5" defer></script><script src="/assets/visits/visits.js?v=5" defer></script>
</body>
</html>
"""


def build(site=SITE, keys=KEYS):
    data = load_bytes(keys)
    for k in load(keys):
        if len(raw(k["public_key"])) != 32 or k["alg"] != "Ed25519":
            raise SystemExit(f"keys.json: {k['key_id']} is not a 32-byte Ed25519 public key")
        if not fingerprint(k["public_key"]).startswith(k["key_id"]):
            raise SystemExit(f"keys.json: {k['key_id']} is not the start of its key's SHA-256")
    out = {}
    for lang, p in PATHS.items():
        out[p.strip("/") + "/index.html"] = page(lang, load(keys), site).encode("utf-8")
    out[WELL_KNOWN.lstrip("/")] = data  # the app's bytes, unchanged
    for rel, b in out.items():
        f = site / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    return out


if __name__ == "__main__":
    for rel in build():
        print("wrote site/" + rel)
