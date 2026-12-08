# Guía de Despliegue y Hardening — Sistema de Expedientes

Guía paso a paso para llevar la aplicación a producción de forma segura,
desde un servidor limpio. Pensada para un sistema privado, de un solo
tenant, con dos usuarios administradores.

## 1. Elección del VPS

Dado que es un sistema de baja concurrencia (2 usuarios) pero alta
criticidad (datos legales confidenciales), prioriza **aislamiento y
control** sobre escalabilidad masiva:

| Proveedor | Por qué | Plan orientativo |
|---|---|---|
| **Hetzner Cloud** | Excelente relación precio/rendimiento, datacenters en EU/US, snapshots baratos, firewall a nivel de proveedor incluido | CX22 (2 vCPU / 4GB RAM) |
| **DigitalOcean** | Documentación muy completa, "Cloud Firewalls" e imágenes con hardening base sencillas de aplicar | Droplet 2vCPU/4GB |
| **Vultr** | Similar a DO, buena cobertura de regiones en LatAm | Regular Performance 2vCPU/4GB |

Para datos legales/administrativos, verifica en qué país reside el
proveedor y si eso es compatible con requisitos de protección de datos
aplicables a tu jurisdicción (ej. LFPDPPP en México) — esto es una
decisión legal/de cumplimiento, no solo técnica.

Con 4GB RAM y 2 vCPU es suficiente para Postgres + backend + Nginx en este
volumen de datos (cientos/miles de expedientes).

## 2. Hardening inicial del servidor (Ubuntu 24.04 LTS)

### 2.1 Usuario no-root y SSH

```bash
# Como root, recién aprovisionado el VPS
adduser deploy
usermod -aG sudo deploy

# Copia tu clave pública (nunca actives login por contraseña)
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy
```

Edita `/etc/ssh/sshd_config`:

```
PermitRootLogin no
PasswordAuthentication no
PubkeyAuthentication yes
Port 2222              # cambia el puerto por defecto (reduce ruido de bots)
MaxAuthTries 3
AllowUsers deploy
```

```bash
sudo systemctl restart sshd
```

Prueba el acceso con el nuevo usuario/puerto **antes de cerrar tu sesión
actual** para no quedar bloqueado.

### 2.2 Firewall (UFW)

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow 2222/tcp     # SSH en el puerto que elegiste
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
sudo ufw status verbose
```

Nota clave: **no abras el puerto de PostgreSQL (5432) ni el del backend
(8000) al exterior.** Solo Nginx (80/443) debe estar expuesto; la base de
datos y el backend viven en la red interna de Docker (`red_interna` en
`docker-compose.yml`, declarada `internal: true`, sin salida a Internet).

### 2.3 Fail2ban (protección contra fuerza bruta a nivel de SO)

```bash
sudo apt update && sudo apt install -y fail2ban
sudo tee /etc/fail2ban/jail.local <<'EOF'
[sshd]
enabled = true
port = 2222
maxretry = 4
bantime = 3600
findtime = 600
EOF
sudo systemctl enable --now fail2ban
```

### 2.4 Actualizaciones automáticas de seguridad

```bash
sudo apt install -y unattended-upgrades
sudo dpkg-reconfigure -plow unattended-upgrades
```

### 2.5 Instalar Docker

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker deploy
```

## 3. Despliegue de la aplicación

```bash
git clone <tu-repo-privado> /opt/expedientes-app
cd /opt/expedientes-app

# Secretos (NUNCA en git)
cp backend/.env.example backend/.env
openssl rand -hex 32   # -> pega en JWT_SECRET
openssl rand -hex 32   # -> pega en CSRF_SECRET
python3 backend/scripts/generar_hash.py   # hash del admin 1 y del admin 2

mkdir -p backend/secrets
openssl rand -base64 24 > backend/secrets/db_password.txt
chmod 600 backend/secrets/db_password.txt
# usa esa misma password dentro de DATABASE_URL en .env

docker compose build
docker compose up -d
docker compose exec backend python -m scripts.seed_admins
```

Verifica que **solo** los puertos 80/443 quedan expuestos al host:

```bash
docker compose ps
sudo ss -tulpn | grep LISTEN
```

## 4. Certificados SSL (Let's Encrypt / Certbot)

```bash
sudo apt install -y certbot
sudo systemctl stop nginx 2>/dev/null || true   # si hay nginx del host corriendo, libera el puerto 80

# Modo standalone para la emisión inicial
sudo certbot certonly --standalone -d tu-dominio.com --agree-tos -m tu-correo@dominio.com

# Los certificados quedan en /etc/letsencrypt/live/tu-dominio.com/
# El docker-compose ya monta /etc/letsencrypt en el contenedor de nginx (solo lectura)
```

Renovación automática (Certbot instala un timer systemd, verifica):

```bash
sudo systemctl list-timers | grep certbot
sudo certbot renew --dry-run
```

Actualiza `nginx/nginx.conf` con tu dominio real y reinicia:

```bash
docker compose restart nginx
```

## 5. Aislamiento de la base de datos

- La red `red_interna` en `docker-compose.yml` está marcada `internal: true`:
  Docker no le asigna salida a Internet ni la expone al host. Solo el
  contenedor `backend` (que también está en `red_interna`) puede alcanzar
  `db:5432`.
- El usuario de conexión (`expedientes_app`) **no es superusuario** de
  Postgres (ver `init_db.sql`): solo tiene privilegios sobre su propio
  esquema, principio de menor privilegio.
- La contraseña de la base de datos se inyecta vía Docker secret
  (`backend/secrets/db_password.txt`), nunca queda en el `docker-compose.yml`
  ni en variables de entorno visibles con `docker inspect`.
- Backups: automatiza `pg_dump` cifrado hacia almacenamiento externo (ej.
  bucket S3-compatible con cifrado at-rest), y prueba la restauración
  periódicamente — un backup nunca probado no es un backup confiable.

```bash
# Ejemplo de cron para backup diario cifrado con GPG
0 3 * * * docker compose exec -T db pg_dump -U expedientes_app expedientes \
  | gpg --symmetric --cipher-algo AES256 -o /backups/expedientes-$(date +\%F).sql.gpg
```

## 6. Monitoreo y respuesta

- Revisa `audit_log` periódicamente (o vuelca a un SIEM ligero) buscando
  patrones de `LOGIN_FAIL` / `LOGIN_BLOQUEADO` inusuales.
- Considera `logrotate` para los logs de Docker/Nginx.
- Define un procedimiento manual documentado (fuera del sistema) para
  reseteo de contraseña de los 2 administradores, ya que el sistema
  deliberadamente no expone auto-recuperación de contraseña (superficie de
  ataque adicional en un sistema de solo 2 cuentas).

## 7. Checklist final antes de ir a producción

- [ ] `.env` y `backend/secrets/` NO están en git (`.gitignore` ya los cubre)
- [ ] `ENVIRONMENT=production` en `.env` (activa cookies `Secure` y HSTS)
- [ ] Puertos 5432 y 8000 **no** aparecen en `docker compose ps` como
      publicados hacia el host
- [ ] `certbot renew --dry-run` funciona sin errores
- [ ] `ufw status` solo muestra 2222/80/443 abiertos
- [ ] Login root por SSH deshabilitado y probado
- [ ] Backup de base de datos probado con una restauración real
- [ ] Las 2 cuentas admin usan contraseñas de 12+ caracteres generadas con
      gestor de contraseñas, no reutilizadas en otros sistemas
