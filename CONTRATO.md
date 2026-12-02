# ZukeDevBlog

Proyecto de un blog personal y su landing (portafolio), dividido en tres partes: **CMS**, **Generador de sitios** y **Servidor web**. Este documento describe la arquitectura y los contratos de API de cada parte. Corresponde a la versión completa del proyecto: esta API (`ZukeDevBlog-API`) y su front (`ZukeDevBlog-Front`).

---

## 1. Descripción general

ZukeDevBlog permite escribir publicaciones con un **editor por bloques** (empezando en blanco o desde una **plantilla**), guardarlas en un gestor de contenido, generar con ellas el sitio del blog y medir sus visitas.

| Parte | Función | Quién la usa |
|---|---|---|
| **CMS** | Guarda y administra el contenido: posts (con su contenido por bloques), plantillas, imágenes y la landing (portafolio). Ofrece el catálogo de bloques del editor, valida los datos, controla los permisos y calcula las métricas. | Administrador |
| **Generador de sitios** | Toma los posts publicados del CMS, genera con ellos las páginas HTML del blog y las sube a GitHub Pages. También genera la landing con su contenido y los últimos posts del blog, y la sube a su propio repositorio. | Administrador |
| **Servidor web** | **GitHub Pages** sirve el blog generado (páginas HTML estáticas). La API conserva las rutas `/public` como vista previa local del blog y para registrar visitas. | Lectores (público) |

### Flujo de funcionamiento

```
[Administrador]
   │ 1. Inicia sesión ─────────────────────────► [CMS]
   │ 2. Elige plantilla y abre el editor ──────► [CMS]
   │ 3. Sube imágenes y guarda el post ────────► [CMS]
   │ 4. Solicita generar el sitio ─────────────► [Generador de sitios]
   │                                                │ lee los posts publicados del CMS
   │                                                │ crea las páginas HTML
   │                                                │ 5. Las sube en un commit
   │                                                ▼
   │                                    [Servidor web: GitHub Pages]
   │                                                ▲
[Lectores] ── 6. Leen los posts ────────────────────┘
   │
[Administrador] ── 7. Consulta las métricas ───► [CMS]
```

1. El administrador inicia sesión (`POST /auth/login`).
2. El administrador elige una plantilla o empieza en blanco (`GET /templates`, `GET /templates/{id}`) y el editor pide los tipos de bloque disponibles (`GET /blocks`).
3. Las imágenes se suben (`POST /images`) y el post se guarda con sus bloques (`POST /posts`).
4. Se solicita generar el sitio (`POST /builds`) y se consulta su avance (`GET /builds/{id}`). El destino se consulta con `GET /sites/{id}`.
5. El generador crea las páginas HTML con los posts `published` y las sube en un solo commit al repositorio de GitHub Pages.
6. Los lectores abren el blog en GitHub Pages (`https://<usuario>.github.io/<repositorio>/`). En la vista previa local (`GET /public/posts/{slug}`) cada lectura registra una visita (`POST /public/posts/{slug}/views`).
7. El administrador consulta las métricas (`GET /metrics`).
8. La landing se edita con `GET /landing` y `PUT /landing` y se publica con `POST /builds` y `{"siteId": 2}`: el generador usa su contenido más los 4 últimos posts del blog ya publicado y la sube al repositorio de la landing.

---

## 2. Tipo de API

Se usa una **API RESTful** con formato **JSON**:

- Todo se maneja como **recursos** con su propia URL (`/posts`, `/posts/42`, `/builds/7`).
- Se usan los **verbos HTTP** según la acción: `GET` (consultar), `POST` (crear), `PUT` (reemplazar), `DELETE` (eliminar).
- Es **sin estado**: cada petición privada incluye su token.
- Se responde con los **códigos de estado HTTP** correctos.
- Los nombres de los campos están en inglés y en **camelCase** (`coverImage`, `createdAt`, `expiresIn`).

---

## 3. Datos generales de la API

### URL base

Las tres partes se sirven desde el mismo servidor, separadas por ruta:

| Parte | Rutas | URL base en desarrollo |
|---|---|---|
| CMS | `/auth`, `/blocks`, `/images`, `/posts`, `/templates`, `/metrics` | `http://127.0.0.1:8000/api/v1` |
| Generador de sitios | `/builds`, `/sites` | `http://127.0.0.1:8000/api/v1` |
| Servidor web (vista previa y visitas) | `/public` | `http://127.0.0.1:8000/api/v1` |
| Servidor web (blog publicado) | páginas HTML | `https://<usuario>.github.io/<repositorio>/` |

Las imágenes subidas se sirven en `http://127.0.0.1:8000/static/img/...`. Al generar el sitio se copian a GitHub Pages (carpeta `img/`).

### Autenticación

Las rutas privadas usan un token en el header:

```
Authorization: Bearer <token>
```

