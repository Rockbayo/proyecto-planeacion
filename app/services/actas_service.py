"""
Servicio de Dominio para Gobernanza de Actas S&OP y Matriz RACI.
Lógica de negocio pura (Clean Architecture - sin streamlit).
"""

from typing import Tuple, Dict, Any, Optional
import pandas as pd
from sqlalchemy.orm import Session
from app.repositories.actas_repository import ActasRepository


def obtener_actas_y_compromisos(db: Session) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna las actas registradas y los compromisos vigentes."""
    df_actas = ActasRepository.listar_actas(db)
    df_comp = ActasRepository.listar_compromisos(db)
    return df_actas, df_comp


def registrar_nueva_acta(
    db: Session,
    codigo: str,
    fecha: str,
    periodo: str,
    lider_comite: str,
    asistentes: str,
    acuerdos: str,
    estado: str,
    compromiso_desc: Optional[str] = None,
    compromiso_resp: Optional[str] = None,
    compromiso_aprob: Optional[str] = None,
    compromiso_fecha: Optional[str] = None
) -> Tuple[bool, str]:
    """Valida y persiste una nueva acta de comité S&OP y su compromiso asociado."""
    if not codigo or not codigo.strip():
        return False, "El código del acta es obligatorio."
    if not acuerdos or not acuerdos.strip():
        return False, "Los acuerdos principales son obligatorios."

    try:
        acta_dict = {
            "codigo": codigo.strip(),
            "fecha": str(fecha),
            "periodo": periodo.strip(),
            "lider_comite": lider_comite.strip(),
            "asistentes": asistentes.strip(),
            "acuerdos": acuerdos.strip(),
            "estado": estado.strip()
        }

        comp_dict = None
        if compromiso_desc and compromiso_desc.strip():
            comp_dict = {
                "codigo_acta": codigo.strip(),
                "compromiso": compromiso_desc.strip(),
                "responsable": (compromiso_resp or "").strip(),
                "aprobador": (compromiso_aprob or "").strip(),
                "consultado": "Comité S&OP",
                "informado": "Planeación Central",
                "fecha_limite": str(compromiso_fecha or ""),
                "estado": "Pendiente",
                "avance_pct": 0.0
            }

        ActasRepository.registrar_acta(db, acta_dict, comp_dict)
        return True, f"Acta '{codigo.strip()}' registrada exitosamente."
    except Exception as e:
        db.rollback()
        return False, f"Error al registrar acta: {str(e)}"
