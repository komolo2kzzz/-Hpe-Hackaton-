"""Genera el notebook `operaciones_analisis.ipynb` (Fases 2-5) sobre la base DuckDB `operaciones.duckdb`.

Uso:
    .venv/Scripts/python 02_construir_notebook.py
    .venv/Scripts/jupyter nbconvert --to notebook --execute --inplace operaciones_analisis.ipynb
    .venv/Scripts/jupyter nbconvert --to html operaciones_analisis.ipynb
"""
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent
cells = []


def md(s):
    cells.append(nbf.v4.new_markdown_cell(s.strip("\n")))


def code(s):
    cells.append(nbf.v4.new_code_cell(s.strip("\n")))


# =====================================================================================
md(r"""
# Base analítica **operaciones** — análisis de tráfico de red en recintos

Fuente: colecciones MongoDB exportadas a JSONL (Extended JSON) en esta carpeta
(`events`, `sectors`, `seats`, `users`, `accreditations`, `traffic`). La carga se hace con `01_cargar_operaciones.py`
en el archivo local **`operaciones.duckdb`**; este notebook sólo consulta esa base (las 7.2 M filas de
`traffic` nunca se traen completas a memoria: todo se agrega en DuckDB y sólo los resúmenes llegan a pandas/Plotly).

> Dos conceptos distintos:
> - **`seat_history`**: historial de asignaciones usuario → asiento, embebido en `users.seat_history` y desanidado
>   (vigencia, `seq`, estado).
> - **`accreditations`**: autorizaciones de emisión por partido (`user_ref`, `event_ref`, `VALID`/`REVOKED`),
>   colección exportada de MongoDB. Se usa en la Fase 6 para responder al reto.
""")

md("## Fase 1 · Entorno y conexión")
code(r"""
import duckdb, pandas as pd, numpy as np
import plotly.express as px, plotly.graph_objects as go, plotly.io as pio
from pathlib import Path

pd.set_option("display.max_columns", 40); pd.set_option("display.width", 220)
pd.set_option("display.float_format", lambda x: f"{x:,.2f}")

# Paleta categórica validada (orden fijo, nunca cíclico) + plantilla sobria
CAT = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
SEQ = ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
CRIT, OK_, GRAY = "#d42a2b", "#008a17", "#9c9c9c"
pio.templates["ops"] = go.layout.Template(layout=dict(
    font=dict(family="Segoe UI, Arial", size=12, color="#191919"), colorway=CAT,
    plot_bgcolor="white", paper_bgcolor="white", hovermode="closest",
    xaxis=dict(gridcolor="#eeeeee", linecolor="#cccccc", zeroline=False),
    yaxis=dict(gridcolor="#eeeeee", linecolor="#cccccc", zeroline=False),
    margin=dict(l=60, r=30, t=60, b=50)))
pio.templates.default = "simple_white+ops"
pio.renderers.default = "notebook_connected"

DB = Path("../jsons/operaciones.duckdb")
con = duckdb.connect(str(DB))
q = lambda sql: con.sql(sql).df()
run = lambda sql: con.execute(sql).fetchall()   # consume siempre el resultado
run("SET memory_limit='3GB'"); run("SET threads=8")
print("DuckDB", duckdb.__version__, "| tablas:", [t[0] for t in run("SHOW TABLES")])
""")

# =====================================================================================
md("""
## Fase 2 · Inspección y calidad de datos
### 2.1 Esquema real y tipos normalizados
En el JSON original: `_id` → `{"$oid"}`, fechas → `{"$date": "ISO-8601Z"}`, enteros → número plano
(el cargador también acepta `{"$numberLong"}`/`{"$numberInt"}`). Todo se normalizó a `VARCHAR`/`TIMESTAMP`(UTC)/`BIGINT`.
""")
code(r"""
for t in ["events", "sectors", "seats", "users", "seat_history", "accreditations", "traffic"]:
    n = run(f"SELECT count(*) FROM {t}")[0][0]
    cols = q(f"DESCRIBE {t}")[["column_name", "column_type"]]
    print(f"\n■ {t}  ({n:,} filas)\n   " + " | ".join(f"{a}:{b}" for a, b in cols.values))
""")
code(r"""
q("SELECT * FROM events ORDER BY start_at")
""")

md("### 2.2 Integridad básica de `traffic`: nulos, vacíos, duplicados y rangos")
code(r"""
nulos = q('''
SELECT count(*) AS filas,
  count(*)-count(record_ref) AS record_ref_nulo, count(*)-count(user_ref) AS user_ref_nulo,
  count(*)-count(seat_ref) AS seat_ref_nulo, count(*)-count(ap_ref) AS ap_ref_nulo,
  count(*)-count(event_ref) AS event_ref_nulo, count(*)-count(minute) AS minute_nulo,
  count(*)-count(duration_seconds) AS duration_nulo, count(*)-count(upload_bytes) AS upload_nulo,
  count(*)-count(download_bytes) AS download_nulo,
  count(*) FILTER (WHERE trim(coalesce(user_ref,'x'))='' OR trim(coalesce(seat_ref,'x'))='' OR trim(coalesce(ap_ref,'x'))='') AS refs_vacias,
  count(*) - count(DISTINCT record_ref) AS record_ref_duplicado,
  count(*) - count(DISTINCT oid) AS oid_duplicado,
  count(*) FILTER (WHERE second(minute)<>0) AS minute_no_alineado
FROM traffic''')
nulos.T.rename(columns={0: "valor"})
""")
code(r"""
rangos = q('''
SELECT 'minute' AS campo, min(minute)::VARCHAR AS minimo, max(minute)::VARCHAR AS maximo, NULL AS p50, NULL AS p99 FROM traffic
UNION ALL SELECT 'duration_seconds', min(duration_seconds)::VARCHAR, max(duration_seconds)::VARCHAR,
       median(duration_seconds)::VARCHAR, quantile_cont(duration_seconds,.99)::VARCHAR FROM traffic
UNION ALL SELECT 'upload_bytes', min(upload_bytes)::VARCHAR, max(upload_bytes)::VARCHAR,
       median(upload_bytes)::BIGINT::VARCHAR, quantile_cont(upload_bytes,.99)::BIGINT::VARCHAR FROM traffic
UNION ALL SELECT 'download_bytes', min(download_bytes)::VARCHAR, max(download_bytes)::VARCHAR,
       median(download_bytes)::BIGINT::VARCHAR, quantile_cont(download_bytes,.99)::BIGINT::VARCHAR FROM traffic''')
rangos
""")
code(r"""
# Integridad de catálogos
q('''
SELECT
 (SELECT count(*)-count(DISTINCT event_ref) FROM events)  AS events_dup,
 (SELECT count(*)-count(DISTINCT sector_ref) FROM sectors) AS sectors_dup,
 (SELECT count(*)-count(DISTINCT ap_ref) FROM sectors)     AS ap_dup_en_sectores,
 (SELECT count(*)-count(DISTINCT seat_ref) FROM seats)     AS seats_dup,
 (SELECT count(*) FROM (SELECT sector_ref, seat_row, seat_number FROM seats GROUP BY ALL HAVING count(*)>1)) AS posicion_asiento_dup,
 (SELECT count(*)-count(DISTINCT user_ref) FROM users)     AS users_dup,
 (SELECT count(*) FROM seats s WHERE NOT EXISTS (SELECT 1 FROM sectors x WHERE x.sector_ref=s.sector_ref)) AS asiento_sin_sector,
 (SELECT count(*) FROM seat_history WHERE seat_ref IS NULL) AS historial_sin_asiento,
 (SELECT count(*) FROM (SELECT seat_ref FROM seat_history WHERE status='ACTIVE' GROUP BY 1 HAVING count(DISTINCT user_ref)>1)) AS asiento_asignado_a_varios,
 (SELECT count(*)-count(DISTINCT (user_ref, event_ref)) FROM accreditations) AS acreditacion_dup,
 (SELECT count(*) FROM accreditations a WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.user_ref=a.user_ref)) AS acreditacion_usuario_huerfano,
 (SELECT count(*) FROM accreditations a WHERE NOT EXISTS (SELECT 1 FROM events e WHERE e.event_ref=a.event_ref)) AS acreditacion_evento_huerfano
''').T.rename(columns={0: "valor"})
""")
code(r"""
display(q("SELECT kind, status, count(*) usuarios FROM users GROUP BY ALL ORDER BY 3 DESC"))
display(q("SELECT status, count(*) asientos FROM seats GROUP BY 1 ORDER BY 2 DESC"))
display(q("SELECT venue_id, level, count(*) sectores, count(DISTINCT zone_type) zonas FROM sectors GROUP BY ALL ORDER BY 1,2"))
""")

