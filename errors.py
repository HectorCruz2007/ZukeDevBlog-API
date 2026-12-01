"""Hace que todos los errores sigan el formato del contrato: {"error", "message", "fields"}."""

from http import HTTPStatus
from typing import Dict, List, Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from models.error import ErrorOut

ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    429: "TOO_MANY_ATTEMPTS",
    500: "INTERNAL_ERROR",
}

DEFAULT_MESSAGES = {
    400: "Datos inválidos o incompletos",
    401: "No autenticado: falta el token o no es válido",
    403: "No tienes permiso para realizar esta acción",
    404: "Recurso no encontrado",
    405: "Método HTTP no permitido en esta ruta",
    409: "La acción choca con otra que está en proceso",
    413: "El archivo es demasiado grande",
    429: "Demasiados intentos fallidos: espera antes de volver a intentar",
    500: "Error interno del servidor",
}

# Pydantic agrega el tipo del bloque a la ruta del error; lo quitamos
BLOCK_TYPES = {"heading", "paragraph", "image", "quote", "list", "code", "divider"}


class ApiError(Exception):
    """Error de nuestro código. Ejemplo: raise ApiError(404, "NOT_FOUND", "No existe")."""

    def __init__(self, status_code: int, error: str, message: str,
                 fields: Optional[List[str]] = None, headers: Optional[Dict[str, str]] = None):
        self.status_code = status_code
        self.error = error
        self.message = message
        self.fields = fields
        self.headers = headers


def error_response(status_code: int, error: str, message: str,
                   fields: Optional[List[str]] = None,
                   headers: Optional[Dict[str, str]] = None) -> JSONResponse:
    body = {"error": error, "message": message}
    if fields:
        body["fields"] = fields
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def doc_errors(*codes: int) -> dict:
    """Documenta los errores en /docs. Uso: responses=doc_errors(401, 404)."""
    return {code: {"model": ErrorOut, "description": DEFAULT_MESSAGES[code]} for code in codes}


def _field_name(loc) -> str:
    """("body", "blocks", 2, "image", "url") -> "blocks.2.url"."""
    parts = []
    for i, part in enumerate(loc[1:], start=1):
        if part in BLOCK_TYPES and isinstance(loc[i - 1], int):
            continue
        parts.append(str(part))
    return ".".join(parts) if parts else str(loc[0])


async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status_code, exc.error, exc.message, exc.fields, exc.headers)


async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI responde 422; el contrato dice 400 VALIDATION."""
    errors = exc.errors()

    if any(err["type"] == "json_invalid" for err in errors):
        return error_response(400, "VALIDATION", "El cuerpo de la petición no es un JSON válido")

    fields: List[str] = []
    for err in errors:
        name = _field_name(err["loc"])
        if name not in fields:
            fields.append(name)

    types = {err["type"] for err in errors}
    if "union_tag_invalid" in types or "union_tag_not_found" in types:
        message = "Hay bloques de un tipo que no existe o sin tipo"
    elif types == {"missing"}:
        message = "Faltan campos obligatorios"
    elif "missing" in types:
        message = "Faltan campos obligatorios o hay valores inválidos"
    else:
        message = "Hay campos con valores inválidos"

    return error_response(400, "VALIDATION", message, fields)


async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Errores que lanza FastAPI (ruta inexistente, método no permitido...)."""
    code = exc.status_code
    default_phrase = HTTPStatus(code).phrase if code in HTTPStatus._value2member_map_ else ""
    message = exc.detail if exc.detail and exc.detail != default_phrase else DEFAULT_MESSAGES.get(code, "Error")
    return error_response(code, ERROR_CODES.get(code, "ERROR"), str(message),
                          headers=getattr(exc, "headers", None))


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    return error_response(500, ERROR_CODES[500], DEFAULT_MESSAGES[500])


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(Exception, handle_unexpected_error)