- El token es un **JWT firmado con HS256**. Se obtiene en `POST /auth/login` y dura **1 hora** (`expiresIn`, en segundos).
- Contenido del JWT: `sub` (id del usuario), `name`, `role`, `tv` (versión de la contraseña), `iss` (`zukedevblog`), `iat`, `exp` y `jti`.
- Al cambiar la contraseña (`PUT /auth/password`) los tokens anteriores dejan de servir (`401`). La respuesta trae un token nuevo.
- Después de 5 intentos fallidos seguidos (login o cambio de contraseña) en 15 minutos la API responde `429 TOO_MANY_ATTEMPTS` con `Retry-After`.
- Si falta, la firma no coincide (alguien lo modificó), no está firmado con HS256 o expiró, la API responde `401`.
- Las contraseñas se guardan con **bcrypt**; nunca se devuelven ni se guardan en texto plano.
- Las rutas `/public` no piden token.

### Roles y permisos

| Acción | `admin` | `reader` | Sin sesión |
|---|---|---|---|
| Iniciar sesión | Sí | Sí | Sí |
| Ver posts publicados en el CMS (`GET /posts`, `GET /posts/{id}`) | Sí | Sí | No |
| Ver borradores | Sí | No (recibe `404`) | No |
| Crear, editar y eliminar posts | Sí | No (`403`) | No |
| Subir imágenes y ver el catálogo de bloques | Sí | No (`403`) | No |
| Usar y administrar plantillas (`/templates`) | Sí | No (`403`) | No |
| Generar el sitio y ver su destino (`/builds`, `/sites`) | Sí | No (`403`) | No |
| Ver métricas (`/metrics`) | Sí | No (`403`) | No |
| Leer el blog y registrar visitas (`/public`) | Sí | Sí | Sí |

El administrador es el único autor del blog.

### Formato de fechas

Todas las fechas usan **ISO 8601** en UTC (`2026-10-12T21:00:00Z`). Los días de las métricas usan el formato `2026-10-12`.

### Formato de error estándar

```json
{
  "error": "VALIDATION",
  "message": "Faltan campos obligatorios",
  "fields": ["title", "blocks.2.url"]
}
```

- `fields` solo aparece en los errores de validación.
- En los errores de un bloque, el campo indica su posición en la lista: `blocks.2.url` es el campo `url` del tercer bloque.

| `error` | Código HTTP | Cuándo |
|---|---|---|
| `VALIDATION` | 400 | Faltan campos, tienen valores inválidos o el JSON no es válido |
| `INVALID_FORMAT` / `EMPTY_FILE` | 400 | La imagen no es JPG/PNG o está vacía |
| `INVALID_CREDENTIALS` | 401 | Correo o contraseña incorrectos (en `PUT /auth/password`: contraseña actual incorrecta, con 400) |
| `UNAUTHORIZED` | 401 | Falta el token o no es válido |
| `TOKEN_EXPIRED` | 401 | El token expiró |
| `FORBIDDEN` | 403 | El usuario no tiene permiso (no es admin) o intenta cambiar una plantilla incluida |
| `NOT_FOUND` | 404 | El recurso no existe |
| `METHOD_NOT_ALLOWED` | 405 | Método HTTP no permitido en la ruta |
| `BUILD_IN_PROGRESS` | 409 | Ya hay una generación del sitio en proceso |
| `TOO_MANY_ATTEMPTS` | 429 | Demasiados intentos fallidos de contraseña; esperar los segundos de `Retry-After` |
| `FILE_TOO_LARGE` | 413 | La imagen pasa de 5 MB |
| `INTERNAL_ERROR` | 500 | Error del servidor |

### Códigos de estado usados

| Código | Significado |
|---|---|
| 200 | OK |
| 201 | Creado |
| 202 | Aceptado (proceso en curso) |
| 204 | Sin contenido |
| 400 | Datos inválidos o incompletos |
| 401 | Sin token, token inválido o expirado |
| 403 | Sin permiso |
| 404 | No encontrado |
| 405 | Método no permitido |
| 409 | Conflicto con una acción en proceso |
| 413 | Archivo demasiado grande |
| 429 | Demasiados intentos fallidos |
| 500 | Error del servidor |

---

## 4. Modelos de datos

### 4.1 Post

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | int | auto | Lo genera el sistema |
| title | string | Sí | Máximo 200 caracteres |
| subtitle | string | Sí | Máximo 300 caracteres; se muestra en las listas del blog |
| coverImage | string (URL) | No | Portada para las listas del blog; URL de `POST /images` |
| blocks | lista de bloques | Sí | Contenido del post, mínimo 1 bloque (ver 4.2) |
| status | string | No | `draft` (por defecto) o `published` |
| author | objeto `{id, name}` | auto | Se toma del token |
| slug | string | auto | Se genera a partir del título; es único y no cambia al editar |
| createdAt | fecha | auto | |
| updatedAt | fecha | auto | Cambia con cada `PUT` |

### 4.2 Bloques

Cada bloque es un objeto con un campo `type` que indica qué otros campos lleva. El orden de la lista `blocks` es el orden en que aparecen en la página.

| `type` | Bloque | Campos obligatorios | Campos opcionales |
|---|---|---|---|
| `heading` | Subtítulo dentro del post | `text` | `level` (2 o 3, por defecto 2) |
| `paragraph` | Párrafo | `text` | — |
| `image` | Imagen | `url` | `alt`, `caption` |
| `quote` | Cita | `text` | `author` |
| `list` | Lista | `items` (mínimo 1) | `style` (`bullet` o `numbered`, por defecto `bullet`) |
| `code` | Bloque de código | `code` | `language` (por defecto `text`) |
| `divider` | Línea separadora | — | — |

