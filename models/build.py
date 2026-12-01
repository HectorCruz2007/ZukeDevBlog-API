from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from models.base import CamelModel

BuildStatus = Literal["in_progress", "ready", "failed"]
StepStatus = Literal["done", "running", "pending", "failed"]

# Pasos de cada generación, en orden
BUILD_STEPS = ["Leer posts publicados del CMS", "Generar páginas HTML", "Publicar en GitHub Pages"]


class BuildIn(CamelModel):
    """Body de POST /builds."""

    site_id: int = Field(examples=[1])


class BuildAccepted(CamelModel):
    """Respuesta 202 de POST /builds."""

    build_id: int
    status: BuildStatus


class BuildStep(BaseModel):
    name: str
    status: StepStatus


class SiteOut(CamelModel):
    """Datos del sitio y a dónde se publica (el token nunca se devuelve)."""

    id: int
    name: str
    provider: str
    repo: Optional[str] = None  # "usuario/repositorio"
    branch: str
    url: Optional[str] = None
    configured: bool  # False si falta GITHUB_PAGES_TOKEN o GITHUB_PAGES_REPO en .env


class BuildOut(CamelModel):
    """Estado de una generación."""

    id: int
    status: BuildStatus
    started_at: datetime
    finished_at: Optional[datetime] = None
    post_count: int
    url: Optional[str] = None  # dirección del sitio en GitHub Pages (cuando está ready)
    commit_url: Optional[str] = None  # commit con el que se publicó en GitHub
    message: Optional[str] = None  # motivo si falló
    steps: List[BuildStep]
    log: List[str]
