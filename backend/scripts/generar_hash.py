"""
Utilidad de un solo uso para generar el hash bcrypt de la contraseña de un
administrador. Ejecutar LOCALMENTE (nunca en el servidor de producción, y
nunca commitear el resultado a git).

Uso:
    python scripts/generar_hash.py
"""
import getpass
import bcrypt

if __name__ == "__main__":
    password = getpass.getpass("Contraseña del administrador (no se mostrará): ")
    confirmacion = getpass.getpass("Confirma la contraseña: ")
    if password != confirmacion:
        print("Las contraseñas no coinciden.")
        raise SystemExit(1)
    if len(password) < 12:
        print("ADVERTENCIA: se recomienda una contraseña de al menos 12 caracteres, "
              "combinando mayúsculas, minúsculas, números y símbolos.")

    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        # bcrypt solo usa los primeros 72 bytes; recortamos de forma explícita
        # y consistente con lo que hace auth.py al verificar.
        password_bytes = password_bytes[:72]
        print("Nota: la contraseña excede 72 bytes; se usarán solo los primeros 72.")

    hash_resultado = bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12))
    print("\nHash bcrypt (copia este valor a ADMIN*_PASSWORD_HASH en tu .env):\n")
    print(hash_resultado.decode("utf-8"))
