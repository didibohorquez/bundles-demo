#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Deja la demo en su configuración inicial, lista para empezar (o para volver a ensayar):
#   1. Borra los agentes de dev (los desplegaste tú desde tu Mac).
#   2. Lanza el workflow de GitHub que borra QA y Producción como el service principal.
#   3. Borra los tags v* (local y remoto) y la rama del cambio, para empezar en v1.0.0.
#   4. Te saca del grupo PII (cédula enmascarada).
# Los datos (bdg_dev, bdg_aurum) NO se tocan.
#
# Uso: ./05_reiniciar_demo.sh <perfil-databricks> <owner/repo> [rama-del-cambio=nuevo-benchmark-hipotecario]
# -----------------------------------------------------------------------------
set -euo pipefail
PERFIL="${1:?Uso: $0 <perfil> <owner/repo> [rama]}"
REPO="${2:?Uso: $0 <perfil> <owner/repo> [rama]}"
RAMA="${3:-nuevo-benchmark-hipotecario}"
RAIZ="$(cd "$(dirname "$0")/../.." && pwd)"

echo "== 1/4 Borrando agentes de dev"
(cd "$RAIZ/demo" && databricks bundle destroy -t dev -p "$PERFIL" --auto-approve)

echo "== 2/4 Borrando QA y Producción (workflow en GitHub, como el service principal)"
gh workflow run reiniciar-demo.yml -R "$REPO" -f confirmar=reiniciar
sleep 8
ID=$(gh run list -R "$REPO" -w reiniciar-demo.yml -L 1 --json databaseId --jq '.[0].databaseId')
gh run watch "$ID" -R "$REPO" --exit-status --interval 10 >/dev/null && echo "   QA y Producción borrados."

echo "== 3/4 Borrando tags y rama del cambio"
cd "$RAIZ"
for t in $(git ls-remote --tags origin 'v*' | awk '{print $2}' | sed 's#refs/tags/##; s#\^{}##' | sort -u); do
  git push origin ":refs/tags/$t" >/dev/null 2>&1 && echo "   tag remoto $t borrado"
done
git tag -l 'v*' | xargs -r git tag -d >/dev/null
git push origin --delete "$RAMA" >/dev/null 2>&1 && echo "   rama remota $RAMA borrada" || true
git branch -D "$RAMA" >/dev/null 2>&1 || true
git checkout -q main && git pull -q

echo "== 4/4 Grupo PII"
"$RAIZ/fevm-setup/scripts/04_acceso_pii.sh" "$PERFIL" quitar >/dev/null 2>&1 || true
"$RAIZ/fevm-setup/scripts/04_acceso_pii.sh" "$PERFIL" estado

echo
echo "Demo reiniciada. Agentes Genie que quedan en el workspace:"
databricks genie list-spaces -p "$PERFIL" -o json | jq -r '.spaces[]?.title' | sort