md("### 2.3 Integridad referencial (referencias huérfanas en `traffic`)")
code(r"""
huerfanos = q('''
SELECT 'user_ref → users' AS relacion,
       count(*) FILTER (WHERE t.user_ref IS NULL) AS nulos,
       count(*) FILTER (WHERE t.user_ref IS NOT NULL AND u.user_ref IS NULL) AS huerfanos,
       count(DISTINCT t.user_ref) FILTER (WHERE t.user_ref IS NOT NULL AND u.user_ref IS NULL) AS refs_distintas
FROM traffic t LEFT JOIN users u USING(user_ref)
UNION ALL
SELECT 'seat_ref → seats', count(*) FILTER (WHERE t.seat_ref IS NULL),
       count(*) FILTER (WHERE t.seat_ref IS NOT NULL AND s.seat_ref IS NULL),
       count(DISTINCT t.seat_ref) FILTER (WHERE s.seat_ref IS NULL)
FROM traffic t LEFT JOIN seats s USING(seat_ref)
UNION ALL
SELECT 'ap_ref → sectors.ap_ref', count(*) FILTER (WHERE t.ap_ref IS NULL),
       count(*) FILTER (WHERE x.ap_ref IS NULL), count(DISTINCT t.ap_ref) FILTER (WHERE x.ap_ref IS NULL)
FROM traffic t LEFT JOIN sectors x USING(ap_ref)
UNION ALL
SELECT 'event_ref → events', count(*) FILTER (WHERE t.event_ref IS NULL),
       count(*) FILTER (WHERE e.event_ref IS NULL), count(DISTINCT t.event_ref) FILTER (WHERE e.event_ref IS NULL)
FROM traffic t LEFT JOIN events e USING(event_ref)''')
huerfanos
""")
code(r"""
# Detalle de los huérfanos
display(q('''SELECT seat_ref, count(*) registros, count(DISTINCT ap_ref) aps_distintos, count(DISTINCT event_ref) eventos,
             count(user_ref) con_usuario, min(minute) primero, max(minute) ultimo
             FROM traffic t WHERE NOT EXISTS (SELECT 1 FROM seats s WHERE s.seat_ref=t.seat_ref) GROUP BY 1'''))
display(q('''SELECT ap_ref, count(*) registros, count(DISTINCT user_ref) usuarios, any_value(user_ref) usuario_ej, count(DISTINCT event_ref) eventos
             FROM traffic t WHERE NOT EXISTS (SELECT 1 FROM sectors s WHERE s.ap_ref=t.ap_ref) GROUP BY 1'''))
""")
code(r"""
# Coherencia asiento ↔ AP: ¿el AP que reporta el registro es el AP del sector donde está el asiento?
q('''
SELECT (xs.ap_ref = t.ap_ref) AS ap_coincide_con_sector_del_asiento, count(*) registros,
       round(100*count(*)/sum(count(*)) OVER (),2) AS pct
FROM traffic t JOIN seats s USING(seat_ref) JOIN sectors xs ON xs.sector_ref=s.sector_ref GROUP BY 1''')
""")
md("""
> **Observación estructural:** sólo ≈0.2 % de los registros usa el AP del sector del asiento; cada asiento aparece en ~516 AP
distintos a lo largo de la temporada. O bien `ap_ref` refleja *roaming* real entre AP de todo el estadio, o el mapeo
`sectors.ap_ref` no representa la cobertura física. Por eso los análisis "por sector" se hacen de dos formas:
**sector de red** (vía `traffic.ap_ref → sectors`) y **sector asignado** (vía `seat → sector`).
""")

