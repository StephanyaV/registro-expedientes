# Registro de Expedientes

Aplicación web completa (Full-Stack) para el **control, seguimiento y auditoría mensual de expedientes y registros administrativos**, diseñada con enfoque *security-first* y lista para desplegarse en Docker.

> **Nota:** Este repositorio es una plantilla limpia y **no contiene datos reales, credenciales ni información confidencial**. Incluye únicamente el código fuente, la configuración base y los scripts de inicialización.

---

## ¿Qué hace esta aplicación?

- **Gestión CRUD de expedientes:** Alta, edición, consulta y eliminación de registros con número de expediente, carpeta, etapa, referencia/oficio, asunto, estatus (`pendiente`, `en_validacion`, `finalizado`), folio, notas y fecha.
- **Vista mensual con arrastre automático (*carry-over*):** Al navegar mes por mes, el panel muestra los expedientes del mes seleccionado **más** los expedientes de meses anteriores que sigan abiertos (no finalizados ni archivados), destacándolos visualmente.
- **Búsqueda y filtros en tiempo real:** Filtrado reactivo con *debounce* por número de expediente, asunto, carpeta, etapa y periodo mensual.
- **Panel de resumen mensual:** Cálculo agregado directamente en PostgreSQL del total de registros activos y arrastrados por mes y etapa.
- **Bitácora de auditoría (`audit_log`):** Registro inmutable de inicios de sesión (exitosos, fallidos y bloqueados), cierres de sesión, altas, ediciones y eliminaciones con IP de origen y marca de tiempo.

---

## Arquitectura y Stack Tecnológico

| Capa | Tecnología |
| :--- | :--- |
| **Backend / API** | FastAPI + Uvicorn (Python 3.12) |
| **Base de datos** | PostgreSQL 16 + SQLAlchemy 2 + Psycopg 3 |
| **Validación y Auth** | Pydantic v2 + PyJWT + bcrypt + SlowAPI |
| **Frontend** | HTML5, CSS3 y JavaScript Vanilla (sin frameworks externos) |
| **Proxy inverso** | Nginx 1.27 (gzip, caché de estáticos, rate limiting, TLS opcional) |
| **Contenedores** | Docker & Docker Compose con red interna aislada |

---

## Medidas de Seguridad Incluidas

- **Sin registro público de usuarios:** Solo existen las cuentas administradoras sembradas desde variables de entorno (`ADMIN1_*`, `ADMIN2_*`) con contraseñas hasheadas en `bcrypt` (nunca en texto plano).
- **Sesiones en cookies `HttpOnly`:** Access token de corta duración (15 min) y refresh token (60 min) con `HttpOnly`, `Secure` (en producción) y `SameSite=Strict`.
- **Protección CSRF (*Double-Submit Cookie*):** Token firmado con HMAC-SHA256 validado en cada `POST`, `PUT` y `DELETE`.
- **Protección contra fuerza bruta:** Rate limiting en Nginx y en FastAPI (`slowapi`), más bloqueo temporal multi-worker respaldado por `audit_log` y comparación en tiempo constante contra *timing attacks*.
- **Validación *Zero-Trust* en backend:** Todos los campos de entrada pasan por validadores estrictos de Pydantic; el frontend inserta datos únicamente vía `textContent` (defensa en profundidad contra XSS).
- **Cabeceras de seguridad (CSP estricta):** `Content-Security-Policy` sin estilos ni scripts en línea, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy` y `HSTS` en producción.
- **Aislamiento de red en Docker:** PostgreSQL y el backend operan en una red interna (`internal: true`); solo Nginx expone puertos al exterior.

---

## Estructura del Proyecto

```text
registro-expedientes/
├── backend/
│   ├── app/
│   │   ├── auth.py          # JWT, bcrypt, bloqueo multi-worker y auditoría
│   │   ├── config.py        # Configuración vía variables de entorno (pydantic-settings)
│   │   ├── database.py      # Conexión y sesiones SQLAlchemy
│   │   ├── main.py          # Endpoints REST de autenticación, expedientes y resumen
│   │   ├── models.py        # Modelos ORM (Usuario, Expediente, AuditLog)
│   │   ├── schemas.py       # Esquemas y validadores Pydantic
│   │   └── security.py      # CSRF, cookies de sesión y cabeceras HTTP
│   ├── migrations/
│   │   └── 001_indices_rendimiento.sql
│   ├── scripts/
│   │   ├── generar_hash.py  # Utilidad local para generar hashes bcrypt
│   │   └── seed_admins.py   # Siembra inicial de usuarios administradores
│   ├── secrets/             # Aquí se coloca db_password.txt (ignorado por git)
│   ├── .env.example         # Plantilla de variables de entorno
│   ├── Dockerfile
│   ├── init_db.sql
│   └── requirements.txt
├── frontend/
│   ├── index.html           # Pantalla de acceso
│   ├── dashboard.html       # Panel principal
│   └── static/
│       ├── css/style.css
│       └── js/
│           ├── login.js
│           └── app.js
├── nginx/
│   └── nginx.conf           # Proxy inverso, gzip, caché y rate limiting
├── docker-compose.yml
├── deploy.sh.example        # Plantilla de script de despliegue
└── DEPLOYMENT_GUIDE.md      # Guía detallada de hardening y despliegue en VPS
```

---

## Inicio Rápido (Desarrollo Local)

1. **Clona el repositorio:**
   ```bash
   git clone https://github.com/StephanyaV/registro-expedientes.git
   cd registro-expedientes
   ```

2. **Configura los secretos y variables de entorno:**
   ```bash
   cp backend/.env.example backend/.env
   echo "tu_password_seguro_postgres" > backend/secrets/db_password.txt
   ```
   Edita `backend/.env` y reemplaza:
   - `DATABASE_URL` con la misma contraseña de `backend/secrets/db_password.txt`.
   - `JWT_SECRET` y `CSRF_SECRET` con valores generados mediante `openssl rand -hex 32`.
   - `ADMIN1_PASSWORD_HASH` y `ADMIN2_PASSWORD_HASH` generados con:
     ```bash
     python3 backend/scripts/generar_hash.py
     ```

3. **Levanta los servicios con Docker Compose:**
   ```bash
   docker compose up -d --build
   ```

4. **Crea las tablas, índices y cuentas administradoras:**
   ```bash
   docker compose exec backend python -m scripts.seed_admins
   docker compose exec -T db psql -U expedientes_app -d expedientes < backend/migrations/001_indices_rendimiento.sql
   ```

5. **Abre la aplicación en tu navegador:**
   - [http://localhost](http://localhost)

Para despliegue en producción con HTTPS/TLS y hardening de servidor, consulta [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).
