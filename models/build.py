from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from models.base import CamelModel

BuildStatus = Literal["in_progress", "ready", "failed"]
StepStatus = Literal["done", "running", "pending", "failed"]

# Sitios que genera el CMS
BLOG_SITE_ID = 1
LANDING_SITE_ID = 2

# Pasos de cada generación, en orden
BUILD_STEPS = {
    BLOG_SITE_ID: ["Leer posts publicados del CMS", "Generar páginas HTML", "Publicar en GitHub Pages"],
    LANDING_SITE_ID: ["Leer la landing y los blogs recientes", "Generar la página HTML", "Publicar en GitHub Pages"],
}


class BuildIn(CamelModel):
    """Body de POST /builds."""

    site_id: int = Field(examples=[1], description="1 = blog, 2 = landing")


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
    configured: bool  # False si falta el token o el repositorio del sitio en .env


class BuildOut(CamelModel):
    """Estado de una generación."""

    id: int
    site_id: int  # 1 = blog, 2 = landing
    status: BuildStatus
    started_at: datetime
    finished_at: Optional[datetime] = None
    post_count: int  # posts publicados (blog) o blogs recientes que muestra la landing
    url: Optional[str] = None  # dirección del sitio en GitHub Pages (cuando está ready)
    commit_url: Optional[str] = None  # commit con el que se publicó en GitHub
    message: Optional[str] = None  # motivo si falló
    steps: List[BuildStep]
    log: List[str]
