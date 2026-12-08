# Carpeta `jsons/`: datos no incluidos

En esta versión de solo documentación, esta carpeta está vacía a propósito. Los registros de la base de datos **no se proveen por temas de almacenamiento y practicidad**.

## Qué falta y cuánto pesa

| Archivo | Contenido | Tamaño |
|---|---|---:|
| `traffic.json` | 7 200 000 registros de tráfico por minuto | 2,93 GB (793 MB comprimido como `traffic.json.gz`) |
| `users.json` | 25 000 usuarios con su historial de asientos | 11,1 MB |
| `seats.json` | 26 000 asientos | 4,9 MB |
| `sectors.json` | 516 sectores y puntos de acceso | 118 KB |
| `accreditations.json` | 150 autorizaciones de emisión por partido | 24 KB |
| `events.json` | 13 eventos | 3 KB |
| `operaciones.duckdb` | La base analítica cargada desde los JSON | ~365 MB |
| `.venv/` | Entorno de Python local | — |

## Por qué no se incluyen

- **Almacenamiento:** los datos ocupan unos 3 GB, y `traffic.json` por sí solo supera el límite de GitHub, incluso con Git LFS (2 GB por archivo en el plan gratuito). La versión completa necesita Git LFS y gasta cuota de almacenamiento y descarga cada vez que alguien la clona.
- **Practicidad:** para leer el análisis no hacen falta los datos. La documentación, el notebook ya ejecutado (con todas sus tablas y gráficos), los resultados y las capturas están completos. Esta versión pesa menos de 10 MB.
- **Datos regenerables:** `operaciones.duckdb` se reconstruye en unos 30 segundos desde los JSON, y `.venv` se recrea con `scripts/requirements.txt`.

## Cómo conseguir los datos para reproducir el análisis

1. **Desde la versión completa del repositorio:** la carpeta `Reto 2 (DEC-26)/jsons/` tiene los 5 catálogos y `traffic.json.gz` (por Git LFS). Copia esos archivos aquí.
2. **Desde la máquina virtual del reto:** el proceso de exportación con `mongoexport` está paso a paso en [`../documentacion/PROCESO_VM.md`](../documentacion/PROCESO_VM.md), secciones 4 y 5.

Con los archivos en esta carpeta, sigue los pasos de [`../documentacion/README.md`](../documentacion/README.md). `scripts/01_cargar_operaciones.py` lee `traffic.json` o, si no existe, `traffic.json.gz` sin descomprimirlo.
