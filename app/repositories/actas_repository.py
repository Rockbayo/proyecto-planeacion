"""
Repositorio para Actas de Comité S&OP y Compromisos RACI.
Capa de acceso a datos relacional pura (Clean Architecture).
"""

from typing import List, Dict, Any, Optional
import pandas as pd
from sqlalchemy.orm import Session
from sqlalchemy import text


class ActasRepository:
    """Acceso y persistencia transaccional de Actas S&OP y Compromisos RACI."""

    @staticmethod
    def listar_actas(db: Session) -> pd.DataFrame:
        sql = text("""
        SELECT codigo, fecha, periodo, lider_comite, acuerdos, estado 
        FROM actas_sop 
        ORDER BY id DESC;
        """)
        return pd.read_sql(sql, db.bind)

    @staticmethod
    def listar_compromisos(db: Session) -> pd.DataFrame:
        sql = text("""
        SELECT codigo_acta, compromiso, responsable, aprobador, consultado, informado, fecha_limite, estado, avance_pct 
        FROM actas_sop_compromisos 
        ORDER BY id ASC;
        """)
        return pd.read_sql(sql, db.bind)

    @staticmethod
    def registrar_acta(
        db: Session,
        acta_dict: Dict[str, Any],
        compromiso_dict: Optional[Dict[str, Any]] = None
    ) -> bool:
        insert_acta = text("""
        INSERT INTO actas_sop (codigo, fecha, periodo, lider_comite, asistentes, acuerdos, estado)
        VALUES (:codigo, :fecha, :periodo, :lider_comite, :asistentes, :acuerdos, :estado);
        """)
        db.execute(insert_acta, acta_dict)

        if compromiso_dict and compromiso_dict.get("compromiso", "").strip():
            insert_comp = text("""
            INSERT INTO actas_sop_compromisos 
            (codigo_acta, compromiso, responsable, aprobador, consultado, informado, fecha_limite, estado, avance_pct)
            VALUES (:codigo_acta, :compromiso, :responsable, :aprobador, :consultado, :informado, :fecha_limite, :estado, :avance_pct);
            """)
            db.execute(insert_comp, compromiso_dict)

        db.commit()
        return True
