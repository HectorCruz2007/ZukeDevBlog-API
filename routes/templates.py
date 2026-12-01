from typing import List

from fastapi import APIRouter, Depends, Response

import data
from errors import ApiError, doc_errors
from models.template import Template, TemplateIn, TemplateSummary
from models.user import UserInternal
from security import require_admin
from utils import now

router = APIRouter(prefix="/templates", tags=["Plantillas"])


def get_template_or_404(template_id: int) -> Template:
    template = data.get_template(template_id)
    if template is None:
        raise ApiError(404, "NOT_FOUND", f"No existe una plantilla con id {template_id}")
    return template


def check_editable(template: Template) -> None:
    if template.built_in:
        raise ApiError(403, "FORBIDDEN", "Las plantillas incluidas no se pueden modificar ni eliminar. Duplícala para crear tu versión.")


@router.get("", response_model=List[TemplateSummary], summary="Listar plantillas (solo admin)",
            description="Primero las incluidas y después las del administrador, de la más reciente a la más antigua.",
            responses=doc_errors(401, 403))
def list_templates(admin: UserInternal = Depends(require_admin)) -> List[TemplateSummary]:
    templates = data.list_templates()
    built_in = [t for t in templates if t.built_in]
    custom = sorted((t for t in templates if not t.built_in), key=lambda t: t.updated_at, reverse=True)
    return [
        TemplateSummary(id=t.id, name=t.name, description=t.description, built_in=t.built_in,
                        block_types=[b.type for b in t.blocks], updated_at=t.updated_at)
        for t in built_in + custom
    ]


@router.get("/{template_id}", response_model=Template, summary="Ver una plantilla con sus bloques (solo admin)",
            responses=doc_errors(400, 401, 403, 404))
def get_template(template_id: int, admin: UserInternal = Depends(require_admin)) -> Template:
    return get_template_or_404(template_id)


@router.post("", status_code=201, response_model=Template, summary="Crear plantilla (solo admin)",
             description="Los bloques pueden ir vacíos y llevar una pista (`hint`).",
             responses=doc_errors(400, 401, 403))
def create_template(template_in: TemplateIn, admin: UserInternal = Depends(require_admin)) -> Template:
    timestamp = now()
    return data.insert_template(built_in=False, created_at=timestamp, updated_at=timestamp, **dict(template_in))


@router.put("/{template_id}", response_model=Template, summary="Editar plantilla (solo admin)",
            description="Las plantillas incluidas no se pueden editar (403).",
            responses=doc_errors(400, 401, 403, 404))
def update_template(template_id: int, template_in: TemplateIn, admin: UserInternal = Depends(require_admin)) -> Template:
    template = get_template_or_404(template_id)
    check_editable(template)
    updated = template.model_copy(update={**dict(template_in), "updated_at": now()})
    return data.update_template(updated)


@router.delete("/{template_id}", status_code=204, response_class=Response, summary="Eliminar plantilla (solo admin)",
               description="Las plantillas incluidas no se pueden eliminar (403). Los posts creados con ella no cambian.",
               responses=doc_errors(401, 403, 404))
def delete_template(template_id: int, admin: UserInternal = Depends(require_admin)) -> Response:
    check_editable(get_template_or_404(template_id))
    data.delete_template(template_id)
    return Response(status_code=204)
