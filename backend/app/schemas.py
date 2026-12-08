"""
Validación estricta en backend. El frontend solo se encarga de la UX;
toda validación de seguridad y formato se aplica aquí (política zero-trust).
"""
import re
import uuid
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, field_validator, ConfigDict

# Charset seguro: letras, números, espacios y puntuación básica (., /, -, paréntesis).
SAFE_TEXT_RE = re.compile(r"^[A-Za-zÀ-ÿ0-9ÑñÁÉÍÓÚáéíóú\s\.\,\/\-\(\)]+$")

# Formato genérico de número de expediente: alfanumérico + / - y espacio (ej. "EXP-001/2026").
EXPEDIENTE_RE = re.compile(r"^[A-Za-z0-9/\-\s]{3,64}$")

# Etapas configurables del proceso (puedes adaptarlas a tu flujo de trabajo).
ETAPAS_PROCESALES_VALIDAS = {
    "Inicio",
    "En análisis",
    "En seguimiento",
    "En revisión",
    "Resolución",
    "Cierre",
    "Archivado",
}

ESTATUS_VALIDOS = {"finalizado", "pendiente", "en_validacion"}

TIPOS_DOCUMENTO_VALIDOS = {"expediente", "documento", "oficio", "otro"}


def _reject_dangerous_chars(v: str, field_name: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError(f"{field_name}: no puede estar vacío")
    if len(v) > 500:
        raise ValueError(f"{field_name}: excede longitud máxima (500)")
    if not SAFE_TEXT_RE.match(v):
        raise ValueError(
            f"{field_name}: contiene caracteres no permitidos. "
            "Solo letras, números, espacios y . , / - ( )"
        )
    return v


class ExpedienteCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    numero_expediente: str
    carpeta: str
    tipo_documento: str = "expediente"
    etapa_procesal: Optional[str] = None
    asunto: Optional[str] = None
    folio: Optional[str] = None
    estatus: str
    estatus_detalle: Optional[str] = None
    exh_oficio: Optional[str] = None
    fecha: date
    notas: Optional[str] = None

    @field_validator("numero_expediente")
    @classmethod
    def validar_expediente(cls, v: str) -> str:
        v = v.strip()
        if not EXPEDIENTE_RE.match(v):
            raise ValueError(
                "numero_expediente: formato inválido. Ejemplo válido: 'EXP-001/2026'"
            )
        return v

    @field_validator("carpeta")
    @classmethod
    def validar_carpeta(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("carpeta: no puede estar vacío")
        if len(v) > 128:
            raise ValueError("carpeta: excede longitud máxima (128)")
        return _reject_dangerous_chars(v, "carpeta")

    @field_validator("etapa_procesal")
    @classmethod
    def validar_etapa_procesal(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if v not in ETAPAS_PROCESALES_VALIDAS:
            opciones = ", ".join(sorted(ETAPAS_PROCESALES_VALIDAS))
            raise ValueError(
                f"etapa_procesal: valor no reconocido. Opciones válidas: {opciones}"
            )
        return v

    @field_validator("asunto", "estatus_detalle", "notas")
    @classmethod
    def validar_texto_libre(cls, v: Optional[str], info) -> Optional[str]:
        if v is None or v == "":
            return None
        return _reject_dangerous_chars(v, info.field_name)

    @field_validator("exh_oficio")
    @classmethod
    def validar_exh_oficio(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v.strip() == "":
            return None
        v = v.strip()
        if len(v) > 255:
            raise ValueError("exh_oficio: excede longitud máxima (255)")
        return _reject_dangerous_chars(v, "exh_oficio")

    @field_validator("folio")
    @classmethod
    def validar_folio(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        v = v.strip()
        if len(v) > 128:
            raise ValueError("folio: excede longitud máxima (128)")
        if not SAFE_TEXT_RE.match(v):
            raise ValueError("folio: contiene caracteres no permitidos")
        return v

    @field_validator("estatus")
    @classmethod
    def validar_estatus(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in ESTATUS_VALIDOS:
            raise ValueError(f"estatus: debe ser uno de {sorted(ESTATUS_VALIDOS)}")
        return v

    @field_validator("tipo_documento")
    @classmethod
    def validar_tipo_documento(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in TIPOS_DOCUMENTO_VALIDOS:
            raise ValueError(f"tipo_documento: debe ser uno de {sorted(TIPOS_DOCUMENTO_VALIDOS)}")
        return v

    @field_validator("fecha")
    @classmethod
    def validar_fecha(cls, v: date) -> date:
        hoy = date.today()
        if v.year < 1990:
            raise ValueError("fecha: año fuera de rango razonable")
        if v > hoy:
            raise ValueError("fecha: no puede ser una fecha futura")
        return v


class ExpedienteUpdate(ExpedienteCreate):
    pass


class ExpedienteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    numero_expediente: str
    carpeta: str
    tipo_documento: str
    etapa_procesal: Optional[str]
    asunto: Optional[str]
    folio: Optional[str]
    estatus: str
    estatus_detalle: Optional[str]
    exh_oficio: Optional[str]
    fecha: date
    notas: Optional[str]
    creado_en: datetime


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str

    @field_validator("username")
    @classmethod
    def validar_username(cls, v: str) -> str:
        v = v.strip()
        if not re.match(r"^[A-Za-z0-9_.\-]{3,64}$", v):
            raise ValueError("username inválido")
        return v

    @field_validator("password")
    @classmethod
    def validar_password_len(cls, v: str) -> str:
        if len(v) < 1 or len(v) > 256:
            raise ValueError("password inválido")
        return v
