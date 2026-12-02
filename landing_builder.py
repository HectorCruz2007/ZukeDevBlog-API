"""Crea la página de la landing (portafolio) a partir de su contenido y de los últimos posts del blog.

Devuelve un diccionario {ruta: contenido}, igual que site_builder: se guarda en la carpeta site_landing/ y se sube
al repositorio de la landing. La plantilla (CSS, JavaScript, iconos e imágenes incluidas) está en landing_template/.
Todos los enlaces a archivos son relativos.
"""

import re
from datetime import timedelta
from html import escape
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urlparse

from models.landing import TECHNOLOGIES, LandingIn
from models.post import Post
from utils import BASE_DIR

TEMPLATE_DIR = BASE_DIR / "landing_template"
RECENT_BLOGS = 4  # 1 grande y 3 pequeños

# Icono de cada tecnología: nombre en la API -> (texto, archivo en landing_template/assets/icons)
TECHNOLOGY_CATALOG = {
    "css": ("CSS", "css.png"),
    "forge": ("Forge", "forge.png"),
    "gdscript": ("GDScript", "GDscript.png"),
    "html": ("HTML", "html.png"),
    "java": ("Java", "java.png"),
    "javascript": ("JavaScript", "javaScript.png"),
    "rust": ("Rust", "rust.png"),
    "tscn": ("Escena de Godot (tscn)", "tscn.png"),
}
assert list(TECHNOLOGY_CATALOG) == TECHNOLOGIES

LOCAL_IMAGE = re.compile(r"^/(?:landing-assets/images/([A-Za-z0-9._-]+)|static/img/([A-Za-z0-9._-]+))$")


class LandingImages:
    """Copia a la landing las imágenes locales (subidas o incluidas en la plantilla) y deja las externas igual."""

    def __init__(self, images_dir: Path):
        self.images_dir = images_dir
        self.files: Dict[str, bytes] = {}
        self.missing: List[str] = []

    def src(self, url: Optional[str]) -> Optional[str]:
        if not url:
            return None
        match = LOCAL_IMAGE.match(urlparse(url).path)
        if not match:
            return url  # imagen externa
        template_name, upload_name = match.groups()
        name = template_name or upload_name
        path = (TEMPLATE_DIR / "assets" / "images" / name) if template_name else (self.images_dir / name)
        if not path.is_file():
            self.missing.append(name)
            return None
        self.files[f"assets/images/{name}"] = path.read_bytes()
        return f"assets/images/{name}"


def format_date(value, utc_offset: int) -> str:
    """2026-12-01T15:30Z con -6 -> '01/12/2026 09:30'."""
    local = value + timedelta(hours=utc_offset)
    return f"{local:%d/%m/%Y %H:%M}"


def _img(src: Optional[str], alt: str, css: str = "") -> str:
    if not src:
        return ""
    cls = f' class="{css}"' if css else ""
    return f'<img src="{escape(src, quote=True)}" alt="{escape(alt, quote=True)}"{cls}>'


def _external(url: str) -> str:
    return f'href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer"'


# ---------- Secciones ----------

def _header(content: LandingIn, images: LandingImages, sections: List[str]) -> str:
    names = {"blogs": "Blogs recientes", "proyectos": "Proyectos", "habilidades": "Habilidades", "contacto": "Contacto"}
    nav = "\n".join(f'                    <li><a href="#{key}">{names[key]}</a></li>' for key in sections)
    links = "\n".join(f"                <a {_external(link.url)}>{escape(link.label)}</a>" for link in content.header_links)
    social = f'\n            <div class="social-links-nav">\n{links}\n            </div>' if links else ""
    return f"""    <header>
        <div class="container header-container">
            <div class="logo-container">
                {_img(images.src(content.brand.logo), content.brand.name + " logo", "logo")}
                <span>{escape(content.brand.name)}</span>
            </div>
            <nav>
                <ul>
{nav}
                </ul>
            </nav>{social}
        </div>
    </header>"""


