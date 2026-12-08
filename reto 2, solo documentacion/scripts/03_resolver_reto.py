"""Reto II - Señal fraudulenta: identifica a los abonados que emitieron sin autorización y
calcula la clave (20 primeros hex del SHA-256 de los user_ref ordenados y unidos con '|').

Reglas (cada una se puede desactivar para ver qué cohorte de señuelos filtra):
  partidos   6 últimos partidos FIRST_TEAM_HOME + FINISHED en RECINTO_01
  ventana    start_at <= minute < end_at
  ap_valido  ap_ref pertenece a un sector habilitado de RECINTO_01
  subida     subida del minuto >= 60 000 000 bytes
  ratio      subida >= 4 x bajada
  minutos    >= 10 minutos sospechosos en ese partido
  abonado    users.kind = 'SUBSCRIBER'
  activo     users.status = 'ACTIVE'
  sin_acred  sin acreditación VALID para ese (usuario, partido); REVOKED no autoriza
  partidos3  >= 3 partidos no autorizados

Uso (desde la carpeta del reto):  jsons/.venv/Scripts/python scripts/03_resolver_reto.py
"""
import hashlib
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
DB = HERE.parent / "jsons" / "operaciones.duckdb"
OUT = HERE.parent / "documentacion" / "resultados"

UMBRAL_SUBIDA = 60_000_000
RATIO = 4
MIN_MINUTOS = 10
MIN_PARTIDOS = 3
REGLAS = ["partidos", "ventana", "ap_valido", "subida", "ratio", "minutos",
          "abonado", "activo", "sin_acred", "partidos3"]


def sql_sospechosos(off=(), vinculo="usuario"):
    """SQL de los abonados sospechosos. `off`: reglas desactivadas.
    `vinculo`: 'usuario' usa traffic.user_ref; 'asiento' identifica al abonado por el asiento
    OCCUPIED de su seat_history (como el resolver.js del write-up)."""
    on = lambda r: r not in off
    ev_filter = ("WHERE kind='FIRST_TEAM_HOME' AND venue_id='RECINTO_01' AND status='FINISHED' "
                 "ORDER BY end_at DESC LIMIT 6") if on("partidos") else ""
    ident = "t.user_ref" if vinculo == "usuario" else "m.user_ref"
    join_seat = ("" if vinculo == "usuario" else
                 "JOIN (SELECT DISTINCT h.seat_ref, h.user_ref FROM seat_history h "
                 "JOIN seats s ON s.seat_ref=h.seat_ref AND s.status='OCCUPIED') m ON m.seat_ref=t.seat_ref")
    conds = [f"{ident} IS NOT NULL"]
    if on("ventana"):
        conds.append("t.minute >= p.start_at AND t.minute < p.end_at")
    if on("ap_valido"):
        conds.append("t.ap_ref IN (SELECT ap_ref FROM sectors WHERE venue_id='RECINTO_01' AND enabled)")
    having = []
    if on("subida"):
        having.append(f"sum(t.upload_bytes) >= {UMBRAL_SUBIDA}")
    if on("ratio"):
        having.append(f"sum(t.upload_bytes) >= {RATIO} * sum(t.download_bytes)")
    user_conds = []
    if on("abonado"):
        user_conds.append("u.kind='SUBSCRIBER'")
    if on("activo"):
        user_conds.append("u.status='ACTIVE'")
    acred = ("AND NOT EXISTS (SELECT 1 FROM accreditations a WHERE a.user_ref=pm.user_ref "
             "AND a.event_ref=pm.event_ref AND a.status='VALID')") if on("sin_acred") else ""
    return f"""
    WITH partidos AS (SELECT event_ref, start_at, end_at FROM events {ev_filter}),
    minutos AS (
        SELECT {ident} AS user_ref, t.event_ref, t.minute
        FROM traffic t JOIN partidos p USING (event_ref) {join_seat}
        WHERE {' AND '.join(conds)}
        GROUP BY ALL
        {('HAVING ' + ' AND '.join(having)) if having else ''}),
    por_partido AS (
        SELECT user_ref, event_ref, count(*) AS minutos_sospechosos FROM minutos GROUP BY ALL
        {f'HAVING count(*) >= {MIN_MINUTOS}' if on('minutos') else ''}),
    no_autorizados AS (
        SELECT pm.* FROM por_partido pm JOIN users u USING (user_ref)
        WHERE {' AND '.join(user_conds) or 'TRUE'} {acred})
    SELECT user_ref, count(*) AS partidos, min(minutos_sospechosos) AS min_minutos,
           max(minutos_sospechosos) AS max_minutos
    FROM no_autorizados GROUP BY user_ref
    {f'HAVING count(*) >= {MIN_PARTIDOS}' if on('partidos3') else ''}
    ORDER BY user_ref
    """