Ejemplo:

```json
[
  { "type": "paragraph", "text": "Llegamos a San Cristóbal de noche..." },
  { "type": "heading", "text": "El Cañón del Sumidero", "level": 2 },
  { "type": "image", "url": "http://127.0.0.1:8000/static/img/canon.jpg", "caption": "Vista desde la lancha" },
  { "type": "list", "style": "numbered", "items": ["Llevar suéter", "Probar el café"] },
  { "type": "quote", "text": "Volveremos.", "author": "Hector" },
  { "type": "code", "language": "python", "code": "print('hola')" },
  { "type": "divider" }
]
```

### 4.3 Generación del sitio (build)

| Campo | Tipo | Notas |
|---|---|---|
| id | int | |
| status | string | `in_progress`, `ready` o `failed` |
| startedAt / finishedAt | fecha | `finishedAt` es `null` mientras está en proceso |
| siteId | int | `1` blog, `2` landing |
| postCount | int | Posts publicados incluidos (blog) o blogs recientes que muestra la landing |
| url | string | Dirección del blog en GitHub Pages cuando está `ready` (`null` si no se publicó) |
| commitUrl | string | Commit de GitHub con el que se publicó |
| message | string | Motivo cuando está `failed` |
| steps | lista `{name, status}` | Pasos: leer posts publicados del CMS (o la landing y los blogs recientes), generar páginas HTML, publicar en GitHub Pages. `status`: `done`, `running`, `pending` o `failed` |
| log | lista de strings | Registro de la generación |

**Sitio publicado en GitHub Pages:**

| Archivo | Contenido |
|---|---|
| `index.html` | Portada con el post más reciente y la lista de los demás |
| `posts/{slug}/index.html` | Una página por post, con sus bloques |
| `img/...` | Imágenes subidas con `POST /images` que usan los posts |
| `assets/style.css` | Estilos del blog |
| `404.html` | Página para enlaces que no existen |

### 4.4 Plantilla

Una plantilla es una estructura de bloques para empezar un post. Usa los mismos 7 tipos de bloque, con dos diferencias:

- Los campos obligatorios **pueden ir vacíos** (`""`): se llenan al escribir el post.
- Cada bloque puede llevar una **pista** opcional (`hint`) que el editor muestra como texto de ayuda. La pista no se guarda en el post.

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| id | int | auto | |
| name | string | Sí | De 1 a 80 caracteres |
| description | string | No | Máximo 200 caracteres |
| blocks | lista de bloques de plantilla | Sí | Mínimo 1 bloque |
| builtIn | bool | auto | `true` en las plantillas incluidas, que no se pueden editar ni eliminar |
| createdAt / updatedAt | fecha | auto | |

Ejemplo de bloques de plantilla:

```json
[
  { "type": "paragraph", "text": "", "hint": "Cuenta a dónde fuiste y cómo empezó el viaje" },
  { "type": "image", "url": "", "hint": "Una foto del lugar" },
  { "type": "heading", "text": "Lo mejor del viaje" },
  { "type": "list", "style": "numbered", "items": [""], "hint": "Un consejo por línea" }
]
```

Plantillas incluidas: **Diario de viaje**, **Tutorial**, **Reseña** y **Notas rápidas**.

### 4.5 Landing

La landing se guarda como un solo documento. Los blogs recientes no forman parte de él: salen de los últimos posts del blog ya publicado.

| Campo | Tipo | Notas |
|---|---|---|
| pageTitle | string | Título de la pestaña del navegador (máx. 120) |
| brand | `{name, logo}` | Nombre y logo del encabezado |
| headerLinks | lista `{label, url}` | Enlaces a la derecha del menú (máx. 6) |
| hero | objeto | `avatar`, `title`, `description` (máx. 300), `image`, `githubLabel`, `githubUrl`, `contactLabel` |
| projectsUrl | string o `null` | Enlace de "Ver todos los proyectos"; `null` = no se muestra |
| projects | lista (máx. 12) | `title` (máx. 80), `description` (máx. 600), `image` (opcional), `url` (opcional), `technologies` (hasta 8, sin repetir) |
| skills | lista (máx. 12) | `name` (máx. 80), `description` (máx. 900), `image` (opcional) |
| networks | lista (máx. 12) | `label`, `kind` y `value`. `kind`: `url` (dirección http/https), `email` (correo, abre `mailto:`) o `copy` (copia el texto) |
| updatedAt | fecha | Solo en las respuestas |

- **Imágenes:** una subida con `POST /images`, una dirección `https://` o una que trae la plantilla (`/landing-assets/images/...`). La API las guarda sin la dirección del servidor y las devuelve completas.
- **Enlaces:** deben empezar con `http://` o `https://` (`#ancla` también en los del encabezado). Otros esquemas, como `javascript:`, se rechazan.
- **Tecnologías** (lista cerrada, `GET /landing/technologies`): `css`, `forge`, `gdscript`, `html`, `java`, `javascript`, `rust`, `tscn`.
- **Secciones vacías:** una lista vacía oculta su sección (y su enlace del menú) en la página generada.

