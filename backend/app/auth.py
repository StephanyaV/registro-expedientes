"""
Autenticación estricta:
- Solo existen las 2 cuentas administradoras predefinidas (sembradas en DB desde .env).
- No hay endpoint de registro público. No hay recuperación de contraseña automática
  (por el nivel de criticidad, el reseteo debe ser un procedimiento manual/offline
  entre los propios administradores, documentado fuera del sistema).
- Contraseñas con bcrypt (via passlib), nunca en texto plano ni siquiera en logs.
- JWT de vida corta (15 min) + refresh token (60 min) en cookies HttpOnly.
- Bloqueo temporal tras intentos fallidos (mitiga fuerza bruta) a nivel de aplicación,
  además del rate-limit global.
"""
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer
from jwt.exceptions import PyJWTError
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Usuario, AuditLog

bearer_scheme = HTTPBearer(auto_error=False)

# Hash "dummy" fijo, calculado una sola vez al importar el módulo, usado para
# igualar el tiempo de respuesta cuando el usuario no existe (mitiga timing attacks).
_DUMMY_HASH = bcrypt.hashpw(b"dummy-para-tiempo-constante", bcrypt.gensalt())

# Bloqueo simple en memoria: {username: (intentos, bloqueado_hasta)}
# En un despliegue multi-worker, esto debe moverse a Redis. Ver DEPLOYMENT_GUIDE.md.
_intentos_fallidos: dict[str, dict] = {}
MAX_INTENTOS = 5
BLOQUEO_MINUTOS = 15


def _preparar_password(password_plano: str) -> bytes:
    """
    bcrypt solo usa los primeros 72 bytes de la contraseña; truncamos de forma
    explícita y consistente (tanto al crear el hash como al verificar) para
    evitar comportamientos distintos entre versiones de la librería.
    """
    return password_plano.encode("utf-8")[:72]


def verificar_password(password_plano: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_preparar_password(password_plano), password_hash.encode("utf-8"))
    except ValueError:
        return False


def hashear_password(password_plano: str) -> str:
    hashed = bcrypt.hashpw(_preparar_password(password_plano), bcrypt.gensalt(rounds=12))
    return hashed.decode("utf-8")


def cuenta_bloqueada(username: str, db: Session | None = None) -> bool:
    ahora = datetime.now(timezone.utc)
    info = _intentos_fallidos.get(username)
    if info:
        bloqueado_hasta = info.get("bloqueado_hasta")
        if info["intentos"] >= MAX_INTENTOS and bloqueado_hasta:
            if ahora < bloqueado_hasta:
                return True
            # Ventana de bloqueo expirada: reiniciar contador para no volver a bloquear al primer fallo.
            _intentos_fallidos.pop(username, None)

    # Verificación compartida entre workers usando audit_log en PostgreSQL.
    if db is not None:
        ventana = (ahora - timedelta(minutes=BLOQUEO_MINUTOS)).replace(tzinfo=None)
        ultimo_ok = (
            db.query(AuditLog.creado_en)
            .filter(AuditLog.accion == "LOGIN_OK", AuditLog.detalle == username)
            .order_by(AuditLog.creado_en.desc())
            .first()
        )
        if ultimo_ok and ultimo_ok[0] and ultimo_ok[0] > ventana:
            ventana = ultimo_ok[0]

        fallos_recientes = (
            db.query(AuditLog)
            .filter(
                AuditLog.accion == "LOGIN_FAIL",
                AuditLog.detalle == username,
                AuditLog.creado_en >= ventana,
            )
            .count()
        )
        if fallos_recientes >= MAX_INTENTOS:
            return True

    return False


def registrar_intento_fallido(username: str):
    ahora = datetime.now(timezone.utc)
    info = _intentos_fallidos.get(username)
    if info and info.get("bloqueado_hasta") and ahora >= info["bloqueado_hasta"]:
        info = None
    if not info:
        info = {"intentos": 0, "bloqueado_hasta": None}
        _intentos_fallidos[username] = info
    info["intentos"] += 1
    if info["intentos"] >= MAX_INTENTOS:
        info["bloqueado_hasta"] = ahora + timedelta(minutes=BLOQUEO_MINUTOS)


def limpiar_intentos(username: str):
    _intentos_fallidos.pop(username, None)


def autenticar_usuario(db: Session, username: str, password: str) -> Usuario | None:
    usuario = db.query(Usuario).filter(Usuario.username == username, Usuario.activo == "1").first()
    if not usuario:
        # Ejecutar verify igual (contra un hash dummy precomputado) para evitar
        # timing attack que revele si el usuario existe.
        bcrypt.checkpw(_preparar_password(password), _DUMMY_HASH)
        return None
    if not verificar_password(password, usuario.password_hash):
        return None
    return usuario


def crear_token(sub: str, minutos: int, tipo: str) -> str:
    ahora = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "tipo": tipo,
        "iat": ahora,
        "exp": ahora + timedelta(minutes=minutos),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def crear_access_token(username: str) -> str:
    return crear_token(username, settings.access_token_expire_minutes, "access")


def crear_refresh_token(username: str) -> str:
    return crear_token(username, settings.refresh_token_expire_minutes, "refresh")


def decodificar_token(token: str, tipo_esperado: str = "access") -> str:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token inválido o expirado")
    if payload.get("tipo") != tipo_esperado:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Tipo de token incorrecto")
    return payload["sub"]


def obtener_usuario_actual(request: Request, db: Session = Depends(get_db)) -> Usuario:
    """
    Lee el access token desde la cookie HttpOnly (no desde localStorage — evita
    exposición del token a XSS). Ver security.py para el set de cookies.
    """
    token = request.cookies.get("access_token")
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No autenticado")
    username = decodificar_token(token, "access")
    usuario = db.query(Usuario).filter(Usuario.username == username, Usuario.activo == "1").first()
    if not usuario:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Usuario no válido")
    return usuario


def registrar_auditoria(db: Session, usuario_id, accion: str, request: Request,
                         entidad: str = None, entidad_id: str = None, detalle: str = None):
    log = AuditLog(
        usuario_id=usuario_id,
        accion=accion,
        entidad=entidad,
        entidad_id=str(entidad_id) if entidad_id else None,
        ip_origen=request.client.host if request.client else None,
        detalle=detalle,
    )
    db.add(log)
    db.commit()
