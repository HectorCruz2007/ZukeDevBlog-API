from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from models.base import CamelModel
from models.block import Block

PostStatus = Literal["draft", "published"]


class Author(BaseModel):
    id: int
    name: str


class PostIn(CamelModel):
    """Body para crear o editar. El autor sale del token."""

    title: str = Field(min_length=1, max_length=200, examples=["Mi viaje"])
    subtitle: str = Field(min_length=1, max_length=300, examples=["Días en Chiapas"])
    cover_image: Optional[str] = None  # portada para las listas del blog
    blocks: List[Block] = Field(min_length=1)  # el orden de la lista es el orden en el post
    status: PostStatus = "draft"


class Post(CamelModel):
    """Post completo: lo que se guarda y devuelven GET/PUT /posts/{id}."""

    id: int
    slug: str
    title: str
    subtitle: str
    cover_image: Optional[str] = None
    blocks: List[Block]
    status: PostStatus
    author: Author
    created_at: datetime
    updated_at: datetime


class PostCreatedOut(CamelModel):
    """Respuesta de POST /posts (parte del Post, como dice el contrato)."""

    id: int
    slug: str
    title: str
    status: PostStatus
    author: Author
    created_at: datetime


class PostSummary(CamelModel):
    """Elemento de la lista de GET /posts (sin bloques, para que sea ligera)."""

    id: int
    slug: str
    title: str
    subtitle: str
    status: PostStatus
    author: Author
    updated_at: datetime


class PostListOut(CamelModel):
    """Respuesta de GET /posts."""

    posts: List[PostSummary]
    page: int
    total: int
