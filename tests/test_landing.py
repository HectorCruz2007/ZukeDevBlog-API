"""Pruebas de la landing: su contenido (GET/PUT /landing) y su generación (POST /builds con siteId 2).

Reutilizan las piezas de test_cms.py (datos de prueba, GitHub simulado, inicio de sesión).
"""

import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import data
import generator
import landing_builder
from test_cms import (ADMIN, API, PNG_BYTES, READER, client, create_post, fresh_data, github, login,  # noqa: F401
                      start_build)
from utils import now

BLOG_URL = "https://hector.github.io/zukedevblog/"
LANDING_URL = "https://hector.github.io/zukedevlanding/"


@pytest.fixture
def landing_repo(monkeypatch, github):  # noqa: F811
    """Además del blog, la landing tiene su propio repositorio."""
    monkeypatch.setenv("GITHUB_LANDING_REPO", "hector/zukedevlanding")
    return github


def start_landing_build(client, headers) -> dict:
    response = client.post(f"{API}/builds", json={"siteId": 2}, headers=headers)
    assert response.status_code == 202, response.json()
    return client.get(f"{API}/builds/{response.json()['buildId']}", headers=headers).json()


def get_landing(client, headers) -> dict:
    response = client.get(f"{API}/landing", headers=headers)
    assert response.status_code == 200, response.json()
    return response.json()


def save_landing(client, headers, **changes):
    body = get_landing(client, headers)
    body.pop("updatedAt")
    body.update(changes)
    return client.put(f"{API}/landing", json=body, headers=headers)


# ---------- Contenido ----------

def test_landing_requires_admin(client):
    assert client.get(f"{API}/landing").status_code == 401
    assert client.get(f"{API}/landing", headers=login(client, READER)).status_code == 403
    assert client.put(f"{API}/landing", json={}, headers=login(client, READER)).status_code == 403
    assert client.get(f"{API}/landing/technologies", headers=login(client, READER)).status_code == 403


def test_landing_starts_with_the_existing_content(client):
    landing = get_landing(client, login(client, ADMIN))
    assert landing["pageTitle"] == "ZukeDev - Portafolio"
    assert landing["hero"]["title"] == "Hola! soy Zuke"
    assert [p["title"] for p in landing["projects"]] == [
        "Psico’s Experience", "MelonMint", "Touhou Kireiden", "Purple Mahou"]
    assert len(landing["skills"]) == 6
    assert len(landing["networks"]) == 8
    assert landing["projects"][1]["technologies"] == ["rust", "html", "css", "javascript"]
    assert landing["hero"]["avatar"] == "http://testserver/landing-assets/images/avatar.jpg"


def test_landing_seed_has_no_real_email(client):
    text = str(get_landing(client, login(client, ADMIN)))
    assert "protonmail" not in text.lower()
    email = next(n for n in get_landing(client, login(client, ADMIN))["networks"] if n["kind"] == "email")
    assert email["value"] == "correo@ejemplo.com"  # sin ADMIN_EMAIL en el entorno


def test_landing_seed_uses_admin_email(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "admin@example.org")
    import landing_seed
    networks = landing_seed.default_landing()["networks"]
    assert networks[0] == {"label": "Correo electrónico", "kind": "email", "value": "admin@example.org"}


def test_landing_save_and_read(client):
    admin = login(client, ADMIN)
    before = get_landing(client, admin)
    body = {**before, "hero": {**before["hero"], "title": "Hola, soy Hector"}}
    body.pop("updatedAt")
    response = client.put(f"{API}/landing", json=body, headers=admin)
    assert response.status_code == 200, response.json()
    assert response.json()["hero"]["title"] == "Hola, soy Hector"
    assert get_landing(client, admin)["hero"]["title"] == "Hola, soy Hector"
    assert get_landing(client, admin)["updatedAt"] >= before["updatedAt"]


def test_landing_stores_images_without_the_server_address(client):
    admin = login(client, ADMIN)
    landing = get_landing(client, admin)
    hero = {**landing["hero"], "avatar": "http://testserver/static/img/foto.png"}
    assert save_landing(client, admin, hero=hero).status_code == 200
    assert data.get_landing()["content"]["hero"]["avatar"] == "/static/img/foto.png"
    assert get_landing(client, admin)["hero"]["avatar"] == "http://testserver/static/img/foto.png"
    # una imagen externa se guarda tal cual
    hero = {**landing["hero"], "avatar": "https://example.org/a.png"}
    save_landing(client, admin, hero=hero)
    assert data.get_landing()["content"]["hero"]["avatar"] == "https://example.org/a.png"


