# Despliegue en AWS (EC2 + Docker)

Guía para publicar ZukeDevBlog (API + CMS) en una instancia EC2 de AWS Academy Learner Lab, desde crear la instancia hasta actualizarla. Está basada en el PDF *De Local a Producción Real* de la materia.

Cada bloque de comandos dice **dónde** se ejecuta:

| Etiqueta | Dónde |
|---|---|
| **[PC · PowerShell]** | PowerShell en tu computadora (Windows) |
| **[AWS · navegador]** | Consola de AWS, en el navegador |
| **[GitHub · navegador]** | github.com, en el navegador |
| **[EC2 · SSH]** | La terminal conectada al servidor (después de `ssh`) |

## Cómo queda armado

```
Internet ──► Caddy (contenedor "web", puertos 80/443, HTTPS automático)
               ├─ /api  /static  /landing-assets  /landing-preview ──► API (contenedor "api", gunicorn, puerto 8000 interno)
               └─ todo lo demás ──► front compilado (React, archivos estáticos)

Volúmenes de Docker (sobreviven a las actualizaciones):  zuke-data (zukedev.db)  ·  zuke-images (imágenes subidas)
```

Las imágenes **no se construyen en el servidor**: GitHub Actions las construye y las publica en `ghcr.io`; el servidor solo las descarga (`docker compose pull`). En el servidor no hay código fuente ni `.git`.

### Qué se aplicó del PDF y qué no

| PDF | Aquí | Por qué |
|---|---|---|
| Imagen multi-stage, sin dependencias de desarrollo | Sí (API y front) | — |
| Usuario sin privilegios (`appuser`) | Sí (API) | Caddy sí corre como root para poder usar los puertos 80/443 |
| Variables inyectadas, sin `.env` en la imagen | Sí | El `.env` solo existe en el servidor (`chmod 600`) |
| `gunicorn ... -w 4` | **`-w 1`** | El límite de intentos de login, el candado "una generación a la vez" y SQLite viven en un solo proceso. Con 4 workers esas protecciones dejarían de funcionar |
| Sin SQLite, usar PostgreSQL/Redis | **SQLite en un volumen** | La API está escrita para SQLite. Cambiarlo es trabajo de código, no de despliegue. Sirve para una sola instancia |
| SPA en un bucket (S3) + CDN | **Caddy sirve el front** | Un solo dominio: el front llama a `/api` igual que con el proxy de Vite en local, sin CORS. Sigue siendo "cero Node en producción" |
| Archivos de usuario en Object Storage | Volumen de Docker en el disco de la instancia | Igual que SQLite: la API guarda las imágenes en disco |
| AWS Secrets Manager | `.env` en el servidor | Más simple; el secreto no viaja en la imagen ni en Git |
| Despliegue zero-downtime | No | Con una sola instancia hay unos segundos de corte al actualizar |
| CORS con dominio explícito | No hace falta | Front y API comparten dominio |

---

## 1. Construir las imágenes (una vez, desde tu PC)

Las imágenes tienen que existir en GitHub **antes** de que el servidor las pida.

**[PC · PowerShell]** — API:

```powershell
cd "C:\Users\chimayu\Desktop\Proyecto CMS\API_CMS"
git add .
git commit -m "Despliegue: Dockerfile multi-stage, /health, compose y CI"
git push
```

**[PC · PowerShell]** — Front (haz esto cuando el `git push` anterior del front ya esté terminado y `git status` diga `working tree clean`):

```powershell
cd "C:\Users\chimayu\Desktop\Proyecto CMS\CMS_front"
git add .
git commit -m "Despliegue: Dockerfile multi-stage con Caddy y CI"
git push
```

**[GitHub · navegador]**

1. En cada repositorio abre la pestaña **Actions**. Espera a que el flujo termine en verde (la API corre primero las pruebas).
2. Entra a tu perfil → **Packages**. Aparecen `zukedevblog-api` y `zukedevblog-front`.
3. Abre cada uno → **Package settings** → **Change visibility** → **Public**. Así el servidor las descarga sin iniciar sesión. (Las imágenes no llevan secretos.)