def _hero(content: LandingIn, images: LandingImages, blog_url: Optional[str]) -> str:
    hero = content.hero
    contact = (f'\n                        <a href="#contacto" class="btn-text">{escape(hero.contact_label)}</a>'
               if content.networks else "")
    return f"""        <section id="hero" class="hero-section">
            <div class="container hero-container">
                <div class="hero-content">
                    <div class="avatar-title">
                        {_img(images.src(hero.avatar), "Avatar", "avatar")}
                        <div class="title-text">
                            <h1>{escape(hero.title)}</h1>
                            <p>{escape(hero.description)}</p>
                        </div>
                    </div>
                    <div class="hero-buttons">
                        <a {_external(hero.github_url)} class="btn-github">
                            <img src="assets/icons/github.png" alt="GitHub">
                            {escape(hero.github_label)}
                            <img src="assets/icons/link.png" alt="Enlace" class="icon-link">
                        </a>
                        <a href="{escape(blog_url or '#', quote=True)}" class="btn-blog">
                            <img src="assets/icons/staff.png" alt="Blog personal"> Blog
                        </a>{contact}
                    </div>
                </div>
                <div class="hero-image">
                    {_img(images.src(hero.image), "Personaje ilustrado")}
                </div>
            </div>
        </section>"""


def _blog_href(post: Post, blog_url: Optional[str]) -> str:
    return escape(f"{blog_url}posts/{post.slug}/" if blog_url else "#", quote=True)


def _blogs(posts: List[Post], images: LandingImages, blog_url: Optional[str], utc_offset: int) -> str:
    if not posts:
        body = '                <p class="blogs-empty">Todavía no hay blogs publicados.</p>'
    else:
        main, side = posts[0], posts[1:RECENT_BLOGS]
        cover = images.src(main.cover_image)
        main_html = f"""                    <a class="main-blog" href="{_blog_href(main, blog_url)}">
                        {_img(cover, main.title) or '<span class="blog-cover-empty"></span>'}
                        <h3>{escape(main.title)}</h3>
                        <p>{escape(main.subtitle)}</p>
                    </a>"""
        small = []
        for post in side:
            thumb = images.src(post.cover_image)
            small.append(f"""                        <a class="small-blog" href="{_blog_href(post, blog_url)}">
                            {_img(thumb, post.title) or '<span class="blog-cover-empty"></span>'}
                            <div class="small-blog-info">
                                <h4>{escape(post.title)}</h4>
                                <p>{escape(post.subtitle)}</p>
                                <time class="blog-date">{format_date(post.created_at, utc_offset)}</time>
                            </div>
                        </a>""")
        view_all = f'                        <a href="{escape(blog_url or "#", quote=True)}" class="view-all">Ver todos los blogs</a>'
        side_html = "\n".join(small + [view_all])
        body = f"""                <div class="blogs-container">
{main_html}
                    <div class="side-blogs">
{side_html}
                    </div>
                </div>"""
    return f"""        <section id="blogs" class="blogs-section">
            <div class="container">
                <h2>Blogs recientes</h2>
{body}
            </div>
        </section>"""


def _projects(content: LandingIn, images: LandingImages) -> str:
    cells = []
    for project in content.projects:
        title = escape(project.title)
        if project.url:
            title = f"<a {_external(project.url)}>{title}</a>"
        tech = ""
        if project.technologies:
            icons = "\n".join(
                f'                                <img src="assets/icons/{TECHNOLOGY_CATALOG[t][1]}" alt="{escape(TECHNOLOGY_CATALOG[t][0], quote=True)}">'
                for t in project.technologies)
            tech = f'\n                            <div class="tech"><span class="tech-label">Technologies</span><div class="tech-stack">\n{icons}\n                            </div></div>'
        cells.append(f"""                    <div class="project-cell"><article class="project-card">
                        {_img(images.src(project.image), project.title)}
                        <div class="project-info">
                            <div class="project-text">
                                <h3>{title}</h3>
                                <p>{escape(project.description)}</p>
                            </div>{tech}
                        </div>
                    </article></div>""")
    more = ""
    if content.projects_url:
        more = f'\n                <a {_external(content.projects_url)} class="view-all right-align">Ver todos los proyectos</a>'
    return f"""        <section id="proyectos" class="projects-section">
            <div class="container">
                <h2>Proyectos</h2>
                <div class="projects-grid">
{chr(10).join(cells)}
                </div>{more}
            </div>
        </section>"""


