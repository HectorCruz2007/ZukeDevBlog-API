from typing import Optional

from fastapi import APIRouter, Depends, Query, Response

import data
from errors import ApiError, doc_errors
from models.post import Post, PostCreatedOut, PostIn, PostListOut, PostStatus, PostSummary
from models.user import UserInternal
from security import get_current_user, require_admin
from utils import generate_slug, now

router = APIRouter(prefix="/posts", tags=["Posts"])


def get_post_or_404(post_id: int) -> Post:
    post = data.get_post(post_id)
    if post is None:
        raise ApiError(404, "NOT_FOUND", f"No existe un post con id {post_id}")
    return post


def can_see(post: Post, user: UserInternal) -> bool:
    """El admin ve todo; el lector solo publicados."""
    return user.role == "admin" or post.status == "published"


# ---------- Solo admin ----------

@router.post(
    "",
    status_code=201,
    response_model=PostCreatedOut,
    summary="Crear post (solo admin)",
    description="Crea un post con su lista de bloques. El autor se toma del token.",
    responses=doc_errors(400, 401, 403),
)
def create_post(post_in: PostIn, admin: UserInternal = Depends(require_admin)) -> Post:
    timestamp = now()
    return data.insert_post(
        slug=generate_slug(post_in.title, data.taken_slugs()),
        **dict(post_in),  # dict() conserva los bloques validados
        author_id=admin.id,
        created_at=timestamp,
        updated_at=timestamp,
    )  # response_model deja solo los campos de PostCreatedOut


@router.put(
    "/{post_id}",
    response_model=Post,
    summary="Editar post (solo admin)",
    description=("Reemplaza el post con la lista completa de bloques tal como queda (también sirve "
                 "para pasarlo de `draft` a `published`). El slug no cambia para no romper enlaces."),
    responses=doc_errors(400, 401, 403, 404),
)
def update_post(post_id: int, post_in: PostIn, admin: UserInternal = Depends(require_admin)) -> Post:
    post = get_post_or_404(post_id)
    updated = post.model_copy(update={**dict(post_in), "updated_at": now()})  # dict() conserva los bloques validados
    return data.update_post(updated)


@router.delete(
    "/{post_id}",
    status_code=204,
    response_class=Response,
    summary="Eliminar post (solo admin)",
    description=("El post deja de aparecer en el CMS y en el blog desde la siguiente generación, pero no se borra de la "
                 "base: se conserva oculto para no perder sus visitas en las métricas. No se puede restaurar desde la API."),
    responses=doc_errors(401, 403, 404),
)
def delete_post(post_id: int, admin: UserInternal = Depends(require_admin)) -> Response:
    get_post_or_404(post_id)
    data.delete_post(post_id, now())
    return Response(status_code=204)


# ---------- Admin y lector ----------

@router.get(
    "",
    response_model=PostListOut,
    summary="Listar posts (admin: todos, lector: solo publicados)",
    description="Lista sin bloques, para que sea ligera. Para ver los bloques usa GET /posts/{id}.",
    responses=doc_errors(400, 401),
)
def list_posts(
    page: int = Query(1, ge=1, description="Número de página"),
    limit: int = Query(10, ge=1, le=100, description="Posts por página"),
    status: Optional[PostStatus] = Query(None, description="Filtrar por estado"),
    user: UserInternal = Depends(get_current_user),
) -> PostListOut:
    items = [p for p in data.list_posts() if can_see(p, user)]  # ya vienen del más nuevo al más viejo
    if status is not None:
        items = [p for p in items if p.status == status]

    start = (page - 1) * limit
    return PostListOut(
        posts=[PostSummary.model_validate(p.model_dump()) for p in items[start:start + limit]],
        page=page,
        total=len(items),
    )


@router.get(
    "/{post_id}",
    response_model=Post,
    summary="Ver un post con sus bloques (lector: solo si está publicado)",
    responses=doc_errors(400, 401, 404),
)
def get_post(post_id: int, user: UserInternal = Depends(get_current_user)) -> Post:
    post = get_post_or_404(post_id)
    if not can_see(post, user):
        # 404 y no 403, para no revelar que existe el borrador
        raise ApiError(404, "NOT_FOUND", f"No existe un post con id {post_id}")
    return post