# =====================================================================================
md("""
## Fase 3 · Cruce de tablas y vistas agregadas
```
events (event_ref) ─────────────┐
users (user_ref) ── seat_history (user_ref, seat_ref, vigencia)
       └──────────── accreditations (user_ref, event_ref, VALID/REVOKED) ── events
                                │            │
seats (seat_ref, sector_ref) ── sectors (sector_ref, ap_ref, level, zone_type, venue_id)
                                │            │
traffic: record_ref · event_ref · user_ref · seat_ref · ap_ref · minute · duration · upload · download
```
Se materializan tablas `agg_*` dentro de `operaciones.duckdb` para graficar sin tocar las filas crudas.
""")
code(r"""
run('''
CREATE OR REPLACE TABLE agg_minuto AS
SELECT t.event_ref, e.kind, e.status, e.venue_id, strftime(e.start_at,'%Y-%m-%d') || CASE WHEN e.kind='CONCERT' THEN ' concierto' ELSE ' partido' END AS evento,
       t.minute, datediff('minute', e.start_at, t.minute) AS min_evento,
       count(*) AS conexiones, count(DISTINCT t.user_ref) AS usuarios, count(DISTINCT t.ap_ref) AS aps,
       sum(t.upload_bytes) AS up_bytes, sum(t.download_bytes) AS down_bytes
FROM traffic t JOIN events e USING(event_ref) GROUP BY ALL;

CREATE OR REPLACE TABLE agg_evento AS
SELECT e.event_ref, strftime(e.start_at,'%Y-%m-%d') || CASE WHEN e.kind='CONCERT' THEN ' concierto' ELSE ' partido' END AS evento, e.kind, e.status, e.venue_id,
       e.start_at, e.end_at, count(t.record_ref) AS registros, count(DISTINCT t.user_ref) AS usuarios,
       count(DISTINCT t.seat_ref) AS asientos, count(DISTINCT t.ap_ref) AS aps,
       coalesce(sum(t.upload_bytes),0) AS up_bytes, coalesce(sum(t.download_bytes),0) AS down_bytes
FROM events e LEFT JOIN traffic t USING(event_ref) GROUP BY ALL;

CREATE OR REPLACE TABLE agg_ap AS
SELECT t.ap_ref, x.code AS sector_code, x.level, x.zone_type, x.venue_id,
       count(*) AS conexiones, count(DISTINCT t.user_ref) AS usuarios,
       sum(t.upload_bytes) AS up_bytes, sum(t.download_bytes) AS down_bytes
FROM traffic t LEFT JOIN sectors x USING(ap_ref) GROUP BY ALL;

CREATE OR REPLACE TABLE agg_usuario AS
SELECT t.user_ref, u.kind, u.status, count(*) AS conexiones, count(DISTINCT t.event_ref) AS eventos,
       count(DISTINCT t.seat_ref) AS asientos, count(DISTINCT t.ap_ref) AS aps,
       sum(t.upload_bytes) AS up_bytes, sum(t.download_bytes) AS down_bytes,
       max(t.upload_bytes) AS max_up_min, max(t.download_bytes) AS max_down_min
FROM traffic t LEFT JOIN users u USING(user_ref) GROUP BY ALL;

CREATE OR REPLACE TABLE agg_asiento AS
SELECT t.seat_ref, s.status AS seat_status, xs.code AS sector_code, xs.level, count(*) AS conexiones,
       count(DISTINCT t.user_ref) AS usuarios, sum(t.upload_bytes) AS up_bytes, sum(t.download_bytes) AS down_bytes
FROM traffic t LEFT JOIN seats s USING(seat_ref) LEFT JOIN sectors xs ON xs.sector_ref = s.sector_ref GROUP BY ALL;

CREATE OR REPLACE TABLE agg_nivel_bloque AS   -- sector de red (nivel) × bloque de 10 min del evento
SELECT coalesce(x.level::VARCHAR, 'AP no catalogado') AS nivel, (datediff('minute', e.start_at, t.minute)//10)*10 AS bloque_min,
       count(*) AS conexiones, sum(t.upload_bytes + t.download_bytes) AS bytes
FROM traffic t JOIN events e USING(event_ref) LEFT JOIN sectors x USING(ap_ref) GROUP BY ALL;
''')
for t in ["agg_minuto", "agg_evento", "agg_ap", "agg_usuario", "agg_asiento", "agg_nivel_bloque"]:
    print(t, run(f"SELECT count(*) FROM {t}")[0][0])
""")
code(r"""
ev = q("SELECT * FROM agg_evento ORDER BY start_at")
ev.assign(up_GB=ev.up_bytes/1e9, down_GB=ev.down_bytes/1e9).drop(columns=["up_bytes", "down_bytes", "event_ref"])
""")

# =====================================================================================
md("## Fase 4 · Visualización exploratoria\n### 4.1 Línea de tiempo por minuto (pequeños múltiplos, uno por evento con tráfico)")
code(r"""
am = q("SELECT * FROM agg_minuto ORDER BY minute")
am["subida_GB"] = am.up_bytes/1e9; am["bajada_GB"] = am.down_bytes/1e9
long = am.melt(id_vars=["evento", "min_evento", "minute", "status"], value_vars=["bajada_GB", "subida_GB"],
               var_name="sentido", value_name="GB")
fig = px.line(long, x="min_evento", y="GB", color="sentido", facet_col="evento", facet_col_wrap=5,
              color_discrete_sequence=CAT, height=560,
              labels={"min_evento": "minuto desde el inicio", "GB": "GB / minuto"},
              title="Tráfico por minuto en cada evento — subida vs. bajada (GB)")
fig.update_traces(line_width=2)
fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1], font_size=11))
fig.show()
""")
code(r"""
fig = px.line(am, x="min_evento", y="conexiones", facet_col="evento", facet_col_wrap=5, height=520,
              color_discrete_sequence=[CAT[0]], labels={"min_evento": "minuto desde el inicio"},
              title="Conexiones (registros) por minuto en cada evento")
fig.update_traces(line_width=2)
fig.for_each_annotation(lambda a: a.update(text=a.text.split("=")[-1], font_size=11))
fig.show()
""")
code(r"""
# Vista por hora
ah = q('''SELECT evento, date_trunc('hour', minute) AS hora, sum(conexiones) conexiones,
          sum(up_bytes)/1e9 subida_GB, sum(down_bytes)/1e9 bajada_GB FROM agg_minuto GROUP BY ALL ORDER BY hora''')
ah
""")

md("### 4.2 Distribuciones e histogramas (bins calculados en DuckDB)")
code(r"""
pct = q('''
SELECT 'duration_seconds' AS metrica, quantile_cont(duration_seconds,[0.01,0.25,0.5,0.75,0.95,0.99,0.999]) AS p, max(duration_seconds) mx FROM traffic
UNION ALL SELECT 'upload_bytes', quantile_cont(upload_bytes,[0.01,0.25,0.5,0.75,0.95,0.99,0.999]), max(upload_bytes) FROM traffic
UNION ALL SELECT 'download_bytes', quantile_cont(download_bytes,[0.01,0.25,0.5,0.75,0.95,0.99,0.999]), max(download_bytes) FROM traffic''')
pct = pd.DataFrame([dict(metrica=r.metrica, **{k: v for k, v in zip(["p1","p25","p50","p75","p95","p99","p99.9"], r.p)}, max=r.mx)
                    for r in pct.itertuples()])
pct
""")
code(r"""
def hist(col, width):
    return q(f"SELECT ({col}//{width})*{width}/1e6 AS MB, count(*) AS registros FROM traffic GROUP BY 1 ORDER BY 1")

from plotly.subplots import make_subplots
hu, hd = hist("upload_bytes", 250_000), hist("download_bytes", 500_000)
fig = make_subplots(rows=1, cols=2, subplot_titles=("upload_bytes por registro (bins 0.25 MB)", "download_bytes por registro (bins 0.5 MB)"))
fig.add_bar(x=hu.MB, y=hu.registros, marker_color=CAT[1], name="subida", row=1, col=1)
fig.add_bar(x=hd.MB, y=hd.registros, marker_color=CAT[0], name="bajada", row=1, col=2)
fig.update_yaxes(type="log", title="registros (escala log)")
fig.update_xaxes(title="MB por minuto")
fig.update_layout(title="Distribución de bytes por registro — la cola aislada a la derecha es anómala", showlegend=False, height=420, bargap=0.05)
fig.show()
dur = q("SELECT duration_seconds, count(*) registros FROM traffic GROUP BY 1 ORDER BY 1")
print("duration_seconds:", dur.to_dict("records"))
""")
md("""
**Comportamiento típico:** subida uniforme ≈10 KB–3 MB/min (mediana ≈1.5 MB), bajada ≈1–12 MB/min (mediana ≈6.5 MB),
`duration_seconds` = 60 en el 100 % de los registros. Aparecen **grupos aislados** muy lejos de la cola: subida de 59–65 MB/min
y bajada de 20 MB/min (≈20× la mediana de subida).
""")