**Blogs recientes (automático):** los 4 posts más nuevos del último blog generado con éxito. El primero se muestra grande y los otros tres con su fecha (`dd/mm/aaaa hh:mm`, con la diferencia de horas de `LANDING_UTC_OFFSET`, por defecto `-6`). Cada tarjeta enlaza a su post en el blog.

**Página publicada en el repositorio de la landing:**

| Archivo | Contenido |
|---|---|
| `index.html` | La landing completa |
| `css/styles.css`, `js/main.js` | Estilos y comportamiento (de la plantilla) |
| `assets/icons/...`, `assets/images/...` | Iconos de tecnologías e imágenes que usa el contenido |
| `README.md`, `tree.txt`, `.nojekyll` | Aviso de que el repositorio es generado, lista de archivos y configuración de GitHub Pages |

Cada generación reemplaza todo el contenido de ese repositorio.

### Decisiones de diseño

- **Contenido por bloques.** En lugar de campos fijos, el contenido es una lista de bloques. El administrador puede agregar, mover y borrar bloques, y el post tiene la estructura que necesite.
- **Tipos de bloque cerrados.** Solo se aceptan los tipos de la tabla 4.2. Un tipo desconocido o un bloque sin sus campos obligatorios se rechaza con `400`. El catálogo se consulta con `GET /blocks`, así el editor no tiene que conocer los tipos de antemano.
- **Plantillas en el cliente.** Usar una plantilla no crea nada en el servidor: el editor pide la plantilla (`GET /templates/{id}`), copia sus bloques y el post se guarda normal con `POST /posts`. Por eso un post nunca queda "atado" a su plantilla: editar o borrar la plantilla no cambia los posts ya creados.
- **Plantillas flexibles, posts estrictos.** Una plantilla acepta bloques vacíos y pistas; un post no. Si el administrador deja un bloque de la plantilla sin llenar, `POST /posts` responde `400` indicando cuál (`blocks.2.url`).
- **Plantillas incluidas protegidas.** Las incluidas (`builtIn: true`) no se pueden editar ni eliminar (`403`); para cambiarlas se duplican.
- **Las imágenes se suben por separado.** Primero se envían a `POST /images`, que devuelve una URL, y el post (portada o bloque `image`) solo guarda esa URL. Así la API de posts trabaja únicamente con JSON.
- **El autor se obtiene del token.** No se envía en el body, para evitar que alguien publique a nombre de otra persona.
- **JWT sin sesiones guardadas.** La API no guarda los tokens: los acepta si la firma y el vencimiento son válidos. El permiso se decide con el rol guardado en la base, no con el del token.
- **Eliminar es ocultar.** `DELETE /posts/{id}` no borra el registro: lo marca como eliminado para no perder sus visitas en las métricas. El post deja de existir para el CMS (`404`) y el blog lo quita en la siguiente generación. Su slug no se reutiliza.
- **Borradores y publicados.** Un post nuevo es `draft` hasta que se cambia a `published`. El CMS muestra ambos al admin; el generador y el servidor web solo usan los publicados.
- **GitHub Pages como servidor web.** El blog publicado son páginas HTML estáticas en un repositorio de GitHub con Pages activado. El generador las sube con la API de GitHub en un solo commit, que reemplaza el sitio anterior completo (así desaparecen los posts que ya no están publicados). El token de GitHub se guarda en el archivo `.env` de la API y nunca aparece en sus respuestas.
- **El blog cambia al generar el sitio.** GitHub Pages y la vista previa (`/public`) muestran la última generación exitosa. Publicar o editar un post no cambia el blog hasta que se genera otra vez.
- **Una generación a la vez.** Mientras una generación (de cualquiera de los dos sitios) está `in_progress`, `POST /builds` responde `409`, para que dos commits no se pisen.
- **La landing es un solo documento.** Se lee y se guarda completa (`GET` y `PUT /landing`), igual que la lista de bloques de un post. Es un portafolio chico con orden fijo de secciones, así que no hace falta una ruta por proyecto o habilidad.
- **Landing en su propio repositorio.** El blog y la landing son dos sitios (`siteId` 1 y 2) que se publican con el mismo mecanismo pero en repositorios distintos, con un solo token que debe tener acceso a los dos. Como cada commit reemplaza todo el repositorio, el de la landing no puede tener nada escrito a mano.
- **Blogs recientes salen del blog publicado.** La landing muestra los últimos posts de la última generación del blog, no los de la base de datos, para que cada tarjeta lleve a un post que ya existe en GitHub Pages.
- **Tecnologías e iconos cerrados.** Un proyecto solo elige entre los iconos del catálogo (`GET /landing/technologies`), y los enlaces solo pueden ser `http` o `https`. Así la página generada no incluye esquemas peligrosos como `javascript:`.
- **Visitas solo en la vista previa.** GitHub Pages solo sirve archivos y no puede llamar a la API local, así que las visitas se cuentan en la vista previa del blog.
- **Slug único y estable.** Si ya existe un post con el mismo slug, se le agrega un número (`mi-viaje`, `mi-viaje-2`). El slug no cambia al editar el título, para no romper los enlaces publicados.
- **Visitas sin cuenta.** El blog registra una visita por post y por sesión del navegador. Las métricas se agrupan por día en la zona horaria del administrador (`tzOffset`).

