from fastapi import APIRouter, Query, Response

import data
from errors import ApiError, doc_errors
from models.public import PublicPost, PublicPostList, PublicPostSummary
from utils import now

# Vista previa del blog y registro de visitas: públicas y de solo lectura.
# Devuelven lo mismo que se publicó en GitHub Pages en la última generación exitosa.
router = APIRouter(prefix="/public", tags=["Blog público"])


def _published_site():
    return sorted(data.get_site().values(), key=lambda p: p.created_at, reverse=True)


@router.get("/posts", response_model=PublicPostList, summary="Lista pública de posts",
            responses=doc_errors(400))
def list_public_posts(page: int = Query(1, ge=1), limit: int = Query(10, ge=1, le=100)) -> PublicPostList:
    items = _published_site()
    start = (page - 1) * limit
    return PublicPostList(
        posts=[PublicPostSummary.model_validate(p.model_dump()) for p in items[start:start + limit]],
        page=page,
        total=len(items),
    )


@router.get("/posts/{slug}", response_model=PublicPost, summary="Ver un post público",
            responses=doc_errors(404))
def get_public_post(slug: str) -> PublicPost:
    post = data.get_site_post(slug)
    if post is None:
        raise ApiError(404, "NOT_FOUND", "No existe un post publicado con ese slug")
    return PublicPost.model_validate(post.model_dump())


@router.post("/posts/{slug}/views", status_code=204, response_class=Response, summary="Registrar una visita",
             description="La llama el blog al abrir un post. Se usa para las métricas del CMS.",
             responses=doc_errors(404))
def register_view(slug: str) -> Response:
    if data.get_site_post(slug) is None:
        raise ApiError(404, "NOT_FOUND", "No existe un post publicado con ese slug")
    data.add_view(slug, now())
    return Response(status_code=204)
