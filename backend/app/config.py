"""
Configuración central de la aplicación.
TODO valor sensible se carga desde variables de entorno (.env) — nunca hardcodeado.
"""
import json
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Base de datos ---
    database_url: str = "postgresql+psycopg://expedientes_app:CAMBIA_ESTO@db:5432/expedientes"

    # --- JWT / Sesiones ---
    jwt_secret: str = ""  # obligatorio, sin default real
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_minutes: int = 60

    # --- CSRF ---
    csrf_secret: str = ""

    # --- Cuentas administradoras predefinidas (hashes bcrypt, NO contraseñas planas) ---
    admin1_username: str = ""
    admin1_password_hash: str = ""
    admin2_username: str = ""
    admin2_password_hash: str = ""

    # --- Entorno ---
    environment: str = "production"
    cors_origins_raw: str = Field(default="http://localhost", validation_alias="CORS_ORIGINS")

    @property
    def cors_origins(self) -> list[str]:
        raw = self.cors_origins_raw.strip()
        if raw.startswith("["):
            return json.loads(raw)
        return [o.strip() for o in raw.split(",") if o.strip()]

    # --- Rate limiting ---
    login_rate_limit: str = "5/minute"


settings = Settings()

if not settings.jwt_secret or not settings.csrf_secret:
    raise RuntimeError(
        "JWT_SECRET y CSRF_SECRET son obligatorios. Genera valores aleatorios de 64+ "
        "caracteres (ej. `openssl rand -hex 32`) y colócalos en el archivo .env. "
        "La aplicación NO debe iniciar sin ellos."
    )

if not all([settings.admin1_username, settings.admin1_password_hash,
            settings.admin2_username, settings.admin2_password_hash]):
    raise RuntimeError(
        "Debes definir ADMIN1_USERNAME/ADMIN1_PASSWORD_HASH y "
        "ADMIN2_USERNAME/ADMIN2_PASSWORD_HASH en el .env. Usa scripts/generar_hash.py "
        "para crear el hash bcrypt de cada contraseña — nunca guardes la contraseña en texto plano."
    )
