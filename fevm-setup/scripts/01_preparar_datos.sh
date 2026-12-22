#!/usr/bin/env bash
# Despliega el bundle de preparación (fevm-setup) y ejecuta el job que crea
# los catálogos bdg_dev / bdg_aurum con datos sintéticos y la capa de gobierno.
# Uso: ./01_preparar_datos.sh <perfil-databricks>
set -euo pipefail
PERFIL="${1:?Uso: $0 <perfil-databricks>}"
cd "$(dirname "$0")/.."
databricks bundle deploy -p "$PERFIL"
databricks bundle run bdg_setup_datos -p "$PERFIL"
