#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Configura la identidad de CI/CD: un service principal (SP) con mínimos privilegios
# y sus credenciales OAuth guardadas como secretos del repositorio en GitHub.
#
# Lo que hace (idempotente):
#   1. Crea el SP "sp-bundles-ai-cicd" en el workspace (si no existe).
#   2. Le da derecho a usar el SQL warehouse (CAN_USE).
#   3. Le da permisos de Unity Catalog sobre bdg_dev y bdg_aurum (USE / SELECT / EXECUTE).
#   4. Genera un secreto OAuth (M2M) y lo guarda DIRECTO en GitHub, sin imprimirlo.
#   5. Crea los environments de GitHub "qa" y "produccion" (este último con aprobación manual).
#
# Uso:
#   ./02_configurar_cicd.sh <perfil-databricks> <owner/repo>
#   ./02_configurar_cicd.sh fe-sandbox-bundles diana-camilabohorqueztamayo_data/bundles_ai
#
# Requisitos: databricks CLI >= 1.0 (admin del workspace), gh CLI autenticado, jq.
#
# Nota de buenas prácticas: en el cliente se recomienda OAuth token federation (OIDC de
# GitHub -> Databricks) para no guardar secretos de larga duración. Requiere admin de cuenta.
# https://docs.databricks.com/aws/en/dev-tools/auth/oauth-federation
# -----------------------------------------------------------------------------
set -euo pipefail

PERFIL="${1:?Uso: $0 <perfil-databricks> <owner/repo>}"
REPO="${2:?Uso: $0 <perfil-databricks> <owner/repo>}"
SP_NOMBRE="${SP_NOMBRE:-sp-bundles-ai-cicd}"
CATALOGOS="${CATALOGOS:-bdg_dev bdg_aurum}"
ESQUEMA="${ESQUEMA:-banca}"
WAREHOUSE_NOMBRE="${WAREHOUSE_NOMBRE:-Serverless Starter Warehouse}"
VIDA_SECRETO="${VIDA_SECRETO:-15552000s}"   # 180 días

db() { databricks "$@" -p "$PERFIL"; }

HOST=$(databricks auth describe -p "$PERFIL" -o json | jq -r '.details.host')
echo "Workspace: $HOST | Repo: $REPO"

# 1. Service principal --------------------------------------------------------
SP_JSON=$(db service-principals list -o json --filter "displayName eq \"$SP_NOMBRE\"" | jq '.[0] // empty')
if [[ -z "$SP_JSON" ]]; then
  echo "Creando service principal $SP_NOMBRE..."
  SP_JSON=$(db service-principals create -o json --json "{
    \"displayName\": \"$SP_NOMBRE\",
    \"active\": true,
    \"entitlements\": [{\"value\": \"workspace-access\"}, {\"value\": \"databricks-sql-access\"}]
  }")
else
  echo "Service principal $SP_NOMBRE ya existe."
fi
SP_ID=$(jq -r '.id' <<<"$SP_JSON")
SP_APP_ID=$(jq -r '.applicationId' <<<"$SP_JSON")
echo "  id=$SP_ID applicationId=$SP_APP_ID"

# 2. Warehouse ----------------------------------------------------------------
WH_ID=$(db warehouses list -o json | jq -r --arg n "$WAREHOUSE_NOMBRE" '.[] | select(.name==$n) | .id' | head -1)
[[ -n "$WH_ID" ]] || { echo "No se encontró el warehouse '$WAREHOUSE_NOMBRE'"; exit 1; }
db permissions update warehouses "$WH_ID" --json "{\"access_control_list\": [
  {\"service_principal_name\": \"$SP_APP_ID\", \"permission_level\": \"CAN_USE\"}]}" >/dev/null
echo "  CAN_USE en warehouse $WAREHOUSE_NOMBRE ($WH_ID)"

# 3. Unity Catalog ------------------------------------------------------------
for CAT in $CATALOGOS; do
  db grants update catalog "$CAT" --json "{\"changes\": [{\"principal\": \"$SP_APP_ID\", \"add\": [\"USE_CATALOG\"]}]}" >/dev/null
  db grants update schema "$CAT.$ESQUEMA" --json "{\"changes\": [{\"principal\": \"$SP_APP_ID\", \"add\": [\"USE_SCHEMA\", \"SELECT\", \"EXECUTE\"]}]}" >/dev/null
  echo "  USE/SELECT/EXECUTE en $CAT.$ESQUEMA"
done

# 4. Secreto OAuth -> GitHub (nunca se imprime) ---------------------------------
echo "Generando secreto OAuth y guardándolo en GitHub..."
SECRETO=$(db service-principal-secrets-proxy create "$SP_ID" --lifetime "$VIDA_SECRETO" -o json | jq -r '.secret')
printf '%s' "$HOST"      | gh secret set DATABRICKS_HOST          -R "$REPO"
printf '%s' "$SP_APP_ID" | gh secret set DATABRICKS_CLIENT_ID     -R "$REPO"
printf '%s' "$SECRETO"   | gh secret set DATABRICKS_CLIENT_SECRET -R "$REPO"
unset SECRETO
echo "  Secretos DATABRICKS_HOST / DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET guardados."

# 5. Environments de GitHub ---------------------------------------------------
YO=$(gh api user --jq '.id')
gh api -X PUT "repos/$REPO/environments/qa" >/dev/null
if gh api -X PUT "repos/$REPO/environments/produccion" --input - >/dev/null 2>&1 <<EOF
{"reviewers": [{"type": "User", "id": $YO}], "deployment_branch_policy": null}
EOF
then
  echo "  Environments 'qa' y 'produccion' (con aprobación manual) listos."
else
  gh api -X PUT "repos/$REPO/environments/produccion" >/dev/null
  echo "  Environment 'produccion' creado SIN aprobación manual (el plan de GitHub no lo permite en repos privados)."
fi

echo "Listo. El pipeline de GitHub Actions ya puede desplegar como $SP_NOMBRE."
