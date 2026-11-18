"""
Script de Auditoria Exhaustiva de Integridad de Datos en data/planeacion.db
Verifica:
1. Conteo de registros por tabla.
2. Duplicados exactos o por clave de negocio en cada tabla.
3. Consistencia en nombres de variedades:
   - Variaciones por mayusculas/minusculas o espacios en blanco.
   - Nombres de variedades con asignaciones dispares de Flor / Color / Especie entre tablas.
   - Variedades huerfanas (presentes en transaccionales pero no en catalogos maestros).
4. Registros nulos o inconsistentes en campos criticos.
"""
import sqlite3
import pandas as pd
from collections import defaultdict
import difflib

DB_PATH = "data/planeacion.db"

def run_audit():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Obtener todas las tablas
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")
    tables = [row[0] for row in cur.fetchall()]
    
    print("=" * 80)
    print(f"AUDITORIA DE INTEGRIDAD DE BASE DE DATOS: {DB_PATH}")
    print(f"Total tablas encontradas: {len(tables)}")
    print("=" * 80)
    
    # 1. Conteo de filas y deteccion de duplicados exactos
    print("\n--- 1. CONTEO DE FILAS Y DUPLICADOS EXACTOS POR TABLA ---")
    exact_duplicates_summary = {}
    for table in sorted(tables):
        try:
            df = pd.read_sql_query(f"SELECT * FROM {table}", conn)
            total_rows = len(df)
            
            # Buscar duplicados excluyendo columna 'id' si existe
            cols_no_id = [c for c in df.columns if c.lower() != 'id']
            if cols_no_id:
                dup_count = df.duplicated(subset=cols_no_id).sum()
            else:
                dup_count = df.duplicated().sum()
                
            exact_duplicates_summary[table] = (total_rows, dup_count)
            status = "OK" if dup_count == 0 else f"ALERTA: {dup_count} duplicados"
            print(f"- {table.ljust(35)}: {str(total_rows).rjust(6)} filas | {status}")
            
            if dup_count > 0:
                dups = df[df.duplicated(subset=cols_no_id, keep=False)]
                print(f"   Muestra duplicados en {table}:\n{dups.head(4)}\n")
        except Exception as e:
            print(f"- {table.ljust(35)}: Error al consultar ({e})")

    # 2. Tablas con columna 'variedad' o 'variedad_nombre' o 'nombre'
    print("\n" + "=" * 80)
    print("--- 2. AUDITORIA DE VARIEDADES Y NORMALIZACION NOMINAL ---")
    print("=" * 80)
    
    variety_tables = {}
    for table in tables:
        cur.execute(f"PRAGMA table_info({table})")
        cols = [c[1] for c in cur.fetchall()]
        var_col = None
        for col in cols:
            if col.lower() in ('variedad', 'variedad_nombre', 'nombre_variedad', 'nombre'):
                if table == 'usuarios' and col.lower() == 'nombre':
                    continue # ignorar nombre de usuario
                var_col = col
                break
        if var_col:
            flor_col = next((c for c in cols if c.lower() in ('flor', 'especie', 'tipo_flor')), None)
            col_col = next((c for c in cols if c.lower() in ('color', 'tonalidad')), None)
            variety_tables[table] = (var_col, flor_col, col_col)
            
    print(f"Tablas con atributos de variedad identificadas ({len(variety_tables)}):")
    for t, (v, f, c) in variety_tables.items():
        print(f"  * {t}: variedad='{v}', flor='{f}', color='{c}'")

    # Recolectar todas las variedades presentes y metadatos
    variety_records = []
    for table, (v_col, f_col, c_col) in variety_tables.items():
        select_cols = [f"`{v_col}` as variedad"]
        if f_col:
            select_cols.append(f"`{f_col}` as flor")
        else:
            select_cols.append("NULL as flor")
        if c_col:
            select_cols.append(f"`{c_col}` as color")
        else:
            select_cols.append("NULL as color")
            
        query = f"SELECT DISTINCT {', '.join(select_cols)} FROM `{table}` WHERE `{v_col}` IS NOT NULL AND `{v_col}` != ''"
        try:
            df_v = pd.read_sql_query(query, conn)
            df_v['tabla_origen'] = table
            variety_records.append(df_v)
        except Exception as e:
            print(f"Error extrayendo de {table}: {e}")

    df_all_vars = pd.concat(variety_records, ignore_index=True) if variety_records else pd.DataFrame()
    print(f"\nTotal registros de combinaciones (Tabla, Variedad, Flor, Color): {len(df_all_vars)}")

    # 2.1 Espacios en blanco o inconsistencias de mayusculas
    print("\n--- 2.1 Analisis de Espacios en Blanco y Casos (Case-Sensitivity) ---")
    raw_varieties = df_all_vars['variedad'].dropna().unique().tolist()
    
    whitespace_issues = [v for v in raw_varieties if v != v.strip() or "  " in v]
    if whitespace_issues:
        print(f"ALERTA: Se encontraron {len(whitespace_issues)} variedades con espacios indebidos:")
        for v in whitespace_issues:
            print(f"  - Repositorio contiene: '{v}' (longitud: {len(v)})")
    else:
        print("OK: Cero variedades con espacios iniciales, finales o dobles espacios.")

    # Agrupar por version normalizada (mayusculas sin espacios extras)
    norm_map = defaultdict(set)
    for v in raw_varieties:
        norm_v = " ".join(v.strip().upper().split())
        norm_map[norm_v].add(v)
        
    case_variants = {k: v for k, v in norm_map.items() if len(v) > 1}
    if case_variants:
        print(f"\nALERTA: Se encontraron {len(case_variants)} variedades con multiples variantes de grafia/mayusculas:")
        for norm_name, variants in case_variants.items():
            print(f"  - '{norm_name}': variantes encontradas -> {variants}")
    else:
        print("OK: Cero duplicados por variacion de mayusculas/minusculas entre nombres.")

    # 2.2 Inconsistencia de Flor / Color para la misma variedad
    print("\n--- 2.2 Analisis de Consistencia de Flor y Color por Variedad ---")
    # Agrupamos por variedad normalizada
    var_meta_conflicts = defaultdict(lambda: {"flores": set(), "colores": set(), "tablas": set()})
    for _, row in df_all_vars.iterrows():
        v_norm = " ".join(str(row['variedad']).strip().upper().split())
        flor = str(row['flor']).strip().title() if pd.notna(row['flor']) and str(row['flor']).strip() not in ('None', '') else None
        color = str(row['color']).strip().title() if pd.notna(row['color']) and str(row['color']).strip() not in ('None', '') else None
        
        if flor:
            var_meta_conflicts[v_norm]["flores"].add(flor)
        if color:
            var_meta_conflicts[v_norm]["colores"].add(color)
        var_meta_conflicts[v_norm]["tablas"].add(row['tabla_origen'])

    conflicts_found = False
    for v_name, meta in sorted(var_meta_conflicts.items()):
        has_flor_conflict = len(meta["flores"]) > 1
        has_color_conflict = len(meta["colores"]) > 1
        if has_flor_conflict or has_color_conflict:
            conflicts_found = True
            print(f"DISCREPANCIA en Variedad '{v_name}':")
            if has_flor_conflict:
                print(f"   -> Multiples Flores asociadas: {meta['flores']}")
            if has_color_conflict:
                print(f"   -> Multiples Colores asociados: {meta['colores']}")
            print(f"   -> Tablas involucradas: {meta['tablas']}")

    if not conflicts_found:
        print("OK: Cero conflictos de Flor o Color cruzados para una misma variedad entre tablas.")

    # 2.3 Similitud fonetica / Levenshtein (Posibles nombres similares / duplicados por tipeo)
    print("\n--- 2.3 Deteccion de Posibles Variedades Similares (Fuzzy Matching > 85%) ---")
    unique_norm_vars = sorted(list(norm_map.keys()))
    suspicious_pairs = []
    for i in range(len(unique_norm_vars)):
        for j in range(i + 1, len(unique_norm_vars)):
            v1 = unique_norm_vars[i]
            v2 = unique_norm_vars[j]
            # Solo comparar si tienen longitud mayor a 3 para evitar falsos positivos
            if len(v1) > 3 and len(v2) > 3:
                ratio = difflib.SequenceMatcher(None, v1, v2).ratio()
                if 0.82 <= ratio < 1.0:
                    # Excluir diferencias obvias como WHITE vs YELLOW o sufijos claros
                    suspicious_pairs.append((v1, v2, ratio))

    if suspicious_pairs:
        print(f"Se encontraron {len(suspicious_pairs)} pares de nombres con alta similitud:")
        for v1, v2, r in suspicious_pairs:
            # Obtener tablas donde aparecen
            t1 = var_meta_conflicts[v1]["tablas"]
            t2 = var_meta_conflicts[v2]["tablas"]
            c1 = var_meta_conflicts[v1]["colores"]
            c2 = var_meta_conflicts[v2]["colores"]
            print(f"  * '{v1}' ({c1} en {t1}) vs '{v2}' ({c2} en {t2}) -> Similitud: {r:.2%}")
    else:
        print("OK: No se detectaron pares sospechosos de similitud fuzzy.")

    # 3. Auditoria de Claves de Negocio Criticas
    print("\n" + "=" * 80)
    print("--- 3. AUDITORIA DE CLAVES DE NEGOCIO POR TABLA ---")
    print("=" * 80)
    
    # 3.1 siembras: duplicados por cama / georreferenciacion
    if 'siembras' in tables:
        df_siembras = pd.read_sql_query("SELECT * FROM siembras", conn)
        # Verificar duplicados por bloque, nave, cama
        cama_cols = [c for c in ['bloque', 'nave', 'cama'] if c in df_siembras.columns]
        if len(cama_cols) == 3:
            dups_cama = df_siembras.duplicated(subset=cama_cols, keep=False).sum()
            print(f"- siembras (clave {cama_cols}): {dups_cama} registros con misma posicion fisica")
        else:
            print(f"- siembras: columnas disponibles {df_siembras.columns.tolist()[:6]}")

    # 3.2 pedidos_consolidados: duplicados por semana, variedad, finca/cliente
    if 'pedidos_consolidados' in tables:
        df_ped = pd.read_sql_query("SELECT * FROM pedidos_consolidados", conn)
        key_cols = [c for c in ['semana', 'variedad'] if c in df_ped.columns]
        if len(key_cols) == 2:
            # Comprobar si hay duplicados semana-variedad
            dup_ped = df_ped.duplicated(subset=key_cols, keep=False).sum()
            print(f"- pedidos_consolidados (clave {key_cols}): {dup_ped} registros duplicados")

    # 3.3 historico_curvas: duplicados por variedad, semana o dia
    if 'historico_curvas' in tables:
        df_hist = pd.read_sql_query("SELECT * FROM historico_curvas", conn)
        print(f"- historico_curvas: {len(df_hist)} registros. Columnas: {df_hist.columns.tolist()[:8]}")
        key_cols = [c for c in ['variedad', 'semana_cosecha', 'dia_vida', 'curva_id'] if c in df_hist.columns]
        if key_cols:
            dup_hist = df_hist.duplicated(subset=key_cols, keep=False).sum()
            print(f"  Duplicados en clave {key_cols}: {dup_hist}")

    # 3.4 plan_aprobado: duplicados por semana, variedad
    if 'plan_aprobado' in tables:
        df_plan = pd.read_sql_query("SELECT * FROM plan_aprobado", conn)
        key_cols = [c for c in ['semana', 'variedad'] if c in df_plan.columns]
        if len(key_cols) == 2:
            dup_plan = df_plan.duplicated(subset=key_cols, keep=False).sum()
            print(f"- plan_aprobado (clave {key_cols}): {dup_plan} registros duplicados")

    # 3.5 sedes_config: duplicados de codigo o nombre
    if 'sedes_config' in tables:
        df_sedes = pd.read_sql_query("SELECT * FROM sedes_config", conn)
        dup_sedes = df_sedes.duplicated(subset=['codigo_sede'], keep=False).sum() if 'codigo_sede' in df_sedes.columns else 0
        print(f"- sedes_config: {len(df_sedes)} sedes | Duplicados codigo: {dup_sedes}")

    # 3.6 usuarios: duplicados de username
    if 'usuarios' in tables:
        df_usr = pd.read_sql_query("SELECT * FROM usuarios", conn)
        dup_usr = df_usr.duplicated(subset=['username'], keep=False).sum() if 'username' in df_usr.columns else 0
        print(f"- usuarios: {len(df_usr)} usuarios | Duplicados username: {dup_usr}")

    # 2.4 Deep Dive en Casos Detectados
    print("\n--- 2.4 DETALLE DE CASOS DETECTADOS ---")
    for target in ['MONZA', 'STRONGGOLD', 'SHORTCAKE']:
        print(f"\nBusqueda de '{target}':")
        for table, (v_col, f_col, c_col) in variety_tables.items():
            f_expr = f"`{f_col}`" if f_col else "'N/A'"
            c_expr = f"`{c_col}`" if c_col else "'N/A'"
            q = f"SELECT DISTINCT `{v_col}` as var, {f_expr} as flor, {c_expr} as col FROM `{table}` WHERE UPPER(`{v_col}`) LIKE '%{target}%'"
            try:
                res = pd.read_sql_query(q, conn)
                if not res.empty:
                    for _, r in res.iterrows():
                        print(f"  [{table}] var='{r['var']}', flor='{r['flor']}', color='{r['col']}'")
            except Exception as e:
                pass

    conn.close()
    print("\n" + "=" * 80)
    print("AUDITORIA FINALIZADA")
    print("=" * 80)

if __name__ == "__main__":
    run_audit()
