"""Crea las páginas HTML del blog a partir de los posts publicados.

Devuelve un diccionario {ruta: contenido} listo para escribir en la carpeta site/ y subir a GitHub Pages.
Todos los enlaces son relativos, así el sitio funciona en usuario.github.io/repositorio/.
"""

import re
from html import escape
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

from models.post import Post
from utils import BASE_DIR

ASSETS_DIR = BASE_DIR / "site_assets"
MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
FONTS = ("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
         "&family=JetBrains+Mono:wght@400;700&family=Space+Grotesk:wght@500;700&display=swap")
LOCAL_IMAGE = re.compile(r"/static/img/([A-Za-z0-9._-]+)$")


def format_date(value) -> str:
    """2026-11-25 -> '25 nov 2026'."""
    return f"{value.day:02d} {MONTHS[value.month - 1]} {value.year}"


def reading_minutes(post: Post) -> int:
    words = 0
    for block in post.blocks:
        parts = [getattr(block, name, None) for name in ("text", "code", "caption")]
        parts += list(getattr(block, "items", []) or [])
        words += sum(len(p.split()) for p in parts if p)
    return max(1, round(words / 200))


class ImageCollector:
    """Copia al sitio las imágenes subidas a la API y cambia su URL por una ruta relativa."""

    def __init__(self, images_dir: Path):
        self.images_dir = images_dir
        self.files: Dict[str, bytes] = {}
        self.missing: List[str] = []

    def src(self, url: Optional[str], prefix: str) -> Optional[str]:
        if not url:
            return None
        match = LOCAL_IMAGE.search(urlparse(url).path)
        if not match:
            return url  # imagen externa: se deja igual
        name = match.group(1)
        path = self.images_dir / name
        if not path.is_file():
            self.missing.append(name)
            return None
        self.files[f"img/{name}"] = path.read_bytes()
        return f"{prefix}img/{name}"


# ---------- Piezas de HTML ----------

def page(title: str, body: str, prefix: str, description: str = "") -> str:
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{escape(title)}</title>
  <meta name="description" content="{escape(description)}">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="{FONTS}">
  <link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body>
<div class="blog">
  <header class="blog-topbar">
    <a href="{prefix}index.html" aria-label="Inicio"><span class="logo">zuke<span>/</span>dev</span></a>
    <nav class="blog-links" aria-label="Blog"><a href="{prefix}index.html"{' class="active"' if not prefix else ''}>Inicio</a></nav>
  </header>
{body}
  <footer class="blog-footer">
    <span class="logo" style="font-size:14px">zuke<span>/</span>dev</span>
    <span>© 2026 ZukeDevBlog · Hecho por Hector · Generado con el CMS de ZukeDevBlog</span>
  </footer>
