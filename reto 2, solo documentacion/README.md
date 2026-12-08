# Reto 2: versión solo documentación

Esta carpeta es una copia de `Reto 2 (DEC-26)` con toda la documentación, los scripts, el notebook ya ejecutado, los resultados y las imágenes, pero **sin los registros de la base de datos**.

> **Los registros de la base de datos no se proveen por temas de almacenamiento y practicidad.** Los 6 JSON exportados de MongoDB (unos 3 GB, de los que 2,9 GB son solo `traffic.json`), la base `operaciones.duckdb` (~365 MB) y `alertas_registro.parquet` (una copia de 158 096 registros de tráfico marcados) ocupan cientos de veces más que el resto. Además, `traffic.json` supera el límite de tamaño de GitHub incluso con Git LFS. No hacen falta para leer y entender el análisis: todas las cifras, tablas y gráficos de los documentos se obtuvieron con los datos completos y están incluidos. Esta versión pesa menos de 10 MB. Para reproducir el análisis, consulta [`jsons/README.md`](jsons/README.md).

## Documentos

| Documento | Contenido |
|---|---|
| [HALLAZGOS.md](documentacion/HALLAZGOS.md) | Resumen corto: la respuesta del reto, la calidad de los datos, las irregularidades y el ranking |
| [ANALISIS_PASO_A_PASO.md](documentacion/ANALISIS_PASO_A_PASO.md) | El análisis completo, desde la carga hasta las conclusiones |
| [PROCESO_VM.md](documentacion/PROCESO_VM.md) | Cómo se sacaron los datos de la máquina virtual, con 30 capturas comentadas |
| [operaciones_analisis.html](documentacion/operaciones_analisis.html) | El notebook ejecutado, con todas sus tablas y gráficos |
| [documentacion/README.md](documentacion/README.md) | Cómo reproducir el análisis si se consiguen los datos |

## Estructura

```
reto 2, solo documentacion/
├── jsons/                      Vacía: solo README.md, que explica qué datos faltan y cómo conseguirlos
├── scripts/                    Scripts de Python 00–03, el notebook operaciones_analisis.ipynb y requirements.txt
└── documentacion/              Documentos (*.md, *.html)
    ├── resultados/             CSV y la clave del reto (sin alertas_registro.parquet)
    └── artefactos/             Imágenes
        ├── capturas_vm/        30 capturas del proceso en la VM (01–30)
        └── graficos/           12 gráficos del análisis (01–12)
```

## Qué cambia respecto de la versión completa

| Elemento | Versión completa | Esta versión |
|---|---|---|
| `jsons/*.json`, `traffic.json.gz` | Incluidos (`traffic.json.gz` por Git LFS) | No incluidos |
| `jsons/operaciones.duckdb` | Se genera localmente | No incluida |
| `documentacion/resultados/alertas_registro.parquet` | Incluido (8,7 MB) | No incluido; se regenera al ejecutar el notebook |
| Documentos, scripts, notebook ejecutado, CSV, clave, gráficos y capturas | Incluidos | **Incluidos, idénticos** |

**Respuesta del reto:** 24 abonados, clave **`bf45694eb384f185b694`** (ver [`documentacion/resultados/reto_clave.txt`](documentacion/resultados/reto_clave.txt)).