@pytest.mark.parametrize("change, field", [
    ({"hero": {"githubUrl": "javascript:alert(1)"}}, "hero.githubUrl"),
    ({"hero": {"title": "  "}}, "hero.title"),
    ({"hero": {"avatar": "foto.png"}}, "hero.avatar"),
    ({"pageTitle": ""}, "pageTitle"),
    ({"projectsUrl": "ftp://x"}, "projectsUrl"),
    ({"headerLinks": [{"label": "X", "url": "no es un enlace"}]}, "headerLinks.0.url"),
    ({"networks": [{"label": "Correo", "kind": "email", "value": "no-es-correo"}]}, "networks.0.value"),
    ({"networks": [{"label": "Web", "kind": "url", "value": "mailto:a@b.c"}]}, "networks.0.value"),
    ({"networks": [{"label": "Web", "kind": "otro", "value": "x"}]}, "networks.0.kind"),
])
def test_landing_validation(client, change, field):
    admin = login(client, ADMIN)
    landing = get_landing(client, admin)
    landing.pop("updatedAt")
    for key, value in change.items():
        landing[key] = {**landing[key], **value} if isinstance(value, dict) else value
    response = client.put(f"{API}/landing", json=landing, headers=admin)
    assert response.status_code == 400
    assert response.json()["error"] == "VALIDATION"
    assert field in response.json()["fields"]


def test_landing_project_rules(client):
    admin = login(client, ADMIN)
    project = {"title": "Juego", "description": "Un juego", "technologies": ["rust"]}
    assert save_landing(client, admin, projects=[project]).status_code == 200
    unknown = save_landing(client, admin, projects=[{**project, "technologies": ["cobol"]}])
    assert unknown.status_code == 400 and "projects.0.technologies.0" in unknown.json()["fields"]
    repeated = save_landing(client, admin, projects=[{**project, "technologies": ["rust", "rust"]}])
    assert repeated.status_code == 400
    assert save_landing(client, admin, projects=[project] * 13).status_code == 400
    assert save_landing(client, admin, projects=[]).status_code == 200  # una sección vacía es válida


def test_landing_technologies(client):
    items = client.get(f"{API}/landing/technologies", headers=login(client, ADMIN)).json()
    assert [i["id"] for i in items] == ["css", "forge", "gdscript", "html", "java", "javascript", "rust", "tscn"]
    assert items[1] == {"id": "forge", "label": "Forge", "icon": "http://testserver/landing-assets/icons/forge.png"}
    assert client.get(items[1]["icon"].replace("http://testserver", "")).status_code == 200


def test_template_images_are_served(client):
    assert client.get("/landing-assets/images/avatar.jpg").status_code == 200


def test_every_technology_has_its_icon_file():
    for _, filename in landing_builder.TECHNOLOGY_CATALOG.values():
        assert (landing_builder.TEMPLATE_DIR / "assets" / "icons" / filename).is_file()


def test_landing_is_created_once(client):
    admin = login(client, ADMIN)
    landing = get_landing(client, admin)
    save_landing(client, admin, pageTitle="Mi página")
    data.ensure_landing()  # no pisa lo guardado
    assert get_landing(client, admin)["pageTitle"] == "Mi página"
    with data.connect() as conn:
        conn.execute("DELETE FROM landing")
    data.ensure_landing()  # una base sin landing la recibe
    assert get_landing(client, admin)["pageTitle"] == landing["pageTitle"]


def test_old_database_gets_landing_and_build_site(tmp_path, monkeypatch):
    """Una zukedev.db de antes (sin tabla landing ni site_id en builds) se actualiza al encender la API."""
    old = tmp_path / "old.db"
    conn = sqlite3.connect(old)
    conn.executescript("""
        CREATE TABLE builds (id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL, started_at TEXT NOT NULL,
            finished_at TEXT, message TEXT, posts TEXT NOT NULL, steps TEXT, log TEXT, url TEXT, commit_url TEXT);
        INSERT INTO builds (status, started_at, posts) VALUES ('ready', '2026-11-01T10:00:00+00:00', '[]');
    """)
    conn.commit()
    conn.close()
    monkeypatch.setattr(data, "DB_PATH", old)
    data.init()
    builds = data.list_builds()
    assert [b["site_id"] for b in builds] == [1]
    assert data.get_landing()["content"]["hero"]["title"] == "Hola! soy Zuke"


# ---------- Generación ----------

