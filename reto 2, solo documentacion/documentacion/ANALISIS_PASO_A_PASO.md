# Análisis de la base `operaciones`, paso a paso

> **Versión solo documentación.** Esta copia no incluye los registros de la base de datos (los 6 JSON exportados de MongoDB, `jsons/operaciones.duckdb` ni `resultados/alertas_registro.parquet`). No se proveen por temas de almacenamiento y practicidad: suman unos 3 GB, y `traffic.json` (2,9 GB) supera el límite de GitHub incluso con Git LFS. Todas las cifras, tablas y gráficos de este documento se obtuvieron con los datos completos. Para reproducir el análisis, consulta [`../jsons/README.md`](../jsons/README.md).

Este documento explica cómo se analizaron los datos de tráfico de red del recinto: desde la carga de los archivos JSON hasta la respuesta final del reto. Para cada paso se dice qué se hizo, por qué se hizo así, qué se encontró y cómo se interpreta.

Acompaña al notebook [`scripts/operaciones_analisis.ipynb`](../scripts/operaciones_analisis.ipynb), que tiene 12 gráficos guardados en `artefactos/graficos/` (del [`01`](artefactos/graficos/01_trafico_por_minuto.png) al [`12`](artefactos/graficos/12_reto_abonados_y_senuelos.png); su versión HTML es [operaciones_analisis.html](operaciones_analisis.html)). Todas las cifras de este documento salen de ese notebook o de consultas directas a `jsons/operaciones.duckdb`, que no se incluye en esta versión.

---

## Resumen

- **Respuesta del reto:** 24 abonados emitieron sin autorización. La clave es **`bf45694eb384f185b694`**, los 20 primeros caracteres del SHA-256 `bf45694eb384f185b694d1e4637d3c864fe92c2bd6af2d8a025f5160f8d41a5a`.
- **Cómo emiten los culpables:** suben exactamente 65 MB por minuto y bajan 10 MB, entre las 20:00 y las 20:24, durante 10 a 13 minutos por partido, en 3 a 6 de los 6 partidos analizados. No tienen una acreditación válida para esos partidos.
- **El resto de las alarmas son señuelos.** Los datos traen 76 usuarios con subidas anómalas. Los otros 52 están puestos a propósito para fallar exactamente una de las condiciones del reto. Cada condición deja fuera su propio grupo de señuelos.
- **Problemas de datos aparte del reto:** tráfico completo en un partido cancelado, un evento de otro recinto servido por los AP de este, 4 dispositivos sin usuario en asientos que no existen, 4 AP fuera del inventario, 128 cuentas dadas de baja con tráfico y un desfase de reloj en el minuto 22:00.

---

## 0. Origen de los datos: extracción desde la VM

Los archivos JSON se sacaron de la máquina virtual del reto. El proceso completo, con 30 capturas comentadas y su metadata, está en [PROCESO_VM.md](PROCESO_VM.md). En resumen:

1. **Acceso:** se entra como `pirrez`, sin permisos de administrador. Para trabajar desde Windows se creó una llave SSH, se levantó un servidor SSH con el propio usuario en el puerto 2222 y se agregó una regla de reenvío de puertos en VirtualBox.
2. **Reconocimiento:** se encontró la nota de entrega, que define el formato de la clave (sección 8.3), y las credenciales del usuario de solo lectura `lector`.
3. **Recuperación del servicio:** se rearmó `docker-compose.yml` con los 3 fragmentos válidos de 9, descartando los que tenían imagen, puerto o volumen inválidos, y se levantó MongoDB 8.0.
4. **Exportación:** `mongoexport` sacó las 6 colecciones a JSON, con `traffic` comprimido (760 MB), y se descargaron a Windows con un servidor HTTP en el puerto 8000.

**Comprobación de origen:** los 5 catálogos locales pesan exactamente lo mismo, byte a byte, que los exportados en la VM, y `traffic.json` tiene las 7 200 000 líneas exportadas. Lo analizado aquí son los datos de la VM, sin cambios. Esos archivos no se incluyen en esta versión.

## 1. Datos de partida

Los datos son colecciones de MongoDB exportadas a archivos JSON, con un documento por línea:

| Colección | Registros | Qué contiene |
|---|---:|---|
| `events` | 13 | Eventos: tipo (`kind`), estado (`status`), recinto (`venue_id`), hora de inicio y de fin |
| `sectors` | 516 | Sectores del recinto. Cada uno tiene un punto de acceso Wi-Fi (`ap_ref`), un nivel, un tipo de zona y un recinto |
| `seats` | 26 000 | Asientos físicos: sector, fila, número y estado (`OCCUPIED`, `FREE`, `VACATED`) |
| `users` | 25 000 | Usuarios: tipo (`SUBSCRIBER` o `STAFF`), estado (`ACTIVE` o `INACTIVE`) e historial de asientos (`seat_history`) |
| `accreditations` | 150 | Autorizaciones para emitir en un partido: usuario, evento y estado (`VALID` o `REVOKED`) |
| `traffic` | 7 200 000 | Un registro por usuario y por minuto: asiento, AP, evento, minuto, duración, bytes subidos y bytes bajados |