---

## 5. Resumen de endpoints

| Parte | Método | Ruta | Descripción | Auth |
|---|---|---|---|---|
| CMS | POST | `/auth/login` | Iniciar sesión | No |
| CMS | PUT | `/auth/password` | Cambiar la contraseña propia | admin, reader |
| CMS | GET | `/blocks` | Tipos de bloque del editor | admin |
| CMS | POST | `/images` | Subir imagen | admin |
| CMS | POST | `/posts` | Crear post | admin |
| CMS | GET | `/posts` | Listar posts | admin, reader |
| CMS | GET | `/posts/{id}` | Ver un post con sus bloques | admin, reader |
| CMS | PUT | `/posts/{id}` | Editar post | admin |
| CMS | DELETE | `/posts/{id}` | Eliminar post (borrado lógico) | admin |
| CMS | GET | `/templates` | Listar plantillas | admin |
| CMS | GET | `/templates/{id}` | Ver una plantilla con sus bloques | admin |
| CMS | POST | `/templates` | Crear plantilla | admin |
| CMS | PUT | `/templates/{id}` | Editar plantilla (no las incluidas) | admin |
| CMS | DELETE | `/templates/{id}` | Eliminar plantilla (no las incluidas) | admin |
| CMS | GET | `/metrics` | Métricas del blog y del contenido | admin |
| CMS | GET | `/landing` | Ver el contenido de la landing | admin |
| CMS | PUT | `/landing` | Guardar la landing completa | admin |
| CMS | GET | `/landing/technologies` | Iconos de tecnologías disponibles | admin |
| Generador | POST | `/builds` | Generar el blog (`siteId` 1) o la landing (`siteId` 2) | admin |
| Generador | GET | `/builds` | Historial de generaciones (`?siteId=` opcional) | admin |
| Generador | GET | `/builds/{id}` | Estado de una generación | admin |
| Generador | GET | `/sites/{id}` | Destino en GitHub Pages | admin |
| Servidor web (vista previa) | GET | `/public/posts` | Lista pública de posts | No |
| Servidor web (vista previa) | GET | `/public/posts/{slug}` | Ver un post público | No |
| Servidor web (vista previa) | POST | `/public/posts/{slug}/views` | Registrar una visita | No |

---

## 6. Contratos de API

### 6.1 CMS

#### `POST /auth/login`
- **Descripción:** Inicia sesión y devuelve un token.
- **Auth:** No
- **Body:**
```json
{ "email": "hector@mail.com", "password": "admin123" }
```
- **Respuesta 200:**
```json
{
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIi...",
  "expiresIn": 3600,
  "user": { "id": 1, "name": "Hector", "role": "admin" }
}
```
- **Errores:** 400 faltan datos · 401 `INVALID_CREDENTIALS` · 429 `TOO_MANY_ATTEMPTS` (encabezado `Retry-After` en segundos)

#### `PUT /auth/password`
- **Descripción:** Cambia la contraseña del usuario del token. Los tokens anteriores dejan de servir y se devuelve uno nuevo.
- **Auth:** admin, reader
- **Body:**
```json
{ "currentPassword": "admin123", "newPassword": "una-clave-nueva-123" }
```
- **Reglas de `newPassword`:** al menos 8 caracteres, máximo 72 bytes, distinta de la actual.
- **Respuesta 200:** igual que el login (`token`, `expiresIn`, `user`).
- **Errores:** 400 `INVALID_CREDENTIALS` con `fields: ["currentPassword"]` (la actual no coincide; es 400 y no 401 para que el cliente no cierre la sesión por una equivocación) · 400 `VALIDATION` con `fields: ["newPassword"]` · 401 · 429 `TOO_MANY_ATTEMPTS`

#### `GET /blocks`
- **Descripción:** Devuelve los tipos de bloque que el editor puede insertar y los campos de cada uno.
- **Auth:** admin
- **Respuesta 200:**
```json
[
  { "type": "heading", "label": "Subtítulo", "fields": [
      { "name": "text", "required": true, "description": "Texto del subtítulo" },
      { "name": "level", "required": false, "description": "2 o 3 (por defecto 2)" } ] },
  { "type": "image", "label": "Imagen", "fields": [
      { "name": "url", "required": true, "description": "URL de POST /images" },
      { "name": "alt", "required": false, "description": "Texto alternativo" },
      { "name": "caption", "required": false, "description": "Pie de foto" } ] },
  { "type": "divider", "label": "Separador", "fields": [] }
]
```
(Se muestran 3 de los 7 tipos; la respuesta incluye todos los de la tabla 4.2.)
- **Errores:** 401 · 403