md("### 4.3 Comparativa por evento, sector y AP")
code(r"""
evp = ev[ev.registros > 0].copy()
evp["GB_total"] = (evp.up_bytes + evp.down_bytes)/1e9
evp["etiqueta"] = evp.evento + " [" + evp.status + ", " + evp.venue_id + "]"
fig = px.bar(evp, x="GB_total", y="etiqueta", orientation="h", color="status",
             color_discrete_map={"FINISHED": CAT[0], "CANCELLED": CRIT}, text=evp.GB_total.round(0),
             labels={"GB_total": "GB totales", "etiqueta": ""}, title="Volumen total por evento (rojo = evento CANCELADO con tráfico)")
fig.update_traces(textposition="outside"); fig.update_layout(height=420, yaxis=dict(autorange="reversed"))
fig.show()
""")
code(r"""
nb = q("SELECT nivel, bloque_min, sum(bytes)/1e9 GB FROM agg_nivel_bloque GROUP BY ALL")
hm = nb.pivot(index="nivel", columns="bloque_min", values="GB").fillna(0)
fig = px.imshow(hm, color_continuous_scale=SEQ, aspect="auto", text_auto=".0f",
                labels=dict(x="bloque de 10 min desde el inicio", y="nivel del sector (vía AP)", color="GB"),
                title="Mapa de calor: carga por nivel de sector (vía AP) × bloque de 10 min (todos los eventos)")
fig.update_layout(height=420); fig.show()
""")
code(r"""
emb = q('''SELECT evento, (min_evento//10)*10 bloque, sum(up_bytes)/1e9 subida_GB FROM agg_minuto GROUP BY ALL''')
hm2 = emb.pivot(index="evento", columns="bloque", values="subida_GB").fillna(0)
fig = px.imshow(hm2, color_continuous_scale=SEQ, aspect="auto", text_auto=".0f",
                labels=dict(x="bloque de 10 min", y="", color="GB subida"),
                title="Mapa de calor: SUBIDA por evento × bloque de 10 min — los primeros bloques concentran subidas anómalas")
fig.update_layout(height=460); fig.show()
""")
code(r"""
zon = q('''SELECT coalesce(zone_type,'AP no catalogado') zona, count(*) aps, sum(conexiones) conexiones,
           sum(up_bytes+down_bytes)/1e9 GB, sum(up_bytes+down_bytes)/sum(conexiones)/1e6 MB_por_conexion
           FROM agg_ap GROUP BY 1 ORDER BY GB DESC''')
fig = px.bar(zon, x="zona", y="MB_por_conexion", text=zon.MB_por_conexion.round(1), color_discrete_sequence=[CAT[0]],
             title="MB medios por conexión-minuto según tipo de zona del AP (AP no catalogados ≈ 9× más)")
fig.update_traces(textposition="outside"); fig.show()
zon
""")

md("### 4.4 Rankings Top 20")
code(r"""
def top_bar(df, ycol, xcol, title, color):
    d = df.copy(); d["etq"] = d[ycol].fillna("(nulo)").str[:8] + "…"
    fig = px.bar(d, x=xcol, y="etq", orientation="h", color_discrete_sequence=[color], title=title,
                 hover_data=[ycol] + [c for c in d.columns if c not in (ycol, "etq", xcol)][:4], labels={"etq": ""})
    fig.update_layout(height=560, yaxis=dict(autorange="reversed")); fig.show()

tu = q("SELECT user_ref, kind, status, conexiones, eventos, up_bytes/1e9 up_GB, down_bytes/1e9 down_GB, (up_bytes+down_bytes)/1e9 total_GB FROM agg_usuario ORDER BY total_GB DESC LIMIT 20")
top_bar(tu, "user_ref", "total_GB", "Top 20 usuarios por consumo total (GB)", CAT[0])
tup = q("SELECT user_ref, kind, status, conexiones, up_bytes/1e9 up_GB, down_bytes/1e9 down_GB FROM agg_usuario ORDER BY up_GB DESC LIMIT 20")
top_bar(tup, "user_ref", "up_GB", "Top 20 usuarios por SUBIDA (GB) — la primera fila es user_ref NULO", CAT[1])
tu
""")
code(r"""
ts = q("SELECT seat_ref, seat_status, sector_code, usuarios, conexiones, (up_bytes+down_bytes)/1e9 total_GB, up_bytes/1e9 up_GB FROM agg_asiento ORDER BY up_GB DESC LIMIT 20")
top_bar(ts, "seat_ref", "up_GB", "Top 20 asientos por subida (GB) — seat_status vacío = asiento inexistente", CAT[2])
ta = q("SELECT ap_ref, sector_code, zone_type, conexiones, usuarios, (up_bytes+down_bytes)/1e9 total_GB FROM agg_ap ORDER BY total_GB DESC LIMIT 20")
top_bar(ta, "ap_ref", "total_GB", "Top 20 AP por consumo total (GB)", CAT[6])
tas = q("SELECT ap_ref, sector_code, zone_type, conexiones, usuarios, (up_bytes+down_bytes)/1e9 total_GB FROM agg_ap ORDER BY conexiones DESC LIMIT 20")
top_bar(tas, "ap_ref", "conexiones", "Top 20 AP por número de sesiones (conexiones-minuto)", CAT[6])
display(ts); display(ta)
""")
md("> En AP el reparto es muy plano (≈13.8k–14.1k conexiones cada uno): no hay AP saturados; lo anómalo son los AP **fuera del catálogo** (ver Fase 5).")

