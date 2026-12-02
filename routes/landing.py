from typing import List

from fastapi import APIRouter, Depends, Request

import data
from errors import doc_errors
from landing_builder import TECHNOLOGY_CATALOG
from models.landing import LandingIn, LandingOut, TechnologyOut
from models.user import UserInternal
from security import require_admin
from utils import now

router = APIRouter(prefix="/landing", tags=["Landing"])

LOCAL_PREFIXES = ("/static/img/", "/landing-assets/")


def _images(content: dict):
    """Los lugares del contenido donde va una imagen: (diccionario, clave)."""
    yield content["brand"], "logo"
    yield content["hero"], "avatar"
    yield content["hero"], "image"
    for item in content["projects"] + content["skills"]:
        yield item, "image"


def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


def _to_relative(content: dict, base: str) -> dict:
    """Se guarda /static/img/x.jpg y no http://servidor/static/img/x.jpg: así la landing no depende de la dirección de la API."""
    for item, key in _images(content):
        value = item.get(key)
        if value and value.startswith(base) and value[len(base):].startswith(LOCAL_PREFIXES):
            item[key] = value[len(base):]
    return content


def _to_absolute(content: dict, base: str) -> dict:
    """El front necesita una dirección completa para mostrar las imágenes."""
    for item, key in _images(content):
        value = item.get(key)
        if value and value.startswith("/"):
            item[key] = base + value
    return content


def _out(stored: dict, request: Request) -> LandingOut:
    content = _to_absolute(stored["content"], _base(request))
    return LandingOut.model_validate({**content, "updatedAt": stored["updated_at"]})


@router.get("", response_model=LandingOut, summary="Ver el contenido de la landing (solo admin)",
            description="La landing completa: encabezado, hero, proyectos, habilidades y redes. Los blogs recientes "
                        "no están aquí: salen solos de los últimos posts publicados del blog.",
            responses=doc_errors(401, 403))
def get_landing(request: Request, admin: UserInternal = Depends(require_admin)) -> LandingOut:
    return _out(data.get_landing(), request)


@router.put("", response_model=LandingOut, summary="Guardar la landing (solo admin)",
            description="Reemplaza todo el contenido de la landing. No la publica: para eso usa POST /builds con "
                        "`siteId` 2.",
            responses=doc_errors(400, 401, 403))
def save_landing(body: LandingIn, request: Request, admin: UserInternal = Depends(require_admin)) -> LandingOut:
    content = _to_relative(body.model_dump(mode="json", by_alias=True), _base(request))
    data.save_landing(content, now())
    return _out(data.get_landing(), request)


@router.get("/technologies", response_model=List[TechnologyOut], summary="Tecnologías disponibles (solo admin)",
            description="Los iconos que se pueden poner en un proyecto. Es una lista cerrada.",
            responses=doc_errors(401, 403))
def list_technologies(request: Request, admin: UserInternal = Depends(require_admin)) -> List[TechnologyOut]:
    base = _base(request)
    return [TechnologyOut(id=key, label=label, icon=f"{base}/landing-assets/icons/{file}")
            for key, (label, file) in TECHNOLOGY_CATALOG.items()]
