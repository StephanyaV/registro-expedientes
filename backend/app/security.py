"""
Protecciones transversales:
- CSRF: patrón "double submit cookie" firmado con HMAC. El token va en una
  cookie NO-HttpOnly (para que JS lo pueda leer y reenviarlo en el header)
  y se valida contra el header X-CSRF-Token en cada petición mutante.
- Cabeceras de seguridad (equivalente a Helmet en Node): CSP estricta, HSTS,
  X-Frame-Options, X-Content-Type-Options, Referrer-Policy.
- Cookies de sesión: HttpOnly + Secure + SameSite=Strict, con expiración corta.
"""
import hashlib
import hmac
import secrets

from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware

from .config import settings


def generar_csrf_token() -> str:
    valor = secrets.token_urlsafe(32)
    firma = hmac.new(settings.csrf_secret.encode(), valor.encode(), hashlib.sha256).hexdigest()
    return f"{valor}.{firma}"


def csrf_token_valido(token: str) -> bool:
    try:
        valor, firma = token.rsplit(".", 1)
    except (ValueError, AttributeError):
        return False
    firma_esperada = hmac.new(settings.csrf_secret.encode(), valor.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(firma, firma_esperada)


def set_cookies_sesion(response, access_token: str, refresh_token: str, csrf_token: str):
    secure = settings.environment == "production"
    response.set_cookie(
        "access_token", access_token, httponly=True, secure=secure,
        samesite="strict", max_age=settings.access_token_expire_minutes * 60, path="/",
    )
    response.set_cookie(
        "refresh_token", refresh_token, httponly=True, secure=secure,
        samesite="strict", max_age=settings.refresh_token_expire_minutes * 60, path="/api/auth/refresh",
    )
    # CSRF token: legible por JS a propósito (patrón double-submit), pero
    # SameSite=Strict + Secure igualmente.
    response.set_cookie(
        "csrf_token", csrf_token, httponly=False, secure=secure,
        samesite="strict", max_age=settings.access_token_expire_minutes * 60, path="/",
    )


def borrar_cookies_sesion(response):
    secure = settings.environment == "production"
    response.delete_cookie("access_token", path="/", secure=secure, samesite="strict")
    response.delete_cookie("csrf_token", path="/", secure=secure, samesite="strict")
    # refresh_token fue creada con path="/api/auth/refresh"; debe coincidir exactamente para eliminarse.
    response.delete_cookie("refresh_token", path="/api/auth/refresh", secure=secure, samesite="strict")


async def verificar_csrf(request: Request):
    """Dependency para endpoints mutantes (POST/PUT/PATCH/DELETE)."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    cookie_token = request.cookies.get("csrf_token")
    header_token = request.headers.get("X-CSRF-Token")
    if not cookie_token or not header_token or cookie_token != header_token:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token faltante o inválido")
    if not csrf_token_valido(cookie_token):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "CSRF token inválido")


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; "
            "form-action 'self'"
        )
        if settings.environment == "production":
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
        return response