# =====================================================================================
md("""
## Fase 5 · Detección de irregularidades
Se construye la tabla **`alertas_registro`** (un registro de `traffic` por fila con banderas booleanas, sólo si dispara al menos una)
y la tabla **`alertas`** (resumen por regla / entidad). Umbrales:
* *extremo de bytes*: valor > **1.5 × p99.9** de la columna (la cola natural termina en el p99.9; este margen sólo deja pasar valores separados de ella).
* *ratio subida/bajada*: `upload > 3 × download` (el máximo natural es 3 MB / 1 MB = 3.0).
""")
code(r"""
thr = run("SELECT 1.5*quantile_cont(upload_bytes,.999), 1.5*quantile_cont(download_bytes,.999) FROM traffic")[0]
UP_T, DN_T = map(int, thr)
print(f"Umbral subida extrema: {UP_T/1e6:.2f} MB/min | Umbral bajada extrema: {DN_T/1e6:.2f} MB/min")

run(f'''
CREATE OR REPLACE TABLE alertas_registro AS
WITH acc AS (
  SELECT *, lead(effective_at) OVER (PARTITION BY user_ref ORDER BY effective_at) AS vigente_hasta
  FROM seat_history WHERE status='ACTIVE'),
base AS (
  SELECT t.*, e.start_at, e.end_at, e.status AS ev_status, e.venue_id AS ev_venue,
    t.duration_seconds IS NULL OR t.duration_seconds < 0 OR t.duration_seconds > 60  AS f_duracion_imposible,
    t.upload_bytes < 0 OR t.download_bytes < 0                                         AS f_bytes_negativos,
    t.duration_seconds = 0 AND (t.upload_bytes + t.download_bytes) > 0                 AS f_bytes_sin_duracion,
    t.minute < e.start_at OR t.minute >= e.end_at                                      AS f_fuera_de_ventana,
    t.user_ref IS NULL                                                                 AS f_usuario_nulo,
    t.user_ref IS NOT NULL AND u.user_ref IS NULL                                      AS f_usuario_inexistente,
    u.status = 'INACTIVE'                                                              AS f_usuario_inactivo,
    s.seat_ref IS NULL                                                                 AS f_asiento_inexistente,
    s.status IS NOT NULL AND s.status <> 'OCCUPIED'                                    AS f_asiento_no_ocupado,
    x.ap_ref IS NULL                                                                   AS f_ap_no_catalogado,
    t.user_ref IS NOT NULL AND NOT EXISTS (SELECT 1 FROM seat_history a WHERE a.user_ref=t.user_ref AND a.seat_ref=t.seat_ref)
                                                                                       AS f_asiento_no_asignado,
    t.user_ref IS NOT NULL AND EXISTS (SELECT 1 FROM acc WHERE acc.user_ref=t.user_ref AND acc.seat_ref=t.seat_ref)
      AND NOT EXISTS (SELECT 1 FROM acc WHERE acc.user_ref=t.user_ref AND acc.seat_ref=t.seat_ref
                      AND t.minute >= acc.effective_at AND (acc.vigente_hasta IS NULL OR t.minute < acc.vigente_hasta))
                                                                                       AS f_asignacion_no_vigente,
    t.upload_bytes > {UP_T}                                                            AS f_subida_extrema,
    t.download_bytes > {DN_T}                                                          AS f_bajada_extrema,
    t.upload_bytes > 3 * t.download_bytes                                              AS f_ratio_subida_bajada
  FROM traffic t JOIN events e USING(event_ref)
  LEFT JOIN users u USING(user_ref) LEFT JOIN seats s USING(seat_ref) LEFT JOIN sectors x USING(ap_ref))
SELECT * EXCLUDE (start_at, end_at) FROM base
WHERE f_duracion_imposible OR f_bytes_negativos OR f_bytes_sin_duracion OR f_fuera_de_ventana OR f_usuario_nulo
   OR f_usuario_inexistente OR f_usuario_inactivo OR f_asiento_inexistente OR f_asiento_no_ocupado OR f_ap_no_catalogado
   OR f_asiento_no_asignado OR f_asignacion_no_vigente OR f_subida_extrema OR f_bajada_extrema OR f_ratio_subida_bajada
''')
flags = [c for c in q("DESCRIBE alertas_registro").column_name if c.startswith("f_")]
resumen = q("SELECT " + ", ".join(f"sum({f}::INT) AS {f}" for f in flags) + " FROM alertas_registro").T
resumen.columns = ["registros"]
resumen["usuarios"] = [run(f"SELECT count(DISTINCT coalesce(user_ref,'∅'||seat_ref)) FROM alertas_registro WHERE {f}")[0][0] for f in flags]
resumen.sort_values("registros", ascending=False)
""")

md("### 5.1 Valores físicamente imposibles o incoherentes")
code(r"""
q('''SELECT count(*) FILTER (WHERE duration_seconds < 0)  AS duracion_negativa,
            count(*) FILTER (WHERE duration_seconds > 60) AS duracion_mayor_60,
            count(*) FILTER (WHERE duration_seconds = 0)  AS duracion_cero,
            count(*) FILTER (WHERE duration_seconds = 0 AND upload_bytes+download_bytes > 0) AS bytes_con_duracion_cero,
            count(*) FILTER (WHERE upload_bytes < 0 OR download_bytes < 0) AS bytes_negativos,
            max((upload_bytes+download_bytes)*8/duration_seconds/1e6) AS max_Mbps_registro
     FROM traffic''')
""")
md("""
✔ No hay duraciones negativas/>60 s, ni bytes negativos, ni transferencias con duración 0 (`duration_seconds` es siempre 60).
El máximo (75 MB en 60 s ≈ 10 Mbps) es físicamente posible, pero **estadísticamente imposible** para este público (ver 5.3).
""")

md("### 5.2 Actividad fuera de ventana y eventos que no deberían tener tráfico")
code(r"""
display(q('''SELECT e.evento, e.status, e.venue_id, e.start_at, e.end_at, e.registros,
   (SELECT count(*) FROM traffic t WHERE t.event_ref=e.event_ref AND (t.minute < e.start_at OR t.minute >= e.end_at)) AS fuera_de_ventana,
   (SELECT count(*) FROM traffic t JOIN sectors x USING(ap_ref) WHERE t.event_ref=e.event_ref AND x.venue_id <> e.venue_id) AS ap_de_otro_recinto
   FROM agg_evento e ORDER BY start_at'''))
display(q('''SELECT a.minute, a.user_ref, u.status, a.seat_ref, a.ap_ref, a.upload_bytes/1e6 up_MB, a.download_bytes/1e6 down_MB
             FROM alertas_registro a LEFT JOIN users u USING(user_ref) WHERE f_fuera_de_ventana ORDER BY minute LIMIT 12'''))
""")
md("""
Hallazgos:
* **Evento CANCELADO (2026‑11‑10) con 720 000 registros** — mismo volumen que un partido real: tráfico que no debió existir (o el estado del evento es incorrecto).
* **Evento en `RECINTO_02` (2026‑11‑22) servido al 100 % por AP de `RECINTO_01`** — no existe ningún sector/AP catalogado para RECINTO_02.
* **40 registros en el minuto 22:00** (`end_at`, exclusivo): 4 usuarios por evento siguen subiendo 65 MB después del cierre; esos mismos usuarios **no tienen registro a las 21:58** (desplazamiento de un minuto ⇒ reloj/timestamp manipulado).
* Los 3 eventos `SCHEDULED` de 2027 no tienen tráfico (correcto).
""")
code(r"""
# Huecos / sesiones incompletas por usuario-evento (minutos esperados = 120)
gaps = q('''
WITH ue AS (SELECT user_ref, event_ref, count(*) FILTER (WHERE t.minute < e.end_at) AS minutos_en_ventana,
                   min(minute) primero, max(minute) ultimo
            FROM traffic t JOIN events e USING(event_ref) WHERE user_ref IS NOT NULL GROUP BY ALL)
SELECT minutos_en_ventana, count(*) usuario_evento, count(DISTINCT user_ref) usuarios,
       min(primero::TIME) primer_min, max(ultimo::TIME) ultimo_min
FROM ue GROUP BY 1 ORDER BY 1''')
gaps
""")
md("> 4 usuarios llegan exactamente a las 20:12 en 6 eventos (108 min) y 4 usuarios pierden el minuto 21:58 pero aparecen a las 22:00 — patrones repetidos idénticos, no aleatorios.")

