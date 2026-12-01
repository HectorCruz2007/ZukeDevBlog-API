from typing import List

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from errors import doc_errors
from models.user import UserInternal
from security import require_admin

router = APIRouter(prefix="/blocks", tags=["Bloques"])


class BlockField(BaseModel):
    name: str
    required: bool
    description: str


class BlockType(BaseModel):
    type: str
    label: str
    fields: List[BlockField]


def f(name: str, required: bool, description: str) -> BlockField:
    return BlockField(name=name, required=required, description=description)


# Catálogo que usa el editor para saber qué bloques puede insertar
CATALOG = [
    BlockType(type="heading", label="Subtítulo", fields=[
        f("text", True, "Texto del subtítulo"), f("level", False, "2 o 3 (por defecto 2)")]),
    BlockType(type="paragraph", label="Párrafo", fields=[f("text", True, "Texto del párrafo")]),
    BlockType(type="image", label="Imagen", fields=[
        f("url", True, "URL de POST /images"), f("alt", False, "Texto alternativo"), f("caption", False, "Pie de foto")]),
    BlockType(type="quote", label="Cita", fields=[f("text", True, "Texto de la cita"), f("author", False, "Quién lo dijo")]),
    BlockType(type="list", label="Lista", fields=[
        f("items", True, "Elementos de la lista"), f("style", False, "bullet o numbered (por defecto bullet)")]),
    BlockType(type="code", label="Código", fields=[f("code", True, "Código"), f("language", False, "Lenguaje (por defecto text)")]),
    BlockType(type="divider", label="Separador", fields=[]),
]


@router.get("", response_model=List[BlockType], summary="Tipos de bloque disponibles (solo admin)",
            responses=doc_errors(401, 403))
def list_block_types(admin: UserInternal = Depends(require_admin)):
    return CATALOG
