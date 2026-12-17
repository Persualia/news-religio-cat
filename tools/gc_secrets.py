#!/usr/bin/env python3
"""Puja .env.gcp (arrel del repo) a Secret Manager.

Aquest repo té un sol servei a Cloud Run (news-religio-cat). Les línies d'abans
de la primera secció són la configuració del desplegament (GC_PROJECT_ID,
GCP_REGION, WIF_*) i no es pugen. Cada línia de qualsevol secció ([src], ...)
és un secret "news-religio-cat-<nom>"; el nom de la secció no compta.

Es pot llançar tantes vegades com calgui: crea el que falta i només afegeix una
versió nova si el valor ha canviat. No escriu mai cap valor per pantalla.

    python3 tools/gc_secrets.py
    python3 tools/gc_secrets.py --dry-run     (diu què faria i no toca res)
    python3 tools/gc_secrets.py --prune       (esborra també el que ja no és al fitxer)

Un valor "file:ruta" puja el contingut del fitxer i es munta com a fitxer.
El servei s'ha de tornar a desplegar perquè agafi els canvis.
"""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
from pathlib import Path

APP = "news-religio-cat"
ROOT = Path(__file__).resolve().parent.parent


def parse(path: Path) -> tuple[dict[str, str], dict[str, str]]:
    """(capçalera, secrets): la capçalera és el que va abans de la primera secció."""
    head: dict[str, str] = {}
    items: dict[str, str] = {}
    cur = head
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            cur = items
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip()
        if value[:1] in ("'", '"'):
            end = value.find(value[0], 1)
            value = value[1:end] if end > 0 else value[1:]
        else:
            value = value.split(" #", 1)[0].strip()
        key = key.strip()
        if cur is items and key in items:
            print(f"AVÍS        {key} repetit a .env.gcp: es queda l'últim")
        cur[key] = value
    return head, items


def gcloud(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["gcloud", *args], input=data, capture_output=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prune", action="store_true")
    args = ap.parse_args()

    head, items = parse(ROOT / ".env.gcp")
    project = head.get("GC_PROJECT_ID")
    if not project:
        sys.exit("Falta GC_PROJECT_ID al principi de .env.gcp.")
    if not items:
        sys.exit("No hi ha cap secret: posa'ls sota una secció, p. ex. [src].")
    proj = ("--project", project)
    runtime_sa = f"{APP}-run@{project}.iam.gserviceaccount.com"

    if not args.dry_run and gcloud("iam", "service-accounts", "describe", runtime_sa, *proj).returncode:
        r = gcloud("iam", "service-accounts", "create", f"{APP}-run", *proj,
                   "--display-name", f"{APP}: execució a Cloud Run")
        if r.returncode:
            sys.exit(r.stderr.decode())
        print(f"creat el compte d'execució {runtime_sa}")

    r = gcloud("secrets", "list", *proj, "--filter", f"labels.app={APP}",
               "--format", "value(name.basename())")
    if r.returncode:
        sys.exit(r.stderr.decode())
    existents = set(r.stdout.decode().split())
    volguts: set[str] = set()
    falten = 0

    for key, value in items.items():
        name = f"{APP}-{key.lower().replace('_', '-')}"
        kind = "env"
        if value.startswith("file:"):
            kind = "file"
            src = ROOT / value.removeprefix("file:")
            if not src.exists():
                print(f"FALTA       {name}: no existeix {value.removeprefix('file:')}")
                falten += 1
                continue
            data = src.read_bytes()
        else:
            data = value.encode()
        if not data:
            continue  # NOM= buit: no es defineix a producció
        volguts.add(name)

        if name not in existents:
            estat = "crearia" if args.dry_run else "creat"
            cmd = ("secrets", "create", name, *proj, "--replication-policy", "automatic",
                   "--labels", f"app={APP},kind={kind}", "--data-file=-")
        else:
            # En JSON el valor ve en base64 (variant urlsafe): per pantalla gcloud espatlla els binaris.
            cur = gcloud("secrets", "versions", "access", "latest", "--secret", name, *proj,
                         "--format", "json")
            if cur.returncode == 0 and base64.urlsafe_b64decode(
                json.loads(cur.stdout)["payload"]["data"]
            ) == data:
                print(f"igual       {name}")
                continue
            estat = "canviaria" if args.dry_run else "actualitzat"
            cmd = ("secrets", "versions", "add", name, *proj, "--data-file=-")
        if not args.dry_run:
            r = gcloud(*cmd, data=data)
            if r.returncode == 0:
                r = gcloud("secrets", "add-iam-policy-binding", name, *proj,
                           "--member", f"serviceAccount:{runtime_sa}",
                           "--role", "roles/secretmanager.secretAccessor")
            if r.returncode:
                sys.exit(f"{name}: {r.stderr.decode()}")
        print(f"{estat:<11} {name}")

    for name in sorted(existents - volguts):
        if args.prune and not args.dry_run:
            r = gcloud("secrets", "delete", name, *proj, "--quiet")
            if r.returncode:
                sys.exit(f"{name}: {r.stderr.decode()}")
            print(f"esborrat    {name}")
        else:
            print(f"SOBRA       {name} (ja no és a .env.gcp; --prune l'esborra)")
    return 1 if falten else 0


if __name__ == "__main__":
    raise SystemExit(main())