def test_format_date_uses_the_utc_offset():
    moment = datetime(2026, 12, 1, 15, 30, tzinfo=timezone.utc)
    assert landing_builder.format_date(moment, -6) == "01/12/2026 09:30"
    assert landing_builder.format_date(datetime(2026, 12, 1, 3, 5, tzinfo=timezone.utc), -6) == "30/11/2026 21:05"


def test_landing_build_publishes_to_its_own_repo(client, landing_repo):
    admin = login(client, ADMIN)
    start_build(client, admin)  # el blog, para que haya blogs recientes
    blog_commit = landing_repo.commit
    build = start_landing_build(client, admin)
    assert build["status"] == "ready", build
    assert build["siteId"] == 2
    assert build["url"] == LANDING_URL
    assert build["commitUrl"].startswith("https://github.com/hector/zukedevlanding/commit/")
    assert build["postCount"] == 1
    assert [s["status"] for s in build["steps"]] == ["done", "done", "done"]
    assert landing_repo.commit["message"] == f"Generación #{build['id']}: landing con 1 blogs recientes"
    assert landing_repo.commit is not blog_commit
    assert any("/repos/hector/zukedevlanding/git/" in path for _, path in landing_repo.calls)
    assert {"index.html", "css/styles.css", "js/main.js", ".nojekyll", "README.md", "tree.txt",
            "assets/icons/forge.png", "assets/icons/github.png", "assets/images/avatar.jpg",
            "assets/images/skill1.png"} <= set(landing_repo.tree)
    assert "posts/bienvenido-a-zukedevblog/index.html" not in landing_repo.tree  # solo la landing


def test_landing_html_has_every_section(client, landing_repo):
    admin = login(client, ADMIN)
    start_build(client, admin)
    start_landing_build(client, admin)
    html = landing_repo.tree["index.html"].decode()
    assert "<title>ZukeDev - Portafolio</title>" in html
    assert "<h1>Hola! soy Zuke</h1>" in html
    assert f'href="{BLOG_URL}posts/bienvenido-a-zukedevblog/"' in html
    assert "<h3>Bienvenido a ZukeDevBlog</h3>" in html
    assert f'class="btn-blog"' in html and f'href="{BLOG_URL}" class="btn-blog"' in html
    assert html.count('class="project-cell"') == 4
    assert html.count('class="skill-card"') == 6
    assert 'src="assets/icons/forge.png"' in html
    assert 'href="mailto:correo@ejemplo.com"' in html
    assert 'data-copy="kasane_hector_2007" data-label="Discord"' in html
    assert 'href="https://www.instagram.com/zukesito/" target="_blank" rel="noopener noreferrer"' in html
    assert html.count('class="footer-column"') == 4
    for anchor in ("#blogs", "#proyectos", "#habilidades", "#contacto"):
        assert f'href="{anchor}"' in html
    assert "http://testserver" not in html  # nada apunta a la API


def test_landing_shows_the_four_latest_published_blogs(client, landing_repo):
    admin = login(client, ADMIN)
    base = now() + timedelta(days=10)  # más nuevos que el post de bienvenida
    for i in range(5):
        data.insert_post(slug=f"post-{i}", title=f"Post número {i}", subtitle=f"Resumen {i}", cover_image=None,
                         blocks=[{"type": "paragraph", "text": "Texto"}], status="published", author_id=1,
                         created_at=base - timedelta(hours=i), updated_at=base)
    data.insert_post(slug="borrador", title="Solo borrador", subtitle="x", cover_image=None,
                     blocks=[{"type": "paragraph", "text": "Texto"}], status="draft", author_id=1,
                     created_at=base + timedelta(days=1), updated_at=base)
    start_build(client, admin)
    build = start_landing_build(client, admin)
    html = landing_repo.tree["index.html"].decode()
    assert build["postCount"] == 4
    # el más nuevo es el grande y los otros tres llevan fecha
    assert html.index("Post número 0") < html.index("Post número 1") < html.index("Post número 3")
    assert "Post número 4" not in html and "Solo borrador" not in html
    assert html.count('class="small-blog"') == 3
    assert html.count('class="blog-date"') == 3


def test_landing_date_uses_configured_offset(client, landing_repo, monkeypatch):
    monkeypatch.setenv("LANDING_UTC_OFFSET", "0")
    admin = login(client, ADMIN)
    base = datetime(2030, 12, 1, 15, 30, tzinfo=timezone.utc)
    for i in range(2):
        data.insert_post(slug=f"p{i}", title=f"P{i}", subtitle="s", cover_image=None,
                         blocks=[{"type": "paragraph", "text": "T"}], status="published", author_id=1,
                         created_at=base - timedelta(hours=i), updated_at=base)
    start_build(client, admin)
    start_landing_build(client, admin)
    html = landing_repo.tree["index.html"].decode()
    assert '<time class="blog-date">01/12/2030 14:30</time>' in html  # con -6 sería 08:30


