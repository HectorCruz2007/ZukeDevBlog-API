from uuid import uuid4

from fastapi import APIRouter, Depends, File, Request, UploadFile

from errors import ApiError, doc_errors
from models.image import ImageOut
from models.user import UserInternal
from security import require_admin
from utils import IMAGES_DIR

router = APIRouter(prefix="/images", tags=["Imágenes"])

MAX_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png"}


@router.post(
    "",
    status_code=201,
    response_model=ImageOut,
    summary="Subir imagen (solo admin)",
    description="Recibe un JPG o PNG (máximo 5 MB) en el campo `file` y devuelve su URL "
                "para usarla en la portada o en un bloque `image`.",
    responses=doc_errors(400, 401, 403, 413),
)
async def upload_image(
    request: Request,
    file: UploadFile = File(..., description="Imagen JPG o PNG, máximo 5 MB"),
    admin: UserInternal = Depends(require_admin),
) -> ImageOut:
    extension = ALLOWED_TYPES.get(file.content_type or "")
    if extension is None:
        raise ApiError(400, "INVALID_FORMAT", "Formato no válido: solo se aceptan imágenes JPG o PNG", ["file"])

    content = await file.read(MAX_SIZE_BYTES + 1)
    if not content:
        raise ApiError(400, "EMPTY_FILE", "El archivo está vacío", ["file"])
    if len(content) > MAX_SIZE_BYTES:
        raise ApiError(413, "FILE_TOO_LARGE", "La imagen supera el límite de 5 MB")

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid4().hex}{extension}"
    (IMAGES_DIR / filename).write_bytes(content)

    return ImageOut(url=str(request.url_for("static", path=f"img/{filename}")))
