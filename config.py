"""Configuración de GitHub Pages. Se lee del archivo .env (ver .env.example).

El token nunca se devuelve en la API ni se escribe en el registro.
"""

import os
from dataclasses import dataclass
from typing import Optional

from utils import BASE_DIR

ENV_FILE = BASE_DIR / ".env"


def load_env_file(path=ENV_FILE) -> None:
    """Lee líneas NOMBRE=valor del .env. Las variables que ya existen en el sistema tienen prioridad."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip('"').strip("'"))


@dataclass
class PagesConfig:
    token: str
    repo: str  # "usuario/repositorio"
    branch: str

    @property
    def configured(self) -> bool:
        return bool(self.token and self.repo and "/" in self.repo)

    @property
    def owner(self) -> str:
        return self.repo.split("/")[0] if "/" in self.repo else ""

    @property
    def name(self) -> str:
        return self.repo.split("/")[1] if "/" in self.repo else ""

    @property
    def url(self) -> Optional[str]:
        """usuario/usuario.github.io -> https://usuario.github.io/ ; usuario/blog -> https://usuario.github.io/blog/"""
        if "/" not in self.repo:
            return None
        owner = self.owner.lower()
        if self.name.lower() == f"{owner}.github.io":
            return f"https://{owner}.github.io/"
        return f"https://{owner}.github.io/{self.name}/"


def pages_config() -> PagesConfig:
    """Se lee en cada generación, así un cambio en .env se nota al reiniciar la API."""
    return PagesConfig(
        token=os.environ.get("GITHUB_PAGES_TOKEN", "").strip(),
        repo=os.environ.get("GITHUB_PAGES_REPO", "").strip().strip("/"),
        branch=os.environ.get("GITHUB_PAGES_BRANCH", "main").strip() or "main",
    )
