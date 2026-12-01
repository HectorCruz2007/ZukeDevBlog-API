from typing import Literal

from pydantic import BaseModel, Field

from models.base import CamelModel

# admin: único que escribe posts. reader: solo lee publicados.
Role = Literal["admin", "reader"]


class LoginIn(BaseModel):
    """Body del login."""

    email: str = Field(min_length=1, examples=["hector@mail.com"])
    password: str = Field(min_length=1, examples=["admin123"])


class PasswordChangeIn(CamelModel):
    """Body de PUT /auth/password."""

    current_password: str = Field(min_length=1, examples=["admin123"])
    new_password: str = Field(min_length=1, examples=["una-clave-nueva-123"])


class UserInternal(CamelModel):
    """Usuario guardado, con el hash de la contraseña. Nunca se devuelve."""

    id: int
    name: str
    email: str
    role: Role
    password_hash: str
    token_version: int = 0  # sube al cambiar la contraseña; los JWT con otra versión se rechazan


class UserOut(CamelModel):
    """Usuario público, sin correo ni contraseña."""

    id: int
    name: str
    role: Role


class TokenOut(CamelModel):
    """Respuesta del login."""

    token: str
    expires_in: int
    user: UserOut
