#!/usr/bin/env bash
# Mira a Secret Manager què té l'app (el que ha pujat tools/gc_secrets.py des de
# .env.gcp) i ho converteix en els paràmetres de `gcloud run deploy`.
# Ús: cloudrun-flags.sh <app> <projecte>
# Deixa `secrets` (per a --set-secrets) i `env_flag` (el paràmetre sencer) a $GITHUB_OUTPUT.
set -euo pipefail

app="$1"; project="$2"
secrets=""; env=""

while read -r name kind; do
  [ -n "$name" ] || continue
  short="${name#"$app-"}"
  var="$(echo "$short" | tr 'a-z-' 'A-Z_')"
  if [ "$kind" = "file" ]; then
    # Un fitxer: es munta en una carpeta pròpia i la variable en diu la ruta.
    secrets+="${secrets:+,}/secrets/$short/file=$name:latest"
    env+="${env:+,}$var=/secrets/$short/file"
  else
    secrets+="${secrets:+,}$var=$name:latest"
  fi
done < <(gcloud secrets list --project "$project" \
           --filter="labels.app=$app" \
           --format="value(name.basename(),labels.kind)")

[ -n "$secrets" ] || { echo "Cap secret de $app a Secret Manager" >&2; exit 1; }

{
  echo "secrets=$secrets"
  # Sense fitxers no hi ha variables normals: gcloud no accepta la llista buida.
  if [ -n "$env" ]; then echo "env_flag=--set-env-vars=$env"; else echo "env_flag=--clear-env-vars"; fi
} >> "${GITHUB_OUTPUT:-/dev/stdout}"