md("### 5.3 Consumo atípico por usuario y por asiento (p99, IQR y Z‑score)")
code(r"""
uz = q('''
WITH u AS (SELECT * FROM agg_usuario WHERE user_ref IS NOT NULL),
st AS (SELECT median(up_bytes) med_up, quantile_cont(up_bytes,.25) q1u, quantile_cont(up_bytes,.75) q3u, avg(up_bytes) mu_up, stddev(up_bytes) sd_up,
              median(down_bytes) med_dn, quantile_cont(down_bytes,.25) q1d, quantile_cont(down_bytes,.75) q3d, avg(down_bytes) mu_dn, stddev(down_bytes) sd_dn,
              quantile_cont(up_bytes,.99) p99u, quantile_cont(down_bytes,.99) p99d FROM u)
SELECT u.user_ref, u.kind, u.status, u.eventos, u.conexiones, u.up_bytes/1e9 up_GB, u.down_bytes/1e9 down_GB,
       (u.up_bytes - mu_up)/sd_up AS z_up, (u.down_bytes - mu_dn)/sd_dn AS z_down,
       u.up_bytes > q3u + 3*(q3u-q1u) AS iqr_up, u.down_bytes > q3d + 3*(q3d-q1d) AS iqr_down,
       u.up_bytes > p99u AS p99_up, u.down_bytes > p99d AS p99_down, u.max_up_min/1e6 max_up_MB_min, u.max_down_min/1e6 max_down_MB_min
FROM u, st''')
print("usuarios con z_up>3:", (uz.z_up > 3).sum(), "| IQR subida:", uz.iqr_up.sum(), "| p99 subida:", uz.p99_up.sum(),
      "| z_down>3:", (uz.z_down > 3).sum(), "| IQR bajada:", uz.iqr_down.sum())
uz["grupo"] = np.where(uz.iqr_up | (uz.z_up > 3), "atípico (IQR/Z subida)", "normal")
fig = px.scatter(uz, x="down_GB", y="up_GB", color="grupo", color_discrete_map={"normal": GRAY, "atípico (IQR/Z subida)": CRIT},
                 hover_data=["user_ref", "kind", "status", "z_up", "max_up_MB_min"], opacity=0.7,
                 title="Subida vs. bajada acumulada por usuario (toda la temporada)")
fig.update_traces(marker_size=8); fig.show()
uz.sort_values("z_up", ascending=False).head(25)
""")
code(r"""
# Mismo análisis por asiento, normalizado por conexión (MB por minuto conectado)
q('''
WITH a AS (SELECT *, up_bytes/conexiones AS up_por_min FROM agg_asiento),
st AS (SELECT avg(up_por_min) mu, stddev(up_por_min) sd, quantile_cont(up_por_min,.25) q1, quantile_cont(up_por_min,.75) q3 FROM a)
SELECT seat_ref, seat_status, sector_code, usuarios, conexiones, up_por_min/1e6 AS up_MB_por_min,
       round((up_por_min-mu)/sd,1) AS z, up_por_min > q3 + 3*(q3-q1) AS iqr
FROM a, st WHERE (up_por_min-mu)/sd > 3 OR up_por_min > q3 + 3*(q3-q1) ORDER BY z DESC''')
""")

md("### 5.4 Relación subida vs. bajada inusual (posible exfiltración)")
code(r"""
rat = q('''SELECT CASE WHEN download_bytes=0 THEN 99 ELSE least(round(upload_bytes/download_bytes,1), 10) END AS ratio, count(*) registros
           FROM traffic GROUP BY 1 ORDER BY 1''')
fig = px.bar(rat, x="ratio", y="registros", log_y=True, color=np.where(rat.ratio > 3, "ratio > 3 (sospechoso)", "normal"),
             color_discrete_map={"normal": CAT[0], "ratio > 3 (sospechoso)": CRIT},
             labels={"ratio": "upload / download por registro (tope 10)", "color": ""},
             title="Ratio subida/bajada por registro — el comportamiento normal nunca pasa de 3")
fig.show()
q('''SELECT coalesce(user_ref,'(NULO)') user_ref, count(*) registros, count(DISTINCT event_ref) eventos,
            round(avg(upload_bytes)/1e6,1) up_MB_medio, round(avg(download_bytes)/1e6,1) down_MB_medio,
            round(avg(upload_bytes/download_bytes),2) ratio_medio, sum(upload_bytes)/1e9 up_GB
     FROM alertas_registro WHERE f_ratio_subida_bajada GROUP BY 1 ORDER BY up_GB DESC''')
""")

md("### 5.5 Usuarios/accesos sin asiento asignado, inactivos y sesiones simultáneas")
code(r"""
q('''
SELECT 'usuario nulo (dispositivo sin identidad)'      AS control, count(*) registros, count(DISTINCT seat_ref) entidades FROM traffic WHERE user_ref IS NULL
UNION ALL SELECT 'usuario no existe en users', count(*), count(DISTINCT user_ref) FROM traffic t WHERE user_ref IS NOT NULL AND NOT EXISTS (SELECT 1 FROM users u WHERE u.user_ref=t.user_ref)
UNION ALL SELECT 'usuario INACTIVE con tráfico', count(*), count(DISTINCT user_ref) FROM alertas_registro WHERE f_usuario_inactivo
UNION ALL SELECT 'asiento no asignado al usuario (seat_history)', count(*), count(DISTINCT user_ref) FROM alertas_registro WHERE f_asiento_no_asignado
UNION ALL SELECT 'asiento usado fuera de la vigencia de su asignación', count(*), count(DISTINCT user_ref) FROM alertas_registro WHERE f_asignacion_no_vigente
UNION ALL SELECT 'asiento FREE/VACATED con tráfico', count(*), count(DISTINCT seat_ref) FROM alertas_registro WHERE f_asiento_no_ocupado
UNION ALL SELECT 'mismo usuario en >1 AP en el mismo minuto', count(*), count(DISTINCT user_ref) FROM (SELECT user_ref, minute FROM traffic WHERE user_ref IS NOT NULL GROUP BY ALL HAVING count(DISTINCT ap_ref)>1)
UNION ALL SELECT 'mismo usuario en >1 asiento en el mismo minuto', count(*), count(DISTINCT user_ref) FROM (SELECT user_ref, minute FROM traffic WHERE user_ref IS NOT NULL GROUP BY ALL HAVING count(DISTINCT seat_ref)>1)
UNION ALL SELECT 'mismo usuario en >1 asiento en el mismo evento', count(*), count(DISTINCT user_ref) FROM (SELECT user_ref, event_ref FROM traffic WHERE user_ref IS NOT NULL GROUP BY ALL HAVING count(DISTINCT seat_ref)>1)
UNION ALL SELECT 'mismo asiento con >1 usuario en el mismo evento', count(*), count(DISTINCT seat_ref) FROM (SELECT seat_ref, event_ref FROM traffic GROUP BY ALL HAVING count(DISTINCT coalesce(user_ref,'∅'))>1)
''')
""")
code(r"""
# Usuarios inactivos con tráfico y STAFF
display(q('''SELECT u.kind, count(DISTINCT t.user_ref) usuarios, count(*) registros, sum(upload_bytes+download_bytes)/1e9 GB
             FROM traffic t JOIN users u USING(user_ref) WHERE u.status='INACTIVE' GROUP BY 1'''))
# Historial de asientos con cambios: detalle de vigencia
display(q('''WITH a AS (SELECT *, lead(effective_at) OVER (PARTITION BY user_ref ORDER BY effective_at) hasta FROM seat_history WHERE status='ACTIVE')
SELECT a.user_ref, a.seq, a.seat_ref, a.effective_at, a.recorded_at, a.hasta,
       count(t.record_ref) registros, min(t.minute) primer_uso, max(t.minute) ultimo_uso,
       count(t.record_ref) FILTER (WHERE t.minute < a.effective_at OR (a.hasta IS NOT NULL AND t.minute >= a.hasta)) AS uso_fuera_vigencia
FROM a LEFT JOIN traffic t ON t.user_ref=a.user_ref AND t.seat_ref=a.seat_ref
WHERE a.user_ref IN (SELECT user_ref FROM users WHERE n_seat_history>1) GROUP BY ALL ORDER BY a.user_ref, a.effective_at'''))
""")
code(r"""
# Anomalías del propio historial de asientos (seat_history)
q('''SELECT count(*) FILTER (WHERE recorded_at > effective_at) AS registradas_retroactivamente,
            count(*) FILTER (WHERE recorded_at < effective_at) AS registradas_por_adelantado,
            count(*) FILTER (WHERE status='CANCELLED') AS canceladas,
            (SELECT count(*) FROM (SELECT user_ref FROM seat_history GROUP BY 1
                HAVING list(seq ORDER BY effective_at) <> list(seq ORDER BY seq))) AS usuarios_seq_desordenada
     FROM seat_history''')
""")