`traffic` ocupa unos 2,9 GB y es la tabla central. Las demás son catálogos que dan contexto a cada registro.

---

## 2. Fase 1: carga de los datos

### Qué se hizo
El script [`scripts/01_cargar_operaciones.py`](../scripts/01_cargar_operaciones.py) lee cada archivo y lo guarda en una base local de DuckDB, `jsons/operaciones.duckdb`. La carga completa tarda unos 30 segundos y la base ocupa 366 MB.

### Por qué así
- **DuckDB en lugar de pandas.** Cargar 7,2 millones de filas en pandas necesita varios GB de RAM, y el equipo tenía unos 1,8 GB libres. DuckDB lee el JSON por partes, guarda los datos por columnas y responde las consultas con agregados sin cargar todo en memoria. Se le puso un límite de 3 GB.
- **Normalizar el formato de MongoDB.** El JSON exportado guarda los identificadores como `{"$oid": "..."}`, las fechas como `{"$date": "2026-10-17T20:00:00Z"}` y a veces los enteros como `{"$numberLong": "..."}`. Tres funciones SQL (`mongo_oid`, `mongo_ts` y `mongo_int`) convierten esos valores a texto, fecha (UTC) y entero. Así se pueden comparar fechas y sumar bytes sin errores de tipo.
- **Leer primero cada campo como JSON genérico.** El script [`scripts/00_perfil_tipos.py`](../scripts/00_perfil_tipos.py) revisó qué tipo de dato trae cada campo en la práctica. Así ningún valor con un formato raro se pierde ni se convierte mal en silencio.

### Una decisión importante: dos tablas distintas
Los usuarios traen embebida una lista `seat_history`. Esa lista se separó en su propia tabla, **`seat_history`**, con una fila por cada vez que un usuario tuvo un asiento asignado.

Esto es distinto de **`accreditations`**, que dice si un usuario estaba autorizado a emitir en un partido concreto. Mezclar las dos cosas lleva a conclusiones equivocadas: una autorización para emitir no es lo mismo que tener un asiento.

---

## 3. Fase 2: calidad de los datos

Antes de buscar anomalías hay que saber si los datos son confiables. Un análisis sobre datos rotos detecta errores de carga en vez de comportamientos sospechosos.

### 3.1 Esquema y tipos
Todas las tablas quedaron con tipos correctos: identificadores como texto, horas como `TIMESTAMP` y bytes y duraciones como enteros.

Hay 13 eventos, todos de 20:00 a 22:00:

| Tipo de evento | Cantidad |
|---|---:|
| Partidos terminados en RECINTO_01 | 7 (del 17-10 al 28-11) |
| Partido cancelado (10-11) | 1 |
| Partido en RECINTO_02 (22-11) | 1 |
| Concierto (27-11) | 1 |
| Partidos programados para abril de 2027 | 3 |

### 3.2 Nulos, vacíos, duplicados y rangos de `traffic`

| Control | Resultado | Interpretación |
|---|---|---|
| Campos nulos | Solo `user_ref`, en **288** registros | Hay tráfico sin dueño. Se estudia más adelante |
| Referencias vacías (`''`) | 0 | Correcto |
| `record_ref` u `_id` repetidos | 0 | No hay registros duplicados |
| Minutos que no empiezan en el segundo 0 | 0 | Cada registro es un minuto exacto |
| `duration_seconds` | Siempre 60 | Cada registro mide un minuto completo |
| `upload_bytes` | De 10 000 a **65 000 000**. Mediana 1,51 MB; p99,9 3,00 MB | El rango normal es de 0 a 3 MB. Por encima de eso no hay nada hasta 60 MB |
| `download_bytes` | De 1 000 000 a **20 000 000**. Mediana 6,50 MB; p99,9 11,99 MB | El rango normal es de 1 a 12 MB. Por encima no hay nada hasta 20 MB |

Los rangos son lo primero que llama la atención. En datos reales la cola de una distribución baja de forma gradual. Aquí el 99,9 % de los registros cae en una franja uniforme y después hay un **hueco vacío** hasta unos pocos valores exactos (59 999 999, 65 000 000 y 20 000 000). Ese hueco indica que esos valores fueron insertados.

### 3.3 Catálogos
- No hay duplicados en eventos, sectores, AP, asientos ni usuarios. Tampoco hay dos asientos en la misma posición.
- **Usuarios:** 23 853 abonados activos, 518 abonados inactivos, 615 empleados activos y 14 empleados inactivos.
- **Asientos:** 25 000 ocupados, 976 libres y 24 desocupados.
- **Sectores:** los 516 sectores (y sus 516 AP) son de **RECINTO_01**. RECINTO_02 no tiene ninguno.
- **Acreditaciones:** 133 `VALID` (61 usuarios) y 17 `REVOKED` (17 usuarios), de 70 usuarios en total. No hay duplicados y todas apuntan a usuarios y eventos que existen.
- **`seat_history`:** 25 032 entradas. 8 son cambios cancelados sin asiento, 4 se registraron con fecha anterior a la real y 16 usuarios tienen la numeración (`seq`) fuera de orden.