def clave(user_refs):
    cadena = "|".join(sorted(user_refs))
    sha = hashlib.sha256(cadena.encode("utf-8")).hexdigest()
    return cadena, sha, sha[:20]


def resolver(con):
    """Devuelve (abonados_df, sha256, clave, señuelos_df, comprobaciones dict)."""
    abonados = con.sql(sql_sospechosos()).df()
    abonados = abonados.merge(
        con.sql("SELECT user_ref, given_name || ' ' || family_name AS nombre, n_seat_history FROM users").df(),
        on="user_ref", how="left")
    acr = con.sql("""SELECT user_ref, count(*) FILTER (status='REVOKED') AS acred_revocadas,
                            count(*) FILTER (status='VALID') AS acred_validas
                     FROM accreditations GROUP BY 1""").df()
    abonados = abonados.merge(acr, on="user_ref", how="left").fillna({"acred_revocadas": 0, "acred_validas": 0}).astype({"acred_revocadas": int, "acred_validas": int})
    base = set(abonados.user_ref)
    cadena, sha, k = clave(base)

    # Señuelos: qué usuarios aparecerían si se quitara cada regla (leave-one-out)
    filas = []
    for r in REGLAS:
        extra = set(con.sql(sql_sospechosos(off=(r,))).df().user_ref) - base
        filas.append({"regla_desactivada": r, "usuarios_extra": len(extra),
                      "ejemplos": ", ".join(sorted(x[:8] for x in extra)[:4])})
    import pandas as pd
    senuelos = pd.DataFrame(filas)

    por_asiento = set(con.sql(sql_sospechosos(vinculo="asiento")).df().user_ref)
    comprob = {
        "abonados": len(base),
        "cadena": cadena,
        "vinculo_por_asiento_igual": por_asiento == base,
        "partidos_objetivo": con.sql("""SELECT event_ref, start_at, end_at FROM events
            WHERE kind='FIRST_TEAM_HOME' AND venue_id='RECINTO_01' AND status='FINISHED'
            ORDER BY end_at DESC LIMIT 6""").df(),
    }
    return abonados, sha, k, senuelos, comprob


def main():
    con = duckdb.connect(str(DB))
    con.execute("SET memory_limit='3GB'")
    abonados, sha, k, senuelos, comprob = resolver(con)
    print("Partidos objetivo:\n", comprob["partidos_objetivo"].to_string(index=False))
    print(f"\nAbonados sospechosos: {comprob['abonados']}")
    print(abonados.to_string(index=False))
    print("\nVínculo por asiento OCCUPIED da el mismo conjunto:", comprob["vinculo_por_asiento_igual"])
    print("\nSeñuelos (usuarios extra si se desactiva cada regla):")
    print(senuelos.to_string(index=False))
    print(f"\nSHA-256: {sha}\nCLAVE:   {k}")

    con.execute("CREATE OR REPLACE TABLE reto_abonados AS SELECT * FROM abonados")
    con.execute("CREATE OR REPLACE TABLE reto_senuelos AS SELECT * FROM senuelos")
    con.close()
    OUT.mkdir(parents=True, exist_ok=True)
    abonados.to_csv(OUT / "reto_abonados.csv", index=False)
    senuelos.to_csv(OUT / "reto_senuelos.csv", index=False)
    cadena, _, _ = clave(abonados.user_ref)
    (OUT / "reto_clave.txt").write_text(
        f"abonados={len(abonados)}\ncadena={cadena}\nsha256={sha}\nclave={k}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
