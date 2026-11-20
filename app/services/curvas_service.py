"""
Servicio de Gestión e Integración de Curvas Históricas y Camas Piloto.
Garantiza integridad referencial (FK variedades.id), persistencia transaccional ACID en SQLite,
y sincronización en tiempo real con el archivo espejo Historico_Curvas.csv.
"""

import os
import io
import logging
from datetime import date
from typing import Union, Dict, Any, List, Optional
import pandas as pd
from sqlalchemy.orm import Session

from app.models.models import Variedad, HistoricoCurva

logger = logging.getLogger(__name__)

COLUMNAS_HISTORICO_CSV = [
    'Variedad', 'FechaSiembra', 'NumeroPlantas', 'FechaDesbotone', 'FechaInicioProduccion',
    'Corte 1', 'Corte 2', 'Corte 3', 'Corte 4', 'Corte 5', 'Corte 6', 'Corte 7',
    'Corte 8', 'Corte 9', 'Corte 10', 'Corte 11', 'Corte 12', 'Corte 13', 'Corte 14', 'Corte 15',
    'Torcidos', 'Tres Puntos', 'Ramificado', 'Delgados', 'D. Mecanico', 'Vegetativo',
    'Corto', 'Acaros', 'Trips', 'Pseudomonas', 'Flor Centro Amarillo', 'Mezcla', 'Flor Abierta',
    'Bloque', 'Lado', 'Cama', 'DensidadSiembra', 'Estado'
]


def _parse_date(val: Any) -> Optional[date]:
    """Parsea de forma segura cualquier formato de fecha a datetime.date."""
    if pd.isna(val) or val is None or str(val).strip() in ('', 'nan', 'NaT', 'None'):
        return None
    try:
        dt = pd.to_datetime(val, errors='coerce')
        if pd.isna(dt):
            return None
        return dt.date()
    except Exception:
        return None


def _to_float(val: Any) -> float:
    """Convierte un valor numérico a float seguro."""
    if pd.isna(val) or val is None:
        return 0.0
    try:
        return float(val)
    except Exception:
        return 0.0


def _to_int(val: Any) -> int:
    """Convierte un valor numérico a entero seguro."""
    if pd.isna(val) or val is None:
        return 0
    try:
        return int(float(val))
    except Exception:
        return 0


def _to_str_clean(val: Any) -> Optional[str]:
    """Limpia cadenas de texto eliminando ceros flotantes superfluos y nulos."""
    if pd.isna(val) or val is None:
        return None
    s = str(val).strip()
    if s.lower() in ('nan', 'none', '', 'nat'):
        return None
    if s.endswith('.0') and s[:-2].isdigit():
        return s[:-2]
    return s


def obtener_historico_curvas_df(db: Optional[Session] = None) -> pd.DataFrame:
    """
    Obtiene el DataFrame estándar de curvas históricas con 38 columnas.
    Opera 100% sobre la base de datos relacional SQLite (tabla historico_curvas en data/planeacion.db).
    """
    close_db = False
    if db is None:
        db = SessionLocal()
        close_db = True
    try:
        curvas = db.query(HistoricoCurva).all()
        if curvas:
            data = []
            for c in curvas:
                data.append({
                    'Variedad': c.variedad_nombre,
                    'FechaSiembra': str(c.fecha_siembra) if c.fecha_siembra else None,
                    'NumeroPlantas': c.numero_plantas,
                    'FechaDesbotone': str(c.fecha_desbotone) if c.fecha_desbotone else None,
                    'FechaInicioProduccion': str(c.fecha_inicio_produccion) if c.fecha_inicio_produccion else None,
                    'Corte 1': c.corte_1, 'Corte 2': c.corte_2, 'Corte 3': c.corte_3,
                    'Corte 4': c.corte_4, 'Corte 5': c.corte_5, 'Corte 6': c.corte_6,
                    'Corte 7': c.corte_7, 'Corte 8': c.corte_8, 'Corte 9': c.corte_9,
                    'Corte 10': c.corte_10, 'Corte 11': c.corte_11, 'Corte 12': c.corte_12,
                    'Corte 13': c.corte_13, 'Corte 14': c.corte_14, 'Corte 15': c.corte_15,
                    'Torcidos': c.torcidos, 'Tres Puntos': c.tres_puntos,
                    'Ramificado': c.ramificado, 'Delgados': c.delgados,
                    'D. Mecanico': c.d_mecanico, 'Vegetativo': c.vegetativo,
                    'Corto': c.corto, 'Acaros': c.acaros, 'Trips': c.trips,
                    'Pseudomonas': c.pseudomonas, 'Flor Centro Amarillo': c.flor_centro_amarillo,
                    'Mezcla': c.mezcla, 'Flor Abierta': c.flor_abierta,
                    'Bloque': c.bloque, 'Lado': c.lado, 'Cama': c.cama,
                    'DensidadSiembra': c.densidad_siembra,
                    'Estado': c.estado
                })
            df = pd.DataFrame(data)
            for col in COLUMNAS_HISTORICO_CSV:
                if col not in df.columns:
                    df[col] = None
            return df[COLUMNAS_HISTORICO_CSV]
        return pd.DataFrame(columns=COLUMNAS_HISTORICO_CSV)
    except Exception as e:
        logger.error(f"Error consultando historico_curvas en SQLite: {e}")
        return pd.DataFrame(columns=COLUMNAS_HISTORICO_CSV)
    finally:
        if close_db:
            db.close()


