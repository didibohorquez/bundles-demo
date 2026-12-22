#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Registra un runner self-hosted de GitHub Actions en esta máquina (macOS/Linux)
# para el repo indicado, y define la variable de repo RUNNER que usan los workflows.
#
# Por qué: si la organización/enterprise de GitHub deshabilita los runners hospedados
# (ubuntu-latest), los workflows corren en un runner propio. Es lo mismo que hacen
# muchos bancos con runners/agentes dentro de su red (GitHub o Azure DevOps).
#
# Uso:
#   ./03_configurar_runner.sh <owner/repo> [directorio=~/actions-runner] [etiqueta=bundles-ai]
# Luego, para dejarlo escuchando:
#   ~/actions-runner/run.sh                      # en primer plano (Ctrl+C para detener)
#   cd ~/actions-runner && ./svc.sh install && ./svc.sh start   # como servicio (opcional)
#
# Si el repo puede usar runners hospedados, no hace falta: borra la variable RUNNER
# (gh variable delete RUNNER -R <owner/repo>) y los workflows usan ubuntu-latest.
# -----------------------------------------------------------------------------
set -euo pipefail
REPO="${1:?Uso: $0 <owner/repo> [directorio] [etiqueta]}"
DIR="${2:-$HOME/actions-runner}"
ETIQUETA="${3:-bundles-ai}"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) PLAT=osx-arm64 ;;
  Darwin-x86_64) PLAT=osx-x64 ;;
  Linux-x86_64) PLAT=linux-x64 ;;
  Linux-aarch64) PLAT=linux-arm64 ;;
  *) echo "Plataforma no soportada"; exit 1 ;;
esac

VERSION=$(gh api repos/actions/runner/releases/latest --jq '.tag_name' | sed 's/^v//')
if [[ ! -x "$DIR/config.sh" ]]; then
  mkdir -p "$DIR" && cd "$DIR"
  ARCHIVO="actions-runner-$PLAT-$VERSION.tar.gz"
  curl -sSfL -o "$ARCHIVO" "https://github.com/actions/runner/releases/download/v$VERSION/$ARCHIVO"
  ESPERADO=$(gh api repos/actions/runner/releases/latest --jq '.body' | grep -i "$PLAT" | grep -oE '[a-f0-9]{64}' | head -1)
  REAL=$(shasum -a 256 "$ARCHIVO" | cut -d' ' -f1)
  [[ "$ESPERADO" == "$REAL" ]] || { echo "Checksum no coincide"; exit 1; }
  tar xzf "$ARCHIVO" && rm "$ARCHIVO"
fi

cd "$DIR"
TOKEN=$(gh api -X POST "repos/$REPO/actions/runners/registration-token" --jq .token)
./config.sh --url "https://github.com/$REPO" --token "$TOKEN" --name "$(hostname -s)-bundles-ai" \
  --labels "$ETIQUETA" --work _work --unattended --replace
unset TOKEN
gh variable set RUNNER --body "$ETIQUETA" -R "$REPO"
echo "Runner registrado con la etiqueta '$ETIQUETA'. Inícialo con: $DIR/run.sh"
