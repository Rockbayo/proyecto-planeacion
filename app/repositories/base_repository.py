from typing import Generic, TypeVar, Type, Optional, List
from sqlalchemy.orm import Session
from app.core.database import Base

T = TypeVar("T", bound=Base)

class BaseRepository(Generic[T]):
    """
    Repositorio base genérico para operaciones de persistencia relacional
    siguiendo Clean Architecture y desacoplamiento de capa de datos.
    """
    def __init__(self, session: Session, model_cls: Type[T]):
        self.session = session
        self.model_cls = model_cls

    def get_by_id(self, entity_id: int) -> Optional[T]:
        """Obtiene una entidad por su clave primaria."""
        return self.session.query(self.model_cls).filter(self.model_cls.id == entity_id).first()

    def list_all(self, limit: Optional[int] = None) -> List[T]:
        """Lista todas las entidades con límite opcional."""
        query = self.session.query(self.model_cls)
        if limit:
            query = query.limit(limit)
        return query.all()

    def add(self, entity: T) -> T:
        """Agrega una nueva entidad a la sesión activa (Unit of Work gestiona commit)."""
        self.session.add(entity)
        return entity

    def delete(self, entity: T) -> None:
        """Marca una entidad para eliminación en la sesión activa."""
        self.session.delete(entity)

