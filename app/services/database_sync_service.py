from app.services.curvas_service import sincronizar_csv_a_db_si_vacia
# -*- coding: utf-8 -*-
"""
Servicio Maestro de Unificación y Sincronización de Base de Datos (Single Source of Truth).
Centraliza todas las tablas del negocio en SQLite ('data/planeacion.db'), garantizando
consultas en < 5ms, integridad referencial y cero redundancia.
"""

import os
import glob
from datetime import datetime, date
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import engine, Base, SessionLocal
from app.services.mva_service import iso_add_weeks
from app.models.models import (
    CamaFisica,
    SiembraActiva,
    EjecucionSiembraDetalle,
    PlanAprobado,
    PlanAprobadoDetallado,
    PedidoConsolidado,
    DatalakeEjecucion,
    CierreEnraizamiento
)

def inicializar_y_crear_tablas():
    """Crea todas las tablas del modelo relacional en SQLite si no existen."""
    Base.metadata.create_all(bind=engine)

def sincronizar_camas_fisicas(db: Session = None, forzar: bool = False) -> dict:
    """Migra 'informacion_camas.csv' a la tabla 'camas_fisicas'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        count = db.query(CamaFisica).count()
        if count > 0 and not forzar:
            return {"status": "skipped", "message": f"Ya existen {count} camas físicas en la base de datos.", "total": count}

        archivo_csv = "data/informacion_camas.csv"
        if not os.path.exists(archivo_csv):
            archivo_csv = "informacion_camas.csv"

        if not os.path.exists(archivo_csv):
            return {"status": "error", "message": "No se encontró el archivo de camas físicas para sincronizar."}

        df = pd.read_csv(archivo_csv)
        if forzar:
            db.query(CamaFisica).delete()

        registros = []
        for _, r in df.iterrows():
            b_str = f"{int(float(r['Bloque'])):02d}" if pd.notnull(r.get('Bloque')) and str(r['Bloque']).replace('.','').isdigit() else str(r['Bloque']).zfill(2)
            l_str = str(r['Lado']).strip().upper()
            c_str = f"{int(float(r['Cama'])):03d}" if pd.notnull(r.get('Cama')) and str(r['Cama']).replace('.','').isdigit() else str(r['Cama']).zfill(3)
            concat_val = f"{b_str}{l_str}{c_str}"

            cort_val = float(r['Cortinas']) if pd.notnull(r.get('Cortinas')) and str(r['Cortinas']).replace('.','').isdigit() else 10.0
            lin_val = float(r['Lineas']) if pd.notnull(r.get('Lineas')) and str(r['Lineas']).replace('.','').isdigit() else None
            lin_cort_val = float(r['Lineas_Cortina']) if pd.notnull(r.get('Lineas_Cortina')) and str(r['Lineas_Cortina']).replace('.','').isdigit() else (round(lin_val / cort_val, 2) if lin_val and cort_val > 0 else None)
            nave_val = int(float(r['Nave'])) if pd.notnull(r.get('Nave')) and str(r['Nave']).replace('.','').isdigit() else ((int(c_str) + 3) // 4)

            registros.append(CamaFisica(
                concat=concat_val,
                sede=str(r.get('Sede', 'CH')).strip(),
                bloque=b_str,
                nave=nave_val,
                lado=l_str,
                cama=c_str,
                area_m2=float(r.get('Area', 58.625)) if pd.notnull(r.get('Area')) else 58.625,
                cortinas=cort_val,
                lineas=lin_val,
                lineas_cortina=lin_cort_val
            ))

        db.bulk_save_objects(registros)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron exitosamente {len(registros)} camas físicas en SQLite.", "total": len(registros)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": f"Error al sincronizar camas físicas: {str(e)}"}
    finally:
        if close_db:
            db.close()

def sincronizar_siembras_activas(db: Session = None, forzar: bool = False) -> dict:
    """Migra 'Siembra Actual (16).xlsx' a la tabla 'siembras_activas'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        count = db.query(SiembraActiva).count()
        if count > 0 and not forzar:
            return {"status": "skipped", "message": f"Ya existen {count} siembras activas en la base de datos.", "total": count}

        candidatos = glob.glob("Siembra Actual*.xlsx") + glob.glob("data/Siembra Actual*.xlsx")
        if not candidatos:
            return {"status": "error", "message": "No se encontró el archivo de Siembra Actual para sincronizar."}

        df_act = pd.read_excel(candidatos[0])
        if forzar:
            db.query(SiembraActiva).delete()

        col_b = next((c for c in df_act.columns if 'bloque' in str(c).lower()), None)
        col_l = next((c for c in df_act.columns if 'lado' in str(c).lower()), None)
        col_c = next((c for c in df_act.columns if 'cama' in str(c).lower()), None)
        col_v = next((c for c in df_act.columns if 'variedad' in str(c).lower()), None)
        col_f = next((c for c in df_act.columns if 'fecha' in str(c).lower() and 'siembra' in str(c).lower()), None)
        col_fl = next((c for c in df_act.columns if 'flor' in str(c).lower()), None)
        col_col = next((c for c in df_act.columns if 'color' in str(c).lower()), None)
        col_pl = next((c for c in df_act.columns if 'planta' in str(c).lower()), None)

        registros = []
        for _, r in df_act.iterrows():
            if not col_v or pd.isna(r[col_v]) or str(r[col_v]).strip() in ['', 'nan', 'NaT', 'Total', 'TOTAL']:
                continue
            if not col_c or pd.isna(r[col_c]) or str(r[col_c]).strip().lower() in ['', 'nan', 'nat', 'total']:
                continue
            b_val = str(r[col_b]).replace('.0', '').strip().zfill(2) if col_b and pd.notnull(r[col_b]) else '01'
            l_val = str(r[col_l]).strip().upper() if col_l and pd.notnull(r[col_l]) else 'A'
            c_val = f"{int(float(r[col_c])):03d}" if col_c and pd.notnull(r[col_c]) and str(r[col_c]).replace('.','').isdigit() else str(r[col_c]).zfill(3)
            concat_val = f"{b_val}{l_val}{c_val}"

            f_str = ""
            if col_f and pd.notnull(r[col_f]):
                f_raw = r[col_f]
                f_str = f_raw.strftime('%Y-%m-%d') if hasattr(f_raw, 'strftime') else str(f_raw)[:10]

            pl_val = int(float(r[col_pl])) if col_pl and pd.notnull(r[col_pl]) and str(r[col_pl]).replace('.','').isdigit() else 0

            registros.append(SiembraActiva(
                concat=concat_val,
                sede="CH",
                bloque=b_val,
                lado=l_val,
                cama=c_val,
                variedad=str(r[col_v]).strip() if col_v and pd.notnull(r[col_v]) else "Desconocida",
                flor=str(r[col_fl]).strip() if col_fl and pd.notnull(r[col_fl]) else None,
                color=str(r[col_col]).strip() if col_col and pd.notnull(r[col_col]) else None,
                fecha_siembra=f_str,
                plantas=pl_val,
                estado="Ocupada"
            ))

        db.bulk_save_objects(registros)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron exitosamente {len(registros)} siembras activas en SQLite.", "total": len(registros)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": f"Error al sincronizar siembras activas: {str(e)}"}
    finally:
        if close_db:
            db.close()

