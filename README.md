# ZukeDevBlog – API (versión completa)

API en **FastAPI** de ZukeDevBlog. Reúne en un solo servidor las partes del proyecto:

- **CMS:** inicio de sesión, subida de imágenes, posts con **editor por bloques**, **plantillas** y **métricas**.
- **Landing:** guarda el contenido del portafolio (hero, proyectos, habilidades y redes) para editarlo desde el CMS.
- **Generador de sitios:** crea las páginas HTML del blog con los posts publicados, y la de la landing, y las sube a **GitHub Pages** (cada una a su propio repositorio).
- **Servidor web:** el blog publicado está en GitHub Pages. La API conserva rutas públicas (`/public`) como vista previa local del blog y para registrar visitas.

## Repositorios del proyecto

| Parte | Repositorio |
|---|---|
| **API** (este repositorio) | https://github.com/HectorCruz2007/ZukeDevBlog-API |
| **Front del CMS** (React + Vite) | https://github.com/HectorCruz2007/ZukeDevBlog-Front |
| **Blog publicado** (lo que genera la API; no se edita a mano) | https://github.com/HectorCruz2007/ZukeDevBlog · https://hectorcruz2007.github.io/ZukeDevBlog/ |
| **Landing publicada** (también la genera la API; no se edita a mano) | https://github.com/HectorCruz2007/ZukeDevLanding · https://hectorcruz2007.github.io/ZukeDevLanding/ |

## Documentación

- [`CONTRATO.md`](CONTRATO.md): contrato completo de la API (arquitectura, endpoints, modelos, errores y decisiones).
- Este README: instalación, pruebas, seguridad, base de datos y publicación en GitHub Pages.
- Documentación interactiva con todos los endpoints: http://127.0.0.1:8000/docs (con la API encendida).
- [`tree.txt`](tree.txt): qué hace cada archivo.

## Resumen

