# Databricks notebook source
# MAGIC %md
# MAGIC # Preparación del entorno: datos bancarios sintéticos
# MAGIC
# MAGIC Este notebook es parte de **`fevm-setup/`** (el lado de *plataforma*), no de la demo.
# MAGIC Crea un catálogo con el esquema `banca` y cinco tablas con datos **sintéticos y deterministas**
# MAGIC (mismo resultado en cada ejecución). Así los benchmarks de los agentes son estables.
# MAGIC
# MAGIC | Parámetro | Descripción |
# MAGIC |---|---|
# MAGIC | `catalogo` | Catálogo destino (p. ej. `bdg_dev` o `bdg_aurum`) |
# MAGIC | `esquema` | Esquema destino (por defecto `banca`) |
# MAGIC | `num_clientes` | Volumen de clientes a generar |
# MAGIC | `semilla` | Texto que cambia la distribución de los datos entre ambientes |
# MAGIC | `gobernado` | `true` = aplica la capa de gobierno de Aurum (comentarios, etiquetas, máscara de PII, permisos) |
# MAGIC | `grupo_lectores` | Grupo que recibe permisos de lectura cuando `gobernado=true` |
# MAGIC | `grupo_pii` | Grupo (del workspace) autorizado a ver la cédula completa; el resto la ve enmascarada |

# COMMAND ----------

dbutils.widgets.text("catalogo", "bdg_dev")
dbutils.widgets.text("esquema", "banca")
dbutils.widgets.text("num_clientes", "2000")
dbutils.widgets.text("semilla", "dev")
dbutils.widgets.text("gobernado", "false")
dbutils.widgets.text("grupo_lectores", "account users")
dbutils.widgets.text("grupo_pii", "bdg_pii_autorizados")

catalogo = dbutils.widgets.get("catalogo")
esquema = dbutils.widgets.get("esquema")
n = int(dbutils.widgets.get("num_clientes"))
s = dbutils.widgets.get("semilla").replace("'", "")
gobernado = dbutils.widgets.get("gobernado").lower() == "true"
grupo = dbutils.widgets.get("grupo_lectores")
grupo_pii = dbutils.widgets.get("grupo_pii").replace("'", "")

print(f"Destino: {catalogo}.{esquema} | clientes={n} | semilla={s} | gobernado={gobernado}")

# COMMAND ----------