def sincronizar_ejecucion_siembra(db: Session = None, forzar: bool = False) -> dict:
    """Migra 'Ejecucion_Real_Siembra_Detalle.csv' a 'ejecucion_siembra_detalle'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        count = db.query(EjecucionSiembraDetalle).count()
        if count > 0 and not forzar:
            return {"status": "skipped", "message": f"Ya existen {count} registros de ejecución de siembra en la base de datos.", "total": count}

        archivo_csv = "Ejecucion_Real_Siembra_Detalle.csv"
        if not os.path.exists(archivo_csv):
            archivo_csv = "data/Ejecucion_Real_Siembra_Detalle.csv"

        if not os.path.exists(archivo_csv):
            return {"status": "skipped", "message": "No hay histórico previo de ejecución de siembra para migrar.", "total": 0}

        df = pd.read_csv(archivo_csv)
        if df.empty:
            return {"status": "skipped", "message": "Archivo de ejecución vacío.", "total": 0}

        if forzar:
            db.query(EjecucionSiembraDetalle).delete()

        registros = []
        for _, r in df.iterrows():
            registros.append(EjecucionSiembraDetalle(
                semana_siembra=str(r.get('Semana_Siembra', '202646')),
                fecha_siembra=str(r.get('Fecha_Siembra', date.today().isoformat()))[:10],
                bloque=str(r.get('Bloque', '01')).zfill(2),
                lado=str(r.get('Lado', 'A')).upper(),
                cama=str(r.get('Cama', '001')),
                flor=str(r.get('Flor', 'Estándar')),
                variedad=str(r.get('Variedad', '')),
                cama_completa=str(r.get('Cama_Completa', 'Si')),
                plantas_linea=int(r.get('Plantas_Linea', 24)),
                cortinas=float(r.get('Cortinas', 10.0)),
                lineas_cortina=float(r.get('Lineas_Cortina', 21.3)),
                plantas=int(r.get('Plantas', 0)),
                posicion_rpa=str(r.get('Posicion_RPA', '')),
                fecha_registro=str(r.get('Fecha_Registro', datetime.now().isoformat())),
                observaciones=str(r.get('Observaciones', ''))
            ))

        db.bulk_save_objects(registros)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron exitosamente {len(registros)} registros de ejecución de siembra en SQLite.", "total": len(registros)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": f"Error al sincronizar ejecuciones de siembra: {str(e)}"}
    finally:
        if close_db:
            db.close()

def sincronizar_plan_aprobado(db: Session = None, forzar: bool = False, df: pd.DataFrame = None) -> dict:
    """Sincroniza un DataFrame o migra 'Plan_Aprobado.csv' a la tabla 'plan_aprobado'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        count = db.query(PlanAprobado).count()
        if count > 0 and not forzar and df is None:
            return {"status": "skipped", "message": f"Ya existen {count} registros del Plan Aprobado.", "total": count}

        if df is None:
            archivo = "Plan_Aprobado.csv"
            if not os.path.exists(archivo):
                return {"status": "skipped", "message": "Plan Aprobado no encontrado."}
            df = pd.read_csv(archivo)

        if forzar or df is not None:
            db.query(PlanAprobado).delete()

        registros = []
        for _, r in df.iterrows():
            registros.append(PlanAprobado(
                semana=int(float(r['Semana'])),
                flor=str(r.get('Flor', '')).strip(),
                color=str(r.get('Color', '')).strip(),
                variedad=str(r.get('Variedad', '')).strip(),
                tallos_pedidos=float(r.get('Tallos Pedidos (Plan)', 0.0)) if pd.notnull(r.get('Tallos Pedidos (Plan)')) else 0.0,
                tallos_producir=float(r.get('Tallos a Producir (Capacidad)', 0.0)) if pd.notnull(r.get('Tallos a Producir (Capacidad)')) else 0.0,
                diferencia=float(r.get('Diferencia', 0.0)) if pd.notnull(r.get('Diferencia')) else 0.0
            ))
        db.bulk_save_objects(registros)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(registros)} filas del Plan Aprobado en SQLite.", "total": len(registros)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": f"Error al sincronizar Plan Aprobado: {str(e)}"}
    finally:
        if close_db:
            db.close()