### 3.4 Integridad referencial
Se comprobó que cada referencia de `traffic` exista en su catálogo:

| Relación | Registros con problema | Detalle |
|---|---:|---|
| `user_ref` → `users` | 288 nulos, 0 huérfanos | Los 288 nulos corresponden a 4 dispositivos |
| `seat_ref` → `seats` | 288 huérfanos | **4 asientos que no existen**, 72 registros cada uno, siempre sin usuario, en 6 eventos y entre las 20:00 y las 20:11. Cada asiento usa **72 AP distintos**, uno por minuto |
| `ap_ref` → `sectors` | 288 huérfanos | **4 AP que no están en el inventario**, 72 registros cada uno. Cada AP lo usa un solo usuario real |
| `event_ref` → `events` | 0 | Correcto |

### 3.5 Coherencia entre asiento y AP
Se esperaría que un espectador se conecte al AP de su propio sector. No ocurre: solo el **0,19 %** de los registros (13 942) pasa por ese AP, y cada asiento aparece en unos 516 AP distintos durante la temporada.

**Interpretación:** el campo `sectors.ap_ref` no describe la cobertura física real, o los datos asignan los AP al azar. Por eso no se usa "AP distinto al del sector" como alarma, porque marcaría el 99,8 % de los datos. Los análisis por zona se hacen de dos formas: por el AP del registro y por el sector del asiento.

---

## 4. Fase 3: relación entre tablas y tablas resumen

### Cómo se relacionan las tablas
```
events (event_ref) ───────────────────────────────┐
users (user_ref) ── seat_history (user_ref, seat_ref, vigencia)
       └──────────── accreditations (user_ref, event_ref, VALID/REVOKED) ── events
seats (seat_ref, sector_ref) ── sectors (sector_ref, ap_ref, level, zone_type, venue_id)
traffic: event_ref · user_ref · seat_ref · ap_ref · minute · duration · upload · download
```

### Por qué se crearon tablas resumen
Graficar 7,2 millones de puntos es lento y no se entiende. Se crearon dentro de DuckDB tablas `agg_*` con resúmenes exactos, y los gráficos se dibujan desde ellas:

| Tabla | Una fila por | Para qué sirve |
|---|---|---|
| `agg_minuto` | evento y minuto | Series de tiempo, picos y caídas |
| `agg_evento` | evento | Comparar eventos |
| `agg_ap` | AP | Carga y rendimiento por punto de acceso |
| `agg_usuario` | usuario | Rankings y valores atípicos por usuario |
| `agg_asiento` | asiento | Consumo por asiento |
| `agg_nivel_bloque` | nivel y bloque de 10 minutos | Mapas de calor |

### Resultado por evento
- Los 10 eventos con tráfico tienen exactamente **720 000 registros y 6 000 usuarios**. Los 3 programados para 2027 no tienen tráfico, lo cual es correcto.
- La bajada es casi igual en todos, unos 4 680 GB por evento.
- La subida separa dos grupos:
  - **Eventos base** (17-10, el cancelado, el de RECINTO_02 y el concierto): unos 1 088 GB, 6 000 asientos y 516 AP.
  - **Los 6 partidos del 24-10 al 28-11:** entre 1 121 y 1 139 GB, es decir, entre 33 y 50 GB más. Además tienen **6 004 asientos y 520 AP**. Los 4 asientos y los 4 AP de más son exactamente los huérfanos de la sección 3.4.

---

## 5. Fase 4: exploración visual

Cada gráfico se diseñó para que la anomalía se vea a simple vista. Por eso se separan escalas, se amplía la zona que importa y se compara contra una línea de referencia.

