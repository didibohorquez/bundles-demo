# bundles_ai: agentes de analítica bancaria con Declarative Automation Bundles + CI/CD

Demo para mostrar cómo **empaquetar agentes Genie como código** y promoverlos entre ambientes
(desarrollo → QA → producción) cambiando solo la configuración: catálogo, esquema y warehouse.
Así se conectan agentes "aislados" sobre tablas de desarrollo a los datos centrales y gobernados
de **Aurum**, sin reconstruirlos. Incluye pruebas de regresión con benchmarks y un supervisor
transversal (Aurum) sobre los agentes del banco.

| Carpeta | Para qué | Quién la usaría en el cliente |
|---|---|---|
| [`fevm-setup/`](fevm-setup/) | Preparar un workspace: catálogos `bdg_dev` / `bdg_aurum`, datos sintéticos, gobierno, service principal de CI/CD | Equipo de plataforma (en el cliente: Terraform) |
| [`demo/`](demo/) | La demo: 3 agentes Genie + targets `dev` / `qa` / `prod`, benchmarks y supervisor | Equipo de analítica / NTT Data |
| [`.github/workflows/`](.github/workflows/) | CI (validar en PR) y CD (QA + benchmarks en `main`, producción con tag `v*`) | Ambos |
| [`docs/guia_demo.md`](docs/guia_demo.md) | **Guía paso a paso de la sesión**, con enlaces a la documentación | Presentador |

## Inicio rápido (workspace nuevo / FEVM)

```bash
databricks auth login --host https://<workspace> --profile <perfil>
./fevm-setup/scripts/00_desplegar_todo.sh <perfil> <owner>/bundles_ai   # el repo es opcional
```

Esto crea los datos, configura el service principal y los secretos de GitHub, y despliega la demo en `dev`.
Después, un push a `main` despliega a QA, y un tag `v*` promueve a producción.

> Si tu GitHub Enterprise bloquea los runners hospedados (como pasa con las cuentas EMU de empresa),
> registra un runner propio con `./fevm-setup/scripts/03_configurar_runner.sh <owner>/bundles_ai`
> y arráncalo con `~/actions-runner/run.sh` antes de hacer push.

Requisitos: Databricks CLI ≥ 1.0 (probado con v1.21), `jq`, `python3` y `gh` (solo para CI/CD).
Hay que ser admin del workspace y poder crear catálogos.
