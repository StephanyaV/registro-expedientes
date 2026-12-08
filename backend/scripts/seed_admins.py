"""
Crea (o actualiza) EXCLUSIVAMENTE las 2 cuentas administradoras predefinidas
a partir de las variables de entorno. No existe ningún otro mecanismo para
crear usuarios en el sistema.

Uso (dentro del contenedor backend o entorno virtual con las mismas env vars):
    python -m scripts.seed_admins
"""
from app.database import SessionLocal, engine, Base
from app.models import Usuario
from app.config import settings

def main():
    Base.metadata.create_all(bind=engine)  # solo para entorno inicial; en prod usar Alembic
    db = SessionLocal()
    try:
        cuentas = [
            (settings.admin1_username, settings.admin1_password_hash),
            (settings.admin2_username, settings.admin2_password_hash),
        ]
        for username, password_hash in cuentas:
            existente = db.query(Usuario).filter(Usuario.username == username).first()
            if existente:
                existente.password_hash = password_hash
                existente.activo = "1"
                print(f"Actualizado: {username}")
            else:
                db.add(Usuario(username=username, password_hash=password_hash, activo="1"))
                print(f"Creado: {username}")
        db.commit()
    finally:
        db.close()

if __name__ == "__main__":
    main()