md("### 5.6 Picos súbitos y caídas en la serie temporal")
code(r"""
anom = q('''
WITH s AS (SELECT *, median(conexiones) OVER w AS med_c, median(up_bytes) OVER w AS med_up,
                  1.4826*mad(up_bytes) OVER w AS mad_up, median(down_bytes) OVER w AS med_dn, 1.4826*mad(down_bytes) OVER w AS mad_dn
           FROM agg_minuto WINDOW w AS (PARTITION BY event_ref))
SELECT evento, minute, min_evento, conexiones, up_bytes/1e9 up_GB, down_bytes/1e9 down_GB,
       round((up_bytes-med_up)/mad_up,1) AS zr_up, round((down_bytes-med_dn)/mad_dn,1) AS zr_down,
       CASE WHEN conexiones < 0.5*med_c THEN 'caída de conexiones'
            WHEN conexiones < med_c THEN 'conexiones faltantes'
            WHEN (up_bytes-med_up)/mad_up > 3.5 THEN 'pico de subida'
            WHEN (down_bytes-med_dn)/mad_dn > 3.5 THEN 'pico de bajada' END AS tipo
FROM s''')
marc = anom[anom.tipo.notna()]
display(marc.groupby(["tipo", "min_evento"]).size().rename("eventos").reset_index())
print("Picos de subida dentro de los primeros 15 min del evento:", (marc[marc.tipo=="pico de subida"].min_evento < 15).mean()*100, "%")
""")
code(r"""
fig = go.Figure()
full = anom.sort_values("minute")
# separar eventos con un hueco (None) para no unir con líneas los días sin evento
xs, ys = [], []
for _, g in full.groupby("evento", sort=False):
    xs += list(g.minute) + [None]; ys += list(g.up_GB) + [None]
fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color=CAT[1], width=2), name="subida GB/min", connectgaps=False)
for tipo, col, sym in [("pico de subida", CRIT, "triangle-up"), ("caída de conexiones", "#191919", "x"),
                       ("conexiones faltantes", CAT[6], "circle-open")]:
    d = marc[marc.tipo == tipo]
    fig.add_scatter(x=d.minute, y=d.up_GB, mode="markers", name=tipo, marker=dict(color=col, size=10, symbol=sym))
fig.update_layout(title="Serie de SUBIDA por minuto (todos los eventos) con anomalías marcadas", xaxis_title="", yaxis_title="GB / minuto",
                  height=460, xaxis=dict(rangeslider=dict(visible=True), type="date"))
fig.show()
""")
md("""
* **Picos de subida**: se concentran en los minutos 0–24 de cada evento (inyección de 65 MB/min de decenas de usuarios a la vez).
  Coinciden con el inicio, pero su magnitud (+50 % de subida total del estadio) no la explica la apertura de puertas: la bajada no sube.
* **Caídas**: el minuto 22:00 de cada evento (4 conexiones vs. 6 000) y el 21:58 (faltan 4 conexiones). No hay ningún AP caído
  (todos los AP tienen tráfico en todos los minutos dentro de ventana).
""")

