"""Contenido de la landing (portafolio). Se guarda como un solo documento: GET /landing y PUT /landing.

Los blogs recientes no se escriben aquí: salen solos de los últimos posts del blog publicado.
Las imágenes son una URL: una subida con POST /images, una externa (https://...) o una incluida con la plantilla
(/landing-assets/images/...).
"""

import re
from datetime import datetime
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, StringConstraints, field_validator

from models.base import CamelModel

TECHNOLOGIES = ["css", "forge", "gdscript", "html", "java", "javascript", "rust", "tscn"]
Technology = Literal["css", "forge", "gdscript", "html", "java", "javascript", "rust", "tscn"]

Text80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text300 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Text600 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
Text900 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=900)]

LINK = re.compile(r"^(https?://[^\s]+|#[A-Za-z0-9_-]*)$")
IMAGE = re.compile(r"^(https?://[^\s]+|/[^\s]+)$")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _check_link(value: str) -> str:
    value = value.strip()
    if not LINK.match(value):
        raise ValueError("debe empezar con http:// o https://")
    return value


def _check_image(value: str) -> str:
    value = value.strip()
    if len(value) > 500 or not IMAGE.match(value):
        raise ValueError("debe ser una imagen subida o una dirección http(s)://")
    return value


class Link(CamelModel):
    label: Text80
    url: str

    _url = field_validator("url")(_check_link)


class Brand(CamelModel):
    name: Text80
    logo: str

    _logo = field_validator("logo")(_check_image)


class Hero(CamelModel):
    avatar: str
    title: Text120
    description: Text300
    image: str  # personaje de la derecha
    github_label: Text80
    github_url: str
    contact_label: Text80

    _avatar = field_validator("avatar")(_check_image)
    _image = field_validator("image")(_check_image)
    _github = field_validator("github_url")(_check_link)


class Project(CamelModel):
    title: Text80
    description: Text600
    image: Optional[str] = None
    technologies: List[Technology] = Field(default_factory=list, max_length=8)
    url: Optional[str] = None  # si lo tiene, la tarjeta es un enlace

    @field_validator("image")
    @classmethod
    def _image(cls, value):
        return _check_image(value) if value else None

    @field_validator("url")
    @classmethod
    def _url(cls, value):
        return _check_link(value) if value else None

    @field_validator("technologies")
    @classmethod
    def _unique(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("hay tecnologías repetidas")
        return value


class Skill(CamelModel):
    name: Text80
    description: Text900
    image: Optional[str] = None

    @field_validator("image")
    @classmethod
    def _image(cls, value):
        return _check_image(value) if value else None


NetworkKind = Literal["url", "email", "copy"]


class Network(CamelModel):
    """Un enlace del pie. url: abre una dirección; email: abre el correo; copy: copia el texto (por ejemplo Discord)."""

    label: Text80
    kind: NetworkKind
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]

    @field_validator("value")
    @classmethod
    def _value(cls, value, info):
        kind = info.data.get("kind")
        if kind == "url":
            return _check_link(value)
        if kind == "email" and not EMAIL.match(value):
            raise ValueError("no parece un correo")
        return value


class LandingIn(CamelModel):
    """Body de PUT /landing: la landing completa."""

    page_title: Text120
    brand: Brand
    header_links: List[Link] = Field(default_factory=list, max_length=6)
    hero: Hero
    projects_url: Optional[str] = None  # "Ver todos los proyectos"; vacío = no se muestra
    projects: List[Project] = Field(default_factory=list, max_length=12)
    skills: List[Skill] = Field(default_factory=list, max_length=12)
    networks: List[Network] = Field(default_factory=list, max_length=12)

    @field_validator("projects_url")
    @classmethod
    def _projects_url(cls, value):
        return _check_link(value) if value else None


class LandingOut(LandingIn):
    updated_at: datetime


class TechnologyOut(CamelModel):
    id: str
    label: str
    icon: str  # URL del icono