| Gráfico | Qué muestra | Por qué está diseñado así | Qué revela |
|---|---|---|---|
| **[01. Tráfico por minuto](artefactos/graficos/01_trafico_por_minuto.png)** | Bajada y subida en paneles separados | La bajada (unos 39 GB/min) y la subida (unos 9 GB/min) en un mismo eje ocultan los picos de subida | Los 6 partidos objetivo suben hasta **13,7 GB/min** entre los minutos 0 y 24 (+52 % sobre la base de 9,05 GB/min). La bajada no cambia. **El tráfico extra es solo de subida** |
| **[02. Conexiones por minuto](artefactos/graficos/02_conexiones_por_minuto.png)** | Vista completa y una ampliación de 5 994 a 6 001 | En la escala de 0 a 6 000, perder 4 conexiones no se ve | Siempre hay 6 000 conexiones por minuto, salvo **5 996 en el minuto 118 (21:58)** y **4 en el minuto 120 (22:00)**, en los 10 eventos |
| **[03. Distribución de bytes](artefactos/graficos/03_distribucion_bytes.png)** | El rango normal y la cola extrema en paneles separados | En un eje de 0 a 65 MB, el rango normal queda aplastado | Subida y bajada son uniformes en su rango normal. La cola tiene **solo 3 valores exactos**: 59 999 999 B (288 registros), 65 000 000 B (4 496) y 20 000 000 B de bajada (288) |
| **[04. Comparación de eventos](artefactos/graficos/04_eventos_subida_y_estado.png)** | Subida total y diferencia frente a la base | Los totales difieren menos del 1 %; la diferencia contra la base lo hace visible | Los 6 partidos objetivo tienen entre 33 y 50 GB extra. El cancelado, el de RECINTO_02 y el concierto quedan en la base |
| **[05. Mapas de calor](artefactos/graficos/05_heatmaps_nivel_y_subida_delta.png)** | MB por conexión según nivel y bloque de 10 min; diferencia de subida por evento y bloque | Con GB totales, un grupo pequeño desaparece al lado de niveles con 112 sectores | Los AP no catalogados mueven **75 MB por conexión, frente a unos 8 MB** en el resto. En los partidos objetivo resaltan los bloques de 0 y 10 minutos |
| **[06. AP y zonas](artefactos/graficos/06_aps_y_zonas_rogue.png)** | Los 12 AP con más MB por conexión y el promedio por tipo de zona | Normalizar por conexión evita que gane el AP con más clientes | Todas las zonas reales están entre 8,02 y 8,06 MB por conexión. Los 4 AP falsos mueven **9,3 veces** eso (65 MB de subida y 10 de bajada) |
| **[07. Top 20 usuarios](artefactos/graficos/07_top20_usuarios_subida.png)** | Ranking por subida y por consumo total frente a la mediana | La mediana (1,81 GB de subida y 9,61 GB en total) da la escala de cada desvío | Arriba están los 4 dispositivos sin usuario (18,7 GB) y varios abonados con unos 6,4–6,8 GB de subida, entre 3,5 y 3,8 veces la mediana. Varios de ellos son los culpables finales |

---

## 6. Fase 5: detección de irregularidades

### 6.1 Banderas por registro
Se creó la tabla `alertas_registro`. Cada registro de tráfico recibe 15 banderas de verdadero o falso, y solo se guardan los registros con al menos una activa.

| Bandera | Se activa cuando | Por qué es una alarma | Registros | Entidades |
|---|---|---|---:|---:|
| `f_duracion_imposible` | La duración es nula, negativa o mayor que 60 s | Un registro mide un minuto | 0 | 0 |
| `f_bytes_negativos` | La subida o la bajada son menores que 0 | Físicamente imposible | 0 | 0 |
| `f_bytes_sin_duracion` | Hay bytes con duración 0 | No se puede transferir sin tiempo | 0 | 0 |
| `f_fuera_de_ventana` | El minuto está antes de `start_at` o en `end_at` o después | Hay tráfico fuera del horario del evento | **40** | **4** |
| `f_usuario_nulo` | `user_ref` es nulo | Tráfico sin dueño identificable | **288** | **4** |
| `f_usuario_inexistente` | El usuario no está en `users` | Identidad falsa | 0 | 0 |
| `f_usuario_inactivo` | El usuario está `INACTIVE` | Una cuenta dada de baja sigue usando la red | **153 600** | **128** |
| `f_asiento_inexistente` | El asiento no está en `seats` | Ubicación falsa | **288** | **4** |
| `f_asiento_no_ocupado` | El asiento está `FREE` o `VACATED` | Nadie debería estar ahí | 0 | 0 |
| `f_ap_no_catalogado` | El AP no está en `sectors` | Posible punto de acceso no autorizado | **288** | **4** |
| `f_asiento_no_asignado` | El asiento no aparece en el historial del usuario | El usuario está en un asiento ajeno | 0 | 0 |
| `f_asignacion_no_vigente` | El asiento se usa fuera de la vigencia de su asignación | Uso fuera de plazo | 0 | 0 |
| `f_subida_extrema` | La subida es mayor que 1,5 × p99,9, es decir, **4,50 MB/min** | Muy por encima de cualquier valor normal | **4 784** | **80** |
| `f_bajada_extrema` | La bajada es mayor que 1,5 × p99,9, es decir, **17,98 MB/min** | Igual, para la bajada | **288** | **4** |
| `f_ratio_subida_bajada` | La subida es más de 3 veces la bajada | En el tráfico normal nunca pasa de 3 veces | **4 784** | **80** |

**Cómo se eligieron los umbrales:**
- **1,5 × p99,9.** En lugar de una cifra fija, se toma el percentil 99,9 de los propios datos y se le da un 50 % de margen. Así nada normal queda marcado. Como hay un hueco entre 3 y 59 MB, cualquier umbral razonable en ese hueco da el mismo resultado.
- **Relación mayor que 3.** El [gráfico 09](artefactos/graficos/09_ratio_subida_bajada.png) muestra que 7 195 216 registros tienen una relación subida/bajada de 3,0 o menos. Por encima de 3 solo aparecen tres valores exactos: 3,25, 6,00 y 6,50.

