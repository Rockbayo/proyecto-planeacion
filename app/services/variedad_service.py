import logging
from typing import Optional
import pandas as pd
from sqlalchemy.orm import Session
from app.core.normalizers import normalizar_color, normalizar_tipo_flor
from app.models.models import Variedad

logger = logging.getLogger(__name__)

def procesar_archivos_variedades(archivos_o_rutas, db: Session):
    """
    Procesa uno o múltiples archivos de Listado de Variedades (ej. Cushion, Daisy, Novelty).
    Actualiza o inserta en la base de datos para garantizar que no existan 'Genéricos'.
    Retorna un diccionario con estadísticas del proceso.
    """
    dfs = []
    
    for f in archivos_o_rutas:
        try:
            df = pd.read_excel(f)
            
            # Normalizar nombres de columnas a minúsculas y sin espacios
            df.columns = [str(c).strip().lower() for c in df.columns]
            
            # Mapeo flexible de columnas esperadas
            col_map = {}
            for c in df.columns:
                if 'variedad' in c:
                    col_map[c] = 'variedad'
                elif 'flor' in c:
                    col_map[c] = 'flor'
                elif 'color' in c:
                    col_map[c] = 'color'
                elif 'estado' in c:
                    col_map[c] = 'estado'
                elif 'tiempo' in c or 'ciclo' in c:
                    col_map[c] = 'tiempodeciclo'
            
            df = df.rename(columns=col_map)
            
            if 'variedad' in df.columns:
                dfs.append(df)
        except Exception as e:
            logger.error(f"Error procesando archivo de variedades: {e}")
            
    if not dfs:
        return {"total": 0, "insertadas": 0, "actualizadas": 0, "error": "No se pudieron leer datos válidos"}
        
    df_total = pd.concat(dfs, ignore_index=True)
    df_total = df_total.dropna(subset=['variedad'])
    
    # Obtener variedades existentes en base de datos
    vars_db = db.query(Variedad).all()
    vars_dict = {v.nombre.strip().lower(): v for v in vars_db}
    
    insertadas = 0
    actualizadas = 0
    
    # Registrar variedades del listado
    for _, row in df_total.iterrows():
        nombre_orig = str(row['variedad']).strip()
        nombre_norm = nombre_orig.lower()
        if not nombre_norm:
            continue
            
        flor = normalizar_tipo_flor(row.get('flor', '')) if pd.notna(row.get('flor')) else 'Desconocida'
        color = normalizar_color(row.get('color', '')) if pd.notna(row.get('color')) else 'Genérico'
        estado_str = str(row.get('estado', 'Activa')).strip().lower()
        activo = (estado_str == 'activa')
        
        # Calcular fenología tentativa por TiempoDeCiclo si está disponible
        dias_ciclo = None
        if 'tiempodeciclo' in row and pd.notna(row['tiempodeciclo']):
            try:
                sem = int(row['tiempodeciclo'])
                dias_ciclo = sem * 7
            except (ValueError, TypeError):
                pass
                
        if nombre_norm in vars_dict:
            var_existente = vars_dict[nombre_norm]
            # Si tiene flor y color válidos, actualizar
            if flor and flor != 'Desconocida':
                var_existente.flor = flor
            if color and color != 'Genérico':
                var_existente.color = color
            var_existente.activo = activo
            if dias_ciclo and var_existente.dia_pico == 0:
                var_existente.dia_pico = dias_ciclo
                var_existente.dia_inicio = max(dias_ciclo - 7, 0)
            actualizadas += 1
        else:
            dia_pico = dias_ciclo if dias_ciclo else 70
            dia_inicio = max(dia_pico - 7, 0)
            nueva_var = Variedad(
                nombre=nombre_orig,
                flor=flor if flor != 'Desconocida' else 'General',
                color=color if color != 'Genérico' else 'Mix',
                dia_pico=dia_pico,
                dia_inicio=dia_inicio,
                aprov_pp=1.0,
                activo=activo
            )
            db.add(nueva_var)
            vars_dict[nombre_norm] = nueva_var
            insertadas += 1
            
    # Guardar archivo consolidado maestro local para persistencia
    try:
        import os
        from app.core.paths import get_data_dir
        master_file = str(get_data_dir() / "ListaDeVariedad_master.xlsx")
        tmp_master = str(get_data_dir() / "ListaDeVariedad_master.tmp.xlsx")
        df_save = df_total.drop_duplicates(subset=['variedad'])
        df_save.to_excel(tmp_master, index=False)
        os.replace(tmp_master, master_file)
    except Exception as e:
        logger.error(f"Error guardando master excel: {e}")

    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    
    total_db = db.query(Variedad).count()
    return {
        "total_en_db": total_db,
        "insertadas": insertadas,
        "actualizadas": actualizadas,
        "total_leidas": len(df_total)
    }


def obtener_ids_variedades_en_operacion(db: Session, sede_id: Optional[str] = None) -> set[int]:
    """Retorna los IDs de variedades con siembra activa EN_PRODUCCION o participación > 0 en MVA."""
    from sqlalchemy import func
    from app.core.database import get_active_sede_id
    from app.models.models import DistribucionMVA, EstadoSiembra, Siembra, Variedad

    sede_norm = str(sede_id or get_active_sede_id() or "CH").strip().upper()
    siembra_ids = {
        int(r[0])
        for r in db.query(Siembra.variedad_id)
        .filter(Siembra.estado == EstadoSiembra.EN_PRODUCCION, Siembra.variedad_id.isnot(None))
        .distinct()
        .all()
        if r[0] is not None
    }
    mva_names = {
        str(r[0]).strip().lower()
        for r in db.query(DistribucionMVA.variedad_nombre)
        .filter(
            DistribucionMVA.porcentaje > 0,
            DistribucionMVA.finca.in_([sede_norm, "ALL"]),
            DistribucionMVA.variedad_nombre.isnot(None),
        )
        .distinct()
        .all()
        if str(r[0] or "").strip()
    }
    if mva_names:
        mva_ids = {
            int(r[0])
            for r in db.query(Variedad.id)
            .filter(func.lower(Variedad.nombre).in_(mva_names))
            .all()
        }
        siembra_ids |= mva_ids
    return siembra_ids


def obtener_variedades_operativas_sede(db: Session, sede_id: Optional[str] = None) -> list[Variedad]:
    """
    Fuente única de variedades operativas activas por sede:
    unión de variedades con Siembra EN_PRODUCCION y variedades con porcentaje > 0 en DistribucionMVA.
    Fallback seguro: si la sede aún no tiene siembras ni MVA configurados, retorna Variedad.activo == True.
    """
    from app.models.models import Variedad

    en_op_ids = obtener_ids_variedades_en_operacion(db, sede_id=sede_id)
    if en_op_ids:
        rows = (
            db.query(Variedad)
            .filter(Variedad.id.in_(en_op_ids))
            .order_by(Variedad.nombre.asc())
            .all()
        )
        if rows:
            return rows
    return (
        db.query(Variedad)
        .filter(Variedad.activo == True)
        .order_by(Variedad.nombre.asc())
        .all()
    )


def obtener_nombres_variedades_operativas_sede(db: Session, sede_id: Optional[str] = None) -> list[str]:
    """Retorna los nombres ordenados de variedades operativas activas de la sede."""
    return [str(v.nombre) for v in obtener_variedades_operativas_sede(db, sede_id=sede_id) if v.nombre]

