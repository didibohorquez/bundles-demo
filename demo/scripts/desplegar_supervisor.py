#!/usr/bin/env python3
"""Crea o actualiza el supervisor "Aurum · Agente Transversal" para un target del bundle.

Por qué un script y no el bundle: a la fecha (CLI v1.21) los Supervisor Agents todavía
no son un tipo de recurso de Declarative Automation Bundles. Este paso se ejecuta en
el pipeline de CI/CD DESPUÉS de `bundle deploy`:

  1. Lee del bundle (`bundle summary`) los IDs de los agentes Genie de ESE ambiente.
     Los IDs cambian entre dev / qa / prod, por eso nunca se escriben a mano.
  2. Crea el supervisor si no existe (búsqueda por nombre) o actualiza sus instrucciones.
  3. Reconecta los subagentes (tools) para que apunten a los agentes del ambiente.

Uso:
  python scripts/desplegar_supervisor.py --target prod [--profile mi-perfil]
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parents[1]

DESCRIPCION = (
    "Agente transversal del proyecto Aurum. Recibe preguntas de negocio y las enruta al agente "
    "especialista del banco: riesgo de crédito, captaciones o tarjetas."
)
INSTRUCCIONES = """Eres Aurum, el agente transversal de analítica del banco. Responde siempre en español.
- Preguntas sobre créditos, cartera, mora, morosidad, castigos o calificación de riesgo -> agente_riesgo_credito.
- Preguntas sobre cuentas de ahorro, corrientes, depósitos a plazo, saldos o aperturas de cuentas -> agente_captaciones.
- Preguntas sobre tarjetas, consumos, comercios, cupos, ticket promedio o fraude -> agente_tarjetas.
- Si una pregunta cruza varios dominios (por ejemplo, clientes con mora que además tienen tarjetas), consulta a cada agente y combina las respuestas indicando de qué agente proviene cada dato.
- No inventes cifras: si un agente no puede responder, dilo.
- Los montos están en USD."""

# clave del recurso en el bundle -> (tool_id, descripción para el enrutamiento)
SUBAGENTES = {
    "agente_riesgo_credito": ("agente_riesgo_credito",
        "Cartera de créditos: saldos, mora, índice de morosidad, castigos y calificación de riesgo."),
    "agente_captaciones": ("agente_captaciones",
        "Captaciones: cuentas de ahorro, corrientes y depósitos a plazo; saldos y aperturas por canal."),
    "agente_tarjetas": ("agente_tarjetas",
        "Tarjetas de crédito y débito: consumo por categoría y canal, utilización de cupo y fraude."),
}


def cli(args, profile, as_json=True):
    cmd = ["databricks", *args] + (["-o", "json"] if as_json else []) + (["-p", profile] if profile else [])
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=DEMO_DIR)
    if r.returncode != 0:
        sys.exit(f"Error ejecutando {' '.join(cmd)}:\n{r.stderr}")
    return json.loads(r.stdout) if as_json and r.stdout.strip() else r.stdout


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--target", required=True)
    p.add_argument("--profile", default=None)
    p.add_argument("--grupo", default="users", help="Grupo de negocio que podrá consultar el supervisor")
    a = p.parse_args()

    resumen = cli(["bundle", "summary", "-t", a.target], a.profile)
    agentes = resumen.get("resources", {}).get("genie_spaces", {})
    faltantes = [k for k in SUBAGENTES if k not in agentes or not agentes[k].get("id")]
    if faltantes:
        sys.exit(f"Faltan agentes desplegados en '{a.target}': {faltantes}. Ejecuta 'bundle deploy' primero.")

    ambiente = resumen.get("variables", {}).get("ambiente", {}).get("value", a.target)
    nombre = f"Aurum · Agente Transversal [{a.target}]"
    descripcion = f"{DESCRIPCION} Ambiente: {ambiente}."

    existentes = cli(["supervisor-agents", "list-supervisor-agents"], a.profile) or []
    sup = next((s for s in existentes if s.get("display_name") == nombre), None)
    if sup:
        print(f"Actualizando supervisor existente: {sup['name']}")
        cli(["supervisor-agents", "update-supervisor-agent", sup["name"], "display_name,description,instructions",
             nombre, "--description", descripcion, "--instructions", INSTRUCCIONES], a.profile)
    else:
        print(f"Creando supervisor: {nombre}")
        cmd = ["databricks", "supervisor-agents", "create-supervisor-agent", nombre, "--description", descripcion,
               "--instructions", INSTRUCCIONES, "-o", "json"] + (["-p", a.profile] if a.profile else [])
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=DEMO_DIR)
        if r.returncode != 0 and "legacy feature" in r.stderr:
            # Workspaces nuevos (p. ej. Free Edition) ya no permiten crear Supervisor Agents de Agent Bricks:
            # el reemplazo son los subagentes de Genie Agents (Beta), que hoy se configuran en la UI.
            print("⚠️  Este workspace ya no permite crear Supervisor Agents (feature legacy).\n"
                  "    Usa un Genie Agent 'Aurum' con subagentes (Configure → Data → Add → Genie Agent).\n"
                  "    Se omite este paso sin fallar el pipeline.")
            return
        if r.returncode != 0:
            sys.exit(f"Error ejecutando {' '.join(cmd[:3])}:\n{r.stderr}")
        sup = json.loads(r.stdout)

    # Reconectar subagentes: se eliminan los anteriores y se crean apuntando a los IDs de este ambiente.
    for tool in cli(["supervisor-agents", "list-tools", sup["name"]], a.profile) or []:
        cli(["supervisor-agents", "delete-tool", tool["name"]], a.profile, as_json=False)
    for clave, (tool_id, desc) in SUBAGENTES.items():
        space_id = agentes[clave]["id"]
        cli(["supervisor-agents", "create-tool", sup["name"], tool_id, "--json",
             json.dumps({"tool_type": "genie_space", "description": desc, "genie_space": {"id": space_id}})],
            a.profile)
        print(f"  ↳ subagente {tool_id} -> Genie {space_id} ({agentes[clave]['title']})")

    sup = cli(["supervisor-agents", "get-supervisor-agent", sup["name"]], a.profile)

    # Permiso de consulta para el negocio (igual que CAN_RUN en los agentes Genie del bundle).
    endpoint = sup.get("endpoint_name")
    if endpoint:
        ep = subprocess.run(["databricks", "serving-endpoints", "get", endpoint, "-o", "json"]
                            + (["-p", a.profile] if a.profile else []), capture_output=True, text=True, cwd=DEMO_DIR)
        if ep.returncode == 0:
            cli(["serving-endpoints", "update-permissions", json.loads(ep.stdout)["id"], "--json",
                 json.dumps({"access_control_list": [{"group_name": a.grupo, "permission_level": "CAN_QUERY"}]})],
                a.profile)
            print(f"  ↳ grupo '{a.grupo}' con CAN_QUERY en el endpoint {endpoint}")
        else:
            print(f"  (el endpoint {endpoint} aún se está creando; vuelve a ejecutar el script para dar CAN_QUERY a '{a.grupo}')")

    print(f"\nSupervisor listo: {sup['name']}  endpoint: {endpoint}")
    print("Nota: la primera vez, el endpoint puede tardar ~10 minutos en estar disponible.")


if __name__ == "__main__":
    main()