### 6.2 Valores físicamente imposibles
No hay ninguno: ni duraciones negativas, ni bytes negativos, ni bytes sin duración. El registro con más tráfico (65 MB de subida y 20 MB de bajada en 60 s) equivale a **11,33 Mbps**, que es posible para una conexión Wi-Fi.

**Interpretación:** las subidas de 65 MB no se detectan porque sean imposibles, sino porque son **estadísticamente imposibles** dentro de esta población y tienen valores exactos repetidos.

### 6.3 Horario del evento y huecos de sesión
- **Fuera de horario:** cada uno de los 10 eventos tiene 4 registros a las 22:00, la hora exacta de cierre. Siempre son los mismos 4 usuarios.
- **Minutos por usuario y evento:**

| Minutos dentro del horario | Pares usuario-evento | Usuarios | Interpretación |
|---:|---:|---:|---|
| 120 | 59 936 | 5 996 | Sesión completa: lo normal |
| 119 | 40 | 4 | Les falta el minuto 21:58 y tienen uno a las 22:00. Es un **desfase de reloj de un minuto**, y en ese minuto suben 65 MB |
| 108 | 24 | 4 | **Llegan exactamente a las 20:12** en 6 eventos. Su consumo es normal (menos de 3 MB) |

Los 4 usuarios del desfase explican a la vez la falta del minuto 21:58 y el tráfico a las 22:00 del [gráfico 02](artefactos/graficos/02_conexiones_por_minuto.png). La llegada a las 20:12 es un patrón repetido, pero no viene con consumo anómalo, así que pesa poco.

**Evento fuera de su recinto:** el 100 % de los 720 000 registros del evento de RECINTO_02 pasa por AP de RECINTO_01.

### 6.4 Grupos de usuarios y relación subida/bajada
- **[Gráfico 08](artefactos/graficos/08_dispersion_cohortes_usuarios.png) (dispersión de usuarios):** la nube normal es compacta, con unos 1,65–1,95 GB de subida y 7,55–8,05 GB de bajada por temporada. Se separan tres grupos: el del desfase de las 22:00, el de subida extrema y el de bajada extrema (20 MB/min). Los métodos estadísticos clásicos sobre la subida total de cada usuario apuntan al mismo grupo con distinta sensibilidad: el rango intercuartílico × 3 marca exactamente a los 76 usuarios con subidas de 59 MB o más, el z mayor que 3 marca 72 de ellos y el p99 se queda en 60. Por eso las reglas finales se basan en los bytes de cada minuto y no en totales.
- **[Gráfico 09](artefactos/graficos/09_ratio_subida_bajada.png) (relación subida/bajada por registro):**

| Relación | Bytes | Registros | Entidades | Qué es |
|---|---|---:|---:|---|
| 3,0 o menos | rango normal | 7 195 216 | ~6 000 | Tráfico normal |
| 3,25 | 65 MB / 20 MB | 288 | 4 | Señuelo de la relación |
| 6,00 | 59 999 999 B / 10 MB | 288 | 4 | Señuelo del umbral de subida |
| 6,50 | 65 MB / 10 MB | 4 208 | 72 | Patrón de emisión: 68 usuarios y los 4 dispositivos sin usuario |

### 6.5 Controles de usuario y asiento
- Ningún usuario aparece en dos AP o dos asientos en el mismo minuto.
- Ningún asiento lo usan dos personas en el mismo evento.
- Nadie usa un asiento libre o un asiento que no tiene asignado.
- **Cuentas inactivas con tráfico:** 124 abonados (148 800 registros, 1 211 GB) y 4 empleados (4 800 registros, 38 GB). Es una alarma de control de acceso: cuentas dadas de baja siguen usando la red.

### 6.6 Serie de tiempo
El [gráfico 10](artefactos/graficos/10_serie_temporal_sin_huecos.png) pone los 10 eventos uno detrás de otro, sin los días vacíos entre partidos. Un pico se marca cuando la subida del minuto supera la mediana del evento en más de 3,5 veces la desviación absoluta mediana (MAD), una medida de dispersión que no se distorsiona con valores extremos.

- Los **picos de subida** se concentran en los minutos 0–24 de los 6 partidos objetivo, con 14 a 19 minutos marcados por partido. En los 4 eventos base aparecen solo 3 a 5 minutos marcados, que vienen de los señuelos que emiten fuera de los partidos objetivo. El minuto 119 también sale marcado en algunos eventos por los 4 usuarios del desfase.
- Las **caídas de conexiones** son las dos ya explicadas: el minuto 118 y el minuto 120.
- No hay caídas de AP dentro del horario.

### 6.7 Resumen y ranking de entidades
La tabla `alertas` agrupa las banderas por regla y por entidad. Además agrega tres reglas a nivel de evento o sesión: tráfico en el evento cancelado, evento de otro recinto y sesión con minutos faltantes.

