# Base `operaciones`: hallazgos del análisis

> **Versión solo documentación.** Esta copia no incluye los registros de la base de datos (los 6 JSON exportados de MongoDB, `jsons/operaciones.duckdb` ni `resultados/alertas_registro.parquet`). No se proveen por temas de almacenamiento y practicidad: suman unos 3 GB, y `traffic.json` (2,9 GB) supera el límite de GitHub incluso con Git LFS. Todas las cifras, tablas y gráficos de este documento se obtuvieron con los datos completos. Para reproducir el análisis, consulta [`../jsons/README.md`](../jsons/README.md).

**Datos:** 13 eventos · 516 sectores/AP · 26 000 asientos · 25 000 usuarios (25 032 entradas en `seat_history`) · 150 acreditaciones por partido · **7 200 000** registros de `traffic` (10 eventos × 120 min × ~6 000 conexiones).
**Origen:** colecciones exportadas de la VM; el proceso, con capturas, está en [PROCESO_VM.md](PROCESO_VM.md). **Base:** `jsons/operaciones.duckdb` (366 MB, se carga en unos 27 s; no incluida en esta versión). **Detalle y gráficos:** [`scripts/operaciones_analisis.ipynb`](../scripts/operaciones_analisis.ipynb) / [operaciones_analisis.html](operaciones_analisis.html), con los 12 gráficos en `artefactos/graficos/` (del [`01`](artefactos/graficos/01_trafico_por_minuto.png) al [`12`](artefactos/graficos/12_reto_abonados_y_senuelos.png)). **Exportes** en `resultados/`: [`reto_abonados.csv`](resultados/reto_abonados.csv), [`reto_clave.txt`](resultados/reto_clave.txt), [`reto_senuelos.csv`](resultados/reto_senuelos.csv), [`entidades_sospechosas.csv`](resultados/entidades_sospechosas.csv), [`alertas.csv`](resultados/alertas.csv).

## Respuesta del reto (Fase 6)
**Clave: `bf45694eb384f185b694`** (SHA-256 `bf45694eb384f185b694d1e4637d3c864fe92c2bd6af2d8a025f5160f8d41a5a`).
Son **24 abonados**, calculados con [`scripts/03_resolver_reto.py`](../scripts/03_resolver_reto.py) sobre la base local. La lista y la cadena exacta están en [`resultados/reto_abonados.csv`](resultados/reto_abonados.csv) y [`resultados/reto_clave.txt`](resultados/reto_clave.txt).

Reglas aplicadas: los 6 últimos partidos `FIRST_TEAM_HOME` + `FINISHED` en `RECINTO_01` (del 24-10 al 28-11); minutos con `start_at <= minute < end_at`; AP de un sector habilitado de `RECINTO_01`; subida ≥ 60 000 000 bytes y ≥ 4 × bajada; ≥ 10 minutos por partido; abonado `SUBSCRIBER` y `ACTIVE`; sin acreditación `VALID` para ese partido (`REVOKED` no autoriza); ≥ 3 partidos.

**Señuelos.** Si se quita una regla a la vez, entran estos usuarios que no deberían estar:

| Regla quitada | Usuarios extra | Cohorte que filtra |
|---|---:|---|
| Partidos objetivo | 4 | Sólo emiten en eventos descartados (17-10, cancelado, RECINTO_02, concierto) |
| AP válido | 4 | Usan los 4 AP fuera del catálogo |
| Subida ≥ 60 MB | 4 | Suben 59 999 999 bytes, 1 byte por debajo |
| Subida ≥ 4 × bajada | 4 | 65 MB de subida y 20 MB de bajada (3,25×) |
| ≥ 10 minutos | 8 | 4 con 9 minutos exactos y los 4 del desfase a las 22:00 |
| SUBSCRIBER | 4 | Personal (`STAFF`) |
| ACTIVE | 4 | Abonados `INACTIVE` |
| Sin acreditación VALID | 16 | 12 acreditados en los 6 partidos y 4 que quedan con 2 partidos no autorizados |
| ≥ 3 partidos | 8 | Sólo 2 partidos no autorizados |
| Ventana horaria | 0 | Los del minuto 22:00 ya caen por la regla de 10 minutos |

Identificar al abonado por el `user_ref` del tráfico o por su asiento `OCCUPIED` en `seat_history` da exactamente el mismo conjunto.

## Calidad de datos (Fase 2)
| Control | Resultado |
|---|---|
| Formato | JSONL con Extended JSON (`$oid`, `$date`). Se normalizó a VARCHAR / TIMESTAMP (UTC) / BIGINT. |
| Nulos | Sólo `user_ref`: **288 nulos**. Ningún otro campo nulo ni vacío. |
| Duplicados | 0 `record_ref` y 0 `_id` duplicados. Los catálogos tampoco tienen duplicados. |
| Rangos | `duration_seconds` = 60 siempre. Subida de 10 KB a **65 MB**, bajada de 1 MB a **20 MB**, `minute` del 17-10 al 28-11-2026. |
| Huérfanos | `user_ref`: 0. `seat_ref`: **288 registros / 4 asientos inexistentes**. `ap_ref`: **288 registros / 4 AP fuera del catálogo**. `event_ref`: 0. |
| Coherencia asiento ↔ AP | Sólo el 0,2 % del tráfico usa el AP del sector del asiento, y cada asiento pasa por unos 516 AP. Es *roaming* total o el mapeo `sectors.ap_ref` no es físico. |
| `seat_history` vs. `accreditations` | `seat_history` (usuario → asiento) se desanida de `users`. `accreditations` (usuario → partido, `VALID`/`REVOKED`) viene de la colección de MongoDB: 133 `VALID`, 17 `REVOKED`, 70 usuarios, sin duplicados ni huérfanos. |

