#!/usr/bin/env bash
# Agrega o quita al usuario actual del grupo que puede ver la cédula completa en Aurum.
# Sirve para demostrar en vivo la máscara de columna de Unity Catalog.
#   ./04_acceso_pii.sh <perfil> agregar|quitar|estado [grupo=bdg_pii_autorizados]
set -euo pipefail
PERFIL="${1:?Uso: $0 <perfil> agregar|quitar|estado [grupo]}"
ACCION="${2:?Uso: $0 <perfil> agregar|quitar|estado [grupo]}"
GRUPO="${3:-bdg_pii_autorizados}"

YO=$(databricks current-user me -p "$PERFIL" -o json | jq -r '.id')
GID=$(databricks groups list -p "$PERFIL" -o json --filter "displayName eq \"$GRUPO\"" | jq -r '.[0].id // empty')
[[ -n "$GID" ]] || { echo "No existe el grupo $GRUPO. Ejecuta 01_preparar_datos.sh."; exit 1; }

case "$ACCION" in
  agregar)
    databricks groups patch "$GID" -p "$PERFIL" --json "{\"schemas\":[\"urn:ietf:params:scim:api:messages:2.0:PatchOp\"],
      \"Operations\":[{\"op\":\"add\",\"path\":\"members\",\"value\":[{\"value\":\"$YO\"}]}]}"
    echo "Agregado a $GRUPO: ahora verás la cédula completa." ;;
  quitar)
    databricks groups patch "$GID" -p "$PERFIL" --json "{\"schemas\":[\"urn:ietf:params:scim:api:messages:2.0:PatchOp\"],
      \"Operations\":[{\"op\":\"remove\",\"path\":\"members[value eq \\\"$YO\\\"]\"}]}"
    echo "Quitado de $GRUPO: verás la cédula enmascarada." ;;
  estado) ;;
  *) echo "Acción inválida: $ACCION"; exit 1 ;;
esac
databricks groups get "$GID" -p "$PERFIL" -o json | jq -r --arg yo "$YO" \
  '"Miembros de \(.displayName): \([.members[]?.display] | join(", ") | if .=="" then "(ninguno)" else . end)"'