El [gráfico 11](artefactos/graficos/11_resumen_reglas_y_entidades.png) compara cuántos registros y cuántas entidades afecta cada regla.

`entidades_sospechosas` ordena **208 entidades** según cuántas reglas cumplen:

| Reglas | Entidades | Quiénes |
|---:|---:|---|
| 4 | 8 | Los 4 dispositivos sin usuario (asiento falso, subida extrema, relación anómala) y los 4 usuarios del desfase de las 22:00 |
| 3 | 12 | 4 inactivos con subida extrema, 4 que usan los AP falsos y 4 con bajada de 20 MB |
| 2 | 60 | Usuarios con subida extrema y relación anómala, sin otra irregularidad |
| 1 | 128 | 124 inactivos con tráfico normal y los 4 que llegan a las 20:12 |

**Advertencia de interpretación:** este ranking mide cuántas cosas raras tiene cada entidad, no cuál es la respuesta del reto. Como se verá, los 24 culpables están en el grupo de "2 reglas", y los primeros puestos son casi todos señuelos.

---

## 7. Resumen de alarmas

| Alarma | Cuándo se dispara | Qué puede significar |
|---|---|---|
| Subida extrema | Más de 4,50 MB/min (los valores reales son 60 y 65 MB) | Envío masivo de datos: retransmisión de video o fuga de datos |
| Relación anómala | Subida más de 3 veces la bajada | El dispositivo emite en vez de consumir |
| Bajada extrema | Más de 17,98 MB/min | Descarga masiva |
| Usuario nulo | Registro sin `user_ref` | Dispositivo sin identificar |
| Asiento inexistente | `seat_ref` que no está en el catálogo | Ubicación inventada |
| AP no catalogado | `ap_ref` que no está en `sectors` | Punto de acceso no autorizado |
| Fuera de horario | Minuto igual o posterior a `end_at` | Reloj desfasado o marca de tiempo manipulada |
| Cuenta inactiva | Tráfico de un usuario `INACTIVE` | Falla en la baja de accesos |
| Evento cancelado con tráfico | Registros en un evento `CANCELLED` | Estado mal cargado o tráfico inventado |
| Evento de otro recinto | Evento servido por AP de otro recinto | Datos mal asignados o tráfico inventado |
| Sesión incompleta | Menos de 120 minutos dentro del horario | Llegada tardía o desfase |
| Pico en la serie | Subida mayor que mediana + 3,5 MAD (desviación absoluta mediana) | Inyección concentrada de tráfico |
| Historial incoherente | Registro retroactivo o `seq` fuera de orden | Cambios administrativos sospechosos |

---

## 8. Fase 6: de las alarmas a la respuesta del reto

### 8.1 La pregunta
El reto pide los **abonados activos que, en al menos 3 de los últimos 6 partidos en el recinto principal, emitieron durante al menos 10 minutos (subida de 60 MB o más por minuto y al menos 4 veces la bajada) sin autorización para ese partido**. La respuesta es una clave calculada con esa lista.

### 8.2 Las reglas y por qué cada una

| # | Regla | Implementación | Por qué |
|---|---|---|---|
| 1 | Los 6 partidos objetivo | `kind='FIRST_TEAM_HOME'`, `venue_id='RECINTO_01'`, `status='FINISHED'`, los 6 con `end_at` más reciente | Deja fuera el concierto, el cancelado, el de RECINTO_02 y el más antiguo (17-10) |
| 2 | Dentro del horario | `start_at <= minute < end_at` | El cierre no cuenta: el minuto 22:00 ya está fuera |
| 3 | AP válido | `ap_ref` de un sector `enabled` de RECINTO_01 | Solo cuenta lo emitido por la red real del recinto |
| 4 | Subida suficiente | Subida del minuto de **60 000 000 bytes o más** | El umbral es inclusivo: 59 999 999 no alcanza |
| 5 | Relación | Subida **mayor o igual que 4 × bajada** | Que el dispositivo emita, no que solo use mucho |
| 6 | Duración | **10 o más minutos** así en el mismo partido | Una emisión sostenida, no un pico aislado |
| 7 | Tipo de usuario | `kind='SUBSCRIBER'` | El personal queda fuera |
| 8 | Estado | `status='ACTIVE'` | Solo abonados vigentes |
| 9 | Sin autorización | No existe acreditación `VALID` para ese usuario y ese partido | `REVOKED` no autoriza, y una acreditación de otro partido no sirve |
| 10 | Reincidencia | **3 o más partidos** que cumplan todo lo anterior | Comportamiento repetido |