def test_landing_without_published_blog_still_builds(client, landing_repo):
    build = start_landing_build(client, login(client, ADMIN))  # el blog nunca se generó
    assert build["status"] == "ready", build
    assert build["postCount"] == 0
    assert "Todavía no hay blogs publicados" in landing_repo.tree["index.html"].decode()
    assert any("aviso" in line for line in build["log"])


def test_landing_copies_uploaded_images_and_survives_missing_ones(client, landing_repo, tmp_path):
    admin = login(client, ADMIN)
    (tmp_path / "portada.png").write_bytes(PNG_BYTES)
    (tmp_path / "logo-nuevo.png").write_bytes(PNG_BYTES)
    create_post(client, admin, status="published", coverImage="http://testserver/static/img/portada.png")
    start_build(client, admin)
    landing = get_landing(client, admin)
    brand = {**landing["brand"], "logo": "http://testserver/static/img/logo-nuevo.png"}
    hero = {**landing["hero"], "avatar": "http://testserver/static/img/no-existe.png"}
    assert save_landing(client, admin, brand=brand, hero=hero).status_code == 200
    build = start_landing_build(client, admin)
    assert build["status"] == "ready"
    assert landing_repo.tree["assets/images/portada.png"] == PNG_BYTES
    assert landing_repo.tree["assets/images/logo-nuevo.png"] == PNG_BYTES
    assert "assets/images/no-existe.png" not in landing_repo.tree
    assert any("no-existe.png" in line for line in build["log"])
    html = landing_repo.tree["index.html"].decode()
    assert 'src="assets/images/portada.png"' in html


def test_landing_escapes_what_you_write(client, landing_repo):
    admin = login(client, ADMIN)
    landing = get_landing(client, admin)
    hero = {**landing["hero"], "title": "<script>alert(1)</script>"}
    project = {"title": 'A "B" & C', "description": "<b>x</b>", "technologies": [], "url": "https://example.org/?a=1&b=2"}
    assert save_landing(client, admin, hero=hero, projects=[project]).status_code == 200
    start_landing_build(client, admin)
    html = landing_repo.tree["index.html"].decode()
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html
    assert 'href="https://example.org/?a=1&amp;b=2"' in html


def test_landing_hides_empty_sections(client, landing_repo):
    admin = login(client, ADMIN)
    assert save_landing(client, admin, projects=[], skills=[], networks=[], headerLinks=[]).status_code == 200
    start_landing_build(client, admin)
    html = landing_repo.tree["index.html"].decode()
    assert 'id="proyectos"' not in html and 'id="habilidades"' not in html and "<footer" not in html
    assert 'href="#proyectos"' not in html and 'href="#contacto"' not in html
    assert "social-links-nav" not in html


def test_landing_without_repo_configured(client, github):
    build = start_landing_build(client, login(client, ADMIN))  # hay token y repo del blog, falta el de la landing
    assert build["status"] == "failed"
    assert "GITHUB_LANDING_REPO" in build["message"]
    assert [s["status"] for s in build["steps"]] == ["done", "done", "failed"]
    assert (generator.LANDING_DIR / "index.html").is_file()  # la página sí quedó en la carpeta local
    assert github.calls == []


def test_landing_github_error_names_the_landing_variable(client, landing_repo):
    landing_repo.fail_status = 404
    build = start_landing_build(client, login(client, ADMIN))
    assert build["status"] == "failed"
    assert "hector/zukedevlanding" in build["message"] and "GITHUB_LANDING_REPO" in build["message"]


def test_landing_build_after_blog_does_not_change_blog_preview(client, landing_repo):
    admin = login(client, ADMIN)
    start_build(client, admin)
    before = client.get(f"{API}/public/posts").json()
    start_landing_build(client, admin)
    assert client.get(f"{API}/public/posts").json() == before


def test_one_build_at_a_time_across_sites(client, landing_repo):
    admin = login(client, ADMIN)
    data.insert_build({"site_id": 1, "status": "in_progress", "started_at": now(), "finished_at": None,
                       "message": None, "posts": [], "steps": [], "log": [], "url": None, "commit_url": None})
    response = client.post(f"{API}/builds", json={"siteId": 2}, headers=admin)
    assert response.status_code == 409
    assert response.json()["error"] == "BUILD_IN_PROGRESS"