> Si prefieres dejarlas privadas, en el paso 6 usa el inicio de sesión de `ghcr.io` que se explica ahí.

---

## 2. Crear la instancia

**[AWS · navegador]**

1. En el curso de AWS Academy abre **Learner Lab** → **Start Lab**. Espera a que el círculo junto a **AWS** se ponga verde y haz clic en **AWS**.
2. Arriba a la derecha comprueba que la región sea **N. Virginia (us-east-1)**.
3. Busca el servicio **EC2** → **Launch instance** y llena:
   - **Name:** `zukedev`
   - **Application and OS Images:** *Ubuntu Server 24.04 LTS* (64 bits, x86)
   - **Instance type:** `t3.small` (2 GB de RAM; `t3.micro` apenas alcanza)
   - **Key pair:** **Create new key pair** → nombre `zukedev-key`, tipo RSA, formato `.pem` → se descarga el archivo. **Guárdalo: no se puede volver a descargar.**
   - **Network settings → Edit:** **Create security group** y deja estas reglas de entrada:

     | Tipo | Puerto | Origen |
     |---|---|---|
     | SSH | 22 | **My IP** |
     | HTTP | 80 | Anywhere (0.0.0.0/0) |
     | HTTPS | 443 | Anywhere (0.0.0.0/0) |

   - **Configure storage:** `20` GiB `gp3`
4. **Launch instance**. Espera a que **Instance state** diga *Running* y **Status check** *2/2*.

### IP fija (Elastic IP)

Sin esto, la IP pública cambia cada vez que la instancia se apaga y el certificado HTTPS deja de servir.

**[AWS · navegador]** EC2 → **Elastic IPs** → **Allocate Elastic IP address** → **Allocate**. Con esa IP seleccionada: **Actions → Associate Elastic IP address** → elige la instancia `zukedev` → **Associate**.

Anota la IP (por ejemplo `3.92.10.45`). Tu dirección pública será la IP con **guiones** más `.sslip.io`: `3-92-10-45.sslip.io`. (sslip.io es un servicio gratuito que convierte esa dirección en tu IP; con eso Caddy consigue el certificado HTTPS sin comprar un dominio.)

---

## 3. Conectarte por SSH

**[PC · PowerShell]** — la primera vez, mueve la llave y quítale permisos a los demás usuarios (OpenSSH rechaza llaves abiertas):

```powershell
mkdir "$env:USERPROFILE\.ssh" -Force
Move-Item "$env:USERPROFILE\Downloads\zukedev-key.pem" "$env:USERPROFILE\.ssh\zukedev-key.pem"
icacls "$env:USERPROFILE\.ssh\zukedev-key.pem" /inheritance:r
icacls "$env:USERPROFILE\.ssh\zukedev-key.pem" /grant:r "${env:USERNAME}:R"
```

Guarda la IP y la llave en variables (valen solo mientras no cierres esa ventana de PowerShell):

```powershell
$IP  = "3.92.10.45"      # ← tu Elastic IP
$KEY = "$env:USERPROFILE\.ssh\zukedev-key.pem"
ssh -i $KEY ubuntu@$IP
```

La primera vez pregunta si confías en el servidor: escribe `yes`. Cuando veas `ubuntu@ip-...:~$` ya estás dentro. Para salir: `exit`.

---

## 4. Instalar Docker en el servidor

**[EC2 · SSH]**

```bash
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker ubuntu
exit
```

**[PC · PowerShell]** vuelve a entrar (así toma el grupo `docker`) y revisa:

```powershell
ssh -i $KEY ubuntu@$IP
```

**[EC2 · SSH]**

```bash
docker --version
docker compose version
```

> Si `docker-compose-v2` no existe en tu imagen, instala Docker con el script oficial: `curl -fsSL https://get.docker.com | sudo sh` y repite el `usermod`.

---

## 5. Copiar el compose al servidor

**[PC · PowerShell]** (con `$IP` y `$KEY` definidos como en el paso 3):

