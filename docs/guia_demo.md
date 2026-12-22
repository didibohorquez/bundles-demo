# Guía de la demo: agentes de analítica del Banco, de desarrollo a producción con CI/CD

**Sesión:** 23 de diciembre, 10:00–12:00 · **Audiencia:** equipo de analítica del Banco + NTT Data
**Workspace de la demo:** `https://dbc-c96f9765-114b.cloud.databricks.com` (Free Edition, perfil CLI `free-edition`) · **Repo:** [`didibohorquez/bundles-demo`](https://github.com/didibohorquez/bundles-demo)

> **Mensaje central:** *el agente es código; el ambiente es configuración.*
> La misma definición de los agentes (instrucciones, SQL de ejemplo, uniones y benchmarks) se
> despliega a desarrollo, QA y producción. Lo único que cambia entre ambientes son variables:
> catálogo, esquema, warehouse y permisos. No hay que reconstruir nada para conectarlos a Aurum.

---

## 0. Antes de la sesión (checklist del presentador)

| ✔ | Qué | Cómo |
|---|---|---|
| ☐ | Login al workspace | `databricks auth login --host https://dbc-c96f9765-114b.cloud.databricks.com --profile free-edition` |
| ☐ | Datos listos (`bdg_dev`, `bdg_aurum`) | Catalog Explorer → buscar `bdg_` |
| ☐ | **Demo en su estado inicial**: sin agentes en dev, QA ni prod; sin tags; cédula enmascarada | `./fevm-setup/scripts/05_reiniciar_demo.sh free-edition didibohorquez/bundles-demo` (≈2 min). Al final debe listar solo *Customer Churn Analysis* |
| ☐ | Terminal de VS Code en el repo, en `main` actualizado | `cd ~/code/bundles_ai && git checkout main && git pull` |
| ☐ | (Opcional) Preview **Subagents in Genie Agents** disponible, para crear Aurum en vivo (sección 7) | Settings → **Previews** |
| ☐ | Pestañas abiertas | [Repo](https://github.com/didibohorquez/bundles-demo), [Actions](https://github.com/didibohorquez/bundles-demo/actions), `demo/databricks.yml`, `demo/resources/agente_riesgo_credito.genie.yml`, Genie en el workspace |

## El flujo de la demo en 3 pasos

| Paso | Qué haces | Quién despliega | Dónde en la guía | Tiempo |
|---|---|---|---|---|
| **1** | Despliegas **a mano solo los agentes de dev** (`bdg_dev`) | Tú, desde tu Mac | 3.3 | ~15 s |
| **2** | Disparas desde GitHub el **primer despliegue a producción**: tag `v1.0.0` → QA + benchmarks → tu aprobación → prod (`bdg_aurum`) | El service principal | 5.3 | ~3–4 min |
| **3** | Haces **un cambio** en un agente (nuevo benchmark de créditos hipotecarios vencidos) y vuelve a correr todo: PR → merge (QA) → tag `v1.1.0` → aprobación → prod **actualizado** | El service principal | 5.4 | ~8 min |

**Estado inicial** (después de `05_reiniciar_demo.sh`): los datos existen, pero **no hay ningún agente** de la demo en el workspace (solo *Customer Churn Analysis*, que se usa en 3.1), ni tags en el repo. Cada agente se crea en vivo y recibe un ID nuevo. Los links salen de `databricks bundle summary -t dev` (paso 1) y del **Summary** del run de GitHub (pasos 2 y 3).

- **Pipeline:** [Actions de `didibohorquez/bundles-demo`](https://github.com/didibohorquez/bundles-demo/actions). Corre en los runners de GitHub: Free Edition no tiene IP access list.
- **Job de datos:** Jobs → *BdG Demo · Preparar datos (dev + Aurum)*.
- **Respaldo (requiere VPN):** `fe-sandbox-bundles` mantiene la versión anterior, con el **Supervisor Agent de Agent Bricks** funcionando.

> **Free Edition y Supervisor Agent:** en este workspace ya no se pueden crear Supervisor Agents de Agent Bricks (*"legacy feature… use Genie Agents instead"*). El pipeline omite ese paso con una advertencia, sin fallar. El reemplazo son los **subagentes de Genie Agents** (sección 7).

**Para ensayar** todas las veces que quieras: corre el flujo completo y luego `05_reiniciar_demo.sh` para volver al estado inicial.

**Redesplegar todo en un workspace nuevo** (≈10 min):

```bash
databricks auth login --host https://<nuevo-workspace> --profile <perfil>
./fevm-setup/scripts/00_desplegar_todo.sh <perfil> <owner>/<repo>
```

---

## Agenda (120 min)

| Hora | Bloque | Tipo |
|---|---|---|
| 10:00 | 1. Contexto: de agentes aislados a Aurum | Conversación |
| 10:10 | 2. Qué cambia por ambiente y qué no | Pizarra |
| 10:25 | 3. Demo 1: el agente como código (bundle) + **Paso 1: desplegar dev** | **Demo** |
| 10:55 | 4. Demo 2: pruebas de regresión con benchmarks | **Demo** |
| 11:15 | 5. Demo 3: CI/CD + **Paso 2: prod por GitHub** + **Paso 3: un cambio** | **Demo** |
| 11:35 | 6. Bundles vs. Terraform: quién automatiza qué | Pizarra |
| 11:45 | 7. Aurum como supervisor de los agentes del Banco: Genie Agents con subagentes (nice-to-have) | **Demo** |
| 11:55 | 8. Próximos pasos | Conversación |

---

## 1. Contexto: de agentes aislados a Aurum (10:00–10:10)

**Qué decir**

- Hoy el Banco tiene agentes de analítica en uso, una App de monitoreo y benchmarks con preguntas de control.
- Esos agentes están "aislados": apuntan a tablas de desarrollo.
- El objetivo es conectarlos a los datos centralizados y gobernados de **Aurum**, y que Aurum sea además el agente transversal que supervise a los agentes del Banco.
- Para eso se necesitan despliegues **reproducibles** e **independientes del ambiente**.

**Qué mostrar:** la arquitectura de la demo.

```
                 ┌──────────── Git (bundles_ai) ────────────┐
                 │  demo/  → agentes como código (YAML)       │
                 │  .github/workflows → CI/CD                 │
                 └───────────────┬───────────────────────────┘
          bundle deploy -t dev   │   -t qa            -t prod
                ┌────────────────┼──────────────┬──────────────────┐
                ▼                ▼              ▼                  │
        bdg_dev.banca      bdg_aurum.banca  bdg_aurum.banca        │
     (tablas aisladas)     (Aurum, QA)      (Aurum, Producción)     │
     3 agentes [dev]       3 agentes [QA]   3 agentes  ◄── Supervisor "Aurum"
```

**Datos de la demo** (sintéticos, en USD, provincias de Ecuador):

| Catálogo | Qué representa | Volumen | Gobierno |
|---|---|---|---|
| `bdg_dev.banca` | Tablas aisladas de desarrollo (lo de hoy) | 2.000 clientes | Ninguno |
| `bdg_aurum.banca` | Datos centrales de Aurum | 25.000 clientes | Comentarios, etiquetas, máscara de cédula (solo `bdg_pii_autorizados` la ve completa), permisos para el negocio |

Tablas: `clientes`, `creditos`, `cuentas`, `tarjetas`, `transacciones_tarjeta`.

**Agentes:**

- **Agente de Riesgo de Crédito:** cartera, mora, índice de morosidad y calificación.
- **Agente de Captaciones:** ahorros, corrientes y depósitos a plazo.
- **Agente de Tarjetas:** consumo, cupo y fraude.
- **Aurum · Agente Transversal:** supervisor que enruta las preguntas a los tres agentes anteriores.

📚 [Genie Agents (antes Genie Spaces)](https://docs.databricks.com/aws/en/genie-agents/) · [Conceptos](https://docs.databricks.com/aws/en/genie-agents/concepts)

---

## 2. Qué cambia por ambiente y qué no (10:10–10:25)

Dibuja esta tabla en la pizarra; es el corazón de la sesión.

| Versionado en Git (igual en todos los ambientes) | Parámetro por ambiente (`targets`) |
|---|---|
| Instrucciones de negocio del agente (definición de morosidad, cartera bruta…) | Catálogo y esquema (`bdg_dev` → `bdg_aurum`) |
| SQL de ejemplo y relaciones (joins) | SQL warehouse |
| Benchmarks: preguntas de control + SQL esperado (ground truth) | Workspace e identidad que despliega |
| Scripts de pruebas y del supervisor | IDs de los agentes (los asigna la plataforma en cada ambiente) |
| Workflows de CI/CD | Permisos / grupos de negocio |

**Mensajes clave**

- **El que despliega a producción es una máquina, no una persona:** un service principal desde CI/CD.
- **Los IDs nunca se escriben a mano.** Cada ambiente tiene sus propios IDs de agentes; el pipeline los lee del bundle (`bundle summary`).
- **Gobierno en la capa de datos, no en el agente.** El agente no "sabe" de máscaras ni permisos: Unity Catalog los aplica con la identidad de cada usuario.
- **Aislamiento por catálogo, y en el cliente también por workspace.** Con *workspace-catalog binding*, el catálogo productivo solo es visible desde el workspace productivo.

📚 [Modos de despliegue (development / production)](https://docs.databricks.com/aws/en/dev-tools/bundles/deployment-modes) · [Workspace-catalog binding](https://docs.databricks.com/aws/en/catalogs/binding) · [Patrones de despliegue MLOps: "deploy code"](https://docs.databricks.com/aws/en/machine-learning/mlops/deployment-patterns)

---

## 3. Demo 1: el agente como código (10:25–10:55)

### 3.1 Partir de un agente que ya existe (5 min)

Al empezar, los agentes de la demo **todavía no existen**: se crean en el paso 1 (3.3).

Muestra cómo un agente que el Banco ya construyó **en la UI** se convierte en código. Usa el agente **Customer Churn Analysis** (`01f1a185c9771bcb84f62e3176e140e0`), que fue creado a mano en el workspace.

Hazlo en una **carpeta aparte**, no en `demo/`: `generate` escribe archivos en el bundle donde lo corres.

```bash
mkdir -p /tmp/rescate_agente && cd /tmp/rescate_agente
printf 'bundle:\n  name: rescate_agente\ninclude:\n  - resources/*.yml\ntargets:\n  dev:\n    default: true\n' > databricks.yml

databricks bundle generate genie-space --existing-id 01f1a185c9771bcb84f62e3176e140e0 -p free-edition

cat resources/customer_churn_analysis.genie_space.yml
head -40 src/customer_churn_analysis.geniespace.json
```

Resultado:

- `resources/customer_churn_analysis.genie_space.yml`: el recurso, con `title`, `warehouse_id` y `file_path`.
- `src/customer_churn_analysis.geniespace.json`: la definición completa del agente (tablas, columnas, instrucciones, SQL de ejemplo).

**Mensaje:** este es el camino para "rescatar" los agentes actuales del Banco. Lo generado trae el `warehouse_id` fijo y el catálogo escrito dentro del JSON. **El siguiente paso** es lo que ya ves en `demo/`: pasar la definición a YAML *inline* y reemplazar catálogo y warehouse por `${var.catalogo}` y `${var.warehouse_id}`. Así queda independiente del ambiente.

> Tip: con `--watch`, el comando se queda escuchando y actualiza los archivos cada vez que alguien edita el agente en la UI.

📚 [`bundle generate`](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands) · [Migrar recursos existentes a un bundle](https://docs.databricks.com/aws/en/dev-tools/bundles/migrate-resources)

### 3.2 Recorrer el bundle (10 min)

Abre en GitHub, en este orden:

1. **`demo/databricks.yml`**
   - `variables`: `catalogo`, `esquema`, `ambiente`, `warehouse_id`, `grupo_negocio`.
   - `warehouse_id` usa **`lookup`** por nombre: no se escriben IDs y funciona en cualquier workspace.
   - `targets`:
     - `dev` → `bdg_dev`, con `mode: development`, que agrega el prefijo `[dev usuario]` y despliega en la carpeta del usuario.
     - `qa` y `prod` → `bdg_aurum`, con `mode: production`.
2. **`demo/resources/agente_riesgo_credito.genie.yml`**: cada tabla, SQL de ejemplo, join y benchmark usa `${var.catalogo}.${var.esquema}`. Muestra:
   - `text_instructions`: las reglas de negocio, por ejemplo "Índice de morosidad = cartera vencida / cartera bruta".
   - `example_question_sqls`: el SQL de referencia.
   - `join_specs`: la relación clientes ↔ créditos.
   - `benchmarks`: 8 preguntas de control con su SQL esperado.
   - `permissions`: el grupo de negocio con `CAN_RUN`.

> 💡 **Detalle técnico que vale oro:** la definición del agente puede ir *inline* en YAML o en
> un archivo `.geniespace.json` (`file_path`). Las variables `${var.*}` **solo se resuelven en
> YAML inline**; el JSON se copia tal cual. Por eso aquí el agente está en YAML: es lo que permite
> cambiar de catálogo sin tocar la definición.

📚 [Variables de bundles](https://docs.databricks.com/aws/en/dev-tools/bundles/variables) · [Targets y configuración](https://docs.databricks.com/aws/en/dev-tools/bundles/settings) · [Recursos soportados (genie_spaces)](https://docs.databricks.com/aws/en/dev-tools/bundles/resources) · [Formato `serialized_space`](https://docs.databricks.com/aws/en/genie-agents/conversation-api)

### 3.3 Paso 1: desplegar a mano los agentes de dev (10 min)

**a) Mismo agente, otro ambiente, sin desplegar nada.** En la terminal de VS Code:

```bash
cd ~/code/bundles_ai/demo
databricks bundle validate -t dev -p free-edition -o json \
  | jq -r '.resources.genie_spaces[] | "\(.title) -> \(.serialized_space|fromjson|[.data_sources.tables[].identifier]|join(", "))"'

databricks bundle validate -t prod -p free-edition -o json \
  | jq -r '.resources.genie_spaces[] | "\(.title) -> \(.serialized_space|fromjson|[.data_sources.tables[].identifier]|join(", "))"'
```

Misma definición. Con `-t dev` apunta a `bdg_dev`; con `-t prod`, a `bdg_aurum`.

**b) Despliega SOLO dev, a mano:**

```bash
databricks bundle deploy -t dev -p free-edition
databricks bundle summary -t dev -p free-edition      # IDs y URLs de los 3 agentes
```

Salida esperada: `Resources: 6 created` (3 agentes + 3 permisos), con el prefijo `[dev dianacbohorquezt]`.

**c) Prueba el agente de dev.** Abre la URL de *Agente de Riesgo de Crédito* que imprimió `summary` y pregunta:

> *¿Cuál es el índice de morosidad por producto?*

Muestra que el SQL generado lee de **`bdg_dev.banca.creditos`**.

**Mensaje:** "Esto es lo que hace hoy el desarrollador del Banco, pero desde código. A producción **no** despliego yo: lo hace el pipeline (paso 2)."

> ⚠️ **No corras `bundle deploy -t prod` desde tu Mac.** Crearía una copia de prod a tu nombre, separada de la del pipeline, porque cada identidad tiene su propio estado.

📚 [Comandos de bundle (validate / deploy / summary / destroy)](https://docs.databricks.com/aws/en/dev-tools/cli/bundle-commands) · [Filtros de fila y máscaras de columna](https://docs.databricks.com/aws/en/data-governance/unity-catalog/row-and-column-filters) · [Etiquetas en Unity Catalog](https://docs.databricks.com/aws/en/database-objects/tags)

---

## 4. Demo 2: pruebas de regresión con benchmarks (10:55–11:15)

**Idea:** el Banco ya tiene preguntas de control con ground truth. Esas preguntas viajan **dentro de la definición del agente** (`benchmarks`) y se convierten en la **compuerta de calidad** del pipeline.

### 4.1 Benchmarks en la UI (5 min)

En el agente → **Benchmarks**: muestra las 8 preguntas, ejecútalas y abre una respuesta para comparar el SQL generado contra el esperado.

### 4.2 Benchmarks desde código (10 min)

Sobre los agentes de **dev** que desplegaste en el paso 1:

```bash
cd ~/code/bundles_ai/demo
python3 scripts/ejecutar_benchmarks.py --target dev --profile free-edition --umbral 0.75
```

Salida esperada:

```
Agente                                        Correctas  Revisar  Total   Score  Estado
Agente de Captaciones                                 8        0      8    100%  ✅ OK
Agente de Riesgo de Crédito                           8        0      8    100%  ✅ OK
Agente de Tarjetas                                    8        0      8    100%  ✅ OK
Todos los agentes superan el umbral de 75%. Listo para promover.
```

El script (`demo/scripts/ejecutar_benchmarks.py`):

1. Lee del bundle los IDs de los agentes del ambiente.
2. Lanza `genie genie-create-eval-run` (API Beta).
3. Espera el resultado.
4. Sale con error si algún agente queda por debajo del umbral, y así **bloquea la promoción**.

**Mensajes clave**

- El **mismo benchmark** corre contra dev y contra Aurum. Si Aurum tiene nombres, reglas o cobertura distinta, el benchmark lo detecta **antes** de que llegue al negocio.
- Un cambio en las instrucciones del agente (un PR) que empeore la calidad no pasa a producción.
- Para agentes de código propio (no Genie), el equivalente es `mlflow.genai.evaluate()` con scorers de *Correctness* sobre el mismo ground truth.

### 4.3 (Opcional) Provocar una regresión

1. En una rama, cambia una regla de negocio en `text_instructions`. Por ejemplo: "La cartera bruta incluye los créditos castigados".
2. Abre un PR.
3. Haz merge. El job de QA fallará en el benchmark *"¿Cuál es la cartera bruta total del banco?"*.

📚 [Benchmarks de Genie](https://docs.databricks.com/aws/en/genie-agents/monitor) · [Ajustar la calidad de un agente](https://docs.databricks.com/aws/en/genie-agents/tune-quality) · [Buenas prácticas](https://docs.databricks.com/aws/en/genie-agents/best-practices) · [Evaluación de agentes con MLflow 3](https://docs.databricks.com/aws/en/mlflow3/genai/eval-monitor/)

---

## 5. Demo 3: CI/CD y la identidad de despliegue (11:15–11:35)

### 5.1 La identidad: un service principal (8 min)

> En producción **no despliega una persona**. Despliega una identidad técnica con permisos mínimos.

Recorre `fevm-setup/scripts/02_configurar_cicd.sh`. Cada paso se puede mostrar en la UI:

| Paso | Qué hace | Dónde se ve en la UI |
|---|---|---|
| 1 | Crea el service principal `sp-bundles-ai-cicd` con los derechos *Workspace access* y *Databricks SQL access* | Settings → Identity and access → Service principals |
| 2 | Le da `CAN_USE` sobre el SQL warehouse | SQL Warehouses → *Serverless Starter Warehouse* → Permissions |
| 3 | Le da `USE CATALOG`, `USE SCHEMA`, `SELECT` y `EXECUTE` en `bdg_dev.banca` y `bdg_aurum.banca` (EXECUTE es para la función de máscara) | Catalog Explorer → `bdg_aurum` → Permissions |
| 4 | Genera un **secreto OAuth (M2M)** con vigencia de 180 días y lo guarda **directamente** en GitHub, sin mostrarlo | Settings → Service principals → `sp-bundles-ai-cicd` → Secrets |
| 5 | Crea los *environments* de GitHub `qa` y `produccion` | GitHub → Settings → Environments / Secrets and variables → Actions |

Secretos del repositorio: `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET`. El CLI de Databricks los toma automáticamente de esas variables de entorno, sin configuración extra.

**Puntos a explicar al cliente**

- **Mínimo privilegio:** el SP no es administrador. Solo puede usar el warehouse y leer los esquemas de banca.
- **Los agentes de prod quedan a nombre del SP.** Se despliegan en `/Workspace/Users/<SP>/.bundle/...` (carpeta restringida). Las personas tienen `CAN_RUN` para usarlos, no para editarlos.
- **Recomendación para el Banco: OAuth token federation (OIDC).** GitHub Actions o Azure DevOps intercambian su token por uno de Databricks y **no hay secreto que rotar**. Requiere un admin de la cuenta para crear la política de federación. En el sandbox usamos un secreto M2M porque no tenemos admin de cuenta.

📚 [Service principals](https://docs.databricks.com/aws/en/admin/users-groups/service-principals) · [OAuth M2M para service principals](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-m2m) · [OAuth token federation](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-federation) · [Federación con GitHub Actions](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github)

### 5.2 El pipeline (12 min)

Abre `.github/workflows/`:

| Workflow | Disparador | Qué hace |
|---|---|---|
| `ci-validar.yml` | Cada Pull Request | `bundle validate --strict` para `dev`, `qa` y `prod`, e imprime a qué catálogo apunta cada agente |
| `cd-desplegar.yml` | Push a `main` | Despliega a **QA** (datos Aurum) → corre los **benchmarks** (compuerta) |
| `cd-desplegar.yml` | Tag `v*` (release) | QA + benchmarks → si pasan, **Producción** → crea o actualiza el **supervisor Aurum** |
| `reiniciar-demo.yml` | Manual | Borra los agentes de QA y prod (para volver al estado inicial) |

El flujo en vivo son los **pasos 2 y 3** (secciones 5.3 y 5.4).

**Mensajes clave**

- **Versionado.** Cada versión en producción corresponde a un tag de Git. Para volver atrás: `git revert` o un nuevo tag sobre una versión anterior, y el pipeline redespliega.
- **Promoción.** El mismo commit pasa por QA y por producción; solo cambia `-t qa` / `-t prod`.
- **Aprobación manual.** El environment `produccion` tiene *required reviewers*: el job de prod espera a que alguien apruebe en **Review deployments**. En Azure DevOps el equivalente son los *approvals* del environment.
- **Funciona igual en Azure DevOps.** Solo cambia la sintaxis del YAML del pipeline.
- **¿Dónde corre el pipeline?** Los jobs usan `runs-on: ${{ vars.RUNNER || 'ubuntu-latest' }}`. En `bundles-demo` corren en los runners de GitHub. Si un banco necesita runners dentro de su red, se define la variable `RUNNER` y se registra un runner propio (`fevm-setup/scripts/03_configurar_runner.sh`).

📚 [CI/CD en Databricks](https://docs.databricks.com/aws/en/dev-tools/ci-cd/) · [Bundles en CI/CD](https://docs.databricks.com/aws/en/dev-tools/bundles/ci-cd-bundles) · [GitHub Actions](https://docs.databricks.com/aws/en/dev-tools/ci-cd/github) · [Acción `databricks/setup-cli`](https://github.com/databricks/setup-cli) · [Environments de GitHub](https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-deployments/managing-environments-for-deployment)

### 5.3 Paso 2: primer despliegue a producción, disparado desde GitHub (≈5 min)

> El cliente ve cómo los agentes salen a producción, contra los datos de Aurum, sin que nadie toque el workspace.
> Lo despliega el pipeline, como el service principal, después de tu aprobación.

**Tiempos medidos:**

| Etapa | Tiempo |
|---|---|
| Cola del runner de GitHub | 10–30 s |
| QA: deploy | ~6 s |
| QA: benchmarks (24 preguntas, compuerta) | ~105 s |
| Tu clic en **Approve and deploy** | lo que tardes |
| Prod: deploy de los 3 agentes | ~7 s |
| **Total** | **≈ 3–4 min** |

**En vivo**, desde `~/code/bundles_ai`, en `main`:

| # | Qué haces | Qué dices |
|---|---|---|
| 1 | Muestra **Genie** en el workspace: solo están los agentes `[dev …]` del paso 1 | "Hoy los agentes solo existen en desarrollo." |
| 2 | `git tag -a v1.0.0 -m "Primera salida a producción con datos Aurum"` y luego `git push origin v1.0.0` | "Una versión en Git es lo único que dispara la promoción." |
| 3 | Abre el run del tag en [**Actions**](https://github.com/didibohorquez/bundles-demo/actions), o en la terminal: `gh run watch -R didibohorquez/bundles-demo` | "Corre como el service principal, no como yo." |
| 4 | **(~2 min)** Mientras corren los benchmarks de QA, explica la compuerta (líneas 92–93 de `demo/scripts/ejecutar_benchmarks.py` y `needs: qa` en el workflow) | "Si un agente baja del 75 %, esto se detiene y nada llega al negocio." |
| 5 | El run se detiene en *Waiting*: **Review deployments → marca `produccion` → Approve and deploy** | "La salida a producción requiere una aprobación explícita." |
| 6 | **(~25 s)** El job de prod despliega: `Resources: 6 created` | "Los agentes de prod quedan a nombre del service principal; el negocio tiene `CAN_RUN`." |
| 7 | En el **Summary** del run, abre los links *Agentes en producción* | — |
| 8 | En el agente de prod, pregunta *¿Cuál es el índice de morosidad por producto?* | "Misma definición que en dev; otros datos, ya gobernados: el SQL lee **`bdg_aurum`**." |

**El gobierno viaja con los datos** (opcional, ≈3 min), en el agente de **producción**:
1. Pregunta *"Muéstrame la identificación y el nombre de 5 clientes"*. La cédula sale **enmascarada** (`*******123`), aunque seas admin: la máscara de Unity Catalog solo la muestra completa a los miembros del grupo `bdg_pii_autorizados`, que empieza vacío.
2. Agrégate al grupo: `./fevm-setup/scripts/04_acceso_pii.sh free-edition agregar`.
3. ⏱️ **Tarda ~1–2 min** en aplicarse (medido: 90 s). Mientras, muestra la máscara en Catalog Explorer (`bdg_aurum.banca.clientes` → columna `identificacion`).
4. Repite la pregunta en una **conversación nueva**: ahora sale completa. "El agente no cambió; cambió la identidad."
5. Quítate del grupo: `./fevm-setup/scripts/04_acceso_pii.sh free-edition quitar`.

> En el Banco, `bdg_pii_autorizados` sería un grupo de cuenta (por ejemplo, sincronizado desde Entra ID) y la máscara usaría `is_account_group_member(...)`.

### 5.4 Paso 3: un cambio en los agentes que vuelve a disparar el pipeline (≈8 min)

**El cambio:** el negocio pide una nueva pregunta de control para el **Agente de Riesgo de Crédito**: *"¿Cuántos créditos hipotecarios vencidos hay y cuál es su saldo?"*. Se agrega como **benchmark**, así que desde ahora toda promoción la valida.

**1. Crea una rama** (desde `~/code/bundles_ai`):

```bash
git checkout main && git pull
git checkout -b nuevo-benchmark-hipotecario
```

**2. Edita `demo/resources/agente_riesgo_credito.genie.yml`.** Ve al **final del archivo** (Cmd + ↓), después del benchmark `...0008` (*"índice de morosidad del segmento Pymes"*), y pega esto **con la misma indentación** (12 espacios antes del `-`):

```yaml
            - id: "1e000000000000000000000000000009"
              question: ["¿Cuántos créditos hipotecarios vencidos hay y cuál es su saldo?"]
              answer:
                - format: SQL
                  content:
                    - >-
                      SELECT COUNT(*) AS num_creditos, ROUND(SUM(saldo_capital), 2) AS saldo_vencido
                      FROM ${var.catalogo}.${var.esquema}.creditos
                      WHERE producto = 'Hipotecario' AND estado = 'Vencido'
```

Reglas: el `id` es único, de 32 caracteres hexadecimales, y la lista va **ordenada por id** (`...09` va después de `...08`).

**3. Valida antes de subir:**

```bash
cd demo && databricks bundle validate -t dev -p free-edition && cd ..     # → Validation OK!
```

**4. Sube el cambio y abre el Pull Request:**

```bash
git commit -am "Agrega benchmark de créditos hipotecarios vencidos"
git push -u origin nuevo-benchmark-hipotecario
gh pr create --fill
```
→ GitHub corre **CI · Validar bundle** (dev, qa y prod), ~1 min. Muestra los checks en verde en el PR.

**5. Merge a `main`:**

```bash
gh pr merge --squash --delete-branch
git checkout main && git pull
```
→ Se dispara **CD** solo hasta **QA**: actualiza el agente de QA y corre los benchmarks, ahora **9** para Riesgo de Crédito. Prod sale *skipped*. ~2–3 min.

**6. Nueva versión a producción:**

```bash
git tag -a v1.1.0 -m "Nuevo benchmark: créditos hipotecarios vencidos"
git push origin v1.1.0
```
→ QA + benchmarks → *Waiting* → **Review deployments → `produccion` → Approve and deploy**.

**7. Verifica el cambio en prod:**
- En el log del job de prod: el agente **se actualiza** (`changed`), no se crea uno nuevo, porque el pipeline tiene el estado de prod. Los IDs y links de prod **no cambian**.
- Abre el *Agente de Riesgo de Crédito* de prod → pestaña **Benchmarks** → ahora hay **9** preguntas.
- Pregunta en el agente: *¿Cuántos créditos hipotecarios vencidos hay y cuál es su saldo?*

| | Dev (`bdg_dev`) | Prod (`bdg_aurum`) |
|---|---|---|
| Créditos hipotecarios vencidos | 42 | 439 |
| Saldo vencido | USD 2.746.353,86 | USD 33.854.383,90 |

**Mensajes clave**
- **El cambio vino del negocio y quedó en Git**: revisado en un PR, validado en QA, aprobado y versionado (`v1.1.0`).
- **Volver atrás es un tag:** si `v1.1.0` tuviera un problema, se corrige con `git revert` y un nuevo tag.
- **Nadie tocó el workspace a mano** en los pasos 2 y 3.

**Si algo falla en vivo:**
- **El run queda en *Queued* más de 1 min:** revisa que el repo no tenga la variable `RUNNER` (Settings → Secrets and variables → Actions → Variables).
- **`Validation` falla en el paso 3:** casi siempre es la indentación del YAML. Compárala con el benchmark `...0008`.
- **Falla la compuerta de benchmarks:** ¡es una buena demo! Muestra la tabla en el Summary: la regresión no llegó a producción.
- **No reutilices un tag.** Si necesitas repetir, usa el siguiente número (`v1.1.1`), o reinicia con `05_reiniciar_demo.sh`.

---

## 6. Bundles vs. Terraform: quién automatiza qué (11:35–11:45)

| Con **bundles** (equipo de analítica / NTT Data) | Con **Terraform** (equipo de plataforma) | Paso adicional por **CLI/SDK** |
|---|---|---|
| Agentes Genie (`genie_spaces`) | Workspaces, red, metastore | **Supervisor Agent** (Agent Bricks): aún no es recurso de bundle → `scripts/desplegar_supervisor.py` |
| Databricks Apps (la App de monitoreo) | Catálogos productivos y *workspace bindings* | **Subagentes en Genie Agents** (Beta): hoy se configuran en la UI |
| Jobs, pipelines, dashboards, alertas | Grants de alto nivel en Unity Catalog | |
| Model serving, experimentos MLflow, modelos registrados | Service principals, grupos (SCIM), políticas de federación OIDC | |
| Esquemas, volúmenes, permisos por recurso | Delta Sharing, si Aurum vive en otro metastore | |

**Cómo se ve en este repo**

- **`fevm-setup/`** = la capa de plataforma (catálogos, datos, gobierno, service principal). Aquí es un bundle + scripts para que sea fácil de recrear; en el Banco normalmente sería Terraform.
- **`demo/`** = la capa de aplicación (agentes). Es lo que el equipo de analítica versiona y promueve.

> El límite entre ambas capas es una decisión de **modelo operativo**: quién es dueño de la
> plataforma y quién es dueño del agente. El bundle ya incluye recursos como `catalogs` y
> `schemas`, pero en un banco normalmente los gestiona plataforma.

📚 [Terraform provider de Databricks](https://registry.terraform.io/providers/databricks/databricks/latest/docs) · [Databricks y Terraform](https://docs.databricks.com/aws/en/dev-tools/terraform/) · [Ejemplos oficiales de bundles](https://github.com/databricks/bundle-examples)

---

## 7. Aurum como supervisor de los agentes del Banco (11:45–11:55, nice-to-have)

Hay dos formas de orquestar agentes, y conviene mostrar ambas.

### 7.1 Aurum como Genie Agent con subagentes (Beta), en vivo en Free Edition

Lo que el Banco mencionó: *"lo que era Supervisor Agent en Agent Bricks ahora está como Beta en Genie Agents"*. Es justo lo que pasa en este workspace: Agent Bricks ya no permite crear supervisores nuevos.

- **Requisito:** la preview **Subagents in Genie Agents** activada (Settings → **Previews**).
- **Pasos en vivo** (≈3 min, justo después del despliegue a prod de la sección 5.3):
  1. **Genie → New** → nombre: `Aurum · Agente Transversal`.
  2. **Configure → Data → Add → Genie Agent** y agrega los 3 agentes **de producción** (sin prefijo).
  3. Escribe la **Guidance** de cada subagente:
     - Riesgo de Crédito: *"Pregúntale sobre cartera, mora, índice de morosidad, castigos y calificación de riesgo."*
     - Captaciones: *"Pregúntale sobre cuentas de ahorro, corrientes, depósitos a plazo, saldos y aperturas."*
     - Tarjetas: *"Pregúntale sobre consumos, comercios, cupo, ticket promedio y fraude."*
  4. **En modo Agent**, pregunta:
     > *¿Qué provincia tiene la mayor cartera vencida y cuál es la tasa de fraude en las transacciones internacionales con tarjeta?*

     Aurum consulta al agente de riesgo y al de tarjetas, y combina las respuestas.

  Valores esperados, verificados con SQL directo (los datos son deterministas, iguales en cualquier workspace):

  | | Dev (`bdg_dev`) | Prod (`bdg_aurum`) |
  |---|---|---|
  | Provincia con mayor cartera vencida | Guayas: USD 4.089.984,83 | Guayas: USD 37.966.274,15 |
  | Tasa de fraude internacional | 2,04 % | 2,18 % |
- **Detalles:** funciona en **modo Agent** (no en Chat). Admite hasta 50 subagentes y 5 niveles de profundidad.
- **Mensaje (honesto) sobre CI/CD:** a la fecha los subagentes **no son parte de la API** de definición de Genie Agents. Lo probé: el campo se ignora. Así que el supervisor todavía se arma en la UI. Los agentes especialistas sí están 100 % en código; cuando los subagentes lleguen a la API, entran al mismo bundle.

### 7.2 Supervisor Agent (Agent Bricks), como código: solo en el respaldo

- En **`fe-sandbox-bundles`** (requiere VPN), `demo/scripts/desplegar_supervisor.py` crea *Aurum · Agente Transversal [prod]* desde el pipeline.
  1. Lee los IDs de los agentes Genie del ambiente desde `bundle summary`.
  2. Crea o actualiza el supervisor.
  3. Reconecta los subagentes.
  4. Da `CAN_QUERY` al grupo de negocio.
- **Mensaje:** los IDs de los subagentes cambian por ambiente; por eso el pipeline los resuelve en tiempo de despliegue.
- En Free Edition el script detecta que la función es *legacy* y se omite sin fallar.
- **Nota para el Banco:** si su cuenta todavía permite Supervisor Agents, este es el camino *as-code* hoy. Si no, el camino es Genie Agents con subagentes (7.1).

📚 [Supervisor Agent (Agent Bricks)](https://docs.databricks.com/aws/en/generative-ai/agent-bricks/multi-agent-supervisor) · [Subagentes en Genie Agents](https://docs.databricks.com/aws/en/genie-agents/set-up#subagents) · [Cómo funcionan los subagentes](https://docs.databricks.com/aws/en/genie-agents/concepts#subagents)

---

## 8. Próximos pasos propuestos (11:55–12:00)

1. **Taller de trabajo:** tomar 1 agente real del Banco, `bundle generate` y parametrizarlo por catálogo.
2. **Cargar sus benchmarks actuales** en el bundle y fijar el umbral de la compuerta de calidad.
3. **Plataforma:**
   - Definir con el equipo de plataforma los catálogos de Aurum por ambiente y sus *workspace bindings* (Terraform).
   - Definir el service principal y la federación OIDC con su herramienta de CI (GitHub o Azure DevOps).
4. **Definir el diseño de Aurum como supervisor:** Agent Bricks o subagentes de Genie, y qué agentes del Banco entran primero.

**Preguntas para cerrar con David / NTT Data**

- ¿Aurum está en el **mismo metastore** que los workspaces actuales del Banco? Si no, el camino es Delta Sharing.
- ¿Los nombres de tablas y columnas en Aurum coinciden con los de desarrollo? Si no, además del catálogo hay que remapear la definición.
- ¿Qué herramienta de CI usa el Banco (GitHub o Azure DevOps)?
- ¿Los agentes actuales son solo Genie, o también hay agentes de código en Model Serving? Eso define Genie benchmarks vs. MLflow evaluation.

---

## Anexo A: estructura del repositorio

```
bundles_ai/
├── fevm-setup/                      # PLATAFORMA: preparar un workspace (separado de la demo)
│   ├── databricks.yml               #   bundle con el job de datos
│   ├── resources/setup_datos.job.yml
│   ├── src/01_crear_datos_banca.py  #   datos sintéticos + gobierno de Aurum
│   └── scripts/
│       ├── 00_desplegar_todo.sh     #   redespliegue completo en un FEVM nuevo
│       ├── 01_preparar_datos.sh
│       ├── 02_configurar_cicd.sh    #   service principal + secretos en GitHub
│       ├── 03_configurar_runner.sh  #   runner self-hosted de GitHub Actions (si no hay hospedados)
│       ├── 04_acceso_pii.sh         #   agregar / quitarte del grupo PII (demo de la máscara)
│       └── 05_reiniciar_demo.sh     #   volver al estado inicial de la demo
├── demo/                            # APLICACIÓN: lo que se muestra al cliente
│   ├── databricks.yml               #   variables + targets dev / qa / prod
│   ├── resources/*.genie.yml        #   los 3 agentes como código
│   ├── notebooks/00_guia_presentador.py
│   └── scripts/
│       ├── ejecutar_benchmarks.py   #   compuerta de calidad
│       └── desplegar_supervisor.py  #   supervisor Aurum (paso fuera del bundle)
├── .github/workflows/               # CI/CD (GitHub exige que esté en la raíz)
│   ├── ci-validar.yml
│   ├── cd-desplegar.yml
│   └── reiniciar-demo.yml           #   borra QA y prod (volver al estado inicial)
└── docs/guia_demo.md                # esta guía
```

## Anexo B: comandos de referencia rápida

```bash
P=free-edition
cd demo
databricks bundle validate -t dev -p $P            # validar
databricks bundle deploy   -t dev -p $P            # desplegar
databricks bundle summary  -t dev -p $P            # ver IDs y URLs
python3 scripts/ejecutar_benchmarks.py --target dev --profile $P
python3 scripts/desplegar_supervisor.py --target dev --profile $P
databricks bundle destroy  -t dev -p $P            # limpiar (pide confirmación)
```

## Anexo C: reiniciar y limpiar

**Volver al estado inicial de la demo** (borra agentes de dev, QA y prod, tags y la rama del cambio; los datos se quedan):

```bash
./fevm-setup/scripts/05_reiniciar_demo.sh free-edition didibohorquez/bundles-demo
```

**Limpieza total del workspace:**

> `qa` y `prod` los desplegó el service principal, así que su estado vive en la carpeta del SP.
> Para destruirlos, ejecuta `bundle destroy -t qa|prod` con las credenciales del SP: exporta
> `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET`, o agrega un workflow manual de limpieza.

```bash
cd demo && databricks bundle destroy -t dev -p free-edition
# Los supervisores se eliminan desde la UI (Agents) o con:
#   databricks supervisor-agents delete-supervisor-agent supervisor-agents/<id> -p free-edition
cd ../fevm-setup && databricks bundle destroy -p free-edition
# Los catálogos se eliminan con: DROP CATALOG bdg_dev CASCADE; DROP CATALOG bdg_aurum CASCADE;
```
