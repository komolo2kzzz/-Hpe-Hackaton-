# Reto 2: documentación

| Documento | Contenido |
|---|---|
| [HALLAZGOS.md](documentacion/HALLAZGOS.md) | Resumen corto: la respuesta del reto, la calidad de los datos, las irregularidades y el ranking |
| [ANALISIS_PASO_A_PASO.md](documentacion/ANALISIS_PASO_A_PASO.md) | El análisis completo, desde la carga hasta las conclusiones |
| [PROCESO_VM.md](documentacion/PROCESO_VM.md) | Cómo se sacaron los datos de la máquina virtual, con 30 capturas comentadas |
| [operaciones_analisis.html](documentacion/operaciones_analisis.html) | El notebook ejecutado, con tablas y gráficos |
| [documentacion/README.md](documentacion/README.md) | Cómo clonar el repositorio y reproducir el análisis |

## Estructura de la carpeta del reto

```
Reto 2 (DEC-26)/
├── README.md                   Este archivo
├── jsons/                      Datos: los 6 JSON exportados de MongoDB, la base operaciones.duckdb y el entorno .venv
├── scripts/                    Código: scripts de Python 00–03 y el notebook operaciones_analisis.ipynb
└── documentacion/              Documentación
    ├── *.md, *.html            Documentos
    ├── resultados/             CSV, parquet y la clave del reto
    └── artefactos/             Imágenes
        ├── capturas_vm/        30 capturas del proceso en la VM (01–30)
        └── graficos/           12 gráficos del análisis (01–12)
```
