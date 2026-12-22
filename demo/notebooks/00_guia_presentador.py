# Databricks notebook source
# MAGIC %md
# MAGIC # 🏦 Agentes de analítica del Banco: de desarrollo a producción con CI/CD
# MAGIC
# MAGIC **Notebook del presentador.** Acompaña a la guía completa (`docs/guia_demo.md` en el repo `bundles_ai`).
# MAGIC Cada sección tiene: 🎯 qué mostrar · 💬 qué decir · 📚 dónde leer más. Las celdas de código se pueden ejecutar en vivo.
# MAGIC
# MAGIC > **Mensaje central:** *el agente es código; el ambiente es configuración.*
# MAGIC
# MAGIC | Hora | Bloque |
# MAGIC |---|---|
# MAGIC | 10:00 | 1. Contexto: de agentes aislados a Aurum |
# MAGIC | 10:10 | 2. Qué cambia por ambiente y qué no |
# MAGIC | 10:25 | 3. Demo 1: el agente como código (bundle) |
# MAGIC | 10:55 | 4. Demo 2: pruebas de regresión con benchmarks |
# MAGIC | 11:15 | 5. Demo 3: CI/CD y la identidad de despliegue (service principal) |
# MAGIC | 11:35 | 6. Bundles vs. Terraform |
# MAGIC | 11:45 | 7. Aurum como supervisor (nice-to-have) |
# MAGIC | 11:55 | 8. Próximos pasos |

# COMMAND ----------

dbutils.widgets.text("catalogo_dev", "bdg_dev")
dbutils.widgets.text("catalogo_aurum", "bdg_aurum")
dbutils.widgets.text("esquema", "banca")
dbutils.widgets.text("service_principal", "sp-bundles-ai-cicd")
DEV, AURUM, ESQ = dbutils.widgets.get("catalogo_dev"), dbutils.widgets.get("catalogo_aurum"), dbutils.widgets.get("esquema")
SP_NOMBRE = dbutils.widgets.get("service_principal")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Contexto: dos mundos de datos
# MAGIC
# MAGIC 💬 *Hoy los agentes del Banco leen tablas aisladas de desarrollo. El objetivo es conectarlos a los datos centrales y
# MAGIC gobernados de Aurum sin reconstruirlos.*
# MAGIC
# MAGIC 🎯 Mostrar que **las tablas se llaman igual** en ambos catálogos, pero los datos y el gobierno son distintos.

# COMMAND ----------

