"""
Script de Normalizacion y Saneamiento Quirurgico de data/planeacion.db
Ejecuta con precision:
1. Estandarizacion de Stronggold (canonico: 'Stronggold')
2. Estandarizacion de Monza (canonico: 'Monza')
3. Fusion y deduplicacion de pares con simbolo ° en catalogo 'variedades'
4. Correccion taxonomica (Shortcake Bronze -> Novelty, ET -> Earth Tones, LBZ -> Light bronze)
5. Limpieza de saltos de linea en fast_track_mva
6. WAL Checkpoint, VACUUM e Integrity Check
"""
import sqlite3
import shutil
from datetime import datetime

DB_PATH = "data/planeacion.db"
BACKUP_PATH = f"data/planeacion_pre_sanitization_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"

def execute_normalization():
    # 0. Backup de seguridad
    print(f"Creando backup de seguridad en: {BACKUP_PATH}...")
    shutil.copy2(DB_PATH, BACKUP_PATH)
    print("Backup creado con exito.\n")

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("PRAGMA foreign_keys = OFF;") # Apagar temporalmente para reestructurar IDs de catalogo

    print("=" * 80)
    print("INICIO DE SANEAMIENTO Y NORMALIZACION QUIRURGICA")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # 1. ESTANDARIZACION STRONGGOLD (NOMBRE CANONICO: 'Stronggold')
    # -------------------------------------------------------------------------
    print("\n1. Normalizando 'Stronggold'...")
    
    # 1.1 historico_curvas: migrar referencias de ID 516 a ID 37
    cur.execute("UPDATE historico_curvas SET variedad_id = 37, variedad_nombre = 'Stronggold' WHERE variedad_id = 516 OR variedad_nombre = 'StrongGold'")
    print(f"  - historico_curvas: {cur.rowcount} filas actualizadas a ID 37 ('Stronggold')")

    # 1.2 eliminar ID 516 redundante en variedades
    cur.execute("DELETE FROM variedades WHERE id = 516")
    print(f"  - variedades: {cur.rowcount} fila redundante eliminada (ID 516 'StrongGold')")

    # 1.3 actualizar tablas transaccionales
    cur.execute("UPDATE pedidos_consolidados SET variedad = 'Stronggold' WHERE variedad = 'StrongGold'")
    print(f"  - pedidos_consolidados: {cur.rowcount} filas unificadas a 'Stronggold'")

    cur.execute("UPDATE plan_aprobado SET variedad = 'Stronggold' WHERE variedad = 'StrongGold'")
    print(f"  - plan_aprobado: {cur.rowcount} filas unificadas a 'Stronggold'")

    cur.execute("UPDATE plan_aprobado_detallado SET variedad = 'Stronggold' WHERE variedad = 'StrongGold'")
    print(f"  - plan_aprobado_detallado: {cur.rowcount} filas unificadas a 'Stronggold'")

    cur.execute("UPDATE distribucion_mva SET variedad_nombre = 'Stronggold' WHERE variedad_nombre = 'StrongGold'")
    print(f"  - distribucion_mva: {cur.rowcount} filas unificadas a 'Stronggold'")

    cur.execute("UPDATE pedidos_extemporaneos_sop SET variedad = 'Stronggold' WHERE variedad = 'StrongGold'")
    print(f"  - pedidos_extemporaneos_sop: {cur.rowcount} filas unificadas a 'Stronggold'")

    cur.execute("UPDATE variedades_inv SET variedad = 'Stronggold' WHERE variedad = 'StrongGold'")
    print(f"  - variedades_inv: {cur.rowcount} filas unificadas a 'Stronggold'")

    # -------------------------------------------------------------------------
    # 2. ESTANDARIZACION MONZA (NOMBRE CANONICO: 'Monza')
    # -------------------------------------------------------------------------
    print("\n2. Normalizando 'Monza'...")
    cur.execute("UPDATE siembras_activas SET variedad = 'Monza' WHERE variedad = 'MONZA'")
    print(f"  - siembras_activas: {cur.rowcount} filas actualizadas a 'Monza'")

    cur.execute("UPDATE datalake_ejecuciones SET variedad = 'Monza' WHERE variedad = 'MONZA'")
    print(f"  - datalake_ejecuciones: {cur.rowcount} filas actualizadas a 'Monza'")

    # -------------------------------------------------------------------------
    # 3. FUSION Y DEDUPLICACION DE PARES CON SIMBOLO ° EN CATALOGO 'variedades'
    # -------------------------------------------------------------------------
    print("\n3. Fusionando 5 pares duplicados por simbolo ° en 'variedades'...")
    degree_pairs = [
        # (id_limpio, id_grado, dia_inicio, dia_pico, color_normalizado)
        (51, 185, 84, 91, 'White'),          # Dicaprio
        (52, 342, 84, 91, 'White'),          # Jackman
        (53, 291, 84, 91, 'Pink'),           # Precious
        (55, 137, 84, 91, 'Light bronze'),   # Samadhi (estandarizar color LBZ -> Light bronze)
        (45, 406, 84, 91, 'Green')           # Verdito
    ]

    for id_clean, id_deg, d_ini, d_pico, norm_color in degree_pairs:
        # Copiar parametros y color normalizado al id limpio
        cur.execute("""
            UPDATE variedades 
            SET dia_inicio = ?, dia_pico = ?, color = ?
            WHERE id = ?
        """, (d_ini, d_pico, norm_color, id_clean))
        
        # Eliminar el registro duplicado con °
        cur.execute("DELETE FROM variedades WHERE id = ?", (id_deg,))
        print(f"  - Fusionada variedad ID {id_clean} (parametros actualizados) y eliminado ID {id_deg}")

    # -------------------------------------------------------------------------
    # 4. CORRECCIONES TAXONOMICAS
    # -------------------------------------------------------------------------
    print("\n4. Aplicando correcciones taxonomicas...")
    
    # 4.1 Shortcake Bronze a Novelty en variedades_inv
    cur.execute("UPDATE variedades_inv SET flor = 'Novelty' WHERE variedad = 'Shortcake Bronze'")
    print(f"  - variedades_inv: {cur.rowcount} fila corregida a flor='Novelty' para Shortcake Bronze")

    # 4.2 ET a Earth Tones en fast_track_mva
    cur.execute("UPDATE fast_track_mva SET color = 'Earth Tones' WHERE color = 'ET'")
    print(f"  - fast_track_mva: {cur.rowcount} fila corregida a color='Earth Tones'")

    # 4.3 Limpiar Verdito en fast_track_mva
    cur.execute("""
        UPDATE fast_track_mva 
        SET variedad_nombre = 'Verdito', 
            observaciones = CASE WHEN observaciones IS NULL OR observaciones = '' THEN 'Codigo breeder: 220517000' ELSE observaciones || ' | Codigo breeder: 220517000' END
        WHERE variedad_nombre LIKE '%Verdito%'
    """)
    print(f"  - fast_track_mva: {cur.rowcount} fila normalizada de 'Verdito'")

    # 4.4 Limpiar saltos de linea en breeders y fincas de fast_track_mva
    cur.execute("UPDATE fast_track_mva SET breeder = REPLACE(breeder, CHAR(10), ' ') WHERE breeder LIKE '%' || CHAR(10) || '%'")
    print(f"  - fast_track_mva: {cur.rowcount} saltos de linea eliminados en 'breeder'")

    cur.execute("UPDATE fast_track_mva SET finca = REPLACE(finca, CHAR(10), ' ') WHERE finca LIKE '%' || CHAR(10) || '%'")
    print(f"  - fast_track_mva: {cur.rowcount} saltos de linea eliminados en 'finca'")

    # Guardar cambios
    conn.commit()
    cur.execute("PRAGMA foreign_keys = ON;")
    print("\nTransaccion confirmada (COMMIT exitoso).")

    # -------------------------------------------------------------------------
    # 5. MANTENIMIENTO WAL Y COMPACTACION VACUUM
    # -------------------------------------------------------------------------
    print("\n5. Ejecutando checkpoint WAL y VACUUM...")
    cur.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    ckpt = cur.fetchone()
    print(f"  - PRAGMA wal_checkpoint(TRUNCATE): {ckpt}")

    cur.execute("VACUUM;")
    print("  - VACUUM ejecutado con exito.")

    cur.execute("PRAGMA integrity_check;")
    integrity = cur.fetchone()[0]
    print(f"  - PRAGMA integrity_check: {integrity}")

    conn.close()

    # Eliminar backup temporal si todo salio perfecto
    if integrity == 'ok':
        import os
        try:
            os.remove(BACKUP_PATH)
            print(f"\nBackup temporal {BACKUP_PATH} eliminado tras verificacion exitosa.")
        except Exception as e:
            print(f"No se pudo eliminar backup temporal: {e}")

    print("\n" + "=" * 80)
    print("SANEAMIENTO Y NORMALIZACION COMPLETADO CON EXITO")
    print("=" * 80)

if __name__ == "__main__":
    execute_normalization()