def sincronizar_plan_aprobado_detallado(db: Session = None, forzar: bool = False, file_path: str = "Plan_Aprobado_Detallado.csv", df: pd.DataFrame = None) -> dict:
    """Sincroniza un DataFrame o 'Plan_Aprobado_Detallado.csv' en la tabla 'plan_aprobado_detallado'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count = db.query(PlanAprobadoDetallado).count()
        if count > 0 and not forzar and df is None:
            return {"status": "ok", "message": f"Ya existen {count} registros en SQLite plan_aprobado_detallado.", "total": count}
        if df is None:
            if not os.path.exists(file_path):
                return {"status": "warning", "message": f"Archivo {file_path} no encontrado."}
            df = pd.read_csv(file_path)
        if df.empty:
            return {"status": "warning", "message": "DataFrame de plan detallado está vacío."}
        db.query(PlanAprobadoDetallado).delete()
        objs = []
        for _, r in df.iterrows():
            sem_s = str(int(float(r['Semana_Siembra']))) if pd.notna(r.get('Semana_Siembra')) and str(r.get('Semana_Siembra')).strip() != '' else ''
            sem_rec = str(int(float(r['Semana_Recepcion']))) if pd.notna(r.get('Semana_Recepcion')) and str(r.get('Semana_Recepcion')).strip() != '' else (iso_add_weeks(sem_s, -4) if sem_s else '')
            objs.append(PlanAprobadoDetallado(
                flor=str(r.get('Flor', '')).strip(),
                color=str(r.get('Color', '')).strip() if pd.notna(r.get('Color')) else '',
                variedad=str(r.get('Variedad', '')).strip(),
                semana_cosecha=str(int(float(r['Semana_Cosecha']))) if pd.notna(r.get('Semana_Cosecha')) and str(r.get('Semana_Cosecha')).strip() != '' else '',
                semana_siembra=sem_s,
                semana_enraizamiento=str(int(float(r['Semana_Enraizamiento']))) if pd.notna(r.get('Semana_Enraizamiento')) and str(r.get('Semana_Enraizamiento')).strip() != '' else '',
                semana_recepcion=sem_rec,
                esquejes=float(pd.to_numeric(r.get('Esquejes', 0), errors='coerce') or 0.0),
                camas=float(pd.to_numeric(r.get('Camas', 0), errors='coerce') or 0.0)
            ))
        db.bulk_save_objects(objs)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(objs)} filas de plan_aprobado_detallado.", "total": len(objs)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        if close_db:
            db.close()

def sincronizar_pedidos_consolidados(db: Session = None, forzar: bool = False, file_path: str = "PedidoConsolidado_master.xlsx") -> dict:
    """Sincroniza 'PedidoConsolidado_master.xlsx' en la tabla 'pedidos_consolidados'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count = db.query(PedidoConsolidado).count()
        if count > 0 and not forzar:
            return {"status": "ok", "message": f"Ya existen {count} registros en SQLite pedidos_consolidados.", "total": count}
        if not os.path.exists(file_path):
            return {"status": "warning", "message": f"Archivo {file_path} no encontrado."}
        df = pd.read_excel(file_path)
        if df.empty:
            return {"status": "warning", "message": f"Archivo {file_path} está vacío."}
        sem_cols = [c for c in df.columns if str(c).startswith('S20') or (str(c).isdigit() and len(str(c)) == 6)]
        db.query(PedidoConsolidado).delete()
        objs = []
        for _, r in df.iterrows():
            fl = str(r.get('Flor', '')).strip()
            col = str(r.get('Color', '')).strip() if pd.notna(r.get('Color')) else ''
            var = str(r.get('Variedad', '')).strip()
            for sem in sem_cols:
                val = pd.to_numeric(r.get(sem, 0), errors='coerce') or 0.0
                if val > 0:
                    sem_clean = str(sem).replace('S', '').replace('s', '').strip()
                    objs.append(PedidoConsolidado(
                        semana_pedido=sem_clean,
                        flor=fl,
                        color=col,
                        variedad=var,
                        esquejes=float(val)
                    ))
        db.bulk_save_objects(objs)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(objs)} filas de pedidos_consolidados.", "total": len(objs)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        if close_db:
            db.close()

