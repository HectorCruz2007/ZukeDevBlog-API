"""Tipos de bloque del contenido.

Se generan dos versiones con la misma definición:
- Block: bloques de un post. Los campos obligatorios no pueden ir vacíos.
- TemplateBlock: bloques de una plantilla. Pueden ir vacíos (se llenan al escribir el post)
  y traen una pista opcional ("hint") que el editor muestra como texto de ayuda.
"""

from typing import Annotated, List, Literal, Optional, Union

from pydantic import Field, create_model


def _block_types(prefix: str, strict: bool):
    """Crea los 7 modelos de bloque. strict=True exige texto en los campos obligatorios."""
    required_text = (str, Field(min_length=1)) if strict else (str, "")
    extra = {} if strict else {"hint": (Optional[str], None)}

    models = [
        # Subtítulo dentro del post
        create_model(f"{prefix}HeadingBlock", type=(Literal["heading"], ...), level=(Literal[2, 3], 2),
                     text=required_text, **extra),
        create_model(f"{prefix}ParagraphBlock", type=(Literal["paragraph"], ...), text=required_text, **extra),
        create_model(f"{prefix}ImageBlock", type=(Literal["image"], ...), url=required_text,
                     alt=(str, ""), caption=(Optional[str], None), **extra),
        create_model(f"{prefix}QuoteBlock", type=(Literal["quote"], ...), text=required_text,
                     author=(Optional[str], None), **extra),
        create_model(f"{prefix}ListBlock", type=(Literal["list"], ...),
                     style=(Literal["bullet", "numbered"], "bullet"),
                     items=(List[str], Field(min_length=1)), **extra),
        create_model(f"{prefix}CodeBlock", type=(Literal["code"], ...), language=(str, "text"),
                     code=required_text, **extra),
        # Línea separadora, sin campos
        create_model(f"{prefix}DividerBlock", type=(Literal["divider"], ...), **extra),
    ]
    # El campo "type" decide qué modelo se usa para validar
    return Annotated[Union[tuple(models)], Field(discriminator="type")]


Block = _block_types("", strict=True)
TemplateBlock = _block_types("Template", strict=False)