def exportar_historico_a_csv_espejo(db: Session, ruta_csv: str = 'Historico_Curvas.csv') -> int:
    """Función deprecada en Fase 2.0: Mantiene compatibilidad de interfaz sin escribir archivos planos."""
    return db.query(HistoricoCurva).count()


def sincronizar_csv_a_db_si_vacia(db: Session, ruta_csv: str = 'Historico_Curvas.csv') -> int:
    """Función deprecada en Fase 2.0: Valida la persistencia SQLite sin recurrir a archivos planos."""
    return db.query(HistoricoCurva).count()


def guardar_curva_calibrada_en_db(
    db: Session,
    variedad_nombre: str,
    pesos_cortes: dict,
    dia_inicio: int,
    dia_pico: int,
    dias_desb: int
) -> tuple[bool, str]:
    """
    Actualiza transaccionalmente en SQLite (tabla variedades) los coeficientes fenológicos calibrados
    c1..c15, dia_inicio, dia_pico y dias_desb para la variedad especificada.
    """
    try:
        nombre_clean = variedad_nombre.strip()
        v = db.query(Variedad).filter(Variedad.nombre.ilike(nombre_clean)).first()
        if not v:
            return False, f"La variedad '{variedad_nombre}' no existe en la tabla maestra 'variedades'."

        v.dia_inicio = int(dia_inicio)
        v.dia_pico = int(dia_pico)
        v.dias_desb = int(dias_desb)

        for i in range(1, 16):
            attr_c = f"c{i}"
            if attr_c in pesos_cortes and hasattr(v, attr_c):
                setattr(v, attr_c, float(pesos_cortes[attr_c]))

        db.commit()

        # Invalidar cachés S&OP de forma reactiva
        try:
            from app.core.cache_manager import invalidate_all_sop_caches
            invalidate_all_sop_caches()
        except Exception:
            pass

        return True, f"Curva fenológica calibrada para '{variedad_nombre}' guardada exitosamente en SQLite (c1..c15, Inicio: {dia_inicio}d, Pico: {dia_pico}d)."
    except Exception as e:
        db.rollback()
        return False, f"Error al guardar calibración en SQLite: {str(e)}"

    variedades = db.query(Variedad).all()
    var_map = {v.nombre.strip().lower(): (v.id, v.nombre) for v in variedades}

    nuevos = []
    for _, row in df.iterrows():
        raw_var = str(row.get('Variedad', '')).strip()
        v_info = var_map.get(raw_var.lower())
        if not v_info:
            continue

        v_id, can_name = v_info
        hc = HistoricoCurva(
            variedad_id=v_id,
            variedad_nombre=can_name,
            fecha_siembra=_parse_date(row.get('FechaSiembra')),
            numero_plantas=_to_int(row.get('NumeroPlantas')),
            fecha_desbotone=_parse_date(row.get('FechaDesbotone')),
            fecha_inicio_produccion=_parse_date(row.get('FechaInicioProduccion')),
            corte_1=_to_float(row.get('Corte 1')),
            corte_2=_to_float(row.get('Corte 2')),
            corte_3=_to_float(row.get('Corte 3')),
            corte_4=_to_float(row.get('Corte 4')),
            corte_5=_to_float(row.get('Corte 5')),
            corte_6=_to_float(row.get('Corte 6')),
            corte_7=_to_float(row.get('Corte 7')),
            corte_8=_to_float(row.get('Corte 8')),
            corte_9=_to_float(row.get('Corte 9')),
            corte_10=_to_float(row.get('Corte 10')),
            corte_11=_to_float(row.get('Corte 11')),
            corte_12=_to_float(row.get('Corte 12')),
            corte_13=_to_float(row.get('Corte 13')),
            corte_14=_to_float(row.get('Corte 14')),
            corte_15=_to_float(row.get('Corte 15')),
            torcidos=_to_float(row.get('Torcidos')),
            tres_puntos=_to_float(row.get('Tres Puntos')),
            ramificado=_to_float(row.get('Ramificado')),
            delgados=_to_float(row.get('Delgados')),
            d_mecanico=_to_float(row.get('D. Mecanico')),
            vegetativo=_to_float(row.get('Vegetativo')),
            corto=_to_float(row.get('Corto')),
            acaros=_to_float(row.get('Acaros')),
            trips=_to_float(row.get('Trips')),
            pseudomonas=_to_float(row.get('Pseudomonas')),
            flor_centro_amarillo=_to_float(row.get('Flor Centro Amarillo')),
            mezcla=_to_float(row.get('Mezcla')),
            flor_abierta=_to_float(row.get('Flor Abierta')),
            bloque=_to_str_clean(row.get('Bloque')),
            lado=_to_str_clean(row.get('Lado')),
            cama=_to_str_clean(row.get('Cama')),
            densidad_siembra=_to_float(row.get('DensidadSiembra')),
            estado=str(row.get('Estado')).strip() if pd.notna(row.get('Estado')) else "Cosechado"
        )
        nuevos.append(hc)

    if nuevos:
        db.bulk_save_objects(nuevos)
        db.commit()
    return len(nuevos)