md("### 5.7 Consolidación: tabla `alertas` y ranking de entidades sospechosas")
code(r"""
run('''
CREATE OR REPLACE TABLE alertas AS
WITH r AS (
  SELECT coalesce(user_ref, 'NULO:' || seat_ref) AS entidad, user_ref, seat_ref, ap_ref, event_ref, minute, upload_bytes, download_bytes,
         unnest([
           CASE WHEN f_usuario_nulo THEN 'Dispositivo sin user_ref' END,
           CASE WHEN f_asiento_inexistente THEN 'Asiento inexistente en catálogo' END,
           CASE WHEN f_ap_no_catalogado THEN 'AP no catalogado (rogue AP)' END,
           CASE WHEN f_fuera_de_ventana THEN 'Tráfico fuera de la ventana del evento' END,
           CASE WHEN f_usuario_inactivo THEN 'Usuario INACTIVE con tráfico' END,
           CASE WHEN f_asignacion_no_vigente THEN 'Asiento usado fuera de vigencia de asignación' END,
           CASE WHEN f_asiento_no_asignado THEN 'Asiento no asignado al usuario' END,
           CASE WHEN f_subida_extrema THEN 'Subida extrema (>1.5×p99.9)' END,
           CASE WHEN f_bajada_extrema THEN 'Bajada extrema (>1.5×p99.9)' END,
           CASE WHEN f_ratio_subida_bajada THEN 'Subida > 3× bajada' END]) AS regla
  FROM alertas_registro)
SELECT regla, entidad, any_value(user_ref) user_ref, count(*) registros, count(DISTINCT event_ref) eventos,
       min(minute) primero, max(minute) ultimo, sum(upload_bytes)/1e9 up_GB, sum(download_bytes)/1e9 down_GB
FROM r WHERE regla IS NOT NULL GROUP BY ALL
UNION ALL
SELECT 'Sesión con minutos faltantes en ventana (llegada tardía / desfase)', user_ref, user_ref, sum(120 - n), count(*),
       min(primero), max(ultimo), NULL, NULL
FROM (SELECT t.user_ref, t.event_ref, count(*) FILTER (WHERE t.minute < e.end_at) n, min(t.minute) primero, max(t.minute) ultimo
      FROM traffic t JOIN events e USING(event_ref) WHERE t.user_ref IS NOT NULL GROUP BY ALL) WHERE n < 120 GROUP BY user_ref
UNION ALL
SELECT 'Tráfico en evento CANCELLED', event_ref, NULL, registros, 1, start_at, end_at, up_bytes/1e9, down_bytes/1e9
FROM agg_evento WHERE status='CANCELLED' AND registros>0
UNION ALL
SELECT 'Evento de otro recinto servido por AP de RECINTO_01', event_ref, NULL, registros, 1, start_at, end_at, up_bytes/1e9, down_bytes/1e9
FROM agg_evento e WHERE registros>0 AND venue_id NOT IN (SELECT DISTINCT venue_id FROM sectors)
''')
reglas = q("SELECT regla, count(*) entidades, sum(registros) registros, round(sum(up_GB),1) up_GB FROM alertas GROUP BY 1 ORDER BY registros DESC")
fig = px.bar(reglas, x="registros", y="regla", orientation="h", text="entidades", color_discrete_sequence=[CRIT], log_x=True,
             title="Registros marcados por regla (etiqueta = nº de entidades)")
fig.update_layout(height=480, yaxis=dict(autorange="reversed"), yaxis_title=""); fig.show()
reglas
""")
code(r"""
ranking = q('''
SELECT a.entidad, u.kind, u.status, count(DISTINCT a.regla) AS n_reglas, string_agg(DISTINCT a.regla, ' | ') AS reglas,
       max(a.registros) AS max_registros_marcados, round(max(a.up_GB),2) up_GB_marcado
FROM alertas a LEFT JOIN users u ON u.user_ref = a.user_ref
WHERE a.regla NOT IN ('Tráfico en evento CANCELLED','Evento de otro recinto servido por AP de RECINTO_01')
GROUP BY ALL ORDER BY n_reglas DESC, up_GB_marcado DESC''')
run("CREATE OR REPLACE TABLE entidades_sospechosas AS SELECT * FROM ranking")
print(f"{len(ranking)} entidades sospechosas (usuarios o dispositivos sin usuario)")
ranking.head(40)
""")
code(r"""
# Exportar resultados
Path("../documentacion/resultados").mkdir(parents=True, exist_ok=True)
ranking.to_csv("../documentacion/resultados/entidades_sospechosas.csv", index=False)
q("SELECT * FROM alertas ORDER BY regla, registros DESC").to_csv("../documentacion/resultados/alertas.csv", index=False)
run("COPY (SELECT * FROM alertas_registro) TO '../documentacion/resultados/alertas_registro.parquet' (FORMAT parquet)")
print("Exportado: resultados/entidades_sospechosas.csv, resultados/alertas.csv, resultados/alertas_registro.parquet")
""")

# =====================================================================================
md("""
## Fase 6 · Respuesta del reto: abonados que emitieron sin autorización
Criterios del enunciado, aplicados en `03_resolver_reto.py` (esta sección reutiliza su función `resolver`):

| Regla | Condición |
|---|---|
| Partidos | los 6 últimos `FIRST_TEAM_HOME` + `FINISHED` en `RECINTO_01` |
| Ventana | `start_at <= minute < end_at` |
| AP válido | `ap_ref` de un sector habilitado de `RECINTO_01` |
| Subida | ≥ 60 000 000 bytes en el minuto y ≥ 4 × bajada |
| Duración | ≥ 10 minutos sospechosos en el partido |
| Usuario | `SUBSCRIBER` y `ACTIVE` |
| Autorización | sin acreditación `VALID` para ese partido (`REVOKED` no autoriza) |
| Reincidencia | ≥ 3 partidos no autorizados |

Clave = 20 primeros caracteres hex del SHA-256 de los `user_ref` ordenados y unidos con `|`.
""")
code(r"""
import runpy
resolver = runpy.run_path("03_resolver_reto.py")["resolver"]
abonados, sha256, clave, senuelos, comprob = resolver(con)
display(comprob["partidos_objetivo"])
print(f"Abonados sospechosos: {len(abonados)}  |  vínculo por asiento OCCUPIED coincide: {comprob['vinculo_por_asiento_igual']}")
print(f"SHA-256: {sha256}\nCLAVE:   {clave}")
abonados
""")
code(r"""
fig = px.bar(abonados.sort_values(["partidos", "user_ref"]), x="partidos", y="nombre", orientation="h",
             color_discrete_sequence=[CAT[0]],
             hover_data=["user_ref", "min_minutos", "acred_revocadas"],
             title="Partidos con emisión no autorizada por abonado (umbral = 3)")
fig.add_vline(x=3, line_dash="dot", line_color="#888")
fig.update_layout(height=620, yaxis_title=None, xaxis_title="partidos no autorizados")
fig.show()
""")
md("""
### 6.1 Señuelos: qué filtra cada regla
Se desactiva una regla cada vez y se cuentan los usuarios que entrarían en la lista. Cada regla elimina su propia
cohorte de falsos positivos, así que el resultado no depende de un solo umbral.
""")
code(r"""
fig = px.bar(senuelos, x="usuarios_extra", y="regla_desactivada", orientation="h", text="usuarios_extra",
             color_discrete_sequence=[CAT[1]], title="Usuarios extra que entrarían si se quitara cada regla")
fig.update_layout(height=420, yaxis_title=None, xaxis_title="usuarios extra", yaxis={"categoryorder": "total ascending"})
fig.show()
senuelos
""")
code(r"""
# Persistir y exportar
run("CREATE OR REPLACE TABLE reto_abonados AS SELECT * FROM abonados")
run("CREATE OR REPLACE TABLE reto_senuelos AS SELECT * FROM senuelos")
abonados.to_csv("../documentacion/resultados/reto_abonados.csv", index=False)
senuelos.to_csv("../documentacion/resultados/reto_senuelos.csv", index=False)
print("Exportado: resultados/reto_abonados.csv, resultados/reto_senuelos.csv")
""")
md("""
## Conclusiones
Respuesta del reto: **24 abonados**, clave **`bf45694eb384f185b694`** (tabla `reto_abonados`).
Ver la tabla `entidades_sospechosas` y el resumen de hallazgos en `HALLAZGOS.md`. Todas las tablas (`agg_*`, `alertas_registro`,
`alertas`, `entidades_sospechosas`, `reto_abonados`, `reto_senuelos`) quedan persistidas en `operaciones.duckdb` para consultas posteriores.
""")
code("con.close()")

nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"name": "python3", "display_name": "Python 3 (.venv)", "language": "python"},
    "language_info": {"name": "python"}})
out = HERE / "operaciones_analisis_v1_plotly.ipynb"  # versión anterior; no pisa el notebook actual
nbf.write(nb, out)
print("notebook ->", out)