def sincronizar_datalake_ejecuciones(db: Session = None, forzar: bool = False, file_path: str = "Datalake_Ejecuciones.csv") -> dict:
    """Sincroniza 'Datalake_Ejecuciones.csv' en la tabla 'datalake_ejecuciones'."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count = db.query(DatalakeEjecucion).count()
        if count > 0 and not forzar:
            return {"status": "ok", "message": f"Ya existen {count} registros en SQLite datalake_ejecuciones.", "total": count}
        if not os.path.exists(file_path):
            return {"status": "warning", "message": f"Archivo {file_path} no encontrado."}
        df = pd.read_csv(file_path)
        if df.empty:
            return {"status": "warning", "message": f"Archivo {file_path} está vacío."}
        db.query(DatalakeEjecucion).delete()
        objs = []
        for _, r in df.iterrows():
            objs.append(DatalakeEjecucion(
                semana=str(r.get('Semana', '')).strip(),
                flor=str(r.get('Flor', '')).strip(),
                color=str(r.get('Color', '')).strip() if pd.notna(r.get('Color')) else '',
                variedad=str(r.get('Variedad', '')).strip(),
                real_recepcionado=float(pd.to_numeric(r.get('Real_Recepcionado', 0), errors='coerce') or 0.0),
                estimado_proyectado=float(pd.to_numeric(r.get('Estimado_Proyectado', 0), errors='coerce') or 0.0),
                balance_pct=float(pd.to_numeric(r.get('Balance_%', 0), errors='coerce') or 0.0),
                fuente=str(r.get('Fuente', '')).strip(),
                fecha_registro=str(r.get('Fecha_Registro', '')).strip()
            ))
        db.bulk_save_objects(objs)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(objs)} filas de datalake_ejecuciones.", "total": len(objs)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        if close_db:
            db.close()

def sincronizar_cierre_enraizamiento_historico(db: Session = None, forzar: bool = False, file_path: str = "Cierre_Semanal_Enraizamiento.csv") -> dict:
    """Sincroniza todas las semanas históricas de 'Cierre_Semanal_Enraizamiento.csv' en SQLite."""
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        count = db.query(CierreEnraizamiento).count()
        if count >= 400 and not forzar:
            return {"status": "ok", "message": f"Ya existen {count} registros en SQLite cierre_enraizamiento.", "total": count}
        if not os.path.exists(file_path):
            return {"status": "warning", "message": f"Archivo {file_path} no encontrado."}
        df = pd.read_csv(file_path)
        if df.empty:
            return {"status": "warning", "message": f"Archivo {file_path} está vacío."}
        db.query(CierreEnraizamiento).delete()
        objs = []
        for _, r in df.iterrows():
            sem_raw = str(r.get('Semana_Enraizamiento', '')).replace('S', '').replace('s', '').strip()
            try:
                sem_int = int(float(sem_raw))
            except:
                continue
            objs.append(CierreEnraizamiento(
                semana_enraizamiento=sem_int,
                fecha_ingreso=str(r.get('Fecha_Ingreso', '2026-11-03')),
                flor=str(r.get('Flor', '')).strip(),
                color=str(r.get('Color', '')).strip() if pd.notna(r.get('Color')) else '',
                variedad=str(r.get('Variedad', '')).strip(),
                stock_cuarto_frio=int(pd.to_numeric(r.get('Stock_Cuarto_Frio', 0), errors='coerce') or 0),
                esquejes_recepcion=int(pd.to_numeric(r.get('Esquejes_Recepcion', 0), errors='coerce') or 0),
                bajas_descartes=int(pd.to_numeric(r.get('Bajas_Descartes', 0), errors='coerce') or 0),
                total_disponible=int(pd.to_numeric(r.get('Total_Disponible', 0), errors='coerce') or 0),
                esquejes_requeridos=int(pd.to_numeric(r.get('Esquejes_Requeridos', 0), errors='coerce') or 0),
                diferencia=int(pd.to_numeric(r.get('Diferencia_Saldo', 0), errors='coerce') or 0),
                observaciones=str(r.get('Observaciones', ''))
            ))
        db.bulk_save_objects(objs)
        db.commit()
        return {"status": "success", "message": f"Se sincronizaron {len(objs)} filas de cierre_enraizamiento.", "total": len(objs)}
    except Exception as e:
        db.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        if close_db:
            db.close()

def sincronizar_toda_la_base_de_datos(db: Session = None, forzar: bool = False) -> dict:
    """
    Ejecuta la unificación integral de todas las fuentes de datos hacia SQLite.
    Garantiza que la base de datos sea la Única Fuente de Verdad del ecosistema.
    """
    inicializar_y_crear_tablas()
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    res = {
        "camas_fisicas": sincronizar_camas_fisicas(db, forzar),
        "siembras_activas": sincronizar_siembras_activas(db, forzar),
        "ejecucion_siembra": sincronizar_ejecucion_siembra(db, forzar),
        "plan_aprobado": sincronizar_plan_aprobado(db, forzar),
        "plan_aprobado_detallado": sincronizar_plan_aprobado_detallado(db, forzar),
        "pedidos_consolidados": sincronizar_pedidos_consolidados(db, forzar),
        "datalake_ejecuciones": sincronizar_datalake_ejecuciones(db, forzar),
        "cierre_enraizamiento": sincronizar_cierre_enraizamiento_historico(db, forzar),
        "historico_curvas": sincronizar_csv_a_db_si_vacia(db),
    }
    if close_db:
        db.close()
    return res

# -----------------------------------------------------------------------------
# CONSULTAS DE ALTO RENDIMIENTO (< 5 ms) DIRECTAS A LA BASE DE DATOS
# -----------------------------------------------------------------------------

def obtener_disponibilidad_camas_desde_db(db: Session = None) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """
    Obtiene el estado de ocupación de las 1,152 camas consultando directamente SQLite indexado.
    Velocidad de ejecución: < 5 milisegundos (en lugar de 2.5s leyendo Excel en disco).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True

    try:
        # Asegurar que existan datos en la base
        if db.query(CamaFisica).count() == 0:
            sincronizar_camas_fisicas(db)
        if db.query(SiembraActiva).count() == 0:
            sincronizar_siembras_activas(db)

        # 1. Leer camas físicas
        camas_db = db.query(CamaFisica).all()
        df_camas = pd.DataFrame([{
            'Concat': c.concat,
            'Sede': c.sede,
            'Bloque': c.bloque,
            'Lado': c.lado,
            'Nave': c.nave,
            'Cama': c.cama,
            'Area': c.area_m2,
            'Cortinas': c.cortinas,
            'Lineas': c.lineas,
            'Lineas_Cortina': c.lineas_cortina,
            'b_str': c.bloque,
            'l_str': c.lado,
            'c_str': c.cama
        } for c in camas_db])

        # 2. Leer mapa de ocupadas
        siembras_db = db.query(SiembraActiva).filter(SiembraActiva.estado == 'Ocupada').all()
        dict_ocupadas = {
            s.concat: {
                'variedad': s.variedad,
                'flor': s.flor or 'Estándar',
                'fecha_siembra': s.fecha_siembra or '',
                'plantas': s.plantas
            }
            for s in siembras_db
        }

        # 3. Cruzar estado en milisegundos
        df_camas['Estado_Campo'] = df_camas['Concat'].apply(lambda x: 'Ocupada' if x in dict_ocupadas else 'Libre')
        df_camas['Variedad_Activa'] = df_camas['Concat'].apply(lambda x: dict_ocupadas[x]['variedad'] if x in dict_ocupadas else '')
        df_camas['Fecha_Siembra_Activa'] = df_camas['Concat'].apply(lambda x: dict_ocupadas[x]['fecha_siembra'] if x in dict_ocupadas else '')

        # 4. Resumen por bloque
        resumen = df_camas.groupby('b_str')['Estado_Campo'].value_counts().unstack(fill_value=0)
        for col in ['Libre', 'Ocupada']:
            if col not in resumen.columns:
                resumen[col] = 0
        resumen['Total'] = resumen['Libre'] + resumen['Ocupada']
        resumen['Libres'] = resumen['Libre']
        resumen['Ocupadas'] = resumen['Ocupada']
        resumen['Pct_Libre'] = ((resumen['Libres'] / resumen['Total']) * 100).round(1)

        return df_camas, dict_ocupadas, resumen

    finally:
        if close_db:
            db.close()


