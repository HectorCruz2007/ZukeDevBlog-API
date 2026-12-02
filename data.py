"""Base de datos SQLite (archivo zukedev.db). Los datos se conservan al reiniciar el servidor.

Cada función abre su propia conexión, así funciona bien con las peticiones en paralelo de FastAPI.
Para empezar de cero, borra zukedev.db: al encender la API se vuelve a crear con los dos usuarios,
un post de bienvenida, la landing de ZukeDevLanding y las plantillas incluidas (sin visitas ni generaciones de ejemplo).
"""

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set

from landing_seed import default_landing
from models.landing import LandingIn
from models.post import Post
from models.template import Template
from models.user import UserInternal
from templates_built_in import BUILT_IN_TEMPLATES
from utils import BASE_DIR, hash_password, now

# Se puede cambiar con la variable de entorno ZUKEDEV_DB (las pruebas usan una base temporal)
DB_PATH = Path(os.environ.get("ZUKEDEV_DB", BASE_DIR / "zukedev.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'reader')),
    password_hash TEXT NOT NULL,
    token_version INTEGER NOT NULL DEFAULT 0  -- sube al cambiar la contraseña: los JWT anteriores dejan de servir
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL                     -- por ejemplo la clave para firmar los JWT
);
CREATE TABLE IF NOT EXISTS posts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    subtitle    TEXT NOT NULL,
    cover_image TEXT,
    blocks      TEXT NOT NULL,              -- lista de bloques en JSON
    status      TEXT NOT NULL CHECK (status IN ('draft', 'published')),
    author_id   INTEGER NOT NULL REFERENCES users(id),
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    deleted_at  TEXT                        -- si tiene fecha, el post está eliminado (oculto) pero no se borra
);
CREATE TABLE IF NOT EXISTS templates (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    blocks      TEXT NOT NULL,              -- bloques de plantilla en JSON
    built_in    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS builds (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    status      TEXT NOT NULL CHECK (status IN ('in_progress', 'ready', 'failed')),
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    message     TEXT,
    posts       TEXT NOT NULL,              -- copia de los posts publicados en JSON
    steps       TEXT,                       -- pasos [{name, status}] en JSON
    log         TEXT,                       -- registro en JSON
    url         TEXT,                       -- dirección en GitHub Pages
    commit_url  TEXT,                       -- commit en GitHub
    site_id     INTEGER NOT NULL DEFAULT 1  -- 1 = blog, 2 = landing
);
CREATE TABLE IF NOT EXISTS site (
    slug TEXT PRIMARY KEY,
    post TEXT NOT NULL                      -- post del sitio publicado en JSON
);
CREATE TABLE IF NOT EXISTS landing (
    id         INTEGER PRIMARY KEY CHECK (id = 1),  -- hay una sola landing
    content    TEXT NOT NULL,                       -- todo su contenido en JSON
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS views (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL,
    at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_views_at ON views(at);
"""

TABLES = ["views", "landing", "site", "builds", "templates", "posts", "settings", "users"]

# Columnas que se agregaron después: si la base es de una versión anterior, se crean al iniciar
NEW_COLUMNS = {
    "builds": ["steps TEXT", "log TEXT", "url TEXT", "commit_url TEXT", "site_id INTEGER NOT NULL DEFAULT 1"],
    "users": ["token_version INTEGER NOT NULL DEFAULT 0"],
    "posts": ["deleted_at TEXT"],
}


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Abre la base, guarda los cambios al terminar y la cierra."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------- Conversión ----------

def _dt(value: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(value) if value else None


def _iso(value: Optional[datetime]) -> Optional[str]:
    return value.isoformat() if value else None


def _dump(obj) -> dict:
    """Modelo de Pydantic (o dict) -> dict listo para JSON."""
    return obj.model_dump(mode="json", exclude_none=True) if hasattr(obj, "model_dump") else obj


def _to_json(items) -> str:
    return json.dumps([_dump(i) for i in items], ensure_ascii=False)


def _row_to_post(row: sqlite3.Row) -> Post:
    return Post(
        id=row["id"], slug=row["slug"], title=row["title"], subtitle=row["subtitle"],
        cover_image=row["cover_image"], blocks=json.loads(row["blocks"]), status=row["status"],
        author={"id": row["author_id"], "name": row["author_name"]},
        created_at=_dt(row["created_at"]), updated_at=_dt(row["updated_at"]),
    )


def _row_to_template(row: sqlite3.Row) -> Template:
    return Template(
        id=row["id"], name=row["name"], description=row["description"], blocks=json.loads(row["blocks"]),
        built_in=bool(row["built_in"]), created_at=_dt(row["created_at"]), updated_at=_dt(row["updated_at"]),
    )


def _row_to_build(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"], "status": row["status"], "started_at": _dt(row["started_at"]),
        "finished_at": _dt(row["finished_at"]), "message": row["message"],
        "posts": [Post.model_validate(p) for p in json.loads(row["posts"])],
        "steps": json.loads(row["steps"]) if row["steps"] else None,
        "log": json.loads(row["log"]) if row["log"] else [],
        "url": row["url"], "commit_url": row["commit_url"], "site_id": row["site_id"],
    }


# ---------- Usuarios ----------

def _user(row: Optional[sqlite3.Row]) -> Optional[UserInternal]:
    return UserInternal(**dict(row)) if row else None


def get_user(user_id: int) -> Optional[UserInternal]:
    with connect() as conn:
        return _user(conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone())


def find_user_by_email(email: str) -> Optional[UserInternal]:
    with connect() as conn:
        return _user(conn.execute("SELECT * FROM users WHERE email = ?", (email.strip().lower(),)).fetchone())


def update_password_hash(user_id: int, password_hash: str) -> None:
    """Cambia solo el hash (por ejemplo al pasar de SHA-256 a bcrypt). Los tokens siguen valiendo."""
    with connect() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))


def change_password(user_id: int, password_hash: str) -> None:
    """Guarda la contraseña nueva y sube token_version: todos los JWT anteriores dejan de servir."""
    with connect() as conn:
        conn.execute("UPDATE users SET password_hash = ?, token_version = token_version + 1 WHERE id = ?",
                     (password_hash, user_id))


# ---------- Ajustes ----------

def get_setting(key: str) -> Optional[str]:
    with connect() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(key: str, value: str) -> None:
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, value))


# ---------- Posts ----------

POST_SELECT = "SELECT p.*, u.name AS author_name FROM posts p JOIN users u ON u.id = p.author_id"


def list_posts() -> List[Post]:
    """Todos los posts que no están eliminados, del más nuevo al más viejo."""
    with connect() as conn:
        return [_row_to_post(r) for r in conn.execute(f"{POST_SELECT} WHERE p.deleted_at IS NULL ORDER BY p.id DESC")]


def get_post(post_id: int) -> Optional[Post]:
    with connect() as conn:
        row = conn.execute(f"{POST_SELECT} WHERE p.id = ? AND p.deleted_at IS NULL", (post_id,)).fetchone()
    return _row_to_post(row) if row else None


def taken_slugs() -> Set[str]:
    """Todos los slugs, también los de posts eliminados: así un post nuevo no hereda las visitas de uno borrado."""
    with connect() as conn:
        return {r["slug"] for r in conn.execute("SELECT slug FROM posts")}


def insert_post(*, slug, title, subtitle, cover_image, blocks, status, author_id, created_at, updated_at) -> Post:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO posts (slug, title, subtitle, cover_image, blocks, status, author_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (slug, title, subtitle, cover_image, _to_json(blocks), status, author_id,
             _iso(created_at), _iso(updated_at)),
        )
        post_id = cur.lastrowid
    return get_post(post_id)


def update_post(post: Post) -> Post:
    """Guarda los cambios de un post (el slug, el autor y la fecha de creación no cambian)."""
    with connect() as conn:
        conn.execute(
            "UPDATE posts SET title = ?, subtitle = ?, cover_image = ?, blocks = ?, status = ?, updated_at = ? "
            "WHERE id = ?",
            (post.title, post.subtitle, post.cover_image, _to_json(post.blocks), post.status,
             _iso(post.updated_at), post.id),
        )
    return get_post(post.id)


def delete_post(post_id: int, at: datetime) -> None:
    """Elimina un post sin borrarlo: solo se marca. Así sus visitas siguen contando en las métricas."""
    with connect() as conn:
        conn.execute("UPDATE posts SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL", (_iso(at), post_id))


def deleted_titles() -> Dict[str, str]:
    """Título de cada post eliminado, por slug (las métricas lo usan para seguir mostrando sus visitas)."""
    with connect() as conn:
        return {r["slug"]: r["title"] for r in conn.execute("SELECT slug, title FROM posts WHERE deleted_at IS NOT NULL")}


# ---------- Plantillas ----------

def list_templates() -> List[Template]:
    with connect() as conn:
        return [_row_to_template(r) for r in conn.execute("SELECT * FROM templates ORDER BY id")]


def get_template(template_id: int) -> Optional[Template]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
    return _row_to_template(row) if row else None


def insert_template(*, name, description, blocks, built_in, created_at, updated_at) -> Template:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO templates (name, description, blocks, built_in, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (name, description, _to_json(blocks), int(built_in), _iso(created_at), _iso(updated_at)),
        )
        template_id = cur.lastrowid
    return get_template(template_id)


def update_template(template: Template) -> Template:
    with connect() as conn:
        conn.execute("UPDATE templates SET name = ?, description = ?, blocks = ?, updated_at = ? WHERE id = ?",
                     (template.name, template.description, _to_json(template.blocks),
                      _iso(template.updated_at), template.id))
    return get_template(template.id)


def delete_template(template_id: int) -> None:
    with connect() as conn:
        conn.execute("DELETE FROM templates WHERE id = ?", (template_id,))


# ---------- Generaciones del sitio ----------

def list_builds(site_id: Optional[int] = None) -> List[dict]:
    """De la más reciente a la más antigua (de un sitio, o de todos si no se indica)."""
    with connect() as conn:
        if site_id is None:
            rows = conn.execute("SELECT * FROM builds ORDER BY id DESC")
        else:
            rows = conn.execute("SELECT * FROM builds WHERE site_id = ? ORDER BY id DESC", (site_id,))
        return [_row_to_build(r) for r in rows]


def get_build(build_id: int) -> Optional[dict]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM builds WHERE id = ?", (build_id,)).fetchone()
    return _row_to_build(row) if row else None


def has_build_in_progress() -> bool:
    with connect() as conn:
        return conn.execute("SELECT 1 FROM builds WHERE status = 'in_progress' LIMIT 1").fetchone() is not None


def insert_build(build: dict) -> dict:
    """Guarda una generación nueva y le pone su id."""
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO builds (status, started_at, finished_at, message, posts, steps, log, url, commit_url, site_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (build["status"], _iso(build["started_at"]), _iso(build["finished_at"]), build["message"],
             _to_json(build["posts"]), json.dumps(build.get("steps"), ensure_ascii=False),
             json.dumps(build.get("log", []), ensure_ascii=False), build.get("url"), build.get("commit_url"),
             build.get("site_id", 1)),
        )
        build["id"] = cur.lastrowid
    return build


def update_build(build: dict) -> None:
    """Guarda el avance: estado, fechas, mensaje, pasos, registro y enlaces (los posts no cambian)."""
    with connect() as conn:
        conn.execute(
            "UPDATE builds SET status = ?, started_at = ?, finished_at = ?, message = ?, steps = ?, log = ?, "
            "url = ?, commit_url = ? WHERE id = ?",
            (build["status"], _iso(build["started_at"]), _iso(build["finished_at"]), build["message"],
             json.dumps(build.get("steps"), ensure_ascii=False), json.dumps(build.get("log", []), ensure_ascii=False),
             build.get("url"), build.get("commit_url"), build["id"]),
        )


# ---------- Sitio publicado ----------

def get_site() -> Dict[str, Post]:
    """slug -> post de la última generación exitosa."""
    with connect() as conn:
        return {r["slug"]: Post.model_validate_json(r["post"]) for r in conn.execute("SELECT * FROM site")}


def get_site_post(slug: str) -> Optional[Post]:
    with connect() as conn:
        row = conn.execute("SELECT post FROM site WHERE slug = ?", (slug,)).fetchone()
    return Post.model_validate_json(row["post"]) if row else None


def replace_site(posts: List[Post]) -> None:
    """Publica un sitio nuevo: reemplaza todo el contenido anterior."""
    with connect() as conn:
        conn.execute("DELETE FROM site")
        conn.executemany("INSERT INTO site (slug, post) VALUES (?, ?)",
                         [(p.slug, json.dumps(_dump(p), ensure_ascii=False)) for p in posts])


# ---------- Landing ----------

def get_landing() -> Optional[dict]:
    """El contenido de la landing y cuándo se guardó, o None si todavía no existe."""
    with connect() as conn:
        row = conn.execute("SELECT content, updated_at FROM landing WHERE id = 1").fetchone()
    return {"content": json.loads(row["content"]), "updated_at": _dt(row["updated_at"])} if row else None


def save_landing(content: dict, updated_at: datetime) -> None:
    with connect() as conn:
        conn.execute("INSERT OR REPLACE INTO landing (id, content, updated_at) VALUES (1, ?, ?)",
                     (json.dumps(content, ensure_ascii=False), _iso(updated_at)))


def ensure_landing() -> None:
    """Si la base no tiene landing (base nueva o de una versión anterior), crea la que ya tenía ZukeDevLanding."""
    if get_landing() is None:
        save_landing(LandingIn.model_validate(default_landing()).model_dump(mode="json", by_alias=True), now())


# ---------- Visitas ----------

def add_view(slug: str, at: datetime) -> None:
    with connect() as conn:
        conn.execute("INSERT INTO views (slug, at) VALUES (?, ?)", (slug, _iso(at)))


def list_views() -> List[dict]:
    with connect() as conn:
        return [{"slug": r["slug"], "at": _dt(r["at"])} for r in conn.execute("SELECT slug, at FROM views")]


def clear_views() -> None:
    with connect() as conn:
        conn.execute("DELETE FROM views")


# ---------- Creación y datos iniciales ----------

DEFAULT_ADMIN_EMAIL = "hector@mail.com"


def configured_admin_email() -> str:
    """ADMIN_EMAIL del .env en minúsculas ("" si no está o no parece un correo)."""
    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    return email if "@" in email else ""


def sync_admin_email() -> None:
    """Si el .env tiene ADMIN_EMAIL, ese es el correo del administrador (también en una base que ya existe)."""
    email = configured_admin_email()
    if not email:
        return
    with connect() as conn:
        admin = conn.execute("SELECT id, email FROM users WHERE role = 'admin' ORDER BY id LIMIT 1").fetchone()
        if admin is None or admin["email"] == email:
            return
        if conn.execute("SELECT 1 FROM users WHERE email = ? AND id <> ?", (email, admin["id"])).fetchone():
            return  # ya lo usa otro usuario: no se toca
        conn.execute("UPDATE users SET email = ? WHERE id = ?", (email, admin["id"]))


def _seed() -> None:
    """Carga los dos usuarios, el post de bienvenida y las plantillas incluidas.

    No hay visitas ni generaciones de ejemplo: las métricas y el historial empiezan vacíos."""
    created = now()
    with connect() as conn:
        # Administrador: el único que escribe posts. Lector: solo lee publicados.
        conn.executemany(
            "INSERT INTO users (id, name, email, role, password_hash) VALUES (?, ?, ?, ?, ?)",
            [(1, "Hector", configured_admin_email() or DEFAULT_ADMIN_EMAIL, "admin", hash_password("admin123")),
             (2, "Lector", "lector@mail.com", "reader", hash_password("lector123"))],
        )

    insert_post(
        slug=WELCOME_SLUG,
        title="Bienvenido a ZukeDevBlog",
        subtitle="El primer post del blog",
        cover_image=None,
        blocks=[
            {"type": "paragraph", "text": "Este es el post de bienvenida que crea la API la primera vez que se enciende. Edítalo o elimínalo desde el CMS."},
            {"type": "heading", "text": "Qué vas a encontrar aquí", "level": 2},
            {"type": "list", "style": "bullet", "items": ["Viajes", "Código", "Lo que voy aprendiendo"]},
        ],
        status="published",
        author_id=1,
        created_at=created,
        updated_at=created,
    )

    # Plantillas incluidas
    for item in BUILT_IN_TEMPLATES:
        insert_template(built_in=True, created_at=created, updated_at=created, **item)

    ensure_landing()


WELCOME_SLUG = "bienvenido-a-zukedevblog"

# Las versiones anteriores cargaban, al crear la base, una generación #1 de ejemplo y 91 visitas falsas
# (las primeras 91 filas de views, todas del post de bienvenida y con los segundos en 00).
OLD_EXAMPLE_BUILD_LOG = "Generación de ejemplo creada junto con la base de datos."
OLD_EXAMPLE_VIEWS = 91


def purge_example_data() -> None:
    """Borra, una sola vez, la generación #1 y las visitas de ejemplo que dejaron las versiones anteriores.

    Solo borra lo que reconoce con seguridad; los posts, las visitas reales y tus generaciones no se tocan."""
    if get_setting("example_data_purged"):
        return
    with connect() as conn:
        examples = conn.execute("SELECT id FROM builds WHERE log LIKE ?", (f"%{OLD_EXAMPLE_BUILD_LOG}%",)).fetchall()
        if examples:  # solo las bases que se crearon con esos datos
            conn.executemany("DELETE FROM builds WHERE id = ?", [(r["id"],) for r in examples])
            rows = conn.execute("SELECT id, slug, at FROM views ORDER BY id LIMIT ?", (OLD_EXAMPLE_VIEWS,)).fetchall()
            if len(rows) == OLD_EXAMPLE_VIEWS and all(r["slug"] == WELCOME_SLUG and r["at"][17:19] == "00" for r in rows):
                conn.execute("DELETE FROM views WHERE id <= ?", (rows[-1]["id"],))
    set_setting("example_data_purged", "1")


def _add_new_columns(conn: sqlite3.Connection) -> None:
    for table, columns in NEW_COLUMNS.items():
        existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for column in columns:
            if column.split()[0] not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column}")


def init() -> None:
    """Crea las tablas si no existen y carga los datos iniciales solo si la base está vacía."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        _add_new_columns(conn)
        conn.execute("DROP TABLE IF EXISTS tokens")  # versión anterior: ahora los JWT no se guardan
        empty = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
    if empty:
        _seed()
    ensure_landing()  # bases de versiones anteriores: se agrega la landing sin tocar nada más
    sync_admin_email()
    purge_example_data()


def reset() -> None:
    """Borra todo y vuelve a cargar los datos iniciales (lo usan las pruebas)."""
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.execute("DROP TABLE IF EXISTS tokens")
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")  # los id vuelven a empezar en 1
    _seed()
