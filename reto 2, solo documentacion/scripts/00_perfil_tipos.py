"""Perfila los tipos JSON reales de cada campo de traffic.json (detecta formato extendido de MongoDB)."""
import os
from pathlib import Path

import duckdb

# Los JSON están en ../jsons respecto a este script
os.chdir(Path(__file__).resolve().parent.parent / "jsons")
TRAFFIC = "traffic.json" if Path("traffic.json").exists() else "traffic.json.gz"

con = duckdb.connect()
con.execute("SET memory_limit='3GB'; SET threads=8; SET preserve_insertion_order=false")
fields = ['_id', 'record_ref', 'seat_ref', 'user_ref', 'ap_ref', 'event_ref',
          'minute', 'duration_seconds', 'upload_bytes', 'download_bytes']
cols = "{" + ",".join(f"'{k}':'JSON'" for k in fields) + "}"
parts = []
for k in fields:
    c = f'"{k}"'
    parts.append(
        f"histogram(coalesce(json_type({c}),'MISSING') || CASE WHEN json_type({c})='OBJECT' "
        f"THEN ':' || json_keys({c})::VARCHAR ELSE '' END) AS {c}")
q = f"SELECT count(*) AS n, {', '.join(parts)} FROM read_json('{TRAFFIC}', format='newline_delimited', columns={cols})"
row = con.execute(q).fetchone()
for d, v in zip(con.description, row):
    print(d[0], v)