```powershell
ssh -i $KEY ubuntu@$IP "mkdir -p ~/zukedev"
scp -i $KEY "C:\Users\chimayu\Desktop\Proyecto CMS\API_CMS\deploy\docker-compose.yml" "ubuntu@${IP}:~/zukedev/"
```

---

## 6. Crear el `.env` del servidor

**[EC2 · SSH]**

```bash
cd ~/zukedev
openssl rand -hex 32
```

Copia el resultado (es tu `JWT_SECRET`). Luego crea el archivo con `nano` (más amable que Vim):

```bash
nano .env
```

Pega esto y cambia los valores. El token es el mismo `GITHUB_PAGES_TOKEN` de tu `.env` local (`API_CMS\.env`):

```
SITE_ADDRESS=3-92-10-45.sslip.io
JWT_SECRET=pega-aquí-lo-que-dio-openssl
ADMIN_EMAIL=tu-correo-real@ejemplo.com
GITHUB_PAGES_TOKEN=github_pat_xxxxxxxxxxxx
GITHUB_PAGES_REPO=HectorCruz2007/ZukeDevBlog
GITHUB_PAGES_BRANCH=main
GITHUB_LANDING_REPO=HectorCruz2007/ZukeDevLanding
GITHUB_LANDING_BRANCH=main
LANDING_UTC_OFFSET=-6
```

Guardar: **Ctrl+O**, **Enter**. Salir: **Ctrl+X**. Después, que solo tu usuario pueda leerlo:

```bash
chmod 600 .env
```

> **Imágenes privadas:** si no las hiciste públicas en el paso 1, antes de continuar inicia sesión con un token clásico de GitHub con el permiso `read:packages`:
> `echo "TU_TOKEN" | docker login ghcr.io -u HectorCruz2007 --password-stdin`

---

## 7. Levantar todo

**[EC2 · SSH]**

```bash
cd ~/zukedev
docker compose pull
docker compose up -d
docker compose ps
```

`docker compose ps` debe mostrar `api` como **healthy** y `web` como **running**. Para ver cómo Caddy consigue el certificado (busca `certificate obtained successfully`; sal con **Ctrl+C**):

```bash
docker compose logs -f web
```

**[PC · PowerShell]**

```powershell
curl.exe -I https://3-92-10-45.sslip.io/
```

Debe responder `HTTP/2 200`. En el navegador abre `https://3-92-10-45.sslip.io/` (con tu IP).

---

## 8. Primer uso (hazlo en cuanto abra el sitio)

**[Navegador]**

1. Abre `https://TU-DIRECCIÓN.sslip.io/login` y entra con el correo que pusiste en `ADMIN_EMAIL` y la contraseña inicial `admin123`.
2. **Cámbiala de inmediato** en **Mi cuenta** (`/cms/cuenta`). Hasta que lo hagas, cualquiera que conozca la dirección y el usuario de ejemplo podría entrar.
3. La cuenta de ejemplo `lector@mail.com` / `lector123` solo puede ver contenido publicado; no escribe nada.
4. Abre `/cms/landing`, revisa tu correo en **Redes** y pulsa **Vista previa**.

---

## 9. (Opcional) Llevar tus datos locales

El servidor arranca con los datos de ejemplo. Si quieres llevar tus posts, plantillas, métricas y landing de tu computadora:

**[PC · PowerShell]** — primero apaga la API local (Ctrl+C en su terminal), para que `zukedev.db` esté completo:

```powershell
scp -i $KEY "C:\Users\chimayu\Desktop\Proyecto CMS\API_CMS\zukedev.db" "ubuntu@${IP}:~/zukedev/zukedev.db"
scp -i $KEY -r "C:\Users\chimayu\Desktop\Proyecto CMS\API_CMS\static\img" "ubuntu@${IP}:~/zukedev/img"
```

**[EC2 · SSH]**