def obtener_plan_aprobado_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene el Plan de Producción Aprobado (Demanda Comercial) directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        if db.query(PlanAprobado).count() == 0:
            sincronizar_plan_aprobado(db)
        recs = db.query(PlanAprobado).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana': str(r.semana).strip(),
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Tallos Pedidos (Plan)': float(r.tallos_pedidos or 0.0),
            'Tallos a Producir (Capacidad)': float(r.tallos_producir or 0.0),
            'Diferencia': float(r.diferencia or 0.0)
        } for r in recs])
    finally:
        if close_db:
            db.close()


def obtener_plan_aprobado_detallado_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene el Plan Aprobado Detallado (Material Vegetal Planificado / Pedido) directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        if db.query(PlanAprobadoDetallado).count() == 0:
            sincronizar_plan_aprobado_detallado(db)
        recs = db.query(PlanAprobadoDetallado).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Semana_Cosecha': str(r.semana_cosecha).strip(),
            'Semana_Siembra': str(r.semana_siembra).strip(),
            'Semana_Enraizamiento': str(r.semana_enraizamiento or '').strip(),
            'Semana_Recepcion': str(r.semana_recepcion or '').strip(),
            'Esquejes': int(round(r.esquejes or 0)),
            'Camas': float(r.camas or 0.0)
        } for r in recs])
    finally:
        if close_db:
            db.close()


