#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Redespliegue completo de la demo en un workspace NUEVO (p. ej. un FEVM recién creado).
#
#   ./00_desplegar_todo.sh <perfil-databricks> [owner/repo-github]
#
# Pasos:
#   1. Datos: catálogos bdg_dev y bdg_aurum + capa de gobierno       (fevm-setup)
#   2. CI/CD: service principal + secretos en GitHub (si se da el repo)
#   3. Demo: agentes en el target dev + supervisor Aurum [dev]       (demo)
#
# Antes: databricks auth login --host https://<workspace> --profile <perfil>
# -----------------------------------------------------------------------------
set -euo pipefail
PERFIL="${1:?Uso: $0 <perfil-databricks> [owner/repo]}"
REPO="${2:-}"
AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/../.." && pwd)"

echo "== 1/3 Preparando datos (dev + Aurum)"
"$AQUI/01_preparar_datos.sh" "$PERFIL"

if [[ -n "$REPO" ]]; then
  echo "== 2/3 Configurando CI/CD (service principal + secretos GitHub)"
  "$AQUI/02_configurar_cicd.sh" "$PERFIL" "$REPO"
else
  echo "== 2/3 (omitido) Sin repo de GitHub: no se configura CI/CD"
fi

echo "== 3/3 Desplegando la demo en dev"
cd "$RAIZ/demo"
databricks bundle deploy -t dev -p "$PERFIL"
python3 scripts/desplegar_supervisor.py --target dev --profile "$PERFIL"
databricks bundle summary -t dev -p "$PERFIL"
echo "Listo. Para QA/Producción haz push a main o crea un tag v* en GitHub."