```bash
cd ~/zukedev
docker compose stop api
docker run --rm -v zukedev_zuke-data:/data -v "$HOME/zukedev":/src alpine sh -c "cp /src/zukedev.db /data/zukedev.db && chown 1000:1000 /data/zukedev.db && rm -f /data/zukedev.db-wal /data/zukedev.db-shm"
docker run --rm -v zukedev_zuke-images:/img -v "$HOME/zukedev/img":/src alpine sh -c "cp -r /src/. /img/ && chown -R 1000:1000 /img"
docker compose up -d
rm -rf ~/zukedev/zukedev.db ~/zukedev/img
```

Se conserva tu contraseña local (ya cambiada), y `ADMIN_EMAIL` actualiza el correo del administrador.

---

## 10. Generar el blog y la landing

**[Navegador]** Entra a `https://TU-DIRECCIÓN.sslip.io/cms/sitio` → **Generar** el blog. Cuando termine, abre `/cms/sitio?sitio=landing` → **Generar** la landing (así sus "Blogs recientes" ya existen). Si sale *"Falta configurar GitHub Pages"*, revisa el `.env` del servidor y aplica el cambio:

**[EC2 · SSH]**

```bash
cd ~/zukedev
docker compose up -d --force-recreate api
```

---

## 11. Actualizar la aplicación

Después de cambiar código:

**[PC · PowerShell]** `git add .`, `git commit -m "..."` y `git push` en la carpeta que cambiaste. En **[GitHub · navegador]** → **Actions** espera el verde.

**[EC2 · SSH]**

```bash
cd ~/zukedev
docker compose pull
docker compose up -d
docker image prune -f
```

Hay unos segundos sin servicio mientras se reinicia el contenedor. Los datos no se pierden: están en los volúmenes.

---

## 12. Respaldo de la base de datos

Haz una copia antes de terminar el laboratorio o de cambios grandes (Learner Lab puede borrar los recursos al reiniciarse).

**[EC2 · SSH]**

```bash
cd ~/zukedev
docker compose exec api python -c "import sqlite3; s=sqlite3.connect('/data/zukedev.db'); d=sqlite3.connect('/data/backup.db'); s.backup(d); d.close()"
docker compose cp api:/data/backup.db ./backup.db
docker compose exec api rm /data/backup.db
```

**[PC · PowerShell]**

```powershell
scp -i $KEY "ubuntu@${IP}:~/zukedev/backup.db" ".\backup-$(Get-Date -Format yyyy-MM-dd).db"
```

---

## 13. Ver registros y problemas comunes

**[EC2 · SSH]**

```bash
docker compose logs --tail 100 api     # errores de la API
docker compose logs --tail 100 web     # certificado y peticiones
docker compose ps                      # estado
docker compose restart api             # reiniciar solo la API
```

| Síntoma | Qué revisar |
|---|---|
| `ssh` se queda esperando | Tu IP cambió: en EC2 → **Security Groups** edita la regla SSH y vuelve a elegir **My IP** |
| El navegador avisa que no es seguro / no hay HTTPS | El grupo de seguridad debe tener 80 y 443 abiertos a `0.0.0.0/0`; `SITE_ADDRESS` debe ser tu IP con guiones + `.sslip.io`; mira `docker compose logs web`. Para probar sin HTTPS pon `SITE_ADDRESS=:80` y abre `http://TU-IP` |
| `docker compose pull` dice `denied` | El paquete sigue privado: ponlo en **Public** (paso 1) o usa `docker login ghcr.io` |
| La Action falla al subir la imagen | En el repositorio: **Settings → Actions → General → Workflow permissions → Read and write permissions** |
| Error 502 en el sitio | La API no está sana: `docker compose logs api` |
| Login dice "demasiados intentos" | Espera 15 minutos o `docker compose restart api` (el contador está en memoria) |
| Cambié el `.env` y no se nota | `docker compose up -d --force-recreate api` |
| Volví a iniciar el laboratorio y no abre | Si la instancia está *Stopped*: EC2 → **Instance state → Start instance**. La Elastic IP no cambia y los contenedores arrancan solos |

## 14. Al terminar

En Learner Lab, **End Lab** apaga los servicios (los datos del disco se conservan, pero haz el respaldo del paso 12 por si acaso). La próxima vez: **Start Lab**, y si la instancia no arrancó sola, inícialo desde EC2.
