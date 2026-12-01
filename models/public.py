from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel

from models.base import CamelModel
from models.block import Block


class PublicAuthor(BaseModel):
    name: str


class PublicPostSummary(CamelModel):
    """Post en la lista pública del blog (sin bloques)."""

    slug: str
    title: str
    subtitle: str
    cover_image: Optional[str] = None
    author: PublicAuthor
    created_at: datetime


class PublicPost(PublicPostSummary):
    """Post público completo, con sus bloques."""

    blocks: List[Block]


class PublicPostList(CamelModel):
    posts: List[PublicPostSummary]
    page: int
    total: int
