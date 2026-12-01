from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """snake_case en Python, camelCase en el JSON (createdAt, expiresIn...)."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