#### `GET /templates`
- **Descripción:** Lista las plantillas: primero las incluidas y después las del administrador, de la más reciente a la más antigua. No incluye los bloques, solo sus tipos para la vista previa.
- **Auth:** admin
- **Respuesta 200:**
```json
[
  {
    "id": 1,
    "name": "Diario de viaje",
    "description": "Relato de un viaje con fotos, lo mejor del lugar y consejos.",
    "builtIn": true,
    "blockTypes": ["paragraph", "image", "heading", "paragraph", "heading", "list", "quote"],
    "updatedAt": "2026-11-28T18:00:00Z"
  }
]
```
- **Errores:** 401 · 403

#### `GET /templates/{id}`
- **Descripción:** Devuelve una plantilla completa con sus bloques. El editor la usa para empezar un post.
- **Auth:** admin
- **Respuesta 200:** la plantilla con todos los campos del modelo 4.4
- **Errores:** 401 · 403 · 404 no existe

#### `POST /templates`
- **Descripción:** Crea una plantilla. Se usa al crear una desde cero, al duplicar una y al "guardar un post como plantilla".
- **Auth:** admin
- **Body:**
```json
{
  "name": "Escapada de fin de semana",
  "description": "Viaje corto de 2 o 3 días",
  "blocks": [
    { "type": "heading", "text": "Itinerario" },
    { "type": "list", "style": "numbered", "items": [""], "hint": "Un lugar por línea" },
    { "type": "image", "url": "", "hint": "La mejor foto del viaje" }
  ]
}
```
Obligatorios: `name` y `blocks` (mínimo 1 bloque; los textos pueden ir vacíos).
- **Respuesta 201:** la plantilla creada (modelo 4.4), con `builtIn: false`
- **Errores:** 400 `VALIDATION` (falta el nombre, no hay bloques o un bloque tiene un `type` desconocido) · 401 · 403

#### `PUT /templates/{id}`
- **Descripción:** Reemplaza el nombre, la descripción y los bloques de una plantilla del administrador.
- **Auth:** admin
- **Body:** los mismos campos que `POST /templates`
- **Respuesta 200:** la plantilla actualizada
- **Errores:** 400 `VALIDATION` · 401 · 403 (también si es una plantilla incluida) · 404

#### `DELETE /templates/{id}`
- **Descripción:** Elimina una plantilla del administrador. Los posts creados con ella no cambian.
- **Auth:** admin
- **Respuesta 204:** sin contenido
- **Errores:** 401 · 403 (también si es una plantilla incluida) · 404

#### `POST /images`
- **Descripción:** Sube una imagen y devuelve su URL. Se usa para la portada y para los bloques `image`.
- **Auth:** admin
- **Body:** `multipart/form-data` con el campo `file` (JPG o PNG, máximo 5 MB)
- **Respuesta 201:**
```json
{ "url": "http://127.0.0.1:8000/static/img/3047aade7b65.png" }
```
- **Errores:** 400 `INVALID_FORMAT` o `EMPTY_FILE` · 401 · 403 · 413 `FILE_TOO_LARGE`

#### `POST /posts`
- **Descripción:** Crea un post con el contenido del editor.
- **Auth:** admin (el autor se toma del token)
- **Body:**
```json
{
  "title": "Mi viaje",
  "subtitle": "Días en Chiapas",
  "coverImage": "http://127.0.0.1:8000/static/img/portada.png",
  "status": "draft",
  "blocks": [
    { "type": "paragraph", "text": "Llegamos a San Cristóbal de noche..." },
    { "type": "image", "url": "http://127.0.0.1:8000/static/img/canon.png", "caption": "Vista desde la lancha" }
  ]
}
```
Obligatorios: `title`, `subtitle`, `blocks` (mínimo 1 bloque válido).
- **Respuesta 201:**
```json
{
  "id": 2,
  "slug": "mi-viaje",
  "title": "Mi viaje",
  "status": "draft",
  "author": { "id": 1, "name": "Hector" },
  "createdAt": "2026-11-25T21:00:00Z"
}
```
- **Errores:** 400 `VALIDATION` (faltan campos, no hay bloques, un bloque tiene un `type` desconocido o le faltan campos) · 401 · 403

#### `GET /posts`
- **Descripción:** Lista los posts del CMS, sin bloques para que la lista sea ligera. El admin ve borradores y publicados; el reader solo publicados.
- **Auth:** admin, reader
- **Parámetros:** `?page=1&limit=10&status=draft` (`page` ≥ 1; `limit` de 1 a 100, por defecto 10; `status` opcional)
- **Respuesta 200:**
```json
{
  "posts": [
    {
      "id": 2,
      "slug": "mi-viaje",
      "title": "Mi viaje",
      "subtitle": "Días en Chiapas",
      "status": "draft",
      "author": { "id": 1, "name": "Hector" },
      "updatedAt": "2026-11-25T21:00:00Z"
    }
  ],
  "page": 1,
  "total": 2
}
```
- **Errores:** 400 parámetros inválidos · 401

#### `GET /posts/{id}`
- **Descripción:** Devuelve un post completo con todos sus bloques (lo usa el editor para abrirlo).
- **Auth:** admin, reader (el reader solo si está publicado)
- **Respuesta 200:** el post con todos los campos del modelo 4.1
- **Errores:** 401 · 404 no existe (o es un borrador y lo pide el reader)

