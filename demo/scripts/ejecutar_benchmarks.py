#!/usr/bin/env python3
"""Pruebas de regresión de los agentes Genie usando sus benchmarks (preguntas de control + SQL esperado).

Para cada agente desplegado en un target del bundle:
  1. Lanza una evaluación de benchmarks (API Beta de Genie: genie-create-eval-run).
  2. Espera a que termine.
  3. Calcula el % de respuestas correctas y falla (exit 1) si alguno está por debajo del umbral.

Uso:
  python scripts/ejecutar_benchmarks.py --target qa --umbral 0.75 [--profile mi-perfil]

En CI/CD la autenticación viene de las variables de entorno DATABRICKS_HOST /
DATABRICKS_CLIENT_ID / DATABRICKS_CLIENT_SECRET (service principal).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

DEMO_DIR = Path(__file__).resolve().parents[1]


def cli(args, profile):
    cmd = ["databricks", *args, "-o", "json"] + (["-p", profile] if profile else [])
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=DEMO_DIR)
    if r.returncode != 0:
        sys.exit(f"Error ejecutando {' '.join(cmd)}:\n{r.stderr}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--target", required=True)
    p.add_argument("--umbral", type=float, default=0.75, help="Mínimo de respuestas correctas (0-1)")
    p.add_argument("--profile", default=None)
    p.add_argument("--timeout", type=int, default=900, help="Segundos máximos de espera por agente")
    a = p.parse_args()

    resumen = cli(["bundle", "summary", "-t", a.target], a.profile)
    agentes = resumen.get("resources", {}).get("genie_spaces", {})
    if not agentes:
        sys.exit(f"No hay agentes Genie desplegados en el target '{a.target}'. Ejecuta 'bundle deploy' primero.")

    # 1. Lanzar todas las evaluaciones en paralelo
    corridas = {}
    for clave, ag in agentes.items():
        run = cli(["genie", "genie-create-eval-run", ag["id"], "--json", "{}"], a.profile)
        corridas[clave] = (ag, run["eval_run_id"])
        print(f"▶ {ag['title']}: evaluación {run['eval_run_id']} ({run['num_questions']} preguntas)")

    # 2. Esperar resultados
    resultados, inicio = {}, time.time()
    while len(resultados) < len(corridas):
        for clave, (ag, run_id) in corridas.items():
            if clave in resultados:
                continue
            r = cli(["genie", "genie-get-eval-run", ag["id"], run_id], a.profile)
            if r.get("eval_run_status") not in ("RUNNING", "PENDING", "QUEUED", None):
                resultados[clave] = r
        if time.time() - inicio > a.timeout:
            sys.exit("Tiempo de espera agotado esperando las evaluaciones.")
        if len(resultados) < len(corridas):
            time.sleep(15)

    # 3. Reporte y compuerta de calidad
    print(f"\n{'Agente':<45}{'Correctas':>10}{'Revisar':>9}{'Total':>7}{'Score':>8}  Estado")
    fallo = False
    md = [f"## Benchmarks · target `{a.target}` · umbral {a.umbral:.0%}", "",
          "| Agente | Correctas | Revisar | Total | Score | Estado |", "|---|---:|---:|---:|---:|---|"]
    for clave, r in resultados.items():
        ag = corridas[clave][0]
        total = r.get("num_questions", 0) or 1
        correctas = r.get("num_correct", 0)
        score = correctas / total
        ok = r.get("eval_run_status") == "DONE" and score >= a.umbral
        fallo |= not ok
        nombre = re.sub(r"^\[[^\]]*\]\s*", "", ag["title"])  # quita prefijos [dev ...] / [QA]
        print(f"{nombre[:44]:<45}{correctas:>10}{r.get('num_needs_review', 0):>9}{total:>7}{score:>8.0%}  "
              f"{'✅ OK' if ok else '❌ BAJO UMBRAL'}")
        md.append(f"| {nombre} | {correctas} | {r.get('num_needs_review', 0)} | {total} | {score:.0%} | "
                  f"{'✅ OK' if ok else '❌ BAJO UMBRAL'} |")

    if os.environ.get("GITHUB_STEP_SUMMARY"):  # tabla visible en la página del run de GitHub Actions
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write("\n".join(md) + "\n")

    (DEMO_DIR / "resultado_benchmarks.json").write_text(json.dumps(resultados, indent=2, ensure_ascii=False))
    if fallo:
        sys.exit(f"\nRegresión detectada: al menos un agente está por debajo del umbral de {a.umbral:.0%}.")
    print(f"\nTodos los agentes superan el umbral de {a.umbral:.0%}. Listo para promover.")


if __name__ == "__main__":
    main()
