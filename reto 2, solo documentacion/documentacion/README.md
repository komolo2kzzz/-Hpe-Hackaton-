
## Reproducir el análisis

> **Esta es la versión solo documentación: no incluye los registros de la base de datos.** Los 6 JSON exportados de MongoDB, `operaciones.duckdb` y `alertas_registro.parquet` no se proveen por temas de almacenamiento y practicidad: suman unos 3 GB, y `traffic.json` (2,9 GB) supera el límite de GitHub incluso con Git LFS. Los documentos, el notebook ejecutado y los resultados ya contienen todas las cifras y gráficos. Los pasos siguientes solo hacen falta si quieres volver a ejecutar el análisis.

1. **Conseguir los datos** y copiarlos en `jsons/`: los 5 catálogos (`events`, `sectors`, `seats`, `users`, `accreditations`) y `traffic.json` o `traffic.json.gz`. Se obtienen de la versión completa del repositorio (`Reto 2 (DEC-26)/jsons/`, con `traffic.json.gz` por Git LFS) o exportándolos de la VM como se explica en [PROCESO_VM.md](PROCESO_VM.md). El detalle está en [`../jsons/README.md`](../jsons/README.md).
2. Crear el entorno, desde la carpeta `reto 2, solo documentacion`:
   ```powershell
   py -3.11 -m venv jsons\.venv
   ```
   ```powershell
   jsons\.venv\Scripts\python -m pip install -r scripts\requirements.txt
   ```
3. Cargar la base. Lee `traffic.json.gz` directamente, sin descomprimir; si existe `traffic.json`, usa ese:
   ```powershell
   jsons\.venv\Scripts\python scripts\01_cargar_operaciones.py
   ```
4. Ejecutar el notebook y el resolvedor. Los comandos están al final de [HALLAZGOS.md](HALLAZGOS.md). El notebook vuelve a generar `resultados/alertas_registro.parquet`.
