from typing import List, Optional

from fastapi import APIRouter, Depends, Query

import data
import generator
from errors import ApiError, doc_errors
from models.build import BuildAccepted, BuildIn, BuildOut
from models.user import UserInternal
from security import require_admin

router = APIRouter(prefix="/builds", tags=["Generador de sitios"])


@router.post(
    "",
    status_code=202,
    response_model=BuildAccepted,
    summary="Generar el sitio (solo admin)",
    description=("Genera las páginas HTML y las sube a GitHub Pages. `siteId` 1 es el blog (con los posts publicados) y "
                 "2 es la landing (con su contenido y los últimos posts del blog). Corre en segundo plano: "
                 "consulta su avance con GET /builds/{id}. Responde 409 si ya hay una generación en proceso."),
    responses=doc_errors(400, 401, 403, 404, 409),
)
def start_build(build_in: BuildIn, admin: UserInternal = Depends(require_admin)) -> BuildAccepted:
    if build_in.site_id not in generator.SITE_IDS:
        raise ApiError(404, "NOT_FOUND", f"No existe un sitio con id {build_in.site_id}")
    try:
        build_id = generator.start_build(build_in.site_id)
    except generator.BuildInProgress:
        raise ApiError(409, "BUILD_IN_PROGRESS", "Ya hay una generación en proceso. Espera a que termine.")
    return BuildAccepted(build_id=build_id, status="in_progress")


@router.get("", response_model=List[BuildOut], summary="Historial de generaciones (solo admin)",
            description="De la más reciente a la más antigua. Con `siteId` solo las de ese sitio.",
            responses=doc_errors(400, 401, 403))
def list_builds(siteId: Optional[int] = Query(None, description="1 = blog, 2 = landing"),
                admin: UserInternal = Depends(require_admin)) -> List[BuildOut]:
    return [generator.to_out(b) for b in data.list_builds(siteId)]


@router.get("/{build_id}", response_model=BuildOut, summary="Estado de una generación (solo admin)",
            responses=doc_errors(400, 401, 403, 404))
def get_build(build_id: int, admin: UserInternal = Depends(require_admin)) -> BuildOut:
    build = data.get_build(build_id)
    if build is None:
        raise ApiError(404, "NOT_FOUND", f"No existe una generación con id {build_id}")
    return generator.to_out(build)
