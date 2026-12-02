"""Contenido inicial de la landing: el que ya tenía ZukeDevLanding. Se crea una sola vez, si la base no tiene landing.

El correo no se escribe aquí (este repositorio es público): se toma de ADMIN_EMAIL del .env.
"""

import os

TEMPLATE_IMAGES = "/landing-assets/images"

HERO_DESCRIPTION = "Estudiante de ITIID y aprendiz de Godot Engine para desarrollo de videojuegos."


def default_landing() -> dict:
    email = os.environ.get("ADMIN_EMAIL", "").strip()
    if "@" not in email:
        email = "correo@ejemplo.com"  # se cambia desde el CMS (Landing > Redes)
    img = TEMPLATE_IMAGES
    return {
        "pageTitle": "ZukeDev - Portafolio",
        "brand": {"name": "ZukeDev", "logo": f"{img}/logo.jpg"},
        "headerLinks": [
            {"label": "YouTube", "url": "https://www.youtube.com/@ZukeDev"},
            {"label": "Steam", "url": "https://steamcommunity.com/profiles/76561199441528592/"},
            {"label": "GitHub", "url": "https://github.com/HectorCruz2007"},
        ],
        "hero": {
            "avatar": f"{img}/avatar.jpg",
            "title": "Hola! soy Zuke",
            "description": HERO_DESCRIPTION,
            "image": f"{img}/hero-character.png",
            "githubLabel": "GitHub - HectorCruz2007",
            "githubUrl": "https://github.com/HectorCruz2007",
            "contactLabel": "Información de contacto",
        },
        "projectsUrl": "https://github.com/HectorCruz2007?tab=repositories",
        "projects": [
            {"title": "Psico’s Experience", "image": f"{img}/proyecto1.png", "technologies": ["forge", "java"],
             "description": "A modpack created to complement the Minecraft experience by adding some decorative and "
                            "functional items, new enemies and bosses, several decoration mods, new terrain generation, "
                            "a balanced map system and QoL mods."},
            {"title": "MelonMint", "image": f"{img}/proyecto3.png", "technologies": ["rust", "html", "css", "javascript"],
             "description": "A persistent desktop virtual assistant that is positioned in any of the 4 corners of the "
                            "screen. It helps create quick notes, reminders, and manage shortcuts from other apps."},
            {"title": "Touhou Kireiden", "image": f"{img}/proyecto2.png", "technologies": ["gdscript", "tscn"],
             "description": "Video game inspired by ZUN's Touhou saga where Nitori Kawashiro and Kogasa Tatara must "
                            "avoid chaos in Gensokyo caused by a miscalculation in a Nitori invention. Two-player "
                            "support. Engine: MZ"},
            {"title": "Purple Mahou", "image": f"{img}/proyecto4.png", "technologies": ["gdscript", "tscn"],
             "description": "A monster avalanche video game where you must help Fern rescue Stark from Aura the "
                            "guillotine. Combine different spells to achieve the best combos."},
        ],
        "skills": [
            {"name": "GDScript", "image": f"{img}/skill1.png",
             "description": "Scripting intermedio y avanzado en Godot Engine. Manejo fluido del árbol de escenas "
                            "(SceneTree), comunicación desacoplada mediante señales (Signals), creación de métodos, "
                            "vinculación de variables (@export), gestión de nodos de física 2D/3D, máquinas de estados "
                            "y optimización de llamadas de ciclo de vida (_process, _physics_process)."},
            {"name": "C++", "image": f"{img}/skill2.png",
             "description": "Programación orientada a objetos y genérica (Plantillas/Templates). Control de memoria "
                            "eficiente (Stack vs. Heap, Punteros Inteligentes), optimización a bajo nivel, manipulación "
                            "de la biblioteca estándar (STL) y desarrollo de sistemas de alto rendimiento para lógica "
                            "de videojuegos y motores."},
            {"name": "Java", "image": f"{img}/skill3.png",
             "description": "Dominio de Programación Orientada a Objetos (encapsulamiento, herencia, polimorfismo y "
                            "abstracción). Manejo de colecciones avanzadas (Collections Framework), control de "
                            "excepciones, concurrencia/multihilo, gestión automática de memoria y diseño de "
                            "arquitectura limpia."},
            {"name": "Forge", "image": f"{img}/skill4.png",
             "description": "Creación e integración de mods. Registro de contenido personalizado (bloques, ítems, "
                            "entidades y recetas), gestión del sistema de eventos (EventBus), desarrollo de "
                            "TileEntities/BlockEntities y sincronización de datos cliente-servidor mediante paquetes NBT."},
            {"name": "Figma", "image": f"{img}/skill5.png",
             "description": "Diseño de interfaces (UI/UX) y maquetación de prototipos interactivos. Creación de "
                            "componentes modulares con variantes y propiedades, maquetación adaptativa mediante Auto "
                            "Layout, estructuración de Design Systems, wireframes de alta fidelidad y preparación de "
                            "entregables (handoff) para desarrollo."},
            {"name": "Geometry Dash Triggers", "image": f"{img}/skill6.png",
             "description": "Programación visual de eventos dentro del editor de niveles. Control avanzado de triggers "
                            "mecánicos y visuales (Move, Rotate, Spawn, Toggle, Alpha, Animate), manipulación de grupos "
                            "e IDs (Group ID, Item ID), variables de conteo y automatización de minijuegos o sistemas "
                            "complejos."},
        ],
        "networks": [
            {"label": "Correo electrónico", "kind": "email", "value": email},
            {"label": "Discord", "kind": "copy", "value": "kasane_hector_2007"},
            {"label": "Instagram", "kind": "url", "value": "https://www.instagram.com/zukesito/"},
            {"label": "Threads", "kind": "url", "value": "https://www.threads.com/@zukesito"},
            {"label": "GitHub", "kind": "url", "value": "https://github.com/HectorCruz2007"},
            {"label": "Steam", "kind": "url", "value": "https://steamcommunity.com/profiles/76561199441528592/"},
            {"label": "Spotify", "kind": "url", "value": "https://open.spotify.com/user/31xq6ah7kqt74r7mmxc4djz5xi5i"},
            {"label": "Facebook", "kind": "url", "value": "https://www.facebook.com/profile.php?id=61574599906195"},
        ],
    }