def test_builds_can_be_filtered_by_site(client, landing_repo):
    admin = login(client, ADMIN)
    blog = start_build(client, admin)
    landing = start_landing_build(client, admin)
    assert [b["id"] for b in client.get(f"{API}/builds", headers=admin).json()] == [landing["id"], blog["id"]]
    only_landing = client.get(f"{API}/builds?siteId=2", headers=admin).json()
    assert [b["id"] for b in only_landing] == [landing["id"]]
    assert [b["siteId"] for b in client.get(f"{API}/builds?siteId=1", headers=admin).json()] == [1]
    assert client.get(f"{API}/builds?siteId=x", headers=admin).status_code == 400


def test_metrics_count_only_blog_builds(client, landing_repo):
    admin = login(client, ADMIN)
    start_build(client, admin)
    start_landing_build(client, admin)
    assert client.get(f"{API}/metrics", headers=admin).json()["builds"]["ready"] == 1


def test_site_info_for_the_landing(client, landing_repo):
    site = client.get(f"{API}/sites/2", headers=login(client, ADMIN)).json()
    assert site == {"id": 2, "name": "ZukeDev (landing)", "provider": "GitHub Pages", "repo": "hector/zukedevlanding",
                    "branch": "main", "url": LANDING_URL, "configured": True}


def test_site_info_landing_not_configured(client, github):
    site = client.get(f"{API}/sites/2", headers=login(client, ADMIN)).json()
    assert site["configured"] is False and site["repo"] is None


def test_tree_file_looks_like_the_tree_command():
    text = landing_builder.render_tree(["index.html", "css/styles.css", "assets/icons/GDscript.png",
                                        "assets/icons/css.png", ".nojekyll"])
    assert text == (".\n├── assets\n│   └── icons\n│       ├── css.png\n│       └── GDscript.png\n"
                    "├── css\n│   └── styles.css\n└── index.html\n\n3 directories, 4 files\n")


# --- Vista previa (/landing-preview/) ---

def test_landing_preview_works_before_any_build(client):
    """Sin haber generado nunca la landing (no existe site_landing/) la vista previa igual se ve."""
    assert not generator.LANDING_DIR.exists()
    response = client.get("/landing-preview/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "<!DOCTYPE html>" in response.text
    assert 'href="css/styles.css"' in response.text


def test_landing_preview_serves_css_js_and_icons(client):
    css = client.get("/landing-preview/css/styles.css")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    js = client.get("/landing-preview/js/main.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert client.get("/landing-preview/index.html").status_code == 200


def test_landing_preview_redirects_without_trailing_slash(client):
    response = client.get("/landing-preview", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"].endswith("/landing-preview/")


def test_landing_preview_shows_the_saved_content_without_building(client):
    headers = login(client, ADMIN)
    content = get_landing(client, headers)
    content["hero"]["title"] = "Título guardado solo para la vista previa"
    assert client.put(f"{API}/landing", json=content, headers=headers).status_code == 200
    response = client.get("/landing-preview/")
    assert "Título guardado solo para la vista previa" in response.text
    assert not generator.LANDING_DIR.exists()  # no hizo falta generar nada


def test_landing_preview_unknown_file_is_404(client):
    response = client.get("/landing-preview/no-existe.html")
    assert response.status_code == 404
    assert response.json()["error"] == "NOT_FOUND"


def test_landing_preview_without_content_is_404(client):
    with data.connect() as conn:
        conn.execute("DELETE FROM landing")
    response = client.get("/landing-preview/")
    assert response.status_code == 404
    assert response.json()["error"] == "NOT_FOUND"


def test_write_local_copy_empties_the_folder_without_deleting_it(tmp_path):
    """En el contenedor la carpeta madre es de root: hay que vaciar el contenido, nunca borrar la carpeta misma."""
    target = tmp_path / "site_landing"
    (target / "viejo").mkdir(parents=True)
    (target / "viejo" / "a.txt").write_text("a")
    (target / "suelto.html").write_text("x")
    inode = target.stat().st_ino
    generator.write_local_copy({"index.html": b"nuevo", "css/s.css": b"c"}, target)
    assert target.stat().st_ino == inode  # la misma carpeta (no se borró y se volvió a crear)
    assert sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()) == ["css/s.css", "index.html"]
    assert (target / "index.html").read_bytes() == b"nuevo"


def test_write_local_copy_creates_the_folder_if_missing(tmp_path):
    generator.write_local_copy({"index.html": b"hola"}, tmp_path / "no_existe")
    assert (tmp_path / "no_existe" / "index.html").read_bytes() == b"hola"
