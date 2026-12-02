from fastapi import APIRouter, Depends

import generator
from errors import ApiError, doc_errors
from models.build import SiteOut
from models.user import UserInternal
from security import require_admin

router = APIRouter(prefix="/sites", tags=["Generador de sitios"])


@router.get("/{site_id}", response_model=SiteOut, summary="Datos del sitio y destino en GitHub Pages (solo admin)",
            description="Sitio 1 (blog) o 2 (landing). Indica a qué repositorio se publica y si GitHub Pages ya está "
                        "configurado en .env. Nunca devuelve el token.",
            responses=doc_errors(400, 401, 403, 404))
def get_site(site_id: int, admin: UserInternal = Depends(require_admin)) -> SiteOut:
    if site_id not in generator.SITE_IDS:
        raise ApiError(404, "NOT_FOUND", f"No existe un sitio con id {site_id}")
    return SiteOut(**generator.site_info(site_id))