#### `PUT /posts/{id}`
- **Descripción:** Reemplaza el post con la lista completa de bloques tal como queda después de editar. También sirve para cambiarlo de `draft` a `published`.
- **Auth:** admin
- **Body:** los mismos campos que `POST /posts`
- **Respuesta 200:** el post actualizado (modelo 4.1)
- **Errores:** 400 `VALIDATION` · 401 · 403 · 404

#### `DELETE /posts/{id}`
- **Descripción:** Elimina un post. Si estaba en el blog, desaparece en la siguiente generación del sitio.
- **Auth:** admin
- **Respuesta 204:** sin contenido
- **Errores:** 401 · 403 · 404

#### `GET /metrics`
- **Descripción:** Métricas del blog (visitas) y del CMS (posts, contenido y generaciones).
- **Auth:** admin
- **Parámetros:** `?days=14&tzOffset=-360`
  - `days`: días que cubre la gráfica de visitas (de 7 a 90, por defecto 14).
  - `tzOffset`: minutos de diferencia con UTC, para agrupar las visitas por día local (Guatemala: `-360`; por defecto `0`).
- **Respuesta 200:**
```json
{
  "generatedAt": "2026-11-25T21:00:00Z",
  "posts": { "total": 4, "published": 2, "drafts": 2 },
  "views": {
    "total": 120,
    "periodDays": 14,
    "period": 92,
    "previousPeriod": 28,
    "byDay": [
      { "date": "2026-11-12", "views": 3 },
      { "date": "2026-11-13", "views": 5 }
    ]
  },
  "topPosts": [
    { "slug": "mi-viaje", "title": "Mi viaje", "views": 64, "postId": 2 }
  ],
  "content": {
    "blocks": 18,
    "words": 540,
    "avgBlocksPerPost": 4.5,
    "byType": { "heading": 3, "paragraph": 8, "image": 3, "quote": 1, "list": 2, "code": 1, "divider": 0 }
  },
  "builds": { "total": 3, "ready": 2, "failed": 1, "lastReadyAt": "2026-11-25T20:58:04Z" }
}
```
  - `byDay` trae un elemento por cada día del periodo (en el ejemplo se muestran 2 de 14).
  - `previousPeriod` son las visitas de los `days` días anteriores, para comparar.
  - `topPosts` trae los 5 posts más vistos; `postId` es `null` si el post ya se eliminó del CMS.
- **Errores:** 400 parámetros fuera de rango · 401 · 403

---

#### `GET /landing`
- **Descripción:** El contenido completo de la landing (modelo 4.5).
- **Auth:** admin
- **Respuesta 200:**
```json
{
  "pageTitle": "ZukeDev - Portafolio",
  "brand": { "name": "ZukeDev", "logo": "http://127.0.0.1:8000/landing-assets/images/logo.jpg" },
  "headerLinks": [{ "label": "GitHub", "url": "https://github.com/HectorCruz2007" }],
  "hero": {
    "avatar": "http://127.0.0.1:8000/landing-assets/images/avatar.jpg",
    "title": "Hola! soy Zuke",
    "description": "Estudiante de ITIID y aprendiz de Godot Engine para desarrollo de videojuegos.",
    "image": "http://127.0.0.1:8000/landing-assets/images/hero-character.png",
    "githubLabel": "GitHub - HectorCruz2007",
    "githubUrl": "https://github.com/HectorCruz2007",
    "contactLabel": "Información de contacto"
  },
  "projectsUrl": "https://github.com/HectorCruz2007?tab=repositories",
  "projects": [{ "title": "MelonMint", "description": "…", "image": "…", "url": null, "technologies": ["rust", "html"] }],
  "skills": [{ "name": "GDScript", "description": "…", "image": "…" }],
  "networks": [{ "label": "Discord", "kind": "copy", "value": "usuario" }],
  "updatedAt": "2026-12-01T23:59:00Z"
}
```
- **Errores:** 401 · 403

#### `PUT /landing`
- **Descripción:** Reemplaza todo el contenido de la landing. No la publica: para eso se usa `POST /builds` con `siteId` 2.
- **Auth:** admin
- **Body:** la landing completa, igual a la respuesta de `GET /landing` sin `updatedAt`
- **Respuesta 200:** la landing guardada (con `updatedAt`)
- **Errores:** 400 `VALIDATION` con `fields` como `hero.githubUrl` o `projects.0.technologies.0` · 401 · 403

#### `GET /landing/technologies`
- **Descripción:** Los iconos que se pueden poner en un proyecto (lista cerrada).
- **Auth:** admin
- **Respuesta 200:**
```json
[{ "id": "forge", "label": "Forge", "icon": "http://127.0.0.1:8000/landing-assets/icons/forge.png" }]
```
- **Errores:** 401 · 403

### 6.2 Generador de sitios

