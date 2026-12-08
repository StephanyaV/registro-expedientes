import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column, String, Date, DateTime, Enum, ForeignKey, Text, Index
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from .database import Base


def _utcnow() -> datetime:
    """UTC naive compatible con columnas TIMESTAMP WITHOUT TIME ZONE."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class EstatusProceso(str, enum.Enum):
    """Estatus controlados del ciclo de vida de un expediente."""
    finalizado = "finalizado"
    pendiente = "pendiente"
    en_validacion = "en_validacion"


class TipoDocumento(str, enum.Enum):
    """Clasificación opcional de tipo de registro."""
    expediente = "expediente"
    documento = "documento"
    oficio = "oficio"
    otro = "otro"


class Usuario(Base):
    """
    Cuentas administradoras predefinidas (sembradas vía scripts/seed_admins.py
    desde variables de entorno). No existe auto-registro público.
    """
    __tablename__ = "usuarios"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)  # bcrypt
    activo = Column(String(1), nullable=False, default="1")
    creado_en = Column(DateTime, default=_utcnow)
    ultimo_login = Column(DateTime, nullable=True)


class Expediente(Base):
    __tablename__ = "expedientes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    numero_expediente = Column(String(64), nullable=False, index=True)
    carpeta = Column(String(128), nullable=False)
    tipo_documento = Column(Enum(TipoDocumento), nullable=False, default=TipoDocumento.expediente)
    etapa_procesal = Column(String(128), nullable=True)
    asunto = Column(Text, nullable=True)
    folio = Column(String(128), nullable=True)
    estatus = Column(Enum(EstatusProceso), nullable=False, default=EstatusProceso.pendiente)
    estatus_detalle = Column(String(255), nullable=True)
    fecha = Column(Date, nullable=False)
    notas = Column(Text, nullable=True)
    exh_oficio = Column(Text, nullable=True)

    creado_por = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=False)
    creado_en = Column(DateTime, default=_utcnow)
    actualizado_por = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=True)
    actualizado_en = Column(DateTime, onupdate=_utcnow, nullable=True)

    creador = relationship("Usuario", foreign_keys=[creado_por])

    __table_args__ = (
        Index("ix_expedientes_fecha", "fecha"),
        Index("ix_expedientes_estatus", "estatus"),
        Index("ix_expedientes_creado_en", "creado_en"),
        Index("ix_expedientes_estatus_fecha", "estatus", "fecha"),
    )


class AuditLog(Base):
    """Bitácora inmutable de acciones sensibles (login, creación, edición, borrado)."""
    __tablename__ = "audit_log"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    usuario_id = Column(UUID(as_uuid=True), ForeignKey("usuarios.id"), nullable=True)
    accion = Column(String(64), nullable=False)
    entidad = Column(String(64), nullable=True)
    entidad_id = Column(String(64), nullable=True)
    ip_origen = Column(String(45), nullable=True)
    detalle = Column(Text, nullable=True)
    creado_en = Column(DateTime, default=_utcnow)

    __table_args__ = (
        Index("ix_audit_log_accion_detalle_fecha", "accion", "detalle", "creado_en"),
    )
