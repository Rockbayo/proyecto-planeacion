import logging
import sys
import os
import pandas as pd
from datetime import datetime

# Añadir el directorio raíz al path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app.core.database import SessionLocal
from app.core.normalizers import normalizar_color, normalizar_tipo_flor
from app.models.models import Variedad, Ubicacion, Siembra, EstadoSiembra

logger = logging.getLogger(__name__)

def parse_date(date_val):
    if date_val is None or pd.isna(date_val):
        return None
    if isinstance(date_val, datetime):
        return date_val.date()
    if hasattr(date_val, "date") and not isinstance(date_val, str):
        try:
            return date_val.date()
        except Exception:
            pass
    if isinstance(date_val, str):
        s = date_val.split()[0].strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%m/%d/%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        try:
            dt = pd.to_datetime(date_val, dayfirst=True, errors="coerce")
            if pd.notna(dt):
                return dt.date()
        except Exception as exc:
            logger.warning("Fecha de siembra no parseable '%s': %s", date_val, exc)
            return None
    logger.warning("Tipo de fecha de siembra no soportado '%r'", date_val)
    return None

SIEMBRA_ACTIVA_FILENAME = "siembra_activa.xlsx"


def _resolver_ruta_siembra_default() -> str:
    from app.core.paths import get_data_dir, get_resource_path
    activa = get_data_dir() / SIEMBRA_ACTIVA_FILENAME
    if activa.exists():
        return str(activa)
    res_activa = get_resource_path(SIEMBRA_ACTIVA_FILENAME)
    if res_activa.exists():
        return str(res_activa)
    return str(activa)


def ingestar_siembra_actual(file_path: str | None = None) -> int:
    if not file_path:
        file_path = _resolver_ruta_siembra_default()
    logger.info("Iniciando ingesta de '%s'...", file_path)

    if not os.path.exists(file_path):
        logger.error("No se encontró el archivo %s", file_path)
        raise FileNotFoundError(f"No se encontró el archivo {file_path}")

    try:
        df = pd.read_excel(file_path, sheet_name="Export")
    except ValueError as exc:
        xls = pd.ExcelFile(file_path)
        sheet_cands = [s for s in xls.sheet_names if "export" in s.lower() or "siembra" in s.lower()]
        if sheet_cands:
            df = pd.read_excel(file_path, sheet_name=sheet_cands[0])
        else:
            logger.error("La hoja 'Export' no existe en %s. Hojas disponibles: %s", file_path, xls.sheet_names)
            raise ValueError(f"La hoja 'Export' no existe en {file_path}. Hojas disponibles: {xls.sheet_names}") from exc

    db = SessionLocal()
    try:
        # 1. Cargar Variedades Únicas
        logger.info("1. Extrayendo Variedades...")
        variedades_unicas = df[['Variedad', 'Flor', 'Color']].drop_duplicates().dropna(subset=['Variedad'])
        variedad_cache = {}

        for _, row in variedades_unicas.iterrows():
            nombre = str(row['Variedad']).strip()
            if not nombre or nombre.lower() in ('nan', 'none'):
                continue
            flor = normalizar_tipo_flor(row.get('Flor', ''))
            color = normalizar_color(row.get('Color', ''))

            var_db = db.query(Variedad).filter(Variedad.nombre.ilike(nombre)).first()
            if not var_db:
                var_db = Variedad(nombre=nombre, flor=flor, color=color, aprov_pp=1.0)
                db.add(var_db)
                db.flush()
            variedad_cache[nombre] = var_db.id

        # 2. Cargar Ubicaciones Únicas
        logger.info("2. Extrayendo Ubicaciones/Camas...")
        df_valid = df.dropna(subset=['Variedad', 'Fecha de siembra', 'Bloque']).copy()
        df_valid = df_valid[~df_valid['Bloque'].astype(str).str.strip().str.lower().isin(['', 'nan', 'none'])]
        bed_areas = df_valid.groupby(['Sede', 'Bloque', 'Nave', 'Lado', 'Cama'])['Área (m2)'].sum().reset_index()
        ubicacion_cache = {}

        for _, row in bed_areas.iterrows():
            sede = str(row.get('Sede', 'CH')).strip()
            bloque = str(row['Bloque']).strip()
            if not bloque or bloque.lower() in ('nan', 'none'):
                continue
            nave = str(row['Nave']).strip()
            lado = str(row['Lado']).strip()
            cama = str(row['Cama']).strip()
            area = float(row.get('Área (m2)', 0.0))
            if pd.isna(area):
                area = 0.0

            loc_key = f"{sede}-{bloque}-{nave}-{lado}-{cama}"

            ubi_db = db.query(Ubicacion).filter(
                Ubicacion.sede == sede, Ubicacion.bloque == bloque,
                Ubicacion.nave == nave, Ubicacion.lado == lado, Ubicacion.cama == cama
            ).first()

            if not ubi_db:
                ubi_db = Ubicacion(
                    sede=sede, bloque=bloque, nave=nave, lado=lado, cama=cama,
                    area_m2=area, capacidad_plantas=int(area * 87)
                )
                db.add(ubi_db)
                db.flush()
            else:
                ubi_db.area_m2 = area
                ubi_db.capacidad_plantas = int(area * 87)

            ubicacion_cache[loc_key] = ubi_db.id

        # 3. Parsear Lotes Físicos en memoria ANTES de eliminar inventario existente
        nuevas_siembras = []
        for _, row in df.iterrows():
            if pd.isna(row['Variedad']) or pd.isna(row['Fecha de siembra']) or pd.isna(row.get('Bloque')):
                continue

            nombre_var = str(row['Variedad']).strip()
            var_id = variedad_cache.get(nombre_var)

            sede = str(row.get('Sede', 'CH')).strip()
            bloque = str(row['Bloque']).strip()
            if not bloque or bloque.lower() in ('nan', 'none'):
                continue
            nave = str(row['Nave']).strip()
            lado = str(row['Lado']).strip()
            cama = str(row['Cama']).strip()
            loc_key = f"{sede}-{bloque}-{nave}-{lado}-{cama}"
            ubi_id = ubicacion_cache.get(loc_key)

            fecha_siembra = parse_date(row['Fecha de siembra'])

            if var_id and ubi_id and fecha_siembra:
                p_sem = pd.to_numeric(row.get('Plantas sembradas', 0), errors='coerce')
                p_mue = pd.to_numeric(row.get('Plantas muertas', 0), errors='coerce')
                a_lot = pd.to_numeric(row.get('Área (m2)', 0.0), errors='coerce')
                plantas_sembradas = int(p_sem) if pd.notna(p_sem) else 0
                plantas_muertas = int(p_mue) if pd.notna(p_mue) else 0
                area_lote = float(a_lot) if pd.notna(a_lot) else 0.0

                nuevas_siembras.append(Siembra(
                    ubicacion_id=ubi_id,
                    variedad_id=var_id,
                    fecha_siembra=fecha_siembra,
                    area_m2=area_lote,
                    plantas_sembradas=plantas_sembradas,
                    plantas_muertas=plantas_muertas,
                    estado=EstadoSiembra.EN_PRODUCCION
                ))

        if not nuevas_siembras:
            raise ValueError("El archivo de siembra no contiene filas válidas; se conservó el inventario activo en SQLite.")

        logger.info("3. Limpiando inventario anterior y registrando %d Lotes de Siembra Activos...", len(nuevas_siembras))
        ids_b07 = {r[0] for r in db.query(Ubicacion.id).filter(Ubicacion.bloque.in_(["07", "7"])).all()}
        if ids_b07:
            db.query(Siembra).filter(~Siembra.ubicacion_id.in_(ids_b07)).delete(synchronize_session=False)
        else:
            db.query(Siembra).delete()

        db.add_all(nuevas_siembras)
        siembras_agregadas = len(nuevas_siembras)

        db.commit()
        logger.info("Ingesta finalizada: %d Variedades, %d Ubicaciones, %d Lotes sembrados.", len(variedad_cache), len(ubicacion_cache), siembras_agregadas)
        return siembras_agregadas
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    ingestar_siembra_actual()