#### `POST /builds`
- **Descripción:** Inicia la generación de un sitio. Con `siteId` 1 (blog) usa los posts publicados del CMS; con `siteId` 2 (landing) usa su contenido y los últimos posts del blog ya publicado, y no pide que haya posts. Corre en segundo plano en tres pasos: leer, generar las páginas HTML y subirlas a GitHub Pages (cada sitio a su repositorio). Solo corre una generación a la vez, de cualquiera de los dos sitios.
- **Auth:** admin
- **Body:**
```json
{ "siteId": 1 }
```
`siteId`: `1` blog, `2` landing.
- **Respuesta 202:**
```json
{ "buildId": 7, "status": "in_progress" }
```
- **Errores:** 400 falta `siteId` · 401 · 403 · 404 el sitio no existe · 409 `BUILD_IN_PROGRESS` ya hay una generación en proceso

#### `GET /builds`
- **Descripción:** Historial de generaciones, de la más reciente a la más antigua. Con `?siteId=1` o `?siteId=2` solo las de ese sitio.
- **Auth:** admin
- **Respuesta 200:** lista de generaciones (modelo 4.3)
- **Errores:** 400 `siteId` no es un número · 401 · 403

#### `GET /builds/{id}`
- **Descripción:** Estado de una generación. Mientras `status` es `in_progress`, se consulta cada segundo para ver el avance.
- **Auth:** admin
- **Respuesta 200:**
```json
{
  "id": 7,
  "siteId": 1,
  "status": "ready",
  "startedAt": "2026-11-25T20:58:00Z",
  "finishedAt": "2026-11-25T20:58:04Z",
  "postCount": 2,
  "url": "https://hector.github.io/zukedevblog/",
  "commitUrl": "https://github.com/hector/zukedevblog/commit/1a2b3c4...",
  "message": null,
  "steps": [
    { "name": "Leer posts publicados del CMS", "status": "done" },
    { "name": "Generar páginas HTML", "status": "done" },
    { "name": "Publicar en GitHub Pages", "status": "done" }
  ],
  "log": ["14:58:00  leyendo posts con status=published", "14:58:00  2 posts encontrados", "...",
          "14:58:03  sitio publicado en https://hector.github.io/zukedevblog/ (GitHub tarda 1 o 2 minutos en mostrar los cambios)"]
}
```
- **Si falla:** `status` es `failed`, el paso que falló queda en `failed` y `message` explica el motivo. Por ejemplo: no hay posts publicados, falta configurar GitHub Pages en `.env`, o GitHub rechazó el token.
- **Errores:** 401 · 403 · 404 no existe

---

#### `GET /sites/{id}`
- **Descripción:** Datos del sitio (1 blog, 2 landing) y a dónde se publica. El CMS lo usa para mostrar el destino antes de generar. Nunca devuelve el token.
- **Auth:** admin
- **Respuesta 200:**
```json
{
  "id": 1,
  "name": "ZukeDevBlog",
  "provider": "GitHub Pages",
  "repo": "hector/zukedevblog",
  "branch": "main",
  "url": "https://hector.github.io/zukedevblog/",
  "configured": true
}
```
`configured` es `false` si falta el token o el repositorio en `.env` (`GITHUB_PAGES_REPO` para el blog, `GITHUB_LANDING_REPO` para la landing). El sitio 2 se llama `ZukeDev (landing)`.
- **Errores:** 401 · 403 · 404 el sitio no existe

---

### 6.3 Servidor web

El blog publicado está en **GitHub Pages** (ver 4.3). La API conserva estas rutas públicas como **vista previa local** del blog: devuelven lo mismo que se publicó en la **última generación exitosa** y solo incluyen posts publicados. No piden token.

#### `GET /public/posts`
- **Descripción:** Lista los posts del blog, del más reciente al más antiguo.
- **Auth:** No
- **Parámetros:** `?page=1&limit=10`
- **Respuesta 200:**
```json
{
  "posts": [
    {
      "slug": "mi-viaje",
      "title": "Mi viaje",
      "subtitle": "Días en Chiapas",
      "coverImage": "http://127.0.0.1:8000/static/img/portada.png",
      "author": { "name": "Hector" },
      "createdAt": "2026-11-25T21:00:00Z"
    }
  ],
  "page": 1,
  "total": 2
}
```

#### `GET /public/posts/{slug}`
- **Descripción:** Devuelve un post del blog con sus bloques.
- **Auth:** No
- **Respuesta 200:** los campos de la lista más `blocks`:
```json
{
  "slug": "mi-viaje",
  "title": "Mi viaje",
  "subtitle": "Días en Chiapas",
  "coverImage": "http://127.0.0.1:8000/static/img/portada.png",
  "author": { "name": "Hector" },
  "createdAt": "2026-11-25T21:00:00Z",
  "blocks": [
    { "type": "paragraph", "text": "Llegamos a San Cristóbal de noche..." },
    { "type": "heading", "text": "El Cañón del Sumidero", "level": 2 }
  ]
}
```
- **Errores:** 404 no existe o no está en el sitio publicado

#### `POST /public/posts/{slug}/views`
- **Descripción:** Registra una visita al post. El blog la envía al abrir un post, una vez por sesión del navegador.
- **Auth:** No
- **Respuesta 204:** sin contenido
- **Errores:** 404 no existe o no está en el sitio publicado
