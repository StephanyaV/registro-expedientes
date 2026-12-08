import calendar
from datetime import date, datetime, timezone
from typing import Optional
from uuid import UUID

from fastapi import FastAPI, Depends, HTTPException, Request, Response, status, Query
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from sqlalchemy import or_, and_, func, case
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Expediente, Usuario
from .schemas import ExpedienteCreate, ExpedienteUpdate, ExpedienteOut, LoginRequest
from .auth import (
    autenticar_usuario, crear_access_token, crear_refresh_token, decodificar_token,
    obtener_usuario_actual, cuenta_bloqueada, registrar_intento_fallido, limpiar_intentos,
    registrar_auditoria,
)
from .security import (
    SecurityHeadersMiddleware, generar_csrf_token, set_cookies_sesion,
    borrar_cookies_sesion, verificar_csrf,
)

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title="Registro de Expedientes", docs_url=None, redoc_url=None, openapi_url=None)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)

_MESES_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


def _cond_activo(Exp):
    """Expediente no archivado (apto para arrastre/carry-over mensual)."""
    return or_(
        Exp.etapa_procesal.is_(None),
        Exp.etapa_procesal != "Archivado",
    )


def _filtro_mes(Exp, mes: int, anio: int):
    """
    Vista mensual con arrastre (carry-over):
      - Expedientes cuya fecha cae dentro del mes/año solicitado.
      - Expedientes de meses anteriores que aún no están en 'Archivado' ni 'finalizado'.
    """
    primer_dia = date(anio, mes, 1)
    ultimo_dia = date(anio, mes, calendar.monthrange(anio, mes)[1])

    cond_arrastrado = and_(
        Exp.fecha < primer_dia,
        _cond_activo(Exp),
        Exp.estatus != "finalizado",
    )

    return or_(
        and_(Exp.fecha >= primer_dia, Exp.fecha <= ultimo_dia),
        cond_arrastrado,
    )


# ---------------------------------------------------------------------------
# AUTENTICACIÓN
# ---------------------------------------------------------------------------

@app.post("/api/auth/login")
@limiter.limit(settings.login_rate_limit)
def login(request: Request, response: Response, datos: LoginRequest, db: Session = Depends(get_db)):
    if cuenta_bloqueada(datos.username, db):
        registrar_auditoria(db, None, "LOGIN_BLOQUEADO", request, detalle=datos.username)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Cuenta bloqueada temporalmente por múltiples intentos fallidos. Intenta más tarde.",
        )

    usuario = autenticar_usuario(db, datos.username, datos.password)
    if not usuario:
        registrar_intento_fallido(datos.username)
        registrar_auditoria(db, None, "LOGIN_FAIL", request, detalle=datos.username)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas")

    limpiar_intentos(datos.username)
    usuario.ultimo_login = datetime.now(timezone.utc).replace(tzinfo=None)
    access = crear_access_token(usuario.username)
    refresh = crear_refresh_token(usuario.username)
    csrf = generar_csrf_token()
    set_cookies_sesion(response, access, refresh, csrf)
    registrar_auditoria(db, usuario.id, "LOGIN_OK", request, detalle=usuario.username)
    return {"ok": True, "username": usuario.username}


@app.post("/api/auth/refresh")
def refresh_token(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get("refresh_token")
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sin sesión activa")
    username = decodificar_token(token, "refresh")
    usuario = db.query(Usuario).filter(Usuario.username == username, Usuario.activo == "1").first()
    if not usuario:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario no válido")
    access = crear_access_token(usuario.username)
    csrf = generar_csrf_token()
    set_cookies_sesion(response, access, token, csrf)
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db),
           usuario: Usuario = Depends(obtener_usuario_actual)):
    borrar_cookies_sesion(response)
    registrar_auditoria(db, usuario.id, "LOGOUT", request)
    return {"ok": True}


# ---------------------------------------------------------------------------
# EXPEDIENTES (sesión válida requerida; mutaciones requieren CSRF)
# ---------------------------------------------------------------------------

