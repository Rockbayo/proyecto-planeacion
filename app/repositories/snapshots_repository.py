"""
Repositorio Relacional para Snapshots de Proyección PER4 y Gobernanza S&OP.
Capa de Persistencia Pura (Clean Architecture - 0 dependencias de Streamlit).
Garantiza transaccionalidad ACID y cumplimiento de la regla de Sello Inmutable del Sábado.
"""

import logging
from typing import Dict, Any, List, Optional
from datetime import datetime
from sqlalchemy import text
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class SnapshotInmutableError(Exception):
    """
    Excepción de gobernanza S&OP:
    Se lanza cuando se intenta sobrescribir o modificar un snapshot que ya fue
    sellado formalmente al cierre del sábado (estado_cierre = 'SELLADO_SABADO').
    """
    pass


class SnapshotsRepository:
    """Acceso a datos y gobernanza para `snapshots_proyeccion_per4`."""

    @staticmethod
    def init_columns(db: Session) -> None:
        """Añade de forma idempotente las columnas de gobernanza a `snapshots_proyeccion_per4` si no existen."""
        try:
            # Inspeccionar columnas existentes
            res = db.execute(text("PRAGMA table_info(snapshots_proyeccion_per4);")).fetchall()
            cols = [r[1] for r in res]

            if "estado_cierre" not in cols:
                db.execute(text("ALTER TABLE snapshots_proyeccion_per4 ADD COLUMN estado_cierre TEXT DEFAULT 'PROVISIONAL';"))
                logger.info("Columna 'estado_cierre' agregada a snapshots_proyeccion_per4.")

            if "ultima_actualizacion" not in cols:
                db.execute(text("ALTER TABLE snapshots_proyeccion_per4 ADD COLUMN ultima_actualizacion TIMESTAMP;"))
                logger.info("Columna 'ultima_actualizacion' agregada a snapshots_proyeccion_per4.")

            db.commit()
        except Exception as e:
            db.rollback()
            logger.warning(f"Error verificando columnas de gobernanza en snapshots: {e}")

    @staticmethod
    def sellar_snapshots_vencidos(db: Session, semana_vigente: str) -> int:
        """
        Marca automáticamente como 'SELLADO_SABADO' cualquier snapshot cuya semana_corte sea menor
        a la semana vigente (pasado el sábado de corte de dicha semana).
        """
        sem_vig_clean = str(semana_vigente).strip().upper()
        if not sem_vig_clean.startswith('S'):
            sem_vig_clean = f"S{sem_vig_clean}"

        sql = text("""
        UPDATE snapshots_proyeccion_per4
        SET estado_cierre = 'SELLADO_SABADO',
            ultima_actualizacion = CURRENT_TIMESTAMP
        WHERE semana_corte < :sem_vig
          AND (estado_cierre IS NULL OR estado_cierre != 'SELLADO_SABADO');
        """)
        res = db.execute(sql, {"sem_vig": sem_vig_clean})
        db.commit()
        filas_selladas = res.rowcount or 0
        if filas_selladas > 0:
            logger.info(f"Gobernanza S&OP: Se sellaron {filas_selladas} registros de snapshot previos a {sem_vig_clean}.")
        return filas_selladas

    @staticmethod
    def obtener_estado_snapshot(db: Session, semana_corte: str) -> str:
        """
        Retorna el estado de cierre de una semana_corte:
        'SELLADO_SABADO', 'PROVISIONAL' o 'SIN_REGISTRO'.
        """
        sem_clean = str(semana_corte).strip().upper()
        if not sem_clean.startswith('S'):
            sem_clean = f"S{sem_clean}"

        sql = text("""
        SELECT estado_cierre
        FROM snapshots_proyeccion_per4
        WHERE semana_corte = :sem
        LIMIT 1;
        """)
        row = db.execute(sql, {"sem": sem_clean}).fetchone()
        if not row:
            return "SIN_REGISTRO"
        return str(row[0] or "PROVISIONAL").strip().upper()

    @staticmethod
    def upsert_snapshot_lote(
        db: Session,
        semana_corte: str,
        semana_objetivo: str,
        batch: List[Dict[str, Any]],
        origen: str = "M03_AUTO"
    ) -> Dict[str, Any]:
        """
        Inserta o actualiza las proyecciones W+4 para la semana_corte.
        Valida que si ya está SELLADO_SABADO, bloquee la operación con SnapshotInmutableError.
        """
        sem_corte_clean = str(semana_corte).strip().upper()
        if not sem_corte_clean.startswith('S'):
            sem_corte_clean = f"S{sem_corte_clean}"

        sem_obj_clean = str(semana_objetivo).strip().upper()
        if not sem_obj_clean.startswith('S'):
            sem_obj_clean = f"S{sem_obj_clean}"

        estado_actual = SnapshotsRepository.obtener_estado_snapshot(db, sem_corte_clean)
        if estado_actual == "SELLADO_SABADO":
            msg_err = (
                f"Gobernanza S&OP: La semana {sem_corte_clean} ya cuenta con Sello Inmutable de Sábado "
                f"(SELLADO_SABADO). Queda estrictamente bloqueada cualquier modificación de la foto oficial W+4."
            )
            logger.error(msg_err)
            raise SnapshotInmutableError(msg_err)

        if not batch:
            return {
                "status": "warning",
                "semana_corte": sem_corte_clean,
                "semana_objetivo": sem_obj_clean,
                "registros_guardados": 0,
                "mensaje": "Lote vacío de variedades a congelar."
            }

        upsert_sql = text("""
        INSERT INTO snapshots_proyeccion_per4 
        (semana_corte, semana_objetivo, variedad, tallos_proyectados, origen, estado_cierre, fecha_snapshot, ultima_actualizacion)
        VALUES (:semana_corte, :semana_objetivo, :variedad, :tallos_proyectados, :origen, 'PROVISIONAL', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        ON CONFLICT(semana_corte, semana_objetivo, variedad) DO UPDATE SET
            tallos_proyectados = excluded.tallos_proyectados,
            origen = excluded.origen,
            estado_cierre = 'PROVISIONAL',
            ultima_actualizacion = CURRENT_TIMESTAMP;
        """)

        db.execute(upsert_sql, batch)
        db.commit()

        tot_tallos = sum(b.get("tallos_proyectados", 0) for b in batch)
        return {
            "status": "success",
            "semana_corte": sem_corte_clean,
            "semana_objetivo": sem_obj_clean,
            "registros_guardados": len(batch),
            "tallos_congelados": tot_tallos,
            "estado_cierre": "PROVISIONAL",
            "mensaje": f"Snapshot W+4 actualizado: {len(batch)} variedades ({tot_tallos:,} tallos). Estado: Provisional (Editable hasta Sábado)."
        }

    @staticmethod
    def obtener_resumen_gobernanza_semana(db: Session, semana_corte: str) -> Dict[str, Any]:
        """Retorna detalles para visualización en M02/M03 del estado de gobernanza del snapshot."""
        sem_clean = str(semana_corte).strip().upper()
        if not sem_clean.startswith('S'):
            sem_clean = f"S{sem_clean}"

        sql = text("""
        SELECT 
            COUNT(*) as total_skus,
            COALESCE(SUM(tallos_proyectados), 0) as total_tallos,
            COALESCE(MAX(estado_cierre), 'PROVISIONAL') as estado,
            COALESCE(MAX(ultima_actualizacion), MAX(fecha_snapshot)) as ultima_act,
            COALESCE(MAX(origen), 'M03_AUTO') as origen
        FROM snapshots_proyeccion_per4
        WHERE semana_corte = :sem;
        """)
        row = db.execute(sql, {"sem": sem_clean}).fetchone()
        if not row or row[0] == 0:
            return {
                "tiene_snapshot": False,
                "semana_corte": sem_clean,
                "estado_cierre": "SIN_REGISTRO",
                "badge_texto": "Sin Foto PER4",
                "badge_tipo": "neutral",
                "total_skus": 0,
                "total_tallos": 0,
                "ultima_actualizacion": None,
                "descripcion": f"No se ha registrado snapshot oficial W+4 para {sem_clean}."
            }

        estado = str(row[2] or "PROVISIONAL").strip().upper()
        es_sellado = (estado == "SELLADO_SABADO")
        return {
            "tiene_snapshot": True,
            "semana_corte": sem_clean,
            "estado_cierre": estado,
            "es_sellado": es_sellado,
            "badge_texto": "Sellado Sábado — Inmutable" if es_sellado else "Provisional — Editable hasta Sábado",
            "badge_tipo": "success" if es_sellado else "warning",
            "total_skus": int(row[0]),
            "total_tallos": int(row[1]),
            "ultima_actualizacion": str(row[3]) if row[3] else None,
            "origen": str(row[4]),
            "descripcion": (
                f"Fotografía oficial W+4 sellada el sábado para {sem_clean}. Inmutable."
                if es_sellado else
                f"Fotografía oficial W+4 provisional para {sem_clean}. Editable ante recalibraciones hasta el sábado."
            )
        }
