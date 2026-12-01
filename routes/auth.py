import os

from fastapi import APIRouter, Depends, Request

import data
import rate_limit
from errors import ApiError, doc_errors
from models.user import LoginIn, PasswordChangeIn, TokenOut, UserInternal, UserOut
from security import TOKEN_TTL_SECONDS, authenticate, create_token, get_current_user
from utils import BCRYPT_MAX_BYTES, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["Autenticación"])

MIN_PASSWORD_LENGTH = 8


def client_ip(request: Request) -> str:
    """IP de quien llama. Detrás de un proxy (nginx en el servidor) hay que poner TRUST_PROXY=1 en el .env
    para leer X-Forwarded-For; si no, todos los visitantes parecerían tener la IP del proxy."""
    if os.environ.get("TRUST_PROXY", "").strip() == "1":
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "desconocida"


def too_many_attempts(wait_seconds: int) -> ApiError:
    minutes = max(1, -(-wait_seconds // 60))
    return ApiError(
        429, "TOO_MANY_ATTEMPTS",
        f"Demasiados intentos fallidos: espera {minutes} minuto(s) antes de volver a intentar",
        headers={"Retry-After": str(wait_seconds)},
    )


def token_response(user) -> TokenOut:
    return TokenOut(
        token=create_token(user),
        expires_in=TOKEN_TTL_SECONDS,
        user=UserOut.model_validate(user.model_dump()),  # sin el hash de la contraseña
    )


@router.post(
    "/login",
    response_model=TokenOut,
    summary="Iniciar sesión",
    description=(
        "Devuelve un JWT firmado (HS256) válido por 1 hora para usar en las rutas privadas. "
        "Después de 5 intentos fallidos seguidos con el mismo correo (o 20 desde la misma IP) en 15 minutos, "
        "responde 429 hasta que pase el tiempo indicado en el encabezado Retry-After."
    ),
    responses=doc_errors(400, 401, 429),
)
def login(credentials: LoginIn, request: Request) -> TokenOut:
    ip = client_ip(request)
    email_key = f"login:{ip}:{credentials.email.strip().lower()}"
    ip_key = f"login-ip:{ip}"

    wait = max(rate_limit.seconds_until_allowed(email_key),
               rate_limit.seconds_until_allowed(ip_key, rate_limit.MAX_FAILURES_PER_IP))
    if wait:
        raise too_many_attempts(wait)

    user = authenticate(credentials.email, credentials.password)
    if user is None:
        rate_limit.register_failure(email_key)
        rate_limit.register_failure(ip_key)
        raise ApiError(401, "INVALID_CREDENTIALS", "Correo o contraseña incorrectos")

    rate_limit.clear(email_key)
    return token_response(user)


@router.put(
    "/password",
    response_model=TokenOut,
    summary="Cambiar la contraseña",
    description=(
        "Cambia la contraseña del usuario del token. Pide la contraseña actual; la nueva debe tener al menos "
        "8 caracteres (máximo 72 bytes) y ser distinta. Los tokens anteriores dejan de servir y la respuesta "
        "trae uno nuevo. Comparte el límite de intentos fallidos del login (429)."
    ),
    responses=doc_errors(400, 401, 429),
)
def change_password(body: PasswordChangeIn, user: UserInternal = Depends(get_current_user)) -> TokenOut:
    key = f"password:{user.id}"
    wait = rate_limit.seconds_until_allowed(key)
    if wait:
        raise too_many_attempts(wait)

    if not verify_password(body.current_password, user.password_hash):
        rate_limit.register_failure(key)
        # 400 y no 401: un 401 haría que el front cierre la sesión por una simple equivocación
        raise ApiError(400, "INVALID_CREDENTIALS", "La contraseña actual no es correcta", fields=["currentPassword"])

    new = body.new_password
    if len(new) < MIN_PASSWORD_LENGTH:
        raise ApiError(400, "VALIDATION", f"La contraseña nueva debe tener al menos {MIN_PASSWORD_LENGTH} caracteres",
                       fields=["newPassword"])
    if len(new.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ApiError(400, "VALIDATION", f"La contraseña nueva es demasiado larga (máximo {BCRYPT_MAX_BYTES} bytes)",
                       fields=["newPassword"])
    if new == body.current_password:
        raise ApiError(400, "VALIDATION", "La contraseña nueva debe ser distinta de la actual", fields=["newPassword"])

    data.change_password(user.id, hash_password(new))
    rate_limit.clear(key)
    return token_response(data.get_user(user.id))  # recargado: trae la nueva versión del token
