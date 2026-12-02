import mimetypes

from fastapi import APIRouter, Response
from fastapi.responses import RedirectResponse

import data
import generator
import landing_builder
from config import landing_utc_offset, pages_config
from errors import ApiError
from models.landing import LandingIn
from utils import IMAGES_DIR

# Vista previa de la landing: se arma en el momento con el contenido guardado en el CMS y los blogs recientes
# de la última generación del blog. No depende de haber generado ni publicado la landing, y siempre muestra lo último guardado.
# Va fuera de /api/v1 porque es una página para abrir en el navegador, no un endpoint JSON.
router = APIRouter(include_in_schema=False)


@router.get("/landing-preview")
def landing_preview_redirect() -> RedirectResponse:
    return RedirectResponse("/landing-preview/")


@router.get("/landing-preview/{path:path}")
def landing_preview(path: str) -> Response:
    stored = data.get_landing()
    if stored is None:
        raise ApiError(404, "NOT_FOUND", "La landing todavía no tiene contenido. Guárdala desde el CMS.")
    blog_url = pages_config().url if pages_config().repo else None
    files, _missing = landing_builder.build_landing(
        LandingIn.model_validate(stored["content"]), generator.recent_blogs(), blog_url, IMAGES_DIR, landing_utc_offset())
    name = path or "index.html"
    if name.endswith("/"):
        name += "index.html"
    if name not in files:
        raise ApiError(404, "NOT_FOUND", f"La vista previa de la landing no tiene el archivo {name}.")
    media_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return Response(files[name], media_type=media_type, headers={"Cache-Control": "no-store"})
