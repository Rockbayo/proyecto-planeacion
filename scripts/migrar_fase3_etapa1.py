# -*- coding: utf-8 -*-
"""
Migración FASE 3.0 — ETAPA 1:
Crea las 3 nuevas tablas maestras e índices en data/planeacion.db con idempotencia total.
"""
import sqlite3

def migrar_tablas():
    con = sqlite3.connect('data/planeacion.db')
    cur = con.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS recepcion_diaria_poscosecha (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        fecha TEXT NOT NULL,
        semana_iso TEXT NOT NULL,
        dia_semana INTEGER NOT NULL,
        bloque TEXT NOT NULL,
        variedad TEXT NOT NULL,
        tallos INTEGER NOT NULL,
        fuente_archivo TEXT,
        fecha_carga TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(fecha, bloque, variedad)
    );
    """)

    cur.execute("CREATE INDEX IF NOT EXISTS idx_recep_sem_var ON recepcion_diaria_poscosecha(semana_iso, variedad);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_recep_fecha_bloque ON recepcion_diaria_poscosecha(fecha, bloque);")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS snapshots_proyeccion_per4 (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        semana_corte TEXT NOT NULL,
        semana_objetivo TEXT NOT NULL,
        variedad TEXT NOT NULL,
        tallos_proyectados INTEGER NOT NULL,
        origen TEXT DEFAULT 'M03_AUTO',
        fecha_snapshot TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(semana_corte, semana_objetivo, variedad)
    );
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS perfil_biologico_corte_diario (
        regimen TEXT NOT NULL,
        dia_semana INTEGER NOT NULL,
        peso_pct REAL NOT NULL,
        n_semanas INTEGER NOT NULL,
        fecha_actualizacion TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (regimen, dia_semana)
    );
    """)

    con.commit()

    tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
    indices = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='index';").fetchall()]
    con.close()

    print("Verificación de Tablas:")
    for t in ['recepcion_diaria_poscosecha', 'snapshots_proyeccion_per4', 'perfil_biologico_corte_diario']:
        print(f"  {t}: {'OK' if t in tables else 'FALTA'}")

    print("Verificación de Índices:")
    for idx in ['idx_recep_sem_var', 'idx_recep_fecha_bloque']:
        print(f"  {idx}: {'OK' if idx in indices else 'FALTA'}")

if __name__ == "__main__":
    migrar_tablas()