</div>
</body>
</html>
"""


def cover(src: Optional[str], label: str = "imagen") -> str:
    if src:
        return f'<img class="cover" src="{escape(src)}" alt="" loading="lazy">'
    return f'<div class="cover cover-empty">{label}</div>'


def render_block(block, images: ImageCollector, prefix: str) -> str:
    t = block.type
    if t == "heading":
        tag = "h3" if block.level == 3 else "h2"
        return f'<{tag} class="art-{tag}">{escape(block.text)}</{tag}>'
    if t == "paragraph":
        return f'<p class="art-p">{escape(block.text)}</p>'
    if t == "image":
        src = images.src(block.url, prefix)
        if not src:
            return ""
        alt = escape(block.alt or block.caption or "")
        caption = f"<figcaption>{escape(block.caption)}</figcaption>" if block.caption else ""
        return f'<figure class="art-figure"><img src="{escape(src)}" alt="{alt}" loading="lazy">{caption}</figure>'
    if t == "quote":
        author = f"<cite>— {escape(block.author)}</cite>" if block.author else ""
        return f'<blockquote class="art-quote"><p>“{escape(block.text)}”</p>{author}</blockquote>'
    if t == "list":
        tag = "ol" if block.style == "numbered" else "ul"
        items = "".join(f"<li>{escape(item)}</li>" for item in block.items if item)
        return f'<{tag} class="art-list">{items}</{tag}>'
    if t == "code":
        return (f'<div class="art-code"><span>{escape(block.language)}</span>'
                f"<pre><code>{escape(block.code)}</code></pre></div>")
    if t == "divider":
        return '<hr class="art-divider">'
    return ""


def render_index(posts: List[Post], images: ImageCollector) -> str:
    hero = """  <main>
    <section class="hero">
      <h1>Notas de un<br><em>desarrollador.</em></h1>
      <p>Viajes, código y lo que voy aprendiendo en el camino. Un blog personal de Hector.</p>
    </section>"""
    if not posts:
        body = hero + '\n    <div class="center-state"><h2>Todavía no hay posts</h2><p>Vuelve pronto.</p></div>\n  </main>'
        return page("ZukeDevBlog", body, "")

    featured, rest = posts[0], posts[1:]
    parts = [hero, f"""    <section class="featured-wrap">
      <a href="posts/{featured.slug}/index.html" class="featured">
        {cover(images.src(featured.cover_image, ""), "imagen principal")}
        <div class="featured-text">
          <span class="kicker">Más reciente</span>
          <h2>{escape(featured.title)}</h2>
          <p>{escape(featured.subtitle)}</p>
          <span class="meta">{escape(featured.author.name)} · {format_date(featured.created_at)}</span>
        </div>
      </a>
    </section>"""]
    if rest:
        cards = "\n".join(f"""      <a href="posts/{p.slug}/index.html" class="post-card">
        {cover(images.src(p.cover_image, ""))}
        <span class="kicker">{format_date(p.created_at)}</span>
        <h3>{escape(p.title)}</h3>
        <p>{escape(p.subtitle)}</p>
      </a>""" for p in rest)
        parts.append(f'    <section class="post-grid" aria-label="Posts recientes">\n{cards}\n    </section>')
    parts.append("  </main>")
    return page("ZukeDevBlog", "\n".join(parts), "", "Viajes, código y lo que voy aprendiendo. Un blog personal de Hector.")


def render_post(post: Post, images: ImageCollector) -> str:
    prefix = "../../"
    cover_src = images.src(post.cover_image, prefix)
    cover_html = f'<img class="art-cover" src="{escape(cover_src)}" alt="">' if cover_src else ""
    blocks = "\n      ".join(filter(None, (render_block(b, images, prefix) for b in post.blocks)))
    body = f"""  <main class="article-wrap">
    <article class="article">
      <a href="{prefix}index.html" class="back">← Volver a todos los posts</a>
      <h1 class="art-title">{escape(post.title)}</h1>
      <p class="art-lead">{escape(post.subtitle)}</p>
      <div class="byline">
        <span class="avatar" aria-hidden="true">{escape(post.author.name[:1])}</span>
        <span><b>{escape(post.author.name)}</b> · {format_date(post.created_at)} · {reading_minutes(post)} min de lectura</span>
      </div>
      {cover_html}
      {blocks}
    </article>
  </main>"""
    return page(f"{post.title} · ZukeDevBlog", body, prefix, post.subtitle)


def render_404(base_path: str) -> str:
    """GitHub Pages usa 404.html para cualquier ruta que no existe, así que aquí los enlaces van desde la raíz del sitio."""
    body = f"""  <main><div class="center-state"><h2>Esta página no existe</h2>
    <p>Puede que el post se haya eliminado o que el enlace esté mal escrito.</p>
    <a href="{base_path}index.html">Ir al inicio</a></div></main>"""
    return page("Página no encontrada · ZukeDevBlog", body, base_path)


def build_site(posts: List[Post], images_dir: Path, base_path: str = "") -> Tuple[Dict[str, bytes], List[str]]:
    """Devuelve ({ruta: contenido}, imágenes que no se encontraron).

    base_path es la carpeta del sitio en GitHub Pages ("/zukedevblog/"); solo la usa 404.html.
    """
    posts = sorted(posts, key=lambda p: p.created_at, reverse=True)
    images = ImageCollector(images_dir)
    files: Dict[str, bytes] = {
        "index.html": render_index(posts, images).encode("utf-8"),
        "404.html": render_404(base_path).encode("utf-8"),
        "assets/style.css": (ASSETS_DIR / "style.css").read_bytes(),
        ".nojekyll": b"",  # GitHub Pages publica los archivos tal cual, sin procesarlos con Jekyll
        "README.md": ("# ZukeDevBlog\n\nSitio generado automáticamente por el generador de ZukeDevBlog. "
                      "No edites estos archivos a mano: se reemplazan en cada generación.\n").encode("utf-8"),
    }
    for post in posts:
        files[f"posts/{post.slug}/index.html"] = render_post(post, images).encode("utf-8")
    files.update(images.files)
    return files, sorted(set(images.missing))