### 8.3 Cómo se calcula ([`scripts/03_resolver_reto.py`](../scripts/03_resolver_reto.py))
1. Se eligen los 6 partidos objetivo, del 24-10 al 28-11.
2. Se filtran los registros de esos partidos que están dentro del horario y pasan por un AP válido.
3. Se suman subida y bajada por usuario, partido y minuto, y se dejan los minutos que cumplen las reglas 4 y 5.
4. Se cuentan esos minutos por usuario y partido, y se dejan los pares con 10 o más.
5. Se cruza con `users` para dejar solo abonados activos.
6. Se descartan los pares que tienen una acreditación `VALID` para ese partido.
7. Se cuentan los partidos de cada usuario y se dejan los que tienen 3 o más.
8. **Clave:** se ordenan los `user_ref` de forma alfabética, se unen con `|` sin espacios ni salto de línea final, se calcula el SHA-256 en UTF-8 y se toman los 20 primeros caracteres.

### 8.4 Resultado

**24 abonados. Clave: `bf45694eb384f185b694`.**

| Partidos no autorizados | Minutos por partido | Abonados |
|---:|---:|---:|
| 6 | 13 | 6 |
| 5 | 12 | 6 |
| 4 | 11 | 6 |
| 3 | 10 | 6 |

Todos siguen el mismo patrón:
- Suben 65 MB y bajan 10 MB por minuto (relación de 6,5), y siempre empiezan a las 20:00.
- Duran entre 10 y 13 minutos según el usuario. Los de 10 a 12 minutos emiten seguido (hasta las 20:09–20:11); los de 13 llegan hasta las 20:24.
- En total son 108 partidos con emisión, 1 272 minutos y unos 83 GB subidos.
- 8 de ellos tienen una acreditación `REVOKED` para el partido del 24-10 y una `VALID` solo para el 17-10, que no es uno de los partidos objetivo. Ninguna de las dos los autoriza.

La lista completa con nombres está en [`resultados/reto_abonados.csv`](resultados/reto_abonados.csv).

### 8.5 Cómo se comprobó el resultado
**Prueba de quitar una regla a la vez.** Se repitió el cálculo diez veces, cada vez sin una de las reglas, y se contaron los usuarios que entrarían de más ([gráfico 12](artefactos/graficos/12_reto_abonados_y_senuelos.png)):

| Regla quitada | Usuarios de más | Señuelo que esa regla deja fuera |
|---|---:|---|
| Partidos objetivo | 4 | Emiten solo en el 17-10, el cancelado, el de RECINTO_02 y el concierto |
| AP válido | 4 | Emiten desde los 4 AP falsos |
| Subida de 60 MB o más | 4 | Suben 59 999 999 bytes, uno menos que el umbral |
| Relación de 4 o más | 4 | Suben 65 MB y bajan 20 MB: relación de 3,25 |
| 10 minutos o más | 8 | 4 que emiten exactamente 9 minutos y los 4 del desfase (1 minuto por partido) |
| Abonado | 4 | Empleados (`STAFF`) |
| Cuenta activa | 4 | Abonados `INACTIVE` |
| Sin acreditación `VALID` | 16 | 12 acreditados para los 6 partidos y 4 acreditados para 4 de los 6 |
| 3 partidos o más | 8 | 4 que solo emiten en 2 partidos y los 4 que quedan con 2 partidos sin autorización |
| Horario | 0 | Los del minuto 22:00 ya caen por la regla de duración |

**Todo cuadra.** Los datos traen **76 usuarios** con subidas de 59 MB o más. Son los 24 culpables más **52 señuelos**, y cada señuelo falla exactamente una condición. La tabla suma 56 porque los 4 acreditados para 4 de los 6 partidos aparecen en dos filas. A eso se suman los 4 dispositivos sin usuario, que quedan fuera porque no tienen identidad. **No queda ninguna subida anómala sin explicar.**

**Dos formas de identificar al abonado.** Identificarlo por el `user_ref` del tráfico o por el asiento ocupado de su `seat_history` da exactamente el mismo conjunto. El resultado no depende de esa decisión.

---

## 9. Cómo se interpretan los resultados

Hay que leer los resultados en dos niveles:

1. **Calidad de datos y control operativo (Fases 2 y 5).** Responde a "¿qué está mal en estos datos o en la operación de la red?". Sus hallazgos valen por sí solos aunque no sean la respuesta del reto: un evento cancelado con tráfico completo, AP fuera del inventario o cuentas dadas de baja con acceso son problemas que un equipo de operaciones tendría que revisar.
2. **Respuesta del reto (Fase 6).** Responde a una pregunta concreta, con condiciones exactas. Aquí la precisión importa más que el número de alarmas. Una entidad que cumple 4 reglas genéricas, como los dispositivos sin usuario, no es culpable si no cumple las condiciones del enunciado. Un abonado que solo cumple 2 reglas genéricas sí lo es si cumple todas.

**¿Por qué los culpables tienen pocas alarmas genéricas?** Están diseñados para parecer normales en todo salvo en la emisión: son abonados activos, en asientos reales, con AP válidos, dentro del horario y sin duplicados. Su única señal es la subida de 65 MB con relación 6,5 durante 10 a 13 minutos. Por eso no basta con ordenar por "cantidad de cosas raras": hay que aplicar las reglas del negocio.

