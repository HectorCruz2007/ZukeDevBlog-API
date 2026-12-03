"""Generador de sitios: crea las páginas HTML y las publica en GitHub Pages.

Hay dos sitios: el blog (id 1) y la landing (id 2), cada uno en su propio repositorio. Una generación corre en
segundo plano en tres pasos y guarda su avance en la base (pasos y registro), así GET /builds/{id} muestra el
progreso real. Solo corre una generación a la vez, de cualquiera de los dos sitios.

Si el blog termina bien, esa copia de los posts pasa a ser también la vista previa local del blog (rutas /public).
La landing se publica con el contenido guardado en GET /landing y los últimos posts del blog ya publicado.
"""

import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict
from urllib.parse import urlparse

import data
import github_pages
import landing_builder
import site_builder
from config import PagesConfig, landing_config, landing_utc_offset, pages_config
from models.build import BLOG_SITE_ID, BUILD_STEPS, LANDING_SITE_ID, BuildOut, BuildStep
from models.landing import LandingIn
from utils import BASE_DIR, IMAGES_DIR, now

SITE_ID = BLOG_SITE_ID
SITE_IDS = (BLOG_SITE_ID, LANDING_SITE_ID)
SITE_NAMES = {BLOG_SITE_ID: "ZukeDevBlog", LANDING_SITE_ID: "ZukeDev (landing)"}
SITE_DIR = BASE_DIR / "site"  # copia local de lo que se sube al repositorio del blog
LANDING_DIR = BASE_DIR / "site_landing"  # copia local de la landing (la vista previa /landing-preview/ se arma aparte, no depende de esta carpeta)
RUN_IN_BACKGROUND = True  # las pruebas lo cambian a False para que la generación termine en la misma petición

_start_lock = threading.Lock()


class BuildInProgress(Exception):
    """Ya hay una generación corriendo."""


def site_config(site_id: int) -> PagesConfig:
    return landing_config() if site_id == LANDING_SITE_ID else pages_config()


def recent_blogs():
    """Los últimos posts del blog ya publicado (los que muestra la landing), del más nuevo al más viejo."""
    posts = sorted(data.get_site().values(), key=lambda p: p.created_at, reverse=True)
    return posts[:landing_builder.RECENT_BLOGS]


def start_build(site_id: int = SITE_ID) -> int:
    """Crea la generación (con los posts publicados o los blogs recientes) y la arranca. Devuelve su id."""
    with _start_lock:
        if data.has_build_in_progress():
            raise BuildInProgress()
        if site_id == LANDING_SITE_ID:
            posts = recent_blogs()
        else:
            posts = [p for p in data.list_posts() if p.status == "published"]
        build = data.insert_build({
            "site_id": site_id,
            "status": "in_progress",
            "started_at": now(),
            "finished_at": None,
            "message": None,
            "posts": posts,
            "steps": [{"name": name, "status": "pending"} for name in BUILD_STEPS[site_id]],
            "log": [],
            "url": None,
            "commit_url": None,
        })
    if RUN_IN_BACKGROUND:
        threading.Thread(target=run, args=(build,), daemon=True, name=f"build-{build['id']}").start()
    else:
        run(build)
    return build["id"]


def write_local_copy(files: Dict[str, bytes], target: Path) -> None:
    """Escribe el sitio en una carpeta local (se borra la versión anterior).

    Se vacía el CONTENIDO de la carpeta, no la carpeta misma: borrarla exige permiso de escritura en su carpeta madre
    (en el contenedor /app es de root y la API corre como usuario sin privilegios) y falla si la carpeta es un volumen.
    """
    target.mkdir(parents=True, exist_ok=True)
    for old in target.iterdir():
        if old.is_dir() and not old.is_symlink():
            shutil.rmtree(old)
        else:
            old.unlink()
    for path, content in files.items():
        file = target / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)


