
## Clonar el repositorio y reproducir el análisis

`traffic.json` (2,9 GB) supera el límite de GitHub, así que se versiona comprimido como `jsons/traffic.json.gz` (793 MB) mediante **Git LFS**. La base `operaciones.duckdb` y el entorno `.venv` no se versionan (ver `.gitignore` en la raíz del repositorio): se regeneran.

1. Clonar con LFS activo. GitHub Desktop lo hace solo; desde la terminal, antes de clonar:
   ```powershell
   git lfs install
   ```
2. Crear el entorno, desde la carpeta `Reto 2 (DEC-26)`:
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
4. Ejecutar el notebook y el resolvedor. Los comandos están al final de [HALLAZGOS.md](HALLAZGOS.md).
