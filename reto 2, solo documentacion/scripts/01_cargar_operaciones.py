"""Fase 1 - Carga todas las colecciones JSON (JSONL / Extended JSON de MongoDB) en la base
analítica local DuckDB `operaciones.duckdb`, normalizando $oid, $date y $numberLong.

Uso (desde la carpeta del reto):  jsons/.venv/Scripts/python scripts/01_cargar_operaciones.py
"""
import os
import time
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
DATOS = HERE.parent / "jsons"          # JSON de entrada y base DuckDB
DB = DATOS / "operaciones.duckdb"

# Macros para normalizar Extended JSON de MongoDB --------------------------------------
MACROS = r"""
-- Entero que puede venir como número, como string o como {"$numberLong": "..."} / {"$numberInt": "..."}
CREATE OR REPLACE MACRO mongo_int(v) AS CASE
    WHEN v IS NULL THEN NULL
    WHEN json_type(v) IN ('BIGINT','UBIGINT','DOUBLE') THEN TRY_CAST(TRY_CAST(v AS DOUBLE) AS BIGINT)
    WHEN json_type(v) = 'OBJECT' THEN TRY_CAST(TRY_CAST(coalesce(json_extract_string(v, '$."$numberLong"'), json_extract_string(v, '$."$numberInt"'),
                                                                  json_extract_string(v, '$."$numberDouble"')) AS DOUBLE) AS BIGINT)
    WHEN json_type(v) = 'VARCHAR' THEN TRY_CAST(TRY_CAST(json_extract_string(v, '$') AS DOUBLE) AS BIGINT)
    ELSE NULL END;
-- Fecha que puede venir como {"$date": "ISO"}, {"$date": {"$numberLong": ms}}, ISO plano o epoch ms
CREATE OR REPLACE MACRO mongo_ts(v) AS CASE
    WHEN v IS NULL THEN NULL
    WHEN json_type(v) = 'OBJECT' AND json_type(json_extract(v, '$."$date"')) = 'VARCHAR'
        THEN TRY_CAST(replace(json_extract_string(v, '$."$date"'), 'Z', '') AS TIMESTAMP)
    WHEN json_type(v) = 'OBJECT' AND json_type(json_extract(v, '$."$date"')) = 'OBJECT'
        THEN make_timestamp(TRY_CAST(json_extract_string(json_extract(v, '$."$date"'), '$."$numberLong"') AS BIGINT) * 1000)
    WHEN json_type(v) = 'OBJECT' AND json_type(json_extract(v, '$."$date"')) IN ('BIGINT','UBIGINT')
        THEN make_timestamp(TRY_CAST(json_extract_string(v, '$."$date"') AS BIGINT) * 1000)
    WHEN json_type(v) = 'VARCHAR' THEN TRY_CAST(replace(json_extract_string(v, '$'), 'Z', '') AS TIMESTAMP)
    ELSE NULL END;
CREATE OR REPLACE MACRO mongo_oid(v) AS coalesce(json_extract_string(v, '$."$oid"'), json_extract_string(v, '$'));
"""


def archivo_traffic():
    """traffic.json si existe (más rápido); si no, traffic.json.gz, que es el que se versiona con Git LFS."""
    return 'traffic.json' if Path('traffic.json').exists() else 'traffic.json.gz'


def jcols(*names):
    return "{" + ",".join(f"'{n}':'JSON'" for n in names) + "}"