def _atomic_write_bytes(dest_path: str, content: bytes) -> None:
    tmp_path = f"{dest_path}.tmp"
    with open(tmp_path, "wb") as f:
        f.write(content)
    os.replace(tmp_path, dest_path)


def persistir_siembra_actual_upload(filename: str, content: bytes) -> dict:
    """Persiste de forma atómica el Excel de siembra activa, controla duplicados por SHA-256 e ingesta en SQLite."""
    import hashlib
    import json
    from app.core.database import existe_ingesta_sha256, get_active_sede_id, registrar_ingesta_manifest
    from app.core.paths import get_sede_data_dir

    data_dir = get_sede_data_dir(get_active_sede_id())
    siembra_path = str(data_dir / SIEMBRA_ACTIVA_FILENAME)
    sha256 = hashlib.sha256(content).hexdigest()
    prev = existe_ingesta_sha256("siembra_activa", sha256)

    if prev is not None:
        if not os.path.exists(siembra_path):
            _atomic_write_bytes(siembra_path, content)
        meta_bytes = json.dumps(
            {
                "archivo": prev["filename"],
                "fecha_carga": prev["uploaded_at"],
                "sha256": sha256,
                "filas_procesadas": prev["filas_procesadas"],
            }
        ).encode("utf-8")
        _atomic_write_bytes(str(data_dir / "siembra_upload_meta.json"), meta_bytes)
        logger.info("Re-carga idéntica detectada para siembra_activa (sha256=%s); se omite re-ingesta.", sha256[:12])
        return {
            "duplicado": True,
            "archivo": prev["filename"],
            "fecha_carga": prev["uploaded_at"],
            "filas_procesadas": prev["filas_procesadas"],
            "sha256": sha256,
        }

    _atomic_write_bytes(siembra_path, content)
    filas = ingestar_siembra_actual(siembra_path)
    ts = registrar_ingesta_manifest("siembra_activa", filename, sha256, filas)

    meta_bytes = json.dumps(
        {"archivo": filename, "fecha_carga": ts, "sha256": sha256, "filas_procesadas": filas}
    ).encode("utf-8")
    _atomic_write_bytes(str(data_dir / "siembra_upload_meta.json"), meta_bytes)
    return {
        "duplicado": False,
        "archivo": filename,
        "fecha_carga": ts,
        "filas_procesadas": filas,
        "sha256": sha256,
    }
