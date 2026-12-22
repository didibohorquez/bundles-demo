# fevm-setup: preparación del entorno (separado de la demo)

Todo lo necesario para que la demo funcione en un workspace nuevo. **No es parte de lo que se
muestra como "el agente"**: representa lo que en el banco haría el equipo de plataforma.

| Archivo | Qué hace |
|---|---|
| `databricks.yml` + `resources/setup_datos.job.yml` | Bundle con un job serverless de 2 tareas (dev y Aurum) |
| `src/01_crear_datos_banca.py` | Crea `<catalogo>.banca` con `clientes`, `creditos`, `cuentas`, `tarjetas` y `transacciones_tarjeta` (datos sintéticos **deterministas**). Con `gobernado=true` agrega comentarios, etiquetas, máscara de la cédula y lectura para `account users` |
| `scripts/00_desplegar_todo.sh <perfil> [owner/repo]` | Todo en un paso: datos → CI/CD → demo en dev |
| `scripts/01_preparar_datos.sh <perfil>` | Solo los datos |
| `scripts/03_configurar_runner.sh <owner/repo>` | Runner self-hosted de GitHub Actions + variable `RUNNER` (necesario si la enterprise bloquea los runners hospedados). Arráncalo con `~/actions-runner/run.sh` |
| `scripts/04_acceso_pii.sh <perfil> agregar\|quitar\|estado` | Te agrega o quita del grupo `bdg_pii_autorizados` (cédula completa vs. enmascarada). Tarda ~90 s en aplicarse |
| `scripts/05_reiniciar_demo.sh <perfil> <owner/repo>` | Deja la demo en su estado inicial: borra agentes de dev (local) y de QA/prod (workflow `reiniciar-demo.yml`), tags `v*` y la rama del cambio. Los datos se quedan |
| `scripts/02_configurar_cicd.sh <perfil> <owner/repo>` | Service principal `sp-bundles-ai-cicd` (mínimo privilegio), secreto OAuth M2M directo a los secretos de GitHub y environments `qa` / `produccion` |

Variables (en `databricks.yml` o con `--var`): `catalogo_dev`, `catalogo_aurum`, `esquema`, `grupo_lectores`.
Si cambias los nombres de catálogo, cámbialos también en `demo/databricks.yml` (targets) y en `CATALOGOS=` para el script de CI/CD.