def main():
    t0 = time.time()
    os.chdir(DATOS)  # read_json usa rutas relativas a la carpeta jsons
    if DB.exists():
        DB.unlink()
    con = duckdb.connect(str(DB))
    con.execute("SET memory_limit='3GB'; SET threads=8; SET preserve_insertion_order=false")
    con.execute(MACROS)

    # ---- Catálogos -------------------------------------------------------------------
    con.execute(f"""
    CREATE TABLE events AS
    SELECT mongo_oid(_id) AS oid, json_extract_string(event_ref, '$') AS event_ref, json_extract_string(kind, '$') AS kind,
           json_extract_string(status, '$') AS status, json_extract_string(venue_id, '$') AS venue_id,
           mongo_ts(start_at) AS start_at, mongo_ts(end_at) AS end_at
    FROM read_json('events.json', format='newline_delimited',
                   columns={jcols('_id','event_ref','kind','status','venue_id','start_at','end_at')})
    """)

    con.execute(f"""
    CREATE TABLE sectors AS
    SELECT mongo_oid(_id) AS oid, json_extract_string(sector_ref, '$') AS sector_ref, json_extract_string(code, '$') AS code,
           mongo_int(level) AS level, json_extract_string(zone_type, '$') AS zone_type,
           TRY_CAST(enabled AS BOOLEAN) AS enabled, json_extract_string(ap_ref, '$') AS ap_ref, json_extract_string(venue_id, '$') AS venue_id
    FROM read_json('sectors.json', format='newline_delimited',
                   columns={jcols('_id','code','level','zone_type','enabled','sector_ref','ap_ref','venue_id')})
    """)

    con.execute(f"""
    CREATE TABLE seats AS
    SELECT mongo_oid(_id) AS oid, json_extract_string(seat_ref, '$') AS seat_ref, json_extract_string(sector_ref, '$') AS sector_ref,
           mongo_int("row") AS seat_row, mongo_int(number) AS seat_number, json_extract_string(status, '$') AS status
    FROM read_json('seats.json', format='newline_delimited',
                   columns={jcols('_id','seat_ref','sector_ref','row','number','status')})
    """)

    con.execute(f"""
    CREATE TEMP TABLE users_raw AS
    SELECT * FROM read_json('users.json', format='newline_delimited',
        columns={jcols('_id','user_ref','kind','status','given_name','family_name','seat_history')})
    """)
    con.execute("""
    CREATE TABLE users AS
    SELECT mongo_oid(_id) AS oid, json_extract_string(user_ref, '$') AS user_ref, json_extract_string(kind, '$') AS kind, json_extract_string(status, '$') AS status,
           json_extract_string(given_name, '$') AS given_name, json_extract_string(family_name, '$') AS family_name,
           coalesce(json_array_length(seat_history), 0) AS n_seat_history
    FROM users_raw
    """)
    # seat_history desanidado = historial de asignaciones usuario -> asiento
    con.execute("""
    CREATE TABLE seat_history AS
    WITH h AS (SELECT json_extract_string(user_ref, '$') AS user_ref, unnest(json_extract(seat_history, '$[*]')) AS e FROM users_raw)
    SELECT user_ref, json_extract_string(e, 'seat_ref') AS seat_ref, json_extract_string(e, 'sector_ref') AS sector_ref,
           mongo_int(json_extract(e, 'row')) AS seat_row, mongo_int(json_extract(e, 'number')) AS seat_number,
           mongo_ts(json_extract(e, 'effective_at')) AS effective_at, mongo_ts(json_extract(e, 'recorded_at')) AS recorded_at,
           mongo_int(json_extract(e, 'seq')) AS seq, json_extract_string(e, 'status') AS status
    FROM h
    """)
    # Autorizaciones de emisión por partido (colección `accreditations` exportada de MongoDB)
    con.execute(f"""
    CREATE TABLE accreditations AS
    SELECT mongo_oid(_id) AS oid, json_extract_string(user_ref, '$') AS user_ref,
           json_extract_string(event_ref, '$') AS event_ref, json_extract_string(status, '$') AS status
    FROM read_json('accreditations.json', format='newline_delimited',
                   columns={jcols('_id','user_ref','event_ref','status')})
    """)
    print(f"catálogos cargados en {time.time()-t0:.1f}s")

    # ---- Hechos: traffic (7.2M filas, streaming) ---------------------------------------
    con.execute(f"""
    CREATE TABLE traffic AS
    SELECT mongo_oid(_id) AS oid,
           json_extract_string(record_ref, '$') AS record_ref, json_extract_string(seat_ref, '$') AS seat_ref, json_extract_string(user_ref, '$') AS user_ref,
           json_extract_string(ap_ref, '$') AS ap_ref, json_extract_string(event_ref, '$') AS event_ref,
           mongo_ts(minute) AS minute,
           mongo_int(duration_seconds) AS duration_seconds,
           mongo_int(upload_bytes) AS upload_bytes,
           mongo_int(download_bytes) AS download_bytes
    FROM read_json('{archivo_traffic()}', format='newline_delimited',
        columns={jcols('_id','record_ref','seat_ref','user_ref','ap_ref','event_ref','minute',
                       'duration_seconds','upload_bytes','download_bytes')})
    """)
    print(f"traffic cargado desde {archivo_traffic()} en {time.time()-t0:.1f}s")

    for t in ['events', 'sectors', 'seats', 'users', 'seat_history', 'accreditations', 'traffic']:
        print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
    con.execute("CHECKPOINT")
    con.close()
    print(f"OK -> {DB} ({DB.stat().st_size/1e6:.0f} MB) en {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
