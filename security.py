"""Inicio de sesión con bcrypt, token JWT (HS256, dura 1 hora) y validación de roles.

El JWT lleva el id del usuario (sub), su nombre, su rol y la versión de su contraseña (tv), y está firmado con
JWT_SECRET. La API no guarda los tokens: para revisar uno basta con verificar su firma, su vencimiento y que
la versión coincida (así, al cambiar la contraseña, los tokens anteriores dejan de servir).
"""

import os
import secrets
from datetime import timedelta
from typing import Optional

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

import data
from errors import ApiError
from models.user import UserInternal
from utils import hash_password, needs_rehash, now, verify_password

TOKEN_TTL_SECONDS = 3600
JWT_ALGORITHM = "HS256"
JWT_ISSUER = "zukedevblog"
BEARER_HEADER = {"WWW-Authenticate": "Bearer"}

bearer_scheme = HTTPBearer(auto_error=False, description="JWT obtenido en POST /api/v1/auth/login")


def jwt_secret() -> str:
    """JWT_SECRET del .env. Si no existe, se crea uno al azar y se guarda en la base para que dure entre reinicios."""
    secret = os.environ.get("JWT_SECRET", "").strip()
    if secret:
        return secret
    secret = data.get_setting("jwt_secret")
    if secret is None:
        secret = secrets.token_urlsafe(48)
        data.set_setting("jwt_secret", secret)
    return secret


def authenticate(email: str, password: str) -> Optional[UserInternal]:
    user = data.find_user_by_email(email)
    if user is None or not verify_password(password, user.password_hash):
        return None
    if needs_rehash(user.password_hash):  # contraseña guardada con el formato viejo (SHA-256): se pasa a bcrypt
        data.update_password_hash(user.id, hash_password(password))
    return user


def create_token(user: UserInternal, ttl_seconds: int = TOKEN_TTL_SECONDS) -> str:
    issued = now()
    claims = {
        "sub": str(user.id),
        "name": user.name,
        "role": user.role,
        "tv": user.token_version,  # versión de la contraseña: si cambia, este token deja de servir
        "iss": JWT_ISSUER,
        "iat": issued,
        "exp": issued + timedelta(seconds=ttl_seconds),
        "jti": secrets.token_hex(8),  # identificador único del token
    }
    return jwt.encode(claims, jwt_secret(), algorithm=JWT_ALGORITHM)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> UserInternal:
    """Devuelve el usuario del token o responde 401."""
    if credentials is None:
        raise ApiError(401, "UNAUTHORIZED", "Falta el token de autenticación (Authorization: Bearer <token>)",
                       headers=BEARER_HEADER)
    try:
        claims = jwt.decode(
            credentials.credentials,
            jwt_secret(),
            algorithms=[JWT_ALGORITHM],  # solo HS256: rechaza tokens con "alg": "none" u otro algoritmo
            issuer=JWT_ISSUER,
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.ExpiredSignatureError:
        raise ApiError(401, "TOKEN_EXPIRED", "El token expiró, inicia sesión de nuevo", headers=BEARER_HEADER)
    except jwt.InvalidTokenError:
        raise ApiError(401, "UNAUTHORIZED", "El token no es válido", headers=BEARER_HEADER)

    user = data.get_user(int(claims["sub"])) if claims["sub"].isdigit() else None
    if user is None:
        raise ApiError(401, "UNAUTHORIZED", "El usuario del token ya no existe", headers=BEARER_HEADER)
    if claims.get("tv", 0) != user.token_version:  # los tokens viejos (sin "tv") valen como versión 0
        raise ApiError(401, "UNAUTHORIZED", "La contraseña cambió: inicia sesión de nuevo", headers=BEARER_HEADER)
    return user  # el rol se toma de la base, no del token, por si cambió


def require_admin(user: UserInternal = Depends(get_current_user)) -> UserInternal:
    """Igual que get_current_user, pero responde 403 si no es admin."""
    if user.role != "admin":
        raise ApiError(403, "FORBIDDEN", "Esta acción es solo para el administrador")
    return user