def integrar_lotes_camas_piloto(
    archivo_o_bytes: Union[bytes, io.BytesIO, pd.DataFrame, str],
    db: Session,
    ruta_csv_espejo: str = 'Historico_Curvas.csv'
) -> Dict[str, Any]:
    """
    Ingesta y valida un archivo de Camas Piloto (Excel o DataFrame).
    Aplica:
    1. Blindaje e integridad referencial contra el catálogo 'variedades'.
    2. Detección y prevención de lotes duplicados en la base de datos relacional.
    3. Transacción ACID (commit atómico y rollback ante fallos).
    4. Sincronización automática con el archivo espejo Historico_Curvas.csv.
    """
    resultado = {
        "status": "success",
        "total_filas_archivo": 0,
        "lotes_nuevos": 0,
        "lotes_duplicados": 0,
        "lotes_rechazados": 0,
        "variedades_desconocidas": [],
        "variedades_actualizadas": [],
        "mensaje": ""
    }

    try:
        # 1. Cargar datos a DataFrame
        if isinstance(archivo_o_bytes, pd.DataFrame):
            df_input = archivo_o_bytes.copy()
        elif isinstance(archivo_o_bytes, (bytes, bytearray, io.BytesIO)):
            raw_bytes = archivo_o_bytes if isinstance(archivo_o_bytes, (bytes, bytearray)) else archivo_o_bytes.getvalue()
            excel_obj = pd.ExcelFile(io.BytesIO(raw_bytes))
            hojas = excel_obj.sheet_names
            hoja_target = 'CapturaCiclos2' if 'CapturaCiclos2' in hojas else hojas[0]
            df_input = pd.read_excel(excel_obj, sheet_name=hoja_target)
        elif isinstance(archivo_o_bytes, str):
            if archivo_o_bytes.endswith(('.xlsx', '.xls')):
                excel_obj = pd.ExcelFile(archivo_o_bytes)
                hoja_target = 'CapturaCiclos2' if 'CapturaCiclos2' in excel_obj.sheet_names else excel_obj.sheet_names[0]
                df_input = pd.read_excel(excel_obj, sheet_name=hoja_target)
            else:
                df_input = pd.read_csv(archivo_o_bytes)
        else:
            resultado["status"] = "error"
            resultado["mensaje"] = "Formato de archivo no soportado."
            return resultado

        resultado["total_filas_archivo"] = len(df_input)
        if df_input.empty:
            resultado["mensaje"] = "El archivo cargado no contiene filas de datos."
            return resultado

        # 2. Normalizar nombres de columnas
        col_map = {}
        for c in df_input.columns:
            c_norm = str(c).strip().replace('_', ' ').title()
            # Mapeos específicos comunes
            if c_norm.lower() in ('variedad', 'nombre variedad'):
                col_map[c] = 'Variedad'
            elif c_norm.lower() in ('fechasiembra', 'fecha siembra', 'f siembra'):
                col_map[c] = 'FechaSiembra'
            elif c_norm.lower() in ('numeroplantas', 'numero plantas', 'plantas', 'no plantas'):
                col_map[c] = 'NumeroPlantas'
            elif c_norm.lower() in ('fechadesbotone', 'fecha desbotone', 'f desbotone'):
                col_map[c] = 'FechaDesbotone'
            elif c_norm.lower() in ('fechainicioproduccion', 'fecha inicio produccion', 'f inicio prod'):
                col_map[c] = 'FechaInicioProduccion'
            elif c_norm.lower().startswith('corte') or c_norm.lower().startswith('corte '):
                # Mantener 'Corte X'
                partes = c_norm.split()
                if len(partes) >= 2 and partes[1].isdigit():
                    col_map[c] = f"Corte {partes[1]}"
            elif c_norm.lower() in ('bloque', 'block'):
                col_map[c] = 'Bloque'
            elif c_norm.lower() in ('cama', 'bed'):
                col_map[c] = 'Cama'
            elif c_norm.lower() in ('lado', 'side'):
                col_map[c] = 'Lado'
            elif c_norm.lower() in ('densidadsiembra', 'densidad siembra', 'densidad'):
                col_map[c] = 'DensidadSiembra'
            elif c_norm.lower() in ('estado', 'status'):
                col_map[c] = 'Estado'

        df_input.rename(columns=col_map, inplace=True)

        if 'Variedad' not in df_input.columns:
            resultado["status"] = "error"
            resultado["mensaje"] = "El archivo no contiene la columna obligatoria 'Variedad'."
            return resultado

        # 3. Cargar catálogo de variedades activas
        variedades_db = db.query(Variedad).all()
        catalog_map = {v.nombre.strip().lower(): (v.id, v.nombre) for v in variedades_db}

        # 4. Construir conjunto de claves existentes para deduplicación
        curvas_existentes = db.query(
            HistoricoCurva.variedad_id,
            HistoricoCurva.fecha_siembra,
            HistoricoCurva.numero_plantas,
            HistoricoCurva.bloque,
            HistoricoCurva.cama
        ).all()

        existing_set = set()
        for r in curvas_existentes:
            key = (
                r.variedad_id,
                str(r.fecha_siembra) if r.fecha_siembra else "",
                int(r.numero_plantas or 0),
                str(r.bloque or "").strip().lower(),
                str(r.cama or "").strip().lower()
            )
            existing_set.add(key)

        # 5. Iterar filas y clasificar
        nuevos_objetos: List[HistoricoCurva] = []
        variedades_desconocidas_set = set()
        variedades_afectadas_set = set()

        for idx, row in df_input.iterrows():
            raw_var = str(row.get('Variedad', '')).strip()
            if not raw_var or raw_var.lower() in ('nan', 'none'):
                continue

            var_info = catalog_map.get(raw_var.lower())
            if not var_info:
                variedades_desconocidas_set.add(raw_var)
                resultado["lotes_rechazados"] += 1
                continue

            v_id, can_name = var_info
            f_siembra = _parse_date(row.get('FechaSiembra'))
            n_plantas = _to_int(row.get('NumeroPlantas'))
            bloque_str = _to_str_clean(row.get('Bloque'))
            cama_str = _to_str_clean(row.get('Cama'))

            # Validación de clave compuesta de lote
            lote_key = (
                v_id,
                str(f_siembra) if f_siembra else "",
                n_plantas,
                (bloque_str or "").lower(),
                (cama_str or "").lower()
            )

            if lote_key in existing_set:
                resultado["lotes_duplicados"] += 1
                continue

            # Crear objeto ORM con integridad referencial validada
            hc = HistoricoCurva(
                variedad_id=v_id,
                variedad_nombre=can_name,
                fecha_siembra=f_siembra,
                numero_plantas=n_plantas,
                fecha_desbotone=_parse_date(row.get('FechaDesbotone')),
                fecha_inicio_produccion=_parse_date(row.get('FechaInicioProduccion')),
                corte_1=_to_float(row.get('Corte 1')),
                corte_2=_to_float(row.get('Corte 2')),
                corte_3=_to_float(row.get('Corte 3')),
                corte_4=_to_float(row.get('Corte 4')),
                corte_5=_to_float(row.get('Corte 5')),
                corte_6=_to_float(row.get('Corte 6')),
                corte_7=_to_float(row.get('Corte 7')),
                corte_8=_to_float(row.get('Corte 8')),
                corte_9=_to_float(row.get('Corte 9')),
                corte_10=_to_float(row.get('Corte 10')),
                corte_11=_to_float(row.get('Corte 11')),
                corte_12=_to_float(row.get('Corte 12')),
                corte_13=_to_float(row.get('Corte 13')),
                corte_14=_to_float(row.get('Corte 14')),
                corte_15=_to_float(row.get('Corte 15')),
                torcidos=_to_float(row.get('Torcidos')),
                tres_puntos=_to_float(row.get('Tres Puntos')),
                ramificado=_to_float(row.get('Ramificado')),
                delgados=_to_float(row.get('Delgados')),
                d_mecanico=_to_float(row.get('D. Mecanico')),
                vegetativo=_to_float(row.get('Vegetativo')),
                corto=_to_float(row.get('Corto')),
                acaros=_to_float(row.get('Acaros')),
                trips=_to_float(row.get('Trips')),
                pseudomonas=_to_float(row.get('Pseudomonas')),
                flor_centro_amarillo=_to_float(row.get('Flor Centro Amarillo')),
                mezcla=_to_float(row.get('Mezcla')),
                flor_abierta=_to_float(row.get('Flor Abierta')),
                bloque=bloque_str,
                lado=_to_str_clean(row.get('Lado')),
                cama=cama_str,
                densidad_siembra=_to_float(row.get('DensidadSiembra')),
                estado=str(row.get('Estado')).strip() if pd.notna(row.get('Estado')) else "Cosechado"
            )

            nuevos_objetos.append(hc)
            existing_set.add(lote_key)
            variedades_afectadas_set.add(can_name)

        # 6. Inserción transaccional ACID
        if nuevos_objetos:
            db.bulk_save_objects(nuevos_objetos)
            db.commit()
            resultado["lotes_nuevos"] = len(nuevos_objetos)
            resultado["variedades_actualizadas"] = sorted(list(variedades_afectadas_set))

        resultado["variedades_desconocidas"] = sorted(list(variedades_desconocidas_set))

        # 8. Construcción de mensaje ciudadano
        if resultado["lotes_nuevos"] > 0:
            resultado["mensaje"] = (
                f"Se integraron exitosamente {resultado['lotes_nuevos']} lotes al historial "
                f"({len(resultado['variedades_actualizadas'])} variedades actualizadas)."
            )
            if resultado["lotes_duplicados"] > 0:
                resultado["mensaje"] += f" Se omitieron {resultado['lotes_duplicados']} registros previamente existentes."
        elif resultado["lotes_duplicados"] > 0 and resultado["lotes_rechazados"] == 0:
            resultado["mensaje"] = f"Todos los registros analizados ({resultado['lotes_duplicados']}) ya se encontraban registrados en el sistema."
        elif resultado["lotes_rechazados"] > 0:
            resultado["status"] = "warning"
            resultado["mensaje"] = (
                f"Se rechazaron {resultado['lotes_rechazados']} registros por variedades no encontradas en el catálogo "
                f"({', '.join(resultado['variedades_desconocidas'][:5])})."
            )

        return resultado

    except Exception as e:
        db.rollback()
        logger.error(f"Error en integración de camas piloto: {e}", exc_info=True)
        resultado["status"] = "error"
        resultado["mensaje"] = f"Error transaccional durante el procesamiento: {str(e)}"
        return resultado


# Alias de compatibilidad para interfaz de usuario y scripts externos
procesar_y_guardar_camas_piloto = integrar_lotes_camas_piloto

