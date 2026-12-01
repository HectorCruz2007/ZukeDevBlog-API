"""Generador de sitios: crea las páginas HTML del blog y las publica en GitHub Pages.

Una generación corre en segundo plano en tres pasos y guarda su avance en la base (pasos y registro),
así GET /builds/{id} muestra el progreso real. Si termina bien, esa copia de los posts pasa a ser
también la vista previa local del blog (rutas /public).
"""

import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict
from urllib.parse import urlparse

import data
import github_pages
import site_builder
from config import pages_config
from models.build import BUILD_STEPS, BuildOut, BuildStep
from utils import BASE_DIR, IMAGES_DIR, now

SITE_ID = 1
SITE_NAME = "ZukeDevBlog"
SITE_DIR = BASE_DIR / "site"  # copia local de lo que se sube a GitHub Pages
RUN_IN_BACKGROUND = True  # las pruebas lo cambian a False para que la generación termine en la misma petición

_start_lock = threading.Lock()


class BuildInProgress(Exception):
    """Ya hay una generación corriendo."""


def start_build() -> int:
    """Crea la generación con los posts publicados y la arranca. Devuelve su id."""
    with _start_lock:
        if data.has_build_in_progress():
            raise BuildInProgress()
        build = data.insert_build({
            "status": "in_progress",
            "started_at": now(),
            "finished_at": None,
            "message": None,
            "posts": [p for p in data.list_posts() if p.status == "published"],
            "steps": [{"name": name, "status": "pending"} for name in BUILD_STEPS],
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
    """Escribe el sitio en la carpeta site/ (se borra la versión anterior)."""
    if target.exists():
        shutil.rmtree(target)
    for path, content in files.items():
        file = target / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)


def run(build: dict) -> None:
    """Hace los tres pasos y guarda el avance después de cada cambio."""
    current = 0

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
        # 1. Leer posts publicados
        set_step(0, "running")
        log("leyendo posts con status=published")
        posts = build["posts"]
        log(f"{len(posts)} posts encontrados")
        if not posts:
            return fail("No hay posts publicados: publica al menos uno antes de generar el sitio.")
        set_step(0, "done")

        # 2. Generar páginas HTML
        set_step(1, "running")
        cfg = pages_config()
        base_path = urlparse(cfg.url).path if cfg.url else ""
        files, missing = site_builder.build_site(posts, IMAGES_DIR, base_path)
        log("/index.html generado")
        for post in posts:
            log(f"/posts/{post.slug}/index.html generado")
        for name in missing:
            log(f"aviso: no se encontró la imagen {name}; se omitió")
        write_local_copy(files, SITE_DIR)
        log(f"{len(files)} archivos guardados en la carpeta site/")
        set_step(1, "done")

        # 3. Publicar en GitHub Pages
        set_step(2, "running")
        if not cfg.configured:
            return fail("Falta configurar GitHub Pages: agrega GITHUB_PAGES_TOKEN y GITHUB_PAGES_REPO al archivo .env "
                        "y reinicia la API. Las páginas sí se generaron en la carpeta site/.")
        log(f"subiendo a github.com/{cfg.repo} (rama {cfg.branch})")
        sha = github_pages.publish(cfg, files, f"Generación #{build['id']}: {len(posts)} posts", log)
        build["url"] = cfg.url
        build["commit_url"] = f"https://github.com/{cfg.repo}/commit/{sha}"
        log(f"sitio publicado en {cfg.url} (GitHub tarda 1 o 2 minutos en mostrar los cambios)")
        build["steps"][2]["status"] = "done"
        build["status"] = "ready"
        build["finished_at"] = now()
        data.update_build(build)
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


def site_info() -> dict:
    cfg = pages_config()
    return {"id": SITE_ID, "name": SITE_NAME, "provider": "GitHub Pages", "repo": cfg.repo or None,
            "branch": cfg.branch, "url": cfg.url, "configured": cfg.configured}


def to_out(build: dict) -> BuildOut:
    steps = build["steps"]
    if not steps:  # generaciones de una versión anterior, sin pasos guardados
        done = build["status"] == "ready"
        steps = [{"name": name, "status": "done" if done else ("failed" if i == 0 else "pending")}
                 for i, name in enumerate(BUILD_STEPS)]
    return BuildOut(
        id=build["id"],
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