def run(build: dict) -> None:
    """Hace los tres pasos y guarda el avance después de cada cambio."""
    current = 0
    site_id = build.get("site_id", SITE_ID)
    is_landing = site_id == LANDING_SITE_ID

    def log(line: str) -> None:
        build["log"].append(f"{datetime.now().astimezone():%H:%M:%S}  {line}")
        data.update_build(build)

    def set_step(index: int, status: str) -> None:
        nonlocal current
        current = index
        build["steps"][index]["status"] = status
        data.update_build(build)

    def fail(message: str) -> None:
        build["steps"][current]["status"] = "failed"
        build["status"] = "failed"
        build["finished_at"] = now()
        build["message"] = message
        log(f"error: {message}")

    try:
        # 1. Leer el contenido
        set_step(0, "running")
        posts = build["posts"]
        if is_landing:
            log("leyendo el contenido de la landing")
            stored = data.get_landing()
            if stored is None:
                return fail("La landing todavía no tiene contenido. Guárdala desde el CMS antes de generarla.")
            content = LandingIn.model_validate(stored["content"])
            log(f"{len(posts)} blogs recientes encontrados")
            if not posts:
                log("aviso: el blog todavía no tiene posts generados; la sección Blogs recientes quedará vacía")
        else:
            log("leyendo posts con status=published")
            log(f"{len(posts)} posts encontrados")
            if not posts:
                return fail("No hay posts publicados: publica al menos uno antes de generar el sitio.")
        set_step(0, "done")

        # 2. Generar la página
        set_step(1, "running")
        cfg = site_config(site_id)
        if is_landing:
            blog_url = pages_config().url if pages_config().repo else None
            files, missing = landing_builder.build_landing(content, posts, blog_url, IMAGES_DIR, landing_utc_offset())
            local_dir, local_name = LANDING_DIR, "site_landing"
            log("/index.html generado")
            if blog_url is None:
                log("aviso: falta GITHUB_PAGES_REPO; las tarjetas de blogs no llevan enlace")
        else:
            base_path = urlparse(cfg.url).path if cfg.url else ""
            files, missing = site_builder.build_site(posts, IMAGES_DIR, base_path)
            local_dir, local_name = SITE_DIR, "site"
            log("/index.html generado")
            for post in posts:
                log(f"/posts/{post.slug}/index.html generado")
        for name in missing:
            log(f"aviso: no se encontró la imagen {name}; se omitió")
        write_local_copy(files, local_dir)
        log(f"{len(files)} archivos guardados en la carpeta {local_name}/")
        set_step(1, "done")

        # 3. Publicar en GitHub Pages
        set_step(2, "running")
        if not cfg.configured:
            if is_landing:
                return fail("Falta configurar el repositorio de la landing: agrega GITHUB_LANDING_REPO (y el token "
                            "GITHUB_PAGES_TOKEN) al archivo .env y reinicia la API. La página sí se generó en la "
                            "carpeta site_landing/.")
            return fail("Falta configurar GitHub Pages: agrega GITHUB_PAGES_TOKEN y GITHUB_PAGES_REPO al archivo .env "
                        "y reinicia la API. Las páginas sí se generaron en la carpeta site/.")
        log(f"subiendo a github.com/{cfg.repo} (rama {cfg.branch})")
        message = (f"Generación #{build['id']}: landing con {len(posts)} blogs recientes" if is_landing
                   else f"Generación #{build['id']}: {len(posts)} posts")
        sha = github_pages.publish(cfg, files, message, log)
        build["url"] = cfg.url
        build["commit_url"] = f"https://github.com/{cfg.repo}/commit/{sha}"
        log(f"sitio publicado en {cfg.url} (GitHub tarda 1 o 2 minutos en mostrar los cambios)")
        build["steps"][2]["status"] = "done"
        build["status"] = "ready"
        build["finished_at"] = now()
        data.update_build(build)
        if not is_landing:
            data.replace_site(posts)  # la vista previa del blog muestra lo mismo que GitHub Pages
    except github_pages.PublishError as exc:
        fail(str(exc))
    except Exception as exc:  # cualquier otro problema se ve en la generación en lugar de dejarla colgada
        fail(f"Error inesperado al generar el sitio: {exc}")


def recover_interrupted() -> None:
    """Al encender la API: las generaciones que quedaron a medias (se apagó la API) se marcan como fallidas."""
    for build in data.list_builds():
        if build["status"] != "in_progress":
            continue
        for step in build["steps"] or []:
            if step["status"] == "running":
                step["status"] = "failed"
        build["status"] = "failed"
        build["finished_at"] = now()
        build["message"] = "La API se apagó mientras se generaba el sitio. Vuelve a generarlo."
        data.update_build(build)


def site_info(site_id: int = SITE_ID) -> dict:
    cfg = site_config(site_id)
    return {"id": site_id, "name": SITE_NAMES[site_id], "provider": "GitHub Pages", "repo": cfg.repo or None,
            "branch": cfg.branch, "url": cfg.url, "configured": cfg.configured}


def to_out(build: dict) -> BuildOut:
    site_id = build.get("site_id", SITE_ID)
    steps = build["steps"]
    if not steps:  # generaciones de una versión anterior, sin pasos guardados
        done = build["status"] == "ready"
        steps = [{"name": name, "status": "done" if done else ("failed" if i == 0 else "pending")}
                 for i, name in enumerate(BUILD_STEPS[site_id])]
    return BuildOut(
        id=build["id"],
        site_id=site_id,
        status=build["status"],
        started_at=build["started_at"],
        finished_at=build["finished_at"],
        post_count=len(build["posts"]),
        url=build["url"],
        commit_url=build["commit_url"],
        message=build["message"],
        steps=[BuildStep(**s) for s in steps],
        log=build["log"],
    )