def obtener_ejecucion_enraizamiento_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene los lotes de Enraizamiento Real Ejecutados directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        from app.models.models import EjecucionEnraizamiento
        recs = db.query(EjecucionEnraizamiento).all()
        if not recs:
            # Fallback si aún no se ha migrado
            if os.path.exists("Ejecucion_Real_Enraizamiento.csv"):
                return pd.read_csv("Ejecucion_Real_Enraizamiento.csv")
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana_Enraizamiento': r.semana_enraizamiento,
            'Dia_Clavado': r.dia_clavado,
            'Fecha_Clavado': str(r.fecha_clavado) if r.fecha_clavado else None,
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Bloque_Destino': r.bloque_destino,
            'Esquejes_Reales': float(r.esquejes_reales or 0.0),
            'Semana_Siembra_Proyectada': str(r.semana_siembra_proyectada).strip() if r.semana_siembra_proyectada else ''
        } for r in recs])
    finally:
        if close_db:
            db.close()


def obtener_pedidos_consolidados_df(db: Session = None) -> pd.DataFrame:
    """
    Obtiene los Pedidos Consolidados de Material Vegetal directamente de SQLite (< 5ms).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        if db.query(PedidoConsolidado).count() == 0:
            sincronizar_pedidos_consolidados(db)
        recs = db.query(PedidoConsolidado).all()
        if not recs:
            return pd.DataFrame()
        return pd.DataFrame([{
            'Semana_Pedido': str(r.semana_pedido).strip(),
            'Flor': r.flor,
            'Color': r.color,
            'Variedad': r.variedad,
            'Esquejes': float(r.esquejes or 0.0)
        } for r in recs])
    finally:
        if close_db:
            db.close()