- Evolución de un prototipo básico anterior. Además de lo básico, incluye subida de imágenes, paginación, formato de error del contrato, **JWT** que expira, contraseñas con **bcrypt** y pruebas automáticas.
- El código, las rutas y los campos del JSON están en **inglés** (JSON en camelCase: `coverImage`, `createdAt`); los mensajes para el usuario y `/docs` están en **español**.
- Los datos se guardan en **SQLite**, en el archivo `zukedev.db`. Se conservan al reiniciar el servidor (ver [Base de datos](#base-de-datos)).

## Instalación y ejecución

Necesitas **Python 3.10 o más nuevo**. Clona el repositorio, entra a su carpeta y ejecuta:

```powershell
git clone https://github.com/HectorCruz2007/ZukeDevBlog-API.git
cd ZukeDevBlog-API
python -m venv venv
venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn main:app --reload
```

`requirements.txt` trae solo lo que necesita la API en producción; `requirements-dev.txt` agrega las pruebas (`pytest`, `httpx2`) y es el que se usa en local. Si ya tenías el `venv` de antes, vuelve a correr `pip install -r requirements-dev.txt`: ahora también se instala `gunicorn`.

Para que el generador publique en GitHub Pages, antes hay que crear el archivo `.env` (ver [Publicar en GitHub Pages](#publicar-en-github-pages)). Sin él, la API funciona igual, pero la generación se queda en la carpeta `site/` y no se publica.

- Documentación interactiva: http://127.0.0.1:8000/docs (botón **Authorize** para pegar el token)
- Prefijo de la API: `http://127.0.0.1:8000/api/v1`
- Para usar el CMS con interfaz, enciende también el front: https://github.com/HectorCruz2007/ZukeDevBlog-Front (la API debe estar en el puerto 8000).

## Pruebas

```powershell
pytest -v
```

137 pruebas (`tests/test_cms.py` y `tests/test_landing.py`). No hace falta tener el servidor encendido: `TestClient` llama a la API directamente.

- Usan una base temporal (`tests/conftest.py`), así que no tocan tu `zukedev.db`.
- Nunca suben nada a GitHub: ignoran tu `.env` y usan una imitación de la API de GitHub que guarda los archivos en memoria.

## Seguridad: JWT y bcrypt

- **Contraseñas:** se guardan con **bcrypt** (costo 12 y sal aleatoria), nunca en texto plano. Si una base de una versión anterior tiene contraseñas en SHA-256, se pasan a bcrypt la siguiente vez que ese usuario inicia sesión.
- **Token:** `POST /auth/login` devuelve un **JWT firmado con HS256** que dura 1 hora. Lleva `sub` (id del usuario), `name`, `role`, `tv`, `iss`, `iat`, `exp` y `jti`.
- La API no guarda los tokens: para aceptar uno revisa la **firma** y el **vencimiento**. Si alguien cambia el contenido del token, la firma ya no coincide y la API responde 401.
- Solo acepta HS256: los tokens sin firma (`"alg": "none"`) se rechazan.
- **Cambio de contraseña:** `PUT /auth/password` (en el CMS: **Mi cuenta**). Pide la contraseña actual; la nueva debe tener 8 caracteres o más, máximo 72 bytes (límite de bcrypt) y ser distinta. Cada usuario tiene una versión de contraseña (`tv` en el JWT): al cambiarla sube, los tokens anteriores dejan de servir (401) y la respuesta trae un token nuevo para no cerrar la sesión de quien la cambió.
- **Límite de intentos:** después de **5 intentos fallidos** seguidos con el mismo correo desde la misma IP (o **20** desde la misma IP con correos distintos) en 15 minutos, `POST /auth/login` responde `429 TOO_MANY_ATTEMPTS` con el encabezado `Retry-After` (segundos). Un acierto reinicia el contador. `PUT /auth/password` usa el mismo límite por usuario. El contador vive en memoria: se borra al reiniciar la API.
- **Detrás de un proxy** (por ejemplo nginx en un servidor), pon `TRUST_PROXY=1` en el `.env`; si no, todas las visitas parecerían venir de la IP del proxy y el límite las bloquearía juntas.
- El permiso se decide con el rol guardado en la base, no con el que dice el token, por si cambia.
- **Clave para firmar (`JWT_SECRET`):** se pone en `.env` y debe tener al menos 32 caracteres. Para crear una:

  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

  Si no la pones, la API crea una al azar la primera vez y la guarda en `zukedev.db`, así los tokens siguen sirviendo después de reiniciar.
- Cambiar `JWT_SECRET` invalida todos los tokens: hay que volver a iniciar sesión.

## Roles y usuarios

| Correo | Contraseña | Rol | Puede |
|---|---|---|---|
| hector@mail.com | admin123 | `admin` | Todo: crear, editar, eliminar y ver todos los posts, subir imágenes y ver el catálogo de bloques |
| lector@mail.com | lector123 | `reader` | Solo ver los posts **publicados**. Si intenta escribir recibe 403; si pide un borrador recibe 404 |

La primera vez que se crea la base se cargan estos dos usuarios, un post de bienvenida (id 1, publicado) y las plantillas incluidas. **No se crean visitas ni generaciones inventadas.**

El correo del administrador se puede cambiar con `ADMIN_EMAIL` en el `.env` (ver `.env.example`): se usa al crear la base y, si la base ya existe, se actualiza al encender la API. Así tu correo real no queda escrito en el código del repositorio público. El login no distingue mayúsculas.

Las contraseñas de la tabla son públicas (están en este README). **Cambia la del administrador** en el CMS, en **Mi cuenta**, antes de dejar la API en un servidor. Si borras `zukedev.db` para empezar de cero, vuelven a ser las de la tabla.

## Endpoints

| Método | Ruta | Descripción | Quién | Éxito |
|---|---|---|---|---|
| POST | `/api/v1/auth/login` | Iniciar sesión (JWT de 1 hora; 429 tras 5 fallos) | Todos | 200 |
| PUT | `/api/v1/auth/password` | Cambiar la contraseña propia (devuelve un token nuevo) | admin, reader | 200 |
| GET | `/api/v1/blocks` | Tipos de bloque del editor y sus campos | admin | 200 |
| GET | `/api/v1/templates` | Listar plantillas (incluidas y propias) | admin | 200 |
| GET | `/api/v1/templates/{id}` | Ver una plantilla con sus bloques | admin | 200 |
| POST | `/api/v1/templates` | Crear plantilla | admin | 201 |
| PUT | `/api/v1/templates/{id}` | Editar plantilla (no las incluidas) | admin | 200 |
| DELETE | `/api/v1/templates/{id}` | Eliminar plantilla (no las incluidas) | admin | 204 |
| POST | `/api/v1/images` | Subir imagen (`multipart/form-data`, campo `file`, JPG/PNG, máx. 5 MB) | admin | 201 |
| POST | `/api/v1/posts` | Crear post | admin | 201 |
| GET | `/api/v1/posts?page=1&limit=10&status=draft` | Listar posts, sin bloques (el lector solo ve publicados) | admin, reader | 200 |
| GET | `/api/v1/posts/{id}` | Ver un post con sus bloques | admin, reader | 200 |
| PUT | `/api/v1/posts/{id}` | Editar post (lista completa de bloques) | admin | 200 |
| DELETE | `/api/v1/posts/{id}` | Eliminar post (se oculta, no se borra; ver más abajo) | admin | 204 |
| GET | `/api/v1/landing` | Ver el contenido de la landing | admin | 200 |
| PUT | `/api/v1/landing` | Guardar la landing completa (no la publica) | admin | 200 |
| GET | `/api/v1/landing/technologies` | Iconos de tecnologías disponibles para los proyectos | admin | 200 |
| POST | `/api/v1/builds` | Generar un sitio (body `{"siteId": 1}` blog o `{"siteId": 2}` landing) | admin | 202 |
| GET | `/api/v1/builds?siteId=2` | Historial de generaciones (`siteId` es opcional) | admin | 200 |
| GET | `/api/v1/builds/{id}` | Estado de una generación (pasos, registro y enlace a GitHub Pages) | admin | 200 |
| GET | `/api/v1/sites/1` | Destino del blog en GitHub Pages y si ya está configurado (`/sites/2` para la landing) | admin | 200 |
| GET | `/api/v1/public/posts?page=1&limit=10` | Lista pública del blog | Todos (sin token) | 200 |
| GET | `/api/v1/public/posts/{slug}` | Post público con sus bloques | Todos (sin token) | 200 |
| POST | `/api/v1/public/posts/{slug}/views` | Registrar una visita | Todos (sin token) | 204 |
| GET | `/api/v1/metrics?days=14&tzOffset=-360` | Métricas: visitas, contenido y generaciones | admin | 200 |

Las rutas privadas usan el header `Authorization: Bearer <token>`.

Además de la API hay tres rutas de archivos, sin token: `/static/img/...` (imágenes subidas), `/landing-assets/...` (imágenes e iconos que trae la plantilla de la landing) y `/landing-preview/` (vista previa de la landing: se arma al momento con lo último que guardaste en el CMS, sin necesidad de generarla).

## Generador de sitios y GitHub Pages

`POST /builds` corre en segundo plano en tres pasos. El avance se consulta con `GET /builds/{id}`: estado (`in_progress`, `ready`, `failed`), pasos y registro.

1. **Leer posts publicados del CMS.** Toma una copia de los posts `published`. Si no hay ninguno, la generación termina en `failed`.
2. **Generar páginas HTML** (`site_builder.py`). Crea la portada, una página por post, `404.html` y los estilos (`site_assets/style.css`). También copia las imágenes subidas con `POST /images` que usan los posts. Todo se guarda en la carpeta `site/`, que puedes abrir en el navegador para revisarla.
3. **Publicar en GitHub Pages** (`github_pages.py`). Sube los archivos con la API de GitHub en **un solo commit**, que reemplaza el sitio anterior completo. No necesita git instalado.

- Al terminar, la generación guarda la dirección del blog (`url`) y el enlace al commit (`commitUrl`). GitHub Pages tarda 1 o 2 minutos más en mostrar los cambios.
- Si falla un paso (por ejemplo, el token no es válido), la generación queda en `failed` y `message` explica el motivo en español.
- Solo puede correr una generación a la vez: otra `POST /builds` responde `409 BUILD_IN_PROGRESS`.
- Si la API se apaga durante una generación, al volver a encenderla esa generación se marca como `failed`.
- Las rutas `/public` son la **vista previa local**: devuelven lo mismo que se publicó en la última generación exitosa. Publicar o editar un post no cambia el blog hasta que se genera el sitio otra vez.
- Al empezar, la base no tiene generaciones y las rutas `/public` están vacías hasta la primera generación exitosa. Si tu base es de una versión anterior, la generación #1 y las visitas de ejemplo que traía se borran una sola vez al encender la API; tus posts, visitas reales y generaciones no se tocan.
- **Eliminar un post no lo borra de la base.** `DELETE /posts/{id}` solo lo marca como eliminado (columna `deleted_at`): desaparece de las listas del CMS, de las métricas de contenido y del blog en la siguiente generación, pero sus visitas siguen contando y en **Más vistos** conserva su título. Su slug queda reservado, así que un post nuevo con el mismo título recibe otro slug (`mi-viaje-2`) y no hereda esas visitas. Desde la API no se puede restaurar.
- En el CMS, **Publicar** (en un borrador) guarda el post como publicado y genera el sitio en un solo paso. **Guardar cambios** en un post ya publicado no regenera el blog: hay que ir a **Generar sitio**.

## La landing

La landing (`ZukeDevLanding`) es el portafolio de ZukeDev. El CMS guarda su contenido como un solo documento (`GET /landing`, `PUT /landing`) y el generador la publica en **su propio repositorio**, aparte del blog.

- **Qué se edita:** nombre y logo del encabezado, enlaces del encabezado, hero (foto, saludo, descripción, imagen del personaje y botón de GitHub), proyectos (nombre, descripción, imagen, enlace y tecnologías), habilidades (nombre, descripción e imagen) y redes del pie (enlace, correo o texto para copiar).
- **Blogs recientes:** no se escriben. La landing muestra los 4 últimos posts del blog ya publicado (el que dejó la última generación del blog), con portada, título, resumen y fecha. Cada tarjeta lleva al post en el blog. Si acabas de publicar posts, genera primero el blog y después la landing.
- **Fechas:** salen como `dd/mm/aaaa hh:mm` con la diferencia de horas de `LANDING_UTC_OFFSET` (por defecto `-6`).
- **Contenido inicial:** la primera vez que se enciende la API (o en una base de una versión anterior) se carga el contenido que ya tenía `ZukeDevLanding`. El correo no se escribe en el código: se toma de `ADMIN_EMAIL` del `.env`, o queda como `correo@ejemplo.com` para que lo cambies en Landing > Redes.
- **Imágenes:** se suben con `POST /images` (como las de los posts) o se pega una dirección `https://`. Las del contenido inicial vienen en `landing_template/assets/images/`.
- **Plantilla:** el CSS, el JavaScript y los iconos de la landing están en `landing_template/`. El generador los copia tal cual al repositorio de la landing.
- **Generar:** `POST /builds` con `{"siteId": 2}`. La página se guarda también en `site_landing/` y se sube en un solo commit. La vista previa (`http://127.0.0.1:8000/landing-preview/`) no depende de esa carpeta: se construye al abrirla con el contenido guardado, así funciona aunque nunca hayas generado la landing. No hace falta que haya posts publicados.
- **Cuidado:** cada generación reemplaza todo el contenido del repositorio de la landing (queda `index.html`, `css/`, `js/`, `assets/`, `README.md`, `tree.txt` y `.nojekyll`). Lo que tengas ahí a mano se pierde.

## Publicar en GitHub Pages

Se hace una sola vez.

**1. Crea el repositorio**

1. Entra a https://github.com/new.
2. Nombre: `ZukeDevBlog` (es un repositorio aparte de este: **no pongas aquí el código de la API**, porque cada generación reemplaza todo su contenido). Visibilidad: **Public** (en la cuenta gratuita, GitHub Pages solo funciona con repos públicos).
3. Marca **Add a README file**. Es importante: la API no puede subir archivos a un repositorio vacío.
4. Pulsa **Create repository**.

**2. Activa GitHub Pages**

1. En el repositorio, ve a **Settings → Pages**.
2. En **Build and deployment**, elige **Source: Deploy from a branch**.
3. En **Branch** elige `main` y la carpeta `/ (root)`, y pulsa **Save**.

El blog quedará en `https://TU_USUARIO.github.io/ZukeDevBlog/`.

**3. Crea un token para la API**

1. En GitHub, ve a tu foto → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Ponle un nombre (por ejemplo `ZukeDevBlog`) y una fecha de vencimiento.
3. En **Repository access** elige **Only select repositories** y selecciona `ZukeDevBlog`.
4. En **Permissions → Repository permissions**, cambia **Contents** a **Read and write**.
5. Pulsa **Generate token** y copia el token. GitHub solo lo muestra una vez.

**4. Crea el archivo `.env`**

En la carpeta de la API:

```powershell
copy .env.example .env
notepad .env
```

Llénalo con tus datos:

```
GITHUB_PAGES_TOKEN=github_pat_xxxxxxxxxxxx
GITHUB_PAGES_REPO=TU_USUARIO/ZukeDevBlog
GITHUB_PAGES_BRANCH=main
```

**5. (Opcional) Agrega la landing**

La landing va en otro repositorio, con el mismo proceso:

1. Usa el repositorio `ZukeDevLanding` (**Public**, con al menos un archivo, por ejemplo el README). Cada generación reemplaza todo su contenido.
2. En **Settings → Pages** elige **Deploy from a branch**, rama `main`, carpeta `/ (root)`.
3. Edita el token del paso 3 (Settings → Developer settings → Fine-grained tokens) y en **Repository access** agrega también `ZukeDevLanding`, o crea uno nuevo con los dos repositorios. Mantén **Contents: Read and write**.
4. Agrega al `.env`:

```
GITHUB_LANDING_REPO=TU_USUARIO/ZukeDevLanding
GITHUB_LANDING_BRANCH=main
LANDING_UTC_OFFSET=-6
```

**6. Reinicia la API**

En el CMS, la página **Generar sitio** debe mostrar el destino (pestañas **Blog** y **Landing**). Pulsa **Generar blog** o **Generar landing**: al terminar aparece el botón **Ver en GitHub Pages**.

> **Cuidado:** el archivo `.env` tiene tu token. No lo compartas ni lo subas a GitHub. El `.gitignore` ya lo excluye, junto con `zukedev.db` y `site/`.

**Si algo falla**, la generación dice el motivo. Los más comunes:

| Mensaje | Qué hacer |
|---|---|
| Falta configurar GitHub Pages | Crea `.env` (paso 4) y reinicia la API |
| GitHub rechazó el token | El token está mal copiado o venció: crea uno nuevo |
| No se encontró el repositorio | Revisa `GITHUB_PAGES_REPO` o `GITHUB_LANDING_REPO` (`usuario/repositorio`) y que el token tenga acceso a ese repo |
| Falta configurar el repositorio de la landing | Agrega `GITHUB_LANDING_REPO` al `.env` (paso 5) y reinicia la API |
| GitHub no dio permiso para escribir | Al token le falta **Contents: Read and write** |
| El repositorio está vacío | Agrega un README al repo desde GitHub y vuelve a generar |

## Plantillas

- Una plantilla es una lista de bloques para empezar un post. Usa los mismos 7 tipos, pero los textos pueden ir vacíos y cada bloque puede llevar una pista (`hint`) que el editor muestra como texto de ayuda.
- Vienen 4 incluidas (Diario de viaje, Tutorial, Reseña y Notas rápidas, en `templates_built_in.py`). No se pueden editar ni borrar (403); se pueden duplicar.
- Usar una plantilla no crea nada en el servidor: el front copia sus bloques al editor y el post se guarda normal. Si quedan bloques vacíos, `POST /posts` responde 400 con su posición.

## Métricas

- El blog registra una visita con `POST /public/posts/{slug}/views` al abrir un post (el front lo hace una vez por post y por sesión del navegador).
- `GET /metrics` devuelve: visitas del periodo (`days`, de 7 a 90) comparadas con el periodo anterior, visitas por día, los 5 posts más vistos, posts publicados y borradores, bloques por tipo, palabras y generaciones exitosas o fallidas.
- `tzOffset` (minutos respecto a UTC, Guatemala `-360`) agrupa las visitas por día local.
- El panel empieza en cero: no hay visitas de ejemplo. Solo cuenta las visitas a la vista previa local; las de GitHub Pages no se registran.

## Base de datos

La API usa **SQLite**, que ya viene con Python (no hay que instalar nada). Todo se guarda en el archivo `zukedev.db`, en la carpeta del proyecto.

- La primera vez que se enciende la API, se crea `zukedev.db` con las tablas, los dos usuarios, el post de bienvenida, la landing y las plantillas incluidas. Las siguientes veces se usa lo que ya está guardado.
- **Para empezar de cero**, apaga la API, borra `zukedev.db` y vuelve a encenderla.
- La sesión sigue abierta si reinicias la API: el JWT sigue siendo válido mientras no expire, no cambie `JWT_SECRET` y no se cambie la contraseña.
- Para usar otro archivo, define la variable de entorno `ZUKEDEV_DB` (las pruebas lo hacen para usar una base temporal).

| Tabla | Qué guarda |
|---|---|
| `users` | Admin y lector, con el hash bcrypt de la contraseña y su versión de token (`token_version`) |
| `settings` | Ajustes internos, como la clave para firmar los JWT si no está en `.env` |
| `posts` | Posts; los bloques van en una columna JSON |
| `templates` | Plantillas incluidas y propias (bloques en JSON) |
| `landing` | El contenido de la landing (una sola fila, en JSON) y cuándo se guardó |
| `builds` | Generaciones de los sitios (`site_id` 1 blog, 2 landing): copia de los posts, pasos, registro y enlaces de GitHub |
| `site` | El sitio publicado (lo que devuelven las rutas `/public`) |
| `views` | Una fila por visita: slug y fecha |

Los bloques se guardan como JSON porque cada tipo tiene campos distintos; así una tabla sirve para los 7 tipos y el orden de la lista se conserva.

## CORS

La API acepta peticiones del front en `http://localhost:5173` y `http://127.0.0.1:5173` (puerto de Vite). En producción no hace falta ampliarlo: el front y la API se sirven desde el mismo dominio (Caddy reparte `/api` a la API), así que el navegador no hace peticiones entre orígenes.

## Despliegue en producción (AWS EC2 con contenedores)

La guía completa, comando por comando, está en [`DESPLIEGUE.md`](DESPLIEGUE.md). Resumen de cómo está armado:

- **Imagen de la API** (`Dockerfile`, dos etapas): la primera instala las dependencias y se descarta; la final no trae `pip`, pruebas ni `.env`, y corre como `appuser` (sin privilegios).
- **Servidor de aplicaciones:** `gunicorn` con `UvicornWorker`, **un solo worker** (`WEB_CONCURRENCY=1`). El límite de intentos de inicio de sesión, el candado de "una generación a la vez" y SQLite viven en un solo proceso; con 4 workers esas protecciones dejarían de ser fiables.
- **`GET /health`:** responde `{"status": "ok"}` solo si la API arrancó y la base contesta; lo usa el `HEALTHCHECK` del contenedor.
- **Estado fuera del contenedor:** la base de datos (`/data/zukedev.db`) y las imágenes subidas (`/app/static/img`) están en volúmenes de Docker, así que sobreviven a cada actualización de la imagen.
- **Configuración y secretos** (`JWT_SECRET`, `GITHUB_PAGES_TOKEN`…) se inyectan desde un `.env` que solo existe en el servidor; nunca van dentro de la imagen.
- **`deploy/docker-compose.yml`** levanta la API y el front (Caddy con HTTPS automático) y **`.github/workflows/docker.yml`** corre las pruebas y publica la imagen en GitHub Container Registry en cada `push` a `main`.
- `TRUST_PROXY=1` y `--forwarded-allow-ips` hacen que la API vea la IP real y el `https` de quien visita, aunque la petición llegue a través de Caddy.

## Contenido por bloques

El contenido de un post es una **lista ordenada de bloques** (`blocks`): el orden de la lista es el orden en la página.

| `type` | Bloque | Campos obligatorios | Campos opcionales |
|---|---|---|---|
| `heading` | Subtítulo | `text` | `level` (2 o 3, por defecto 2) |
| `paragraph` | Párrafo | `text` | — |
| `image` | Imagen | `url` | `alt`, `caption` |
| `quote` | Cita | `text` | `author` |
| `list` | Lista | `items` (al menos 1) | `style` (`bullet` o `numbered`) |
| `code` | Código | `code` | `language` (por defecto `text`) |
| `divider` | Separador | — | — |

Datos del post: `title` y `subtitle` (obligatorios), `coverImage` (opcional), `blocks` (al menos 1) y `status` (`draft` por defecto, o `published`).

### Ejemplo

```json
{
  "title": "Mi viaje",
  "subtitle": "Días en Chiapas",
  "coverImage": "http://127.0.0.1:8000/static/img/portada.jpg",
  "status": "draft",
  "blocks": [
    { "type": "paragraph", "text": "Llegamos a San Cristóbal de noche..." },
    { "type": "heading", "text": "El Cañón del Sumidero" },
    { "type": "image", "url": "http://127.0.0.1:8000/static/img/canon.jpg", "caption": "Vista desde la lancha" },
    { "type": "list", "style": "numbered", "items": ["Llevar suéter", "Probar el café"] },
    { "type": "quote", "text": "Volveremos.", "author": "Hector" },
    { "type": "code", "language": "python", "code": "print('hola')" },
    { "type": "divider" }
  ]
}
```

## Formato de error

```json
{
  "error": "VALIDATION",
  "message": "Faltan campos obligatorios",
  "fields": ["blocks.2.url"]
}
```

En los errores de bloques, `fields` indica la posición del bloque: `blocks.2.url` es el campo `url` del tercer bloque. Códigos usados: 400, 401, 403, 404, 405, 409, 413, 429 y 500.

## Diferencias con el contrato (`CONTRATO.md`)

El contrato describe esta versión, con los mismos nombres y respuestas. Solo cambia lo interno:

- La landing se agregó después: `GET /landing`, `PUT /landing`, `GET /landing/technologies`, `siteId` 2 en `POST /builds` y `GET /sites/2` están en el contrato (secciones 4.5 y 6.2).

- El CMS, el generador y la vista previa del blog corren en el mismo servidor. El blog publicado está aparte, en GitHub Pages.
- Las visitas solo se cuentan en la vista previa: GitHub Pages solo sirve archivos y no puede avisar a la API local.
