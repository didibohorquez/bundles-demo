# demo: agentes Genie del banco como código

- `databricks.yml`: variables (`catalogo`, `esquema`, `ambiente`, `warehouse_id` por `lookup`, `grupo_negocio`) y targets:
  - `dev` → `bdg_dev` (modo development, por usuario)
  - `qa` → `bdg_aurum` (prefijo `[QA]`)
  - `prod` → `bdg_aurum`
- `resources/*.genie.yml`: Agente de Riesgo de Crédito, Agente de Captaciones y Agente de Tarjetas. Cada uno tiene instrucciones, SQL de ejemplo, joins y 8 benchmarks, todo parametrizado con `${var.catalogo}.${var.esquema}`.
- `scripts/ejecutar_benchmarks.py --target <t> [--umbral 0.75]`: compuerta de calidad (API Beta de evaluación de Genie).
- `scripts/desplegar_supervisor.py --target <t>`: crea o actualiza el supervisor *Aurum · Agente Transversal* (Agent Bricks) apuntando a los agentes de ese target.
- `notebooks/00_guia_presentador.py`: notebook para presentar dentro del workspace.

```bash
databricks bundle validate -t dev -p <perfil>
databricks bundle deploy   -t dev -p <perfil>
python3 scripts/ejecutar_benchmarks.py  --target dev --profile <perfil>
python3 scripts/desplegar_supervisor.py --target dev --profile <perfil>
```
