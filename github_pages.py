"""Sube el sitio a GitHub Pages con la API de GitHub, en un solo commit.

Pasos (API "Git Database"):
1. Lee el último commit de la rama.
2. Sube cada archivo como blob.
3. Crea un árbol con todos los archivos (reemplaza el sitio anterior completo).
4. Crea el commit y mueve la rama a ese commit.

No necesita git instalado. El token necesita permiso "Contents: Read and write" en el repositorio.
"""

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Callable, Dict, Optional

from config import PagesConfig

DEFAULT_API_URL = "https://api.github.com"
TIMEOUT_SECONDS = 30


class PublishError(Exception):
    """Error al publicar, con un mensaje en español para mostrar al admin."""


def _request(cfg: PagesConfig, method: str, path: str, body: Optional[dict] = None) -> dict:
    request = urllib.request.Request(
        os.environ.get("GITHUB_API_URL", DEFAULT_API_URL) + path,  # GITHUB_API_URL solo se cambia para pruebas locales
        method=method,
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={
            "Authorization": f"Bearer {cfg.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "ZukeDevBlog-generator",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read() or b"{}").get("message", "")
        except ValueError:
            detail = ""
        raise PublishError(_friendly_error(cfg, exc.code, detail)) from None
    except urllib.error.URLError as exc:
        raise PublishError(f"No se pudo conectar con GitHub ({exc.reason}). Revisa tu conexión a internet.") from None


def _friendly_error(cfg: PagesConfig, status: int, detail: str) -> str:
    if status == 401:
        return "GitHub rechazó el token: no es válido o ya expiró. Crea uno nuevo y cámbialo en .env."
    if status == 404:
        return (f"No se encontró el repositorio {cfg.repo} o la rama {cfg.branch}, o el token no tiene acceso a él. "
                f"Revisa {cfg.repo_var} y los permisos del token (deben cubrir este repositorio).")
    if status == 409:
        return f"El repositorio {cfg.repo} está vacío. Créalo con la opción \"Add a README file\" y vuelve a generar."
    if status == 403:
        return ("GitHub no dio permiso para escribir en el repositorio. "
                "El token necesita el permiso \"Contents: Read and write\".")
    return f"GitHub respondió {status}: {detail or 'error desconocido'}"


def publish(cfg: PagesConfig, files: Dict[str, bytes], message: str,
            log: Callable[[str], None] = lambda line: None) -> str:
    """Sube los archivos en un commit y devuelve el sha del commit."""
    repo = f"/repos/{cfg.repo}"
    ref = _request(cfg, "GET", f"{repo}/git/ref/heads/{cfg.branch}")
    parent = ref["object"]["sha"]
    log(f"rama {cfg.branch} encontrada (commit {parent[:7]})")

    tree = []
    for path, content in sorted(files.items()):
        blob = _request(cfg, "POST", f"{repo}/git/blobs",
                        {"content": base64.b64encode(content).decode("ascii"), "encoding": "base64"})
        tree.append({"path": path, "mode": "100644", "type": "blob", "sha": blob["sha"]})
    log(f"{len(tree)} archivos subidos")

    # Sin base_tree: el árbol nuevo reemplaza todo, así desaparecen los posts que ya no están publicados
    new_tree = _request(cfg, "POST", f"{repo}/git/trees", {"tree": tree})
    commit = _request(cfg, "POST", f"{repo}/git/commits",
                      {"message": message, "tree": new_tree["sha"], "parents": [parent]})
    _request(cfg, "PATCH", f"{repo}/git/refs/heads/{cfg.branch}", {"sha": commit["sha"]})
    log(f"commit {commit['sha'][:7]} publicado en {cfg.repo}")
    return commit["sha"]