## Irregularidades detectadas (Fase 5)
Casi todas estas anomalías son los señuelos del reto (ver la tabla anterior). Los 24 culpables están dentro del hallazgo 5.

| # | Hallazgo | Magnitud | Por qué es sospechoso |
|---|---|---|---|
| 1 | **Tráfico en evento CANCELADO** (10-11-2026) | 720 000 registros, 1,09 TB de subida | Volumen idéntico al de un partido real. O el tráfico es inventado o el estado del evento está mal. |
| 2 | **Evento de RECINTO_02** (22-11-2026) servido al 100 % por AP de RECINTO_01 | 720 000 registros | RECINTO_02 no tiene ningún sector ni AP. |
| 3 | **4 dispositivos sin `user_ref`**, en asientos que no existen | 288 registros: 65 MB de subida y 10 MB de bajada por minuto, minutos 0–11 de 6 eventos, **un AP distinto cada minuto** | Identidad ausente, asiento falso, AP itinerante y subida masiva. Es el patrón más claro de exfiltración. |
| 4 | **4 AP no catalogados** (posibles *rogue AP*) | 288 registros de 4 usuarios reales. Cargan unos 75 MB por conexión, frente a 8 MB en un AP normal. | Puntos de acceso que no figuran en el inventario y que sólo transportan subidas de 65 MB. |
| 5 | **Subida extrema (umbral 4,5 MB/min) con subida > 3× bajada** | 4 784 registros, **76 usuarios + 4 dispositivos**, unos 310 GB | Lo normal es entre 0 y 3 MB/min con una relación de 3 como máximo. Estos registros suben 59–65 MB/min, unas 20 veces la mediana, en bloques de 9 a 15 minutos al inicio de 6 eventos. |
| 6 | **Bajada extrema** (20 MB/min) | 4 usuarios, 288 registros | Combinan 20 MB de bajada con 65 MB de subida. |
| 7 | **Actividad fuera de ventana** | 40 registros en el minuto 22:00 (`end_at`) | Siempre son los mismos 4 usuarios, que además **no tienen registro a las 21:58**. Es un desfase de reloj o timestamps manipulados, y también suben 65 MB. |
| 8 | **Sesiones con huecos idénticos** | 4 usuarios se conectan exactamente a las 20:12 en 6 eventos | Un patrón repetido y determinista no parece comportamiento humano. |
| 9 | **Usuarios INACTIVE con tráfico** | 128 usuarios (124 abonados y 4 de staff), 153 600 registros, unos 1,25 TB | Cuentas dadas de baja que siguen conectándose. 4 de ellos también hacen subidas extremas. |
| 10 | **Historial de asientos (`seat_history`) incoherente** | 4 registradas con fecha retroactiva, 16 usuarios con `seq` fuera de orden frente a `effective_at` | Cambios de asiento con fecha de efecto anterior a su registro. |
| 11 | **Picos y caídas en la serie** | Picos de subida (+50 %) en los minutos 0–24, caída a 4 conexiones en el minuto 22:00 y 4 conexiones faltantes en el 21:58 | Los picos coinciden con el inicio, pero la bajada no sube: son las inyecciones de los puntos 3–6. **Ningún AP cayó** dentro de la ventana. |

**Controles en cero (correctos):** duraciones negativas o mayores de 60 s, bytes negativos, bytes con duración 0, usuarios inexistentes, asientos FREE o VACATED con tráfico, asiento no asignado en `seat_history`, el mismo usuario en más de un AP o asiento en el mismo minuto, y un asiento compartido entre varios usuarios.

## Ranking de entidades
[`resultados/entidades_sospechosas.csv`](resultados/entidades_sospechosas.csv) (tabla `entidades_sospechosas`) lista **208 entidades**. Por número de reglas que cumplen, de más a menos sospechosas:
- **4 reglas:** los 4 dispositivos `NULO:*` y los 4 usuarios del desfase a las 22:00 (`b01b1284…`, `d044bf12…`, `27810e60…`, `5e297232…`).
- **3 reglas:** 4 usuarios INACTIVE con subida extrema (`5ee84510…`, `76c51bcb…`, `19b04762…`, `8622d5c5…`), 4 usuarios de *rogue AP* (`6592daff…`, `47bd5db7…`, `a51e2026…`, `d42b6244…`) y 4 usuarios con bajada extrema (`73261415…`, `6ec6b9fe…`, `29d56e5d…`, `70781eb4…`).
- **2 reglas:** 60 usuarios con subida extrema y relación anómala.
- **1 regla:** 124 usuarios INACTIVE y 4 sesiones con llegada tardía.

## Cómo reproducir
El notebook [`scripts/operaciones_analisis.ipynb`](../scripts/operaciones_analisis.ipynb) se edita directamente: tiene 12 gráficos en matplotlib que se guardan en `documentacion/artefactos/graficos/`. [`scripts/02_construir_notebook.py`](../scripts/02_construir_notebook.py) es la versión anterior (Plotly); ahora genera un archivo aparte, `operaciones_analisis_v1_plotly.ipynb`, y no reemplaza el actual.

Primero hay que copiar los datos en `jsons/` (ver [`../jsons/README.md`](../jsons/README.md)). Luego, desde la carpeta `reto 2, solo documentacion`:

```powershell
jsons\.venv\Scripts\python scripts\01_cargar_operaciones.py      # JSON -> jsons\operaciones.duckdb
jsons\.venv\Scripts\jupyter nbconvert --to notebook --execute --inplace scripts\operaciones_analisis.ipynb
jsons\.venv\Scripts\jupyter nbconvert --to html scripts\operaciones_analisis.ipynb --output-dir documentacion
jsons\.venv\Scripts\python scripts\03_resolver_reto.py         # respuesta del reto y clave
```
