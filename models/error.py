from typing import List, Optional

from pydantic import BaseModel


class ErrorOut(BaseModel):
    """Formato estándar de error. "fields" solo aparece en errores de validación."""

    error: str
    message: str
    fields: Optional[List[str]] = None