display(spark.sql(f"""
  SELECT 'Desarrollo ({DEV})' AS ambiente, COUNT(*) AS clientes,
         (SELECT COUNT(*) FROM {DEV}.{ESQ}.creditos) AS creditos,
         (SELECT COUNT(*) FROM {DEV}.{ESQ}.transacciones_tarjeta) AS transacciones
  FROM {DEV}.{ESQ}.clientes
  UNION ALL
  SELECT 'Aurum ({AURUM})', COUNT(*),
         (SELECT COUNT(*) FROM {AURUM}.{ESQ}.creditos),
         (SELECT COUNT(*) FROM {AURUM}.{ESQ}.transacciones_tarjeta)
  FROM {AURUM}.{ESQ}.clientes
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC 🎯 **La misma regla de negocio** (índice de morosidad = cartera vencida / cartera bruta) da cifras distintas en cada ambiente.
# MAGIC Esto es lo que el agente calculará en cada uno.

# COMMAND ----------

def morosidad(cat):
    return f"""
      SELECT '{cat}' AS catalogo, producto,
             ROUND(SUM(saldo_capital), 2) AS cartera_bruta,
             ROUND(100 * SUM(CASE WHEN estado = 'Vencido' THEN saldo_capital ELSE 0 END) / SUM(saldo_capital), 2) AS indice_morosidad_pct
      FROM {cat}.{ESQ}.creditos WHERE estado IN ('Vigente', 'Vencido') GROUP BY producto"""

display(spark.sql(morosidad(DEV) + " UNION ALL " + morosidad(AURUM) + " ORDER BY producto, catalogo"))

# COMMAND ----------

# MAGIC %md
# MAGIC 🎯 **Gobierno en Aurum**: comentarios de negocio, etiquetas y máscara sobre la cédula. Desarrollo no tiene nada de esto.
# MAGIC
# MAGIC 📚 [Máscaras de columna](https://docs.databricks.com/aws/en/data-governance/unity-catalog/row-and-column-filters) ·
# MAGIC [Etiquetas](https://docs.databricks.com/aws/en/database-objects/tags)

# COMMAND ----------

display(spark.sql(f"DESCRIBE TABLE EXTENDED {AURUM}.{ESQ}.clientes").filter("col_name IN ('identificacion','segmento','score_riesgo','Comment','Column Masks')"))

# COMMAND ----------

display(spark.sql(f"SHOW GRANTS ON SCHEMA {AURUM}.{ESQ}"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Qué cambia por ambiente y qué no (pizarra)
# MAGIC
# MAGIC | Versionado en Git (igual en todos los ambientes) | Parámetro por ambiente (`targets`) |
# MAGIC |---|---|
# MAGIC | Instrucciones de negocio del agente | Catálogo y esquema (`bdg_dev` → `bdg_aurum`) |
# MAGIC | SQL de ejemplo y joins | SQL warehouse |
# MAGIC | Benchmarks (preguntas de control + SQL esperado) | Workspace e identidad que despliega |
# MAGIC | Scripts de pruebas y del supervisor | IDs de los agentes (los asigna la plataforma) |
# MAGIC | Workflows de CI/CD | Permisos / grupos de negocio |
# MAGIC
# MAGIC 💬 Puntos clave:
# MAGIC - A producción despliega **una identidad técnica**, no una persona.
# MAGIC - Los **IDs nunca se escriben a mano**.
# MAGIC - El **gobierno vive en Unity Catalog**, no en el agente.
# MAGIC
# MAGIC 📚 [Modos de despliegue](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes) ·
# MAGIC [Workspace-catalog binding](https://docs.databricks.com/aws/en/catalogs/binding)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Demo 1: el agente como código
# MAGIC
# MAGIC 🎯 En GitHub, abrir:
# MAGIC 1. **`demo/databricks.yml`**: las `variables` y los `targets` `dev` / `qa` / `prod`. El `warehouse_id` se resuelve por nombre con `lookup`.
# MAGIC 2. **`demo/resources/agente_riesgo_credito.genie.yml`**: tablas, instrucciones, SQL de ejemplo, joins y benchmarks, todo con `${var.catalogo}.${var.esquema}`.
# MAGIC
# MAGIC 💡 Las variables `${var.*}` solo se resuelven en la definición **inline en YAML**. Un `.geniespace.json` referenciado con `file_path` se copia tal cual.
# MAGIC
# MAGIC 🎯 En una terminal:
# MAGIC ```bash
# MAGIC # Convertir un agente existente (creado en la UI) en código
# MAGIC databricks bundle generate genie-space --existing-id <ID> -p free-edition   # en una carpeta aparte, no en demo/
# MAGIC
# MAGIC # Ver a qué tablas apunta cada agente en cada ambiente, sin desplegar
# MAGIC cd demo
# MAGIC databricks bundle validate -t prod -p free-edition -o json \
# MAGIC   | jq -r '.resources.genie_spaces[] | "\(.title) -> \(.serialized_space|fromjson|[.data_sources.tables[].identifier]|join(", "))"'
# MAGIC
# MAGIC databricks bundle deploy  -t dev -p free-edition
# MAGIC databricks bundle summary -t dev -p free-edition
# MAGIC ```
# MAGIC
# MAGIC 🎯 Abrir el agente en dev y en prod y hacer la misma pregunta: *¿Cuál es el índice de morosidad por producto?* Comparar el SQL generado (catálogo) y las cifras.
# MAGIC
# MAGIC 📚 [Variables](https://docs.databricks.com/aws/en/dev-tools/bundles/variables) ·
# MAGIC [Recursos de bundles (genie_spaces)](https://docs.databricks.com/aws/en/dev-tools/bundles/resources) ·
# MAGIC [`bundle generate`](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands) ·
# MAGIC [Formato serialized_space](https://docs.databricks.com/aws/en/genie-agents/conversation-api)

# COMMAND ----------

# MAGIC %md 🎯 Los agentes desplegados en este workspace, por ambiente (el prefijo lo pone el `mode` / `presets` del target):

# COMMAND ----------

from databricks.sdk import WorkspaceClient
w = WorkspaceClient()

# REST directo: funciona con cualquier versión del SDK instalada en serverless.
espacios, token = [], None
while True:
    r = w.api_client.do("GET", "/api/2.0/genie/spaces", query={"page_size": 100, **({"page_token": token} if token else {})})
    espacios += [e for e in r.get("spaces", []) if "Agente de" in e.get("title", "")]
    token = r.get("next_page_token")
    if not token:
        break
display(spark.createDataFrame([(e["title"], e["space_id"], e.get("description", "").split("Ambiente:")[-1].strip()) for e in espacios],
                              "agente string, space_id string, ambiente_y_datos string").orderBy("agente"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Demo 2: pruebas de regresión con benchmarks
# MAGIC
# MAGIC 💬 *Las preguntas de control del Banco viven dentro de la definición del agente y son la compuerta de calidad del pipeline.*
# MAGIC
# MAGIC 🎯 En la UI: agente → **Benchmarks** → ejecutar → abrir una respuesta (SQL generado vs. esperado).
# MAGIC
# MAGIC 🎯 Desde código (lo mismo que corre el pipeline en QA):
# MAGIC ```bash
# MAGIC python3 scripts/ejecutar_benchmarks.py --target dev --profile free-edition --umbral 0.75
# MAGIC ```
# MAGIC Sale con error si algún agente queda por debajo del umbral, y así **bloquea la promoción a producción**.
# MAGIC
# MAGIC 📚 [Benchmarks](https://docs.databricks.com/aws/en/genie-agents/monitor) ·
# MAGIC [Ajustar calidad](https://docs.databricks.com/aws/en/genie-agents/tune-quality) ·
# MAGIC [Evaluación con MLflow 3 (agentes de código)](https://docs.databricks.com/aws/en/mlflow3/genai/eval-monitor/)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Demo 3: CI/CD y la identidad de despliegue
# MAGIC
# MAGIC ### 5.1 El service principal (SP), paso a paso
# MAGIC
# MAGIC 💬 *En producción no despliega una persona. Despliega una identidad técnica con permisos mínimos.*
# MAGIC Todo esto lo hace `fevm-setup/scripts/02_configurar_cicd.sh`. Mostrar cada paso:
# MAGIC
# MAGIC | Paso | Qué hace | Dónde se ve |
# MAGIC |---|---|---|
# MAGIC | 1 | Crea el SP `sp-bundles-ai-cicd` con los derechos *Workspace access* y *Databricks SQL access* | Settings → Identity and access → Service principals |
# MAGIC | 2 | `CAN_USE` sobre el SQL warehouse | SQL Warehouses → Permissions |
# MAGIC | 3 | `USE CATALOG`, `USE SCHEMA`, `SELECT` y `EXECUTE` (para la función de máscara) en `bdg_dev.banca` y `bdg_aurum.banca` | Catalog Explorer → Permissions |
# MAGIC | 4 | Secreto **OAuth M2M** (180 días) guardado directo en GitHub, sin mostrarse | SP → Secrets · GitHub → Settings → Secrets |
# MAGIC | 5 | Environments de GitHub `qa` y `produccion` | GitHub → Settings → Environments |
# MAGIC
# MAGIC Secretos en GitHub: `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET`. El CLI los toma automáticamente.
# MAGIC
# MAGIC Las celdas siguientes **verifican** en vivo lo que tiene el SP.

# COMMAND ----------

sps = list(w.service_principals.list(filter=f'displayName eq "{SP_NOMBRE}"'))
if not sps:
    print(f"No existe el service principal {SP_NOMBRE}. Ejecuta fevm-setup/scripts/02_configurar_cicd.sh")
else:
    sp = sps[0]
    print(f"Service principal : {sp.display_name}")
    print(f"Application ID    : {sp.application_id}   <- es el DATABRICKS_CLIENT_ID del pipeline")
    print(f"Activo            : {sp.active}")
    print(f"Derechos          : {[e.value for e in (sp.entitlements or [])]}")
    print(f"¿Es admin?        : {'admins' in [g.display for g in (sp.groups or [])]}   <- mínimo privilegio: no")

# COMMAND ----------

# MAGIC %md 🎯 Permisos de Unity Catalog del SP (paso 3):

# COMMAND ----------

if sps:
    filas = []
    for cat in (DEV, AURUM):
        for nivel, nombre in (("CATALOG", cat), ("SCHEMA", f"{cat}.{ESQ}")):
            for g in spark.sql(f"SHOW GRANTS `{sps[0].application_id}` ON {nivel} {nombre}").collect():
                filas.append((nivel, nombre, g["ActionType"]))
    display(spark.createDataFrame(filas, "nivel string, objeto string, privilegio string"))

# COMMAND ----------

# MAGIC %md 🎯 Secretos OAuth del SP (paso 4). Solo se ven metadatos; el valor nunca se puede volver a leer:

# COMMAND ----------

if sps:
    try:
        for s in w.service_principal_secrets_proxy.list(service_principal_id=sps[0].id):
            print(f"secreto {s.id}: estado={s.status} creado={s.create_time} expira={s.expire_time}")
    except Exception as e:
        print(f"(Requiere ser admin del workspace) {e}")

# COMMAND ----------

# MAGIC %md
# MAGIC 💬 **Recomendación para el Banco: OAuth token federation (OIDC).** GitHub Actions o Azure DevOps intercambian su propio
# MAGIC token por uno de Databricks y no hay secreto que rotar. Requiere un admin de la cuenta para crear la política de federación del SP.
# MAGIC
# MAGIC 📚 [Service principals](https://docs.databricks.com/aws/en/admin/users-groups/service-principals) ·
# MAGIC [OAuth M2M](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m) ·
# MAGIC [OAuth token federation](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-federation) ·
# MAGIC [Federación con GitHub Actions](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github)
# MAGIC
# MAGIC ### 5.2 El pipeline
# MAGIC
# MAGIC | Workflow | Disparador | Qué hace |
# MAGIC |---|---|---|
# MAGIC | `ci-validar.yml` | Pull Request | `bundle validate --strict` para dev, qa y prod |
# MAGIC | `cd-desplegar.yml` | Push a `main` | Deploy a **QA** (Aurum) + **benchmarks** (compuerta) |
# MAGIC | `cd-desplegar.yml` | Tag `v*` | QA + benchmarks → **Producción** → **supervisor Aurum** |
# MAGIC
# MAGIC 🎯 Flujo en vivo:
# MAGIC ```bash
# MAGIC git checkout -b mejora-instrucciones
# MAGIC # editar una instrucción o agregar un benchmark en demo/resources/*.genie.yml
# MAGIC git commit -am "Agrega benchmark" && git push -u origin mejora-instrucciones
# MAGIC gh pr create --fill && gh pr merge --squash          # CI y luego CD a QA
# MAGIC git checkout main && git pull && git tag v1.1.0 && git push origin v1.1.0   # promoción a prod
# MAGIC ```
# MAGIC
# MAGIC 📚 [CI/CD con bundles](https://docs.databricks.com/aws/en/dev-tools/bundles/ci-cd-bundles) ·
# MAGIC [GitHub Actions](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github)

# COMMAND ----------

# MAGIC %md 🎯 Quién es el dueño de cada agente: los de QA y prod los desplegó el SP, no una persona.

# COMMAND ----------

filas = []
for e in espacios:
    try:
        acl = w.api_client.do("GET", f"/api/2.0/permissions/genie/{e['space_id']}")
        for a in acl.get("access_control_list", []):
            quien = a.get("user_name") or a.get("service_principal_name") or a.get("group_name")
            for p in a.get("all_permissions", []):
                if not p.get("inherited"):
                    filas.append((e["title"], quien, p["permission_level"]))
    except Exception as ex:
        filas.append((e["title"], "(sin acceso a permisos)", str(ex)[:60]))
display(spark.createDataFrame(filas, "agente string, principal string, permiso string").orderBy("agente"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Bundles vs. Terraform
# MAGIC
# MAGIC | Con **bundles** (analítica / NTT Data) | Con **Terraform** (plataforma) | Paso adicional por **CLI/SDK** |
# MAGIC |---|---|---|
# MAGIC | Agentes Genie (`genie_spaces`) | Workspaces, red, metastore | Supervisor Agent (aún no es recurso de bundle) |
# MAGIC | Databricks Apps (la App de monitoreo) | Catálogos productivos y *bindings* | Subagentes de Genie (Beta, hoy solo UI) |
# MAGIC | Jobs, pipelines, dashboards, alertas | Grants de alto nivel | |
# MAGIC | Model serving, MLflow | Service principals, grupos, federación OIDC | |
# MAGIC
# MAGIC 💬 En el repo, `fevm-setup/` es la capa de plataforma y `demo/` la de aplicación. El límite entre ambas es una decisión de modelo operativo.
# MAGIC
# MAGIC 📚 [Terraform provider](https://registry.terraform.io/providers/databricks/databricks/latest/docs) ·
# MAGIC [Ejemplos de bundles](https://github.com/databricks/bundle-examples)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Aurum como supervisor (nice-to-have)
# MAGIC
# MAGIC **7.1 Genie Agent con subagentes (Beta), en vivo.** En Free Edition, Agent Bricks ya no permite crear Supervisor Agents
# MAGIC (*legacy*); el reemplazo son los subagentes de Genie Agents. Después del despliegue a prod:
# MAGIC 1. **Genie → New** → `Aurum · Agente Transversal`.
# MAGIC 2. **Configure → Data → Add → Genie Agent** y agregar los 3 agentes de producción.
# MAGIC 3. Escribir la *Guidance* de cada uno.
# MAGIC
# MAGIC 🎯 En **modo Agent**: *¿Qué provincia tiene la mayor cartera vencida y cuál es la tasa de fraude en las transacciones internacionales con tarjeta?*
# MAGIC Valores esperados en prod: **Guayas, USD 37.966.274,15** y **2,18 %**.
# MAGIC
# MAGIC 💬 A la fecha, los subagentes no son parte de la API de Genie Agents, así que se arman en la UI. Los especialistas sí están 100 % en código.
# MAGIC
# MAGIC **7.2 Supervisor Agent (Agent Bricks) como código.** Solo en el workspace de respaldo `fe-sandbox-bundles`: `demo/scripts/desplegar_supervisor.py`.
# MAGIC
# MAGIC 📚 [Subagentes en Genie Agents](https://docs.databricks.com/aws/en/genie-agents/set-up#subagents) ·
# MAGIC [Supervisor Agent](https://docs.databricks.com/aws/en/generative-ai/agent-bricks/multi-agent-supervisor)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Próximos pasos
# MAGIC 1. Taller: `bundle generate` de un agente real del Banco y parametrizarlo por catálogo.
# MAGIC 2. Cargar sus benchmarks actuales y fijar el umbral de la compuerta.
# MAGIC 3. Con plataforma: catálogos de Aurum por ambiente, *workspace bindings*, SP con federación OIDC (Terraform).
# MAGIC 4. Diseño de Aurum como supervisor: Agent Bricks o subagentes de Genie.
# MAGIC
# MAGIC ❓ **Para cerrar con NTT Data:**
# MAGIC - ¿Aurum está en el mismo metastore?
# MAGIC - ¿Coinciden los nombres de tablas y columnas?
# MAGIC - ¿El Banco usa GitHub o Azure DevOps?
# MAGIC - ¿Hay agentes de código, además de Genie?
