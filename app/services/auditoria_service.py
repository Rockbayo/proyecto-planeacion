"""
Servicio Central de Auditoría y Bitácora Transaccional S&OP
Registra y consulta eventos inmutables de autenticación, control de accesos RBAC y operaciones maestras.
Persistido 100% en la tabla 'auditoria_eventos_sop' (SQLite SSOT).
"""

import logging
from datetime import datetime
import pandas as pd
from sqlalchemy.orm import Session
from app.core.database import engine
from app.models.models import AuditoriaEventoSOP, Base

logger = logging.getLogger(__name__)

# Asegurar que la tabla exista
Base.metadata.create_all(bind=engine, tables=[AuditoriaEventoSOP.__table__])


def registrar_evento_auditoria(
    db: Session,
    usuario: str,
    nombre: str,
    rol: str,
    evento: str,
    terminal: str = "127.0.0.1 (Localhost)",
    estado_cuenta: str = "Habilitada",
    estado_token: str = "Token Activo",
    cifrado: str = "Bcrypt (12 rounds)",
    origen: str = "",
) -> AuditoriaEventoSOP:
    """Registra de manera atómica un evento inmutable en la bitácora transaccional."""
    try:
        term_val = f"{terminal} · {origen}" if origen else str(terminal)
        nuevo_evento = AuditoriaEventoSOP(
            usuario=str(usuario),
            nombre=str(nombre),
            rol=str(rol),
            evento=str(evento),
            estado_cuenta=str(estado_cuenta),
            fecha_hora=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            terminal=term_val,
            estado_token=str(estado_token),
            cifrado=str(cifrado)
        )
        db.add(nuevo_evento)
        db.commit()
        db.refresh(nuevo_evento)
        logger.info(f"[AUDITORIA] Registrado evento: {usuario} | {evento}")
        return nuevo_evento
    except Exception as e:
        db.rollback()
        logger.error(f"[AUDITORIA] Error al registrar evento: {e}")
        return None


def obtener_historial_auditoria(db: Session, limit: int = 100) -> pd.DataFrame:
    """Obtiene los eventos recientes de auditoría ordenados cronológicamente descendente."""
    try:
        rows = db.query(AuditoriaEventoSOP).order_by(AuditoriaEventoSOP.id.desc()).limit(limit).all()
        if not rows:
            return pd.DataFrame()

        data = []
        for row in rows:
            data.append({
                "ID": row.id,
                "Usuario": row.usuario,
                "Nombre": row.nombre,
                "Rol Asignado": row.rol,
                "Evento Registrado": row.evento,
                "Estado de Cuenta": row.estado_cuenta,
                "Fecha y Hora": row.fecha_hora,
                "Terminal / Origen": row.terminal,
                "Estado de Token": row.estado_token,
                "Cifrado": row.cifrado
            })
        return pd.DataFrame(data)
    except Exception as e:
        logger.error(f"[AUDITORIA] Error al consultar historial: {e}")
        return pd.DataFrame()
