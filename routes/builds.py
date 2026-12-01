from typing import List

from fastapi import APIRouter, Depends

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
    description=("Genera las páginas HTML con los posts publicados y las sube a GitHub Pages. Corre en segundo plano: "
                 "consulta su avance con GET /builds/{id}. Responde 409 si ya hay una generación en proceso."),
    responses=doc_errors(400, 401, 403, 404, 409),
)
def start_build(build_in: BuildIn, admin: UserInternal = Depends(require_admin)) -> BuildAccepted:
    if build_in.site_id != generator.SITE_ID:
        raise ApiError(404, "NOT_FOUND", f"No existe un sitio con id {build_in.site_id}")
    try:
        build_id = generator.start_build()
    except generator.BuildInProgress:
        raise ApiError(409, "BUILD_IN_PROGRESS", "Ya hay una generación en proceso. Espera a que termine.")
    return BuildAccepted(build_id=build_id, status="in_progress")


@router.get("", response_model=List[BuildOut], summary="Historial de generaciones (solo admin)",
            responses=doc_errors(401, 403))
def list_builds(admin: UserInternal = Depends(require_admin)) -> List[BuildOut]:
    return [generator.to_out(b) for b in data.list_builds()]


@router.get("/{build_id}", response_model=BuildOut, summary="Estado de una generación (solo admin)",
            responses=doc_errors(400, 401, 403, 404))
def get_build(build_id: int, admin: UserInternal = Depends(require_admin)) -> BuildOut:
    build = data.get_build(build_id)
    if build is None:
        raise ApiError(404, "NOT_FOUND", f"No existe una generación con id {build_id}")
    return generator.to_out(build)
