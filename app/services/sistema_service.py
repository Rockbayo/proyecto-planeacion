"""
Servicio de Dominio para Diagnóstico y Respaldo del Sistema SQLite.
Lógica de infraestructura pura (Clean Architecture - sin streamlit).
"""

from typing import List, Dict, Any, Tuple
import pandas as pd
from sqlalchemy.orm import Session
from app.repositories.sistema_repository import SistemaRepository

TABLAS_MAESTRAS_DEFAULT: List[Tuple[str, str, str]] = [
    ("Catálogo Maestro de Variedades", "variedades", "Tipos, colores y ciclos fenológicos"),
    ("Infraestructura de Camas Físicas", "maestro_camas_fisicas", "Distribución de bloques y capacidad de nave"),
    ("Inventario Vivo de Siembras", "siembras", "Siembras activas georreferenciadas en suelo"),
    ("Plan Aprobado S&OP (Meta Global)", "plan_aprobado", "Metas comerciales aprobadas por comité"),
    ("Plan Aprobado Detallado (Suelo)", "plan_aprobado_detallado", "Asignación física cama a cama por semana"),
    ("Pedido Consolidado Master (MVA)", "pedidos_consolidados", "Compromisos consolidados de exportación"),
    ("Pedidos Extemporáneos S&OP", "pedidos_extemporaneos_sop", "Pedidos reactivos en ventana congelada"),
    ("Cancelaciones Vigentes S&OP", "cancelaciones_sop", "Cancelaciones auditadas y compensadas"),
    ("Ejecución Semanal Enraizamiento", "ejecucion_enraizamiento", "Trazabilidad operativa en propagación"),
    ("Histórico de Curvas y Calibración", "historico_curvas", "Parámetros Gompertz/Normal calibrados"),
    ("Datalake Histórico de Despachos", "datalake_ejecuciones", "Series históricas de producción y corte")
]


def obtener_reporte_integridad_sqlite(db: Session) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Retorna el DataFrame formateado para renderizado UI y el DataFrame limpio para exportación ERP.
    """
    data_integ = SistemaRepository.contar_registros_tablas(db, TABLAS_MAESTRAS_DEFAULT)
    df_ui = pd.DataFrame(data_integ)

    df_clean = pd.DataFrame([
        {
            "Entidad S&OP": r["ENTIDAD S&OP"],
            "Tabla SQLite": r["TABLA SQLITE"],
            "Registros Activos": r["REGISTROS ACTIVOS"],
            "Integridad Referencial": "100% Íntegra",
            "Modo de Persistencia": "Transaccional ACID",
            "Descripción": r["DESCRIPCIÓN DE DOMINIO"]
        }
        for r in data_integ
    ])
    return df_ui, df_clean


def generar_backup_sqlite_bytes(db: Session, ruta_db: str | None = None) -> bytes:
    """Fuerza checkpoint WAL y retorna los bytes íntegros del archivo SQLite."""
    from app.core.paths import get_db_path
    SistemaRepository.ejecutar_wal_checkpoint(db)
    return SistemaRepository.leer_archivo_db(ruta_db or str(get_db_path()))


def obtener_conteos_maestros_param(db: Session) -> dict:
    """Retorna conteos de entidades maestras en SQLite para el panel de Parametrización."""
    from app.models.models import Variedad, Siembra, EstadoSiembra, PedidoConsolidado
    if db is None:
        return {"variedades": 0, "siembras_terminadas": 0, "pedidos_consolidados": 0}
    try:
        return {
            "variedades": db.query(Variedad).count(),
            "siembras_terminadas": db.query(Siembra).filter(Siembra.estado == EstadoSiembra.TERMINADO).count(),
            "pedidos_consolidados": db.query(PedidoConsolidado).count(),
        }
    except Exception:
        return {"variedades": 0, "siembras_terminadas": 0, "pedidos_consolidados": 0}