def _skills(content: LandingIn, images: LandingImages) -> str:
    cards = []
    for skill in content.skills:
        cards.append(f"""                    <article class="skill-card">
                        <div class="skill-img-container">{_img(images.src(skill.image), skill.name)}</div>
                        <div class="skill-desc">
                            <h4>{escape(skill.name)}</h4>
                            <p>{escape(skill.description)}</p>
                        </div>
                    </article>""")
    return f"""        <section id="habilidades" class="skills-section">
            <div class="container">
                <h2>Habilidades</h2>
                <div class="skills-grid">
{chr(10).join(cards)}
                </div>
            </div>
        </section>"""


def _network_link(network) -> str:
    label = escape(network.label)
    if network.kind == "url":
        return f"<a {_external(network.value)}>{label}</a>"
    if network.kind == "email":
        return f'<a href="mailto:{escape(network.value, quote=True)}">{label}</a>'
    value, name = escape(network.value, quote=True), escape(network.label, quote=True)
    return f'<a href="#" data-copy="{value}" data-label="{name}" title="Copiar {name}">{label}</a>'


def _footer(content: LandingIn) -> str:
    columns = []
    for start in range(0, len(content.networks), 2):
        links = "\n".join(f"                    {_network_link(n)}" for n in content.networks[start:start + 2])
        columns.append(f'                <div class="footer-column">\n{links}\n                </div>')
    return f"""    <footer id="contacto">
        <div class="container">
            <h2>Redes</h2>
            <div class="footer-links">
{chr(10).join(columns)}
            </div>
        </div>
    </footer>"""


# ---------- Archivos extra ----------

def render_tree(paths: List[str]) -> str:
    """tree.txt con el mismo formato que el comando tree (sin archivos ocultos)."""
    root: dict = {}
    for path in paths:
        if any(part.startswith(".") for part in path.split("/")):
            continue
        node = root
        for part in path.split("/"):
            node = node.setdefault(part, {})
    lines, counts = ["."], {"dirs": 0, "files": 0}

    def walk(node: dict, prefix: str) -> None:
        names = sorted(node, key=str.lower)
        for i, name in enumerate(names):
            last = i == len(names) - 1
            lines.append(f"{prefix}{'└── ' if last else '├── '}{name}")
            if node[name]:
                counts["dirs"] += 1
                walk(node[name], prefix + ("    " if last else "│   "))
            else:
                counts["files"] += 1

    walk(root, "")
    lines += ["", f"{counts['dirs']} directories, {counts['files']} files"]
    return "\n".join(lines) + "\n"


README = """# ZukeDev (landing)

Este repositorio lo genera el CMS de ZukeDevBlog (sección Landing > Generar). No se edita a mano: el siguiente
generado reemplaza todo su contenido. Para cambiar la página, edítala en el CMS y vuelve a generarla.
"""


def build_landing(content: LandingIn, posts: List[Post], blog_url: Optional[str], images_dir: Path,
                  utc_offset: int):
    """Devuelve ({ruta: contenido}, imágenes que no se encontraron)."""
    images = LandingImages(images_dir)
    recent = posts[:RECENT_BLOGS]

    sections = ["blogs"]
    if content.projects:
        sections.append("proyectos")
    if content.skills:
        sections.append("habilidades")
    if content.networks:
        sections.append("contacto")

    main = [_hero(content, images, blog_url), _blogs(recent, images, blog_url, utc_offset)]
    if content.projects:
        main.append(_projects(content, images))
    if content.skills:
        main.append(_skills(content, images))
    header = _header(content, images, sections)
    footer = _footer(content) if content.networks else ""
    main_html = "\n\n".join(main)

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{escape(content.page_title)}</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Alegreya:wght@400;500;600;700;800&display=swap" rel="stylesheet">
    <link rel="stylesheet" href="css/styles.css">
</head>
<body>

{header}

    <main>
{main_html}
    </main>

{footer}

    <script src="js/main.js"></script>
</body>
</html>
"""
    files: Dict[str, bytes] = {"index.html": html.encode("utf-8")}
    for relative in ("css/styles.css", "js/main.js"):
        files[relative] = (TEMPLATE_DIR / relative).read_bytes()
    for icon in sorted((TEMPLATE_DIR / "assets" / "icons").iterdir()):
        files[f"assets/icons/{icon.name}"] = icon.read_bytes()
    files.update(images.files)
    files[".nojekyll"] = b""
    files["README.md"] = README.encode("utf-8")
    files["tree.txt"] = render_tree(list(files) + ["tree.txt"]).encode("utf-8")
    return files, images.missing
