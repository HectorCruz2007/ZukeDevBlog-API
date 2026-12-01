from pydantic import BaseModel


class ImageOut(BaseModel):
    """Respuesta de POST /images: URL para la portada o un bloque imagen."""

    url: str