**¿Por qué hay tantos señuelos tan precisos?** Los valores exactos (59 999 999 bytes, 9 minutos, relación de 3,25, el minuto 22:00 justo en el cierre) están puestos para que fallen soluciones que usen mal un umbral: "mayor que" en vez de "mayor o igual", un horario que incluye el cierre, tomar `REVOKED` como autorización u olvidar filtrar por tipo o estado de usuario.

---

## 10. Conclusiones

1. **Respuesta:** 24 abonados emitieron sin autorización en 3 o más de los 6 últimos partidos de RECINTO_01. La clave es **`bf45694eb384f185b694`**.
2. **Patrón de la emisión:** 65 MB por minuto de subida al inicio de cada partido, durante 10 a 13 minutos, con una relación de 6,5 entre subida y bajada. Es compatible con retransmitir video del partido.
3. **El resultado no depende de un solo filtro.** Cada regla del enunciado deja fuera su propio grupo de señuelos, y las 76 subidas anómalas de usuarios quedan todas explicadas.
4. **Hallazgos operativos para revisar aparte del reto:**
   - 720 000 registros en un partido **cancelado**.
   - Un evento de **RECINTO_02** servido por la red de RECINTO_01.
   - **4 dispositivos sin identidad**, en asientos inexistentes y cambiando de AP cada minuto.
   - **4 AP que no están en el inventario.**
   - **128 cuentas dadas de baja** con 1,25 TB de tráfico.
   - Un **desfase de reloj** de un minuto en 4 usuarios.
   - El campo `sectors.ap_ref` no coincide con la conexión real en el 99,8 % de los casos.
5. **Sin problemas:** no hay duplicados, valores físicamente imposibles, usuarios inexistentes, asientos compartidos ni conexiones simultáneas en dos lugares.

---

## 11. Supuestos y limitaciones

- Las horas se tratan como UTC, tal como vienen en `$date`.
- **"Los 6 últimos partidos"** se entiende como los 6 con `end_at` más reciente entre los de tipo `FIRST_TEAM_HOME`, estado `FINISHED` y recinto `RECINTO_01`. Los partidos programados de 2027 no se han jugado.
- **Umbrales genéricos de la Fase 5.** El factor 1,5 × p99,9 y la relación de 3 se eligieron mirando estos datos. En datos reales, sin un hueco tan claro en la distribución, habría que calibrarlos.
- **Coincidencia con el informe externo.** El resultado coincide con el del README externo, pero se calculó de forma independiente desde los archivos JSON, sin usar su script.

---

## 12. Cómo reproducirlo

Esta versión no incluye los datos. Primero hay que copiarlos en `jsons/` (ver [`../jsons/README.md`](../jsons/README.md)) y crear el entorno con `scripts/requirements.txt` (ver [README.md](README.md)). Luego, desde la carpeta `reto 2, solo documentacion`:

```powershell
jsons\.venv\Scripts\python scripts\01_cargar_operaciones.py
```
```powershell
jsons\.venv\Scripts\jupyter nbconvert --to notebook --execute --inplace scripts\operaciones_analisis.ipynb
```
```powershell
jsons\.venv\Scripts\jupyter nbconvert --to html scripts\operaciones_analisis.ipynb --output-dir documentacion
```
```powershell
jsons\.venv\Scripts\python scripts\03_resolver_reto.py
```

| Archivo | Contenido |
|---|---|
| `jsons/operaciones.duckdb` *(no incluida en esta versión)* | Base con las tablas originales, los resúmenes `agg_*`, `alertas_registro`, `alertas`, `entidades_sospechosas`, `reto_abonados` y `reto_senuelos` |
| [`scripts/operaciones_analisis.ipynb`](../scripts/operaciones_analisis.ipynb) | El análisis completo con los 12 gráficos ([`documentacion/operaciones_analisis.html`](operaciones_analisis.html) es su versión HTML) |
| `documentacion/artefactos/graficos/` | Los gráficos en PNG, del [`01`](artefactos/graficos/01_trafico_por_minuto.png) al [`12`](artefactos/graficos/12_reto_abonados_y_senuelos.png) |
| `documentacion/artefactos/capturas_vm/` | Las 30 capturas del proceso en la VM (ver [PROCESO_VM.md](PROCESO_VM.md)) |
| [`documentacion/resultados/reto_abonados.csv`](resultados/reto_abonados.csv) | Los 24 abonados con nombre, partidos y acreditaciones |
| [`documentacion/resultados/reto_senuelos.csv`](resultados/reto_senuelos.csv) | La prueba de quitar una regla a la vez |
| [`documentacion/resultados/reto_clave.txt`](resultados/reto_clave.txt) | La cadena, el SHA-256 y la clave |
| [`documentacion/resultados/entidades_sospechosas.csv`](resultados/entidades_sospechosas.csv), [`alertas.csv`](resultados/alertas.csv), `alertas_registro.parquet` | Las alarmas de la Fase 5. El parquet no se incluye en esta versión; el notebook lo regenera |
| [`HALLAZGOS.md`](HALLAZGOS.md) | Resumen corto de los hallazgos |