@app.get("/api/expedientes", response_model=list[ExpedienteOut])
def listar_expedientes(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(obtener_usuario_actual),
    mes: Optional[int] = Query(None, ge=1, le=12, description="Mes 1-12"),
    anio: Optional[int] = Query(None, ge=1990, le=2100, description="Año"),
    carpeta: Optional[str] = Query(None, max_length=128),
    estatus: Optional[str] = Query(None, max_length=32),
    etapa_procesal: Optional[str] = Query(None, max_length=128),
    q: Optional[str] = Query(None, max_length=128, description="Búsqueda en expediente y asunto"),
    fecha_desde: Optional[date] = None,
    fecha_hasta: Optional[date] = None,
    excluir_finalizado: bool = Query(False, description="Si true, omite estatus=finalizado"),
    limit: int = Query(100, le=500),
    offset: int = Query(0, ge=0),
):
    consulta = db.query(Expediente)

    if mes and anio:
        consulta = consulta.filter(_filtro_mes(Expediente, mes, anio))
    else:
        if fecha_desde:
            consulta = consulta.filter(Expediente.fecha >= fecha_desde)
        if fecha_hasta:
            consulta = consulta.filter(Expediente.fecha <= fecha_hasta)

    if carpeta:
        consulta = consulta.filter(Expediente.carpeta.ilike(f"%{carpeta}%"))
    if estatus:
        consulta = consulta.filter(Expediente.estatus == estatus)
    if etapa_procesal:
        consulta = consulta.filter(Expediente.etapa_procesal == etapa_procesal)
    if q:
        like = f"%{q}%"
        consulta = consulta.filter(
            or_(
                Expediente.numero_expediente.ilike(like),
                Expediente.asunto.ilike(like),
            )
        )
    if excluir_finalizado:
        consulta = consulta.filter(Expediente.estatus != "finalizado")
    return consulta.order_by(Expediente.creado_en.desc()).offset(offset).limit(limit).all()


@app.post("/api/expedientes", response_model=ExpedienteOut, status_code=201, dependencies=[Depends(verificar_csrf)])
def crear_expediente(
    datos: ExpedienteCreate, request: Request, db: Session = Depends(get_db),
    usuario: Usuario = Depends(obtener_usuario_actual),
):
    registro = Expediente(**datos.model_dump(), creado_por=usuario.id)
    db.add(registro)
    db.commit()
    db.refresh(registro)
    registrar_auditoria(db, usuario.id, "CREATE", request, "expediente", registro.id)
    return registro


@app.put("/api/expedientes/{expediente_id}", response_model=ExpedienteOut, dependencies=[Depends(verificar_csrf)])
def actualizar_expediente(
    expediente_id: UUID, datos: ExpedienteUpdate, request: Request,
    db: Session = Depends(get_db), usuario: Usuario = Depends(obtener_usuario_actual),
):
    registro = db.query(Expediente).filter(Expediente.id == expediente_id).first()
    if not registro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    for campo, valor in datos.model_dump().items():
        setattr(registro, campo, valor)
    registro.actualizado_por = usuario.id
    db.commit()
    db.refresh(registro)
    registrar_auditoria(db, usuario.id, "UPDATE", request, "expediente", registro.id)
    return registro


@app.delete("/api/expedientes/{expediente_id}", status_code=204, dependencies=[Depends(verificar_csrf)])
def eliminar_expediente(
    expediente_id: UUID, request: Request, db: Session = Depends(get_db),
    usuario: Usuario = Depends(obtener_usuario_actual),
):
    registro = db.query(Expediente).filter(Expediente.id == expediente_id).first()
    if not registro:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Expediente no encontrado")
    db.delete(registro)
    db.commit()
    registrar_auditoria(db, usuario.id, "DELETE", request, "expediente", expediente_id)


# ---------------------------------------------------------------------------
# DASHBOARD — resumen mensual con carry-over
# ---------------------------------------------------------------------------

@app.get("/api/dashboard/resumen")
def resumen_dashboard(
    db: Session = Depends(get_db),
    usuario: Usuario = Depends(obtener_usuario_actual),
    mes: Optional[int] = Query(None, ge=1, le=12),
    anio: Optional[int] = Query(None, ge=1990, le=2100),
    excluir_finalizado: bool = Query(False, description="Si true, omite estatus=finalizado"),
):
    hoy = date.today()
    m = mes or hoy.month
    a = anio or hoy.year

    primer_dia = date(a, m, 1)
    ultimo_dia = date(a, m, calendar.monthrange(a, m)[1])

    cond_arrastrado = and_(
        Expediente.fecha < primer_dia,
        _cond_activo(Expediente),
        Expediente.estatus != "finalizado",
    )
    cond_del_mes = and_(
        Expediente.fecha >= primer_dia,
        Expediente.fecha <= ultimo_dia,
    )

    filtros = [or_(cond_del_mes, cond_arrastrado)]
    if excluir_finalizado:
        filtros.append(Expediente.estatus != "finalizado")

    etapa_col = func.coalesce(Expediente.etapa_procesal, "Sin etapa")
    filas = (
        db.query(
            etapa_col.label("etapa"),
            func.count().label("conteo"),
            func.sum(case((cond_arrastrado, 1), else_=0)).label("arrastrados"),
        )
        .filter(*filtros)
        .group_by(etapa_col)
        .all()
    )

    conteo_etapa: dict[str, int] = {}
    total = 0
    carry_over = 0
    for etapa, conteo, arrastrados in filas:
        conteo_etapa[etapa] = conteo
        total += conteo
        carry_over += int(arrastrados or 0)

    return {
        "total": total,
        "carry_over": carry_over,
        "por_etapa_procesal": conteo_etapa,
        "mes": m,
        "anio": a,
        "nombre_mes": _MESES_ES[m - 1],
    }


@app.get("/api/health")
def health():
    return {"status": "ok"}
