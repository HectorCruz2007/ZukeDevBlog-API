from datetime import datetime
from typing import List

from pydantic import Field

from models.base import CamelModel
from models.block import TemplateBlock


class TemplateIn(CamelModel):
    """Body para crear o editar una plantilla."""

    name: str = Field(min_length=1, max_length=80, examples=["Diario de viaje"])
    description: str = Field("", max_length=200)
    blocks: List[TemplateBlock] = Field(min_length=1)


class Template(CamelModel):
    """Plantilla completa."""

    id: int
    name: str
    description: str
    blocks: List[TemplateBlock]
    built_in: bool  # las incluidas no se pueden editar ni borrar
    created_at: datetime
    updated_at: datetime


class TemplateSummary(CamelModel):
    """Plantilla en la lista (sin bloques, solo sus tipos para la vista previa)."""

    id: int
    name: str
    description: str
    built_in: bool
    block_types: List[str]
    updated_at: datetime