spark.sql(f"CREATE CATALOG IF NOT EXISTS `{catalogo}`")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalogo}`.`{esquema}`")
spark.sql(f"USE CATALOG `{catalogo}`")
spark.sql(f"USE SCHEMA `{esquema}`")

# `h(x)` devuelve un entero 0..999 determinista a partir del id y una etiqueta.
def h(col: str, tag: str) -> str:
    return f"(abs(hash({col}, '{s}', '{tag}')) % 1000)"

# COMMAND ----------

# MAGIC %md ## clientes

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE clientes AS
WITH base AS (
  SELECT id AS id_cliente, {h('id','seg')} AS r_seg, {h('id','prov')} AS r_prov, {h('id','ing')} AS r_ing
  FROM range(1, {n} + 1)
)
SELECT
  id_cliente,
  lpad(cast(abs(hash(id_cliente, '{s}', 'ced')) % 10000000000 AS STRING), 10, '0') AS identificacion,
  concat(
    element_at(array('María','José','Luis','Ana','Carlos','Gabriela','Andrés','Daniela','Jorge','Valeria','Diego','Fernanda'),
               cast(abs(hash(id_cliente, '{s}', 'n')) % 12 AS INT) + 1), ' ',
    element_at(array('Mendoza','Zambrano','Vera','Cedeño','Torres','Morales','Castro','Andrade','Bravo','Pazmiño','Salazar','Moreira'),
               cast(abs(hash(id_cliente, '{s}', 'a')) % 12 AS INT) + 1)) AS nombre,
  CASE WHEN r_seg < 700 THEN 'Personas' WHEN r_seg < 880 THEN 'Pymes'
       WHEN r_seg < 960 THEN 'Corporativo' ELSE 'Banca Privada' END AS segmento,
  CASE WHEN r_prov < 350 THEN 'Guayas' WHEN r_prov < 600 THEN 'Pichincha' WHEN r_prov < 700 THEN 'Manabí'
       WHEN r_prov < 780 THEN 'Azuay' WHEN r_prov < 840 THEN 'El Oro' WHEN r_prov < 900 THEN 'Los Ríos'
       WHEN r_prov < 950 THEN 'Tungurahua' ELSE 'Loja' END AS provincia,
  date_add(DATE'2012-01-01', cast(abs(hash(id_cliente, '{s}', 'alta')) % 5400 AS INT)) AS fecha_alta,
  round(CASE WHEN r_seg < 700 THEN 450 + r_ing * 2.5 WHEN r_seg < 880 THEN 3000 + r_ing * 12
             WHEN r_seg < 960 THEN 25000 + r_ing * 80 ELSE 15000 + r_ing * 40 END, 2) AS ingreso_mensual,
  300 + cast(abs(hash(id_cliente, '{s}', 'score')) % 551 AS INT) AS score_riesgo
FROM base
""")

# COMMAND ----------

# MAGIC %md ## creditos

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE creditos AS
WITH base AS (
  SELECT id AS id_credito,
         1 + cast(abs(hash(id, '{s}', 'cli')) % {n} AS INT) AS id_cliente,
         {h('id','prod')} AS r_prod, {h('id','monto')} AS r_monto, {h('id','saldo')} AS r_saldo,
         {h('id','mora')} AS r_mora, {h('id','tasa')} AS r_tasa, {h('id','canc')} AS r_canc
  FROM range(1, cast({n} * 1.2 AS INT) + 1)
), p AS (
  SELECT *,
    CASE WHEN r_prod < 400 THEN 'Consumo' WHEN r_prod < 550 THEN 'Hipotecario' WHEN r_prod < 730 THEN 'Microcrédito'
         WHEN r_prod < 900 THEN 'Comercial' ELSE 'Automotriz' END AS producto,
    CASE WHEN r_mora < 750 THEN 0
         WHEN r_mora < 870 THEN 1 + r_mora % 30
         WHEN r_mora < 930 THEN 31 + r_mora % 60
         WHEN r_mora < 970 THEN 91 + r_mora % 90
         ELSE 181 + r_mora % 400 END AS dias_mora
  FROM base
)
SELECT
  id_credito, id_cliente, producto,
  round(CASE producto WHEN 'Consumo' THEN 1500 + r_monto * 25 WHEN 'Hipotecario' THEN 40000 + r_monto * 180
                      WHEN 'Microcrédito' THEN 500 + r_monto * 8 WHEN 'Comercial' THEN 20000 + r_monto * 400
                      ELSE 12000 + r_monto * 30 END, 2) AS monto_desembolsado,
  CASE WHEN r_canc < 100 AND dias_mora = 0 THEN 0.0 ELSE
    round(CASE producto WHEN 'Consumo' THEN 1500 + r_monto * 25 WHEN 'Hipotecario' THEN 40000 + r_monto * 180
                        WHEN 'Microcrédito' THEN 500 + r_monto * 8 WHEN 'Comercial' THEN 20000 + r_monto * 400
                        ELSE 12000 + r_monto * 30 END * (0.15 + r_saldo / 1200.0), 2) END AS saldo_capital,
  round(CASE producto WHEN 'Consumo' THEN 14.5 WHEN 'Hipotecario' THEN 9.8 WHEN 'Microcrédito' THEN 22.0
                      WHEN 'Comercial' THEN 10.5 ELSE 13.2 END + (r_tasa % 300) / 100.0, 2) AS tasa_interes,
  CASE producto WHEN 'Hipotecario' THEN 180 + 60 * (r_tasa % 4) WHEN 'Comercial' THEN 36 + 12 * (r_tasa % 4)
                WHEN 'Microcrédito' THEN 12 + 6 * (r_tasa % 4) ELSE 24 + 12 * (r_tasa % 4) END AS plazo_meses,
  date_add(DATE'2020-01-01', cast(abs(hash(id_credito, '{s}', 'fd')) % 2525 AS INT)) AS fecha_desembolso,
  dias_mora,
  CASE WHEN r_canc < 100 AND dias_mora = 0 THEN 'Cancelado'
       WHEN dias_mora > 180 THEN 'Castigado'
       WHEN dias_mora > 30 THEN 'Vencido'
       ELSE 'Vigente' END AS estado,
  CASE WHEN dias_mora = 0 THEN 'A1' WHEN dias_mora <= 15 THEN 'A2' WHEN dias_mora <= 30 THEN 'A3'
       WHEN dias_mora <= 60 THEN 'B1' WHEN dias_mora <= 90 THEN 'B2' WHEN dias_mora <= 120 THEN 'C1'
       WHEN dias_mora <= 180 THEN 'C2' WHEN dias_mora <= 360 THEN 'D' ELSE 'E' END AS calificacion
FROM p
""")

# COMMAND ----------

# MAGIC %md ## cuentas (captaciones)

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE cuentas AS
WITH base AS (
  SELECT id AS id_cuenta,
         1 + cast(abs(hash(id, '{s}', 'cli')) % {n} AS INT) AS id_cliente,
         {h('id','tipo')} AS r_tipo, {h('id','saldo')} AS r_saldo, {h('id','est')} AS r_est, {h('id','canal')} AS r_canal
  FROM range(1, cast({n} * 1.5 AS INT) + 1)
)
SELECT
  id_cuenta, id_cliente,
  CASE WHEN r_tipo < 650 THEN 'Ahorros' WHEN r_tipo < 850 THEN 'Corriente' ELSE 'Depósito a Plazo' END AS tipo_cuenta,
  round(CASE WHEN r_tipo < 650 THEN 50 + r_saldo * r_saldo / 120.0
             WHEN r_tipo < 850 THEN 500 + r_saldo * r_saldo / 25.0
             ELSE 5000 + r_saldo * 95.0 END, 2) AS saldo,
  date_add(DATE'2015-01-01', cast(abs(hash(id_cuenta, '{s}', 'fa')) % 4350 AS INT)) AS fecha_apertura,
  CASE WHEN r_est < 900 THEN 'Activa' WHEN r_est < 970 THEN 'Inactiva' ELSE 'Bloqueada' END AS estado,
  CASE WHEN r_canal < 400 THEN 'Agencia' WHEN r_canal < 750 THEN 'Banca Móvil'
       WHEN r_canal < 900 THEN 'Banca Web' ELSE 'Corresponsal No Bancario' END AS canal_apertura
FROM base
""")

# COMMAND ----------

# MAGIC %md ## tarjetas y transacciones_tarjeta

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE TABLE tarjetas AS
WITH base AS (
  SELECT id AS id_tarjeta,
         1 + cast(abs(hash(id, '{s}', 'cli')) % {n} AS INT) AS id_cliente,
         {h('id','marca')} AS r_marca, {h('id','tipo')} AS r_tipo, {h('id','cupo')} AS r_cupo, {h('id','uso')} AS r_uso
  FROM range(1, cast({n} * 0.6 AS INT) + 1)
)
SELECT
  id_tarjeta, id_cliente,
  CASE WHEN r_marca < 450 THEN 'Visa' WHEN r_marca < 800 THEN 'Mastercard' WHEN r_marca < 920 THEN 'Diners Club'
       ELSE 'American Express' END AS marca,
  CASE WHEN r_tipo < 600 THEN 'Crédito' ELSE 'Débito' END AS tipo_tarjeta,
  CASE WHEN r_tipo < 600 THEN round(500 + r_cupo * 14.5, 2) END AS cupo,
  CASE WHEN r_tipo < 600 THEN round((500 + r_cupo * 14.5) * r_uso / 1000.0, 2) END AS saldo_utilizado,
  date_add(DATE'2016-01-01', cast(abs(hash(id_tarjeta, '{s}', 'fe')) % 3800 AS INT)) AS fecha_emision
FROM base
""")

num_tarjetas = int(n * 0.6)
spark.sql(f"""
CREATE OR REPLACE TABLE transacciones_tarjeta AS
WITH base AS (
  SELECT id AS id_transaccion,
         1 + cast(abs(hash(id, '{s}', 'tj')) % {num_tarjetas} AS INT) AS id_tarjeta,
         {h('id','cat')} AS r_cat, {h('id','monto')} AS r_monto, {h('id','canal')} AS r_canal,
         {h('id','pais')} AS r_pais, {h('id','fraude')} AS r_fraude
  FROM range(1, {n} * 10 + 1)
), t AS (
  SELECT b.*, tj.id_cliente, tj.tipo_tarjeta,
    CASE WHEN r_cat < 200 THEN 'Supermercados' WHEN r_cat < 330 THEN 'Restaurantes' WHEN r_cat < 450 THEN 'Combustible'
         WHEN r_cat < 540 THEN 'Farmacias' WHEN r_cat < 610 THEN 'Viajes' WHEN r_cat < 700 THEN 'Tecnología'
         WHEN r_cat < 770 THEN 'Educación' WHEN r_cat < 870 THEN 'Entretenimiento' ELSE 'Servicios Básicos' END AS categoria_comercio,
    CASE WHEN tj.tipo_tarjeta = 'Débito' AND r_canal < 250 THEN 'ATM'
         WHEN r_canal < 650 THEN 'POS' ELSE 'E-commerce' END AS canal,
    CASE WHEN r_pais < 920 THEN 'Ecuador' WHEN r_pais < 945 THEN 'Estados Unidos' WHEN r_pais < 965 THEN 'Colombia'
         WHEN r_pais < 980 THEN 'Perú' WHEN r_pais < 990 THEN 'Panamá' ELSE 'España' END AS pais
  FROM base b JOIN tarjetas tj USING (id_tarjeta)
)
SELECT
  id_transaccion, id_tarjeta, id_cliente,
  timestamp_seconds(unix_timestamp(TIMESTAMP'2026-01-01 00:00:00')
                    + abs(hash(id_transaccion, '{s}', 'ts')) % (334 * 86400)) AS fecha_transaccion,
  round(CASE categoria_comercio WHEN 'Viajes' THEN 150 + r_monto * 1.8 WHEN 'Tecnología' THEN 60 + r_monto * 1.2
                                WHEN 'Educación' THEN 80 + r_monto * 0.9 WHEN 'Supermercados' THEN 15 + r_monto * 0.25
                                ELSE 5 + r_monto * 0.15 END, 2) AS monto,
  categoria_comercio, canal, pais,
  CASE WHEN (pais <> 'Ecuador' AND canal = 'E-commerce' AND r_fraude < 60)
         OR (canal = 'E-commerce' AND r_fraude < 8)
         OR r_fraude < 2 THEN true ELSE false END AS es_fraude
FROM t
""")

# COMMAND ----------

for t in ["clientes", "creditos", "cuentas", "tarjetas", "transacciones_tarjeta"]:
    print(t, spark.table(t).count())

# COMMAND ----------

# MAGIC %md
# MAGIC ## Capa de gobierno (solo Aurum)
# MAGIC
# MAGIC Lo que diferencia al catálogo central de Aurum de las tablas aisladas de desarrollo:
# MAGIC comentarios de negocio, etiquetas, máscara sobre la cédula y permisos de lectura para el negocio.

# COMMAND ----------

if gobernado:
    comentarios = {
        "clientes": ("Maestro de clientes del banco (fuente: Aurum).", {
            "identificacion": "Cédula/RUC del cliente. Dato personal: solo visible completo para el grupo autorizado de PII.",
            "segmento": "Segmento comercial: Personas, Pymes, Corporativo, Banca Privada.",
            "provincia": "Provincia de residencia del cliente en Ecuador.",
            "ingreso_mensual": "Ingreso mensual declarado en USD.",
            "score_riesgo": "Puntaje interno de riesgo (300-850). Mayor es mejor."}),
        "creditos": ("Cartera de créditos (fuente: Aurum).", {
            "saldo_capital": "Saldo de capital pendiente en USD.",
            "dias_mora": "Días de atraso del crédito.",
            "estado": "Vigente (<=30 días de mora), Vencido (31-180), Castigado (>180), Cancelado.",
            "calificacion": "Calificación de riesgo A1..E según días de mora."}),
        "cuentas": ("Cuentas de captación: ahorros, corriente y depósitos a plazo (fuente: Aurum).", {
            "saldo": "Saldo de la cuenta en USD.",
            "canal_apertura": "Canal por el que se abrió la cuenta."}),
        "tarjetas": ("Tarjetas de crédito y débito emitidas (fuente: Aurum).", {
            "cupo": "Cupo aprobado (solo tarjetas de crédito), USD.",
            "saldo_utilizado": "Saldo utilizado del cupo (solo crédito), USD."}),
        "transacciones_tarjeta": ("Transacciones con tarjeta de 2026 (fuente: Aurum).", {
            "monto": "Monto de la transacción en USD.",
            "es_fraude": "true si la transacción fue confirmada como fraude."}),
    }
    for tabla, (desc, cols) in comentarios.items():
        spark.sql(f"COMMENT ON TABLE {tabla} IS '{desc}'")
        for c, d in cols.items():
            spark.sql(f"ALTER TABLE {tabla} ALTER COLUMN {c} COMMENT '{d}'")
        try:
            spark.sql(f"ALTER TABLE {tabla} SET TAGS ('origen' = 'aurum', 'dominio' = 'banca')")
        except Exception as e:  # algunas cuentas restringen etiquetas con políticas
            print(f"Etiquetas omitidas en {tabla}: {e}")

    # Grupo del workspace autorizado a ver PII. Se crea vacío: ni los administradores ven la cédula
    # hasta que alguien los agrega explícitamente (así se demuestra la máscara en vivo).
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    if not list(w.groups.list(filter=f'displayName eq "{grupo_pii}"')):
        w.groups.create(display_name=grupo_pii)
        print(f"Grupo {grupo_pii} creado (vacío).")

    spark.sql(f"""
      CREATE OR REPLACE FUNCTION mascara_identificacion(valor STRING)
      RETURNS STRING
      COMMENT 'Cédula completa solo para miembros de {grupo_pii}; al resto, los últimos 3 dígitos.'
      RETURN CASE WHEN is_member('{grupo_pii}') THEN valor
                  ELSE concat('*******', right(valor, 3)) END
    """)
    spark.sql("ALTER TABLE clientes ALTER COLUMN identificacion SET MASK mascara_identificacion")

    spark.sql(f"GRANT USE CATALOG ON CATALOG `{catalogo}` TO `{grupo}`")
    spark.sql(f"GRANT USE SCHEMA, SELECT, EXECUTE ON SCHEMA `{catalogo}`.`{esquema}` TO `{grupo}`")
    print("Capa de gobierno aplicada.")
else:
    print("Ambiente de desarrollo: sin capa de gobierno (tablas aisladas).")
