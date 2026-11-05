from typing import List, Optional
from sqlalchemy.orm import Session, joinedload
from app.repositories.base_repository import BaseRepository
from app.models.models import Siembra, EstadoSiembra

class SiembraRepository(BaseRepository[Siembra]):
    """
    Repositorio especializado para la entidad Siembra.
    Implementa consultas optimizadas con joinedload para erradicar el problema N+1.
    """
    def __init__(self, session: Session):
        super().__init__(session, Siembra)

    def get_with_relations(self, siembra_id: int) -> Optional[Siembra]:
        """
        Recupera una siembra con sus relaciones de Variedad y Ubicación
        en una sola consulta JOIN, eliminando viajes de ida y vuelta adicionales.
        """
        return (
            self.session.query(Siembra)
            .options(
                joinedload(Siembra.variedad),
                joinedload(Siembra.ubicacion)
            )
            .filter(Siembra.id == siembra_id)
            .first()
        )

    def get_activas_en_produccion(self) -> List[Siembra]:
        """
        Retorna todas las siembras en estado EN_PRODUCCION o PROGRAMADA
        con relaciones pre-cargadas para evaluación fenológica.
        """
        return (
            self.session.query(Siembra)
            .options(
                joinedload(Siembra.variedad),
                joinedload(Siembra.ubicacion)
            )
            .filter(Siembra.estado.in_([EstadoSiembra.EN_PRODUCCION, EstadoSiembra.PROGRAMADA]))
            .all()
        )

    def get_by_ubicacion(self, ubicacion_id: int) -> List[Siembra]:
        """Obtiene el historial de siembras asignadas a una cama o ubicación física."""
        return (
            self.session.query(Siembra)
            .options(joinedload(Siembra.variedad))
            .filter(Siembra.ubicacion_id == ubicacion_id)
            .order_by(Siembra.fecha_siembra.desc())
            .all()
        )

    def get_by_variedad(self, variedad_id: int) -> List[Siembra]:
        """Obtiene siembras activas o históricas filtradas por ID de variedad."""
        return (
            self.session.query(Siembra)
            .options(joinedload(Siembra.ubicacion))
            .filter(Siembra.variedad_id == variedad_id)
            .order_by(Siembra.fecha_siembra.desc())
            .all()
        )

