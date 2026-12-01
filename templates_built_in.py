"""Plantillas incluidas. Los textos vacíos se llenan al escribir el post; "hint" es la pista de ayuda."""

BUILT_IN_TEMPLATES = [
    {
        "name": "Diario de viaje",
        "description": "Relato de un viaje con fotos, lo mejor del lugar y consejos.",
        "blocks": [
            {"type": "paragraph", "text": "", "hint": "Cuenta a dónde fuiste y cómo empezó el viaje"},
            {"type": "image", "url": "", "hint": "Una foto del lugar"},
            {"type": "heading", "text": "Lo mejor del viaje"},
            {"type": "paragraph", "text": "", "hint": "Qué fue lo que más te gustó y por qué"},
            {"type": "heading", "text": "Consejos si vas", "level": 3},
            {"type": "list", "style": "numbered", "items": [""], "hint": "Un consejo por línea"},
            {"type": "quote", "text": "", "hint": "Una frase que resuma el viaje"},
        ],
    },
    {
        "name": "Tutorial",
        "description": "Explicación paso a paso con requisitos y código de ejemplo.",
        "blocks": [
            {"type": "paragraph", "text": "", "hint": "Qué vas a enseñar y para quién es"},
            {"type": "heading", "text": "Lo que necesitas"},
            {"type": "list", "items": [""], "hint": "Herramientas o conocimientos previos, uno por línea"},
            {"type": "heading", "text": "Paso 1"},
            {"type": "paragraph", "text": "", "hint": "Explica el primer paso"},
            {"type": "code", "language": "python", "code": "", "hint": "Código de ejemplo"},
            {"type": "heading", "text": "Resultado"},
            {"type": "paragraph", "text": "", "hint": "Qué se logra al terminar"},
        ],
    },
    {
        "name": "Reseña",
        "description": "Opinión sobre un libro, juego, película o herramienta.",
        "blocks": [
            {"type": "paragraph", "text": "", "hint": "De qué trata lo que vas a reseñar"},
            {"type": "image", "url": "", "hint": "Portada o captura"},
            {"type": "heading", "text": "Lo bueno"},
            {"type": "list", "items": [""], "hint": "Un punto a favor por línea"},
            {"type": "heading", "text": "Lo malo"},
            {"type": "list", "items": [""], "hint": "Un punto en contra por línea"},
            {"type": "heading", "text": "Veredicto"},
            {"type": "quote", "text": "", "hint": "Tu opinión en una frase"},
        ],
    },
    {
        "name": "Notas rápidas",
        "description": "Ideas sueltas de lo que aprendiste, en formato de lista.",
        "blocks": [
            {"type": "heading", "text": "Qué aprendí"},
            {"type": "list", "items": [""], "hint": "Una idea por línea"},
            {"type": "divider"},
            {"type": "paragraph", "text": "", "hint": "Reflexión final"},
        ],
    },
]
