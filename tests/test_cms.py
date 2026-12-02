"""Pruebas del CMS. Se corren desde la carpeta del proyecto con:  pytest -v

TestClient llama a la API directamente, no hace falta tener el servidor encendido.
Usan una base SQLite temporal (ver conftest.py), así que no tocan zukedev.db.
"""

import base64
import hashlib
import json
from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient

import config
import data
import rate_limit
import security
import generator
import github_pages
from main import app
from routes import images
from utils import now

API = "/api/v1"
ADMIN = {"email": "hector@mail.com", "password": "admin123"}
READER = {"email": "lector@mail.com", "password": "lector123"}

NEW_POST = {
    "title": "Mi viaje",
    "subtitle": "Días en Chiapas",
    "coverImage": "http://testserver/static/img/portada.jpg",
    "blocks": [
        {"type": "paragraph", "text": "Llegamos a San Cristóbal de noche."},
        {"type": "heading", "text": "El Cañón del Sumidero", "level": 2},
        {"type": "image", "url": "http://testserver/static/img/canon.jpg", "caption": "Vista desde la lancha"},
        {"type": "list", "style": "numbered", "items": ["Llevar suéter", "Probar el café"]},
        {"type": "quote", "text": "Volveremos.", "author": "Hector"},
        {"type": "code", "language": "python", "code": "print('hola')"},
        {"type": "divider"},
    ],
}

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture(autouse=True)
def fresh_data(tmp_path, monkeypatch):
    """Cada prueba empieza con los usuarios, el post de bienvenida y las plantillas; imágenes y sitio van a una carpeta temporal."""
    data.reset()
    rate_limit.reset()
    monkeypatch.setattr(images, "IMAGES_DIR", tmp_path)
    monkeypatch.setattr(generator, "IMAGES_DIR", tmp_path)
    monkeypatch.setattr(generator, "SITE_DIR", tmp_path / "site")
    monkeypatch.setattr(generator, "RUN_IN_BACKGROUND", False)  # la generación termina dentro de la petición
    monkeypatch.delenv("GITHUB_PAGES_TOKEN", raising=False)  # sin GitHub, salvo en las pruebas que usan el fixture github
    monkeypatch.delenv("GITHUB_PAGES_REPO", raising=False)
    monkeypatch.delenv("GITHUB_LANDING_REPO", raising=False)
    monkeypatch.setattr(generator, "LANDING_DIR", tmp_path / "site_landing")


@pytest.fixture
def client():
    return TestClient(app)


def login(client, credentials) -> dict:
    response = client.post(f"{API}/auth/login", json=credentials)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


def create_post(client, headers, **changes) -> dict:
    response = client.post(f"{API}/posts", json={**NEW_POST, **changes}, headers=headers)
    assert response.status_code == 201, response.json()
    return response.json()


# ---------- Autenticación ----------

def test_login_ok(client):
    response = client.post(f"{API}/auth/login", json=ADMIN)
    body = response.json()
    assert response.status_code == 200
    assert body["expiresIn"] == 3600
    assert body["user"] == {"id": 1, "name": "Hector", "role": "admin"}


def test_login_reader(client):
    response = client.post(f"{API}/auth/login", json=READER)
    assert response.json()["user"]["role"] == "reader"


def test_login_wrong_password(client):
    response = client.post(f"{API}/auth/login", json={**ADMIN, "password": "x"})
    assert response.status_code == 401
    assert response.json()["error"] == "INVALID_CREDENTIALS"


def test_login_missing_fields_uses_standard_error(client):
    response = client.post(f"{API}/auth/login", json={})
    assert response.status_code == 400
    assert response.json() == {"error": "VALIDATION", "message": "Faltan campos obligatorios",
                               "fields": ["email", "password"]}


def test_private_route_without_token(client):
    response = client.get(f"{API}/posts")
    assert response.status_code == 401
    assert response.json()["error"] == "UNAUTHORIZED"


def test_expired_token(client):
    headers = login(client, ADMIN)
    token = security.create_token(data.get_user(1), ttl_seconds=-1)  # venció hace 1 segundo
    headers = {"Authorization": f"Bearer {token}"}
    response = client.get(f"{API}/posts", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"] == "TOKEN_EXPIRED"


def test_login_rate_limit(client):
    for _ in range(rate_limit.MAX_FAILURES):
        assert client.post(f"{API}/auth/login", json={**ADMIN, "password": "mala"}).status_code == 401
    blocked = client.post(f"{API}/auth/login", json=ADMIN)  # aunque ahora sea la correcta
    assert blocked.status_code == 429
    assert blocked.json()["error"] == "TOO_MANY_ATTEMPTS"
    assert int(blocked.headers["Retry-After"]) > 0
    # Otro correo no queda bloqueado
    assert client.post(f"{API}/auth/login", json=READER).status_code == 200


def test_login_success_clears_failures(client):
    for _ in range(rate_limit.MAX_FAILURES - 1):
        client.post(f"{API}/auth/login", json={**ADMIN, "password": "mala"})
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 200
    for _ in range(rate_limit.MAX_FAILURES - 1):  # el contador volvió a cero
        assert client.post(f"{API}/auth/login", json={**ADMIN, "password": "mala"}).status_code == 401


def test_login_rate_limit_per_ip(client):
    for i in range(rate_limit.MAX_FAILURES_PER_IP):  # correos distintos, misma IP
        client.post(f"{API}/auth/login", json={"email": f"x{i}@mail.com", "password": "mala"})
    assert client.post(f"{API}/auth/login", json=READER).status_code == 429


def test_rate_limit_window_expires(monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock["now"])
    for _ in range(rate_limit.MAX_FAILURES):
        rate_limit.register_failure("k")
    assert rate_limit.seconds_until_allowed("k") > 0
    clock["now"] += rate_limit.WINDOW_SECONDS
    assert rate_limit.seconds_until_allowed("k") == 0


# ---------- Correo del administrador (ADMIN_EMAIL) ----------

def test_admin_email_from_env_changes_existing_admin(client, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "Nuevo.Admin@Ejemplo.com")  # el .env puede traerlo con mayúsculas
    data.sync_admin_email()
    assert data.get_user(1).email == "nuevo.admin@ejemplo.com"
    credentials = {"email": "NUEVO.ADMIN@ejemplo.com", "password": "admin123"}  # el login no distingue mayúsculas
    assert client.post(f"{API}/auth/login", json=credentials).status_code == 200
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 401  # el correo viejo ya no entra


def test_admin_email_is_used_when_seeding(monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", "otro@mail.com")
    data.reset()
    assert data.get_user(1).email == "otro@mail.com"
    assert data.get_user(2).email == "lector@mail.com"


def test_admin_email_ignored_when_invalid_or_taken(monkeypatch):
    for value in ("", "sin-arroba", "lector@mail.com"):  # vacío, no es correo, ya lo usa el lector
        monkeypatch.setenv("ADMIN_EMAIL", value)
        data.sync_admin_email()
        assert data.get_user(1).email == "hector@mail.com"


# ---------- Cambio de contraseña ----------

def change_password(client, headers, current="admin123", new="una-clave-nueva-123"):
    return client.put(f"{API}/auth/password", json={"currentPassword": current, "newPassword": new}, headers=headers)


def test_change_password(client):
    old_headers = login(client, ADMIN)
    response = change_password(client, old_headers)
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "admin"
    new_headers = {"Authorization": f"Bearer {response.json()['token']}"}

    assert client.get(f"{API}/posts", headers=new_headers).status_code == 200  # el token nuevo sirve
    old = client.get(f"{API}/posts", headers=old_headers)  # el anterior ya no
    assert old.status_code == 401 and old.json()["error"] == "UNAUTHORIZED"
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 401
    assert client.post(f"{API}/auth/login", json={**ADMIN, "password": "una-clave-nueva-123"}).status_code == 200


def test_change_password_requires_token(client):
    response = client.put(f"{API}/auth/password", json={"currentPassword": "a", "newPassword": "b" * 8})
    assert response.status_code == 401


def test_change_password_wrong_current(client):
    response = change_password(client, login(client, ADMIN), current="incorrecta")
    assert response.status_code == 400  # no 401: el front no debe cerrar la sesión por esto
    assert response.json()["error"] == "INVALID_CREDENTIALS"
    assert response.json()["fields"] == ["currentPassword"]


@pytest.mark.parametrize("new,fragment", [
    ("corta", "al menos 8"),
    ("admin123", "distinta"),
    ("é" * 40, "demasiado larga"),  # 80 bytes
])
def test_change_password_invalid_new(client, new, fragment):
    response = change_password(client, login(client, ADMIN), new=new)
    assert response.status_code == 400
    assert response.json()["error"] == "VALIDATION"
    assert fragment in response.json()["message"]
    assert response.json()["fields"] == ["newPassword"]


def test_change_password_rate_limit(client):
    headers = login(client, ADMIN)
    for _ in range(rate_limit.MAX_FAILURES):
        assert change_password(client, headers, current="incorrecta").status_code == 400
    assert change_password(client, headers).status_code == 429


def test_change_password_reader_can_change_own(client):
    headers = login(client, READER)
    response = change_password(client, headers, current="lector123")
    assert response.status_code == 200
    assert client.post(f"{API}/auth/login", json={**READER, "password": "una-clave-nueva-123"}).status_code == 200
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 200  # el admin no cambió


def test_token_without_tv_claim_counts_as_version_zero(client):
    claims = {"sub": "1", "iss": security.JWT_ISSUER, "iat": now(), "exp": now() + timedelta(hours=1)}
    token = jwt.encode(claims, security.jwt_secret(), algorithm="HS256")
    assert client.get(f"{API}/posts", headers={"Authorization": f"Bearer {token}"}).status_code == 200


# ---------- Catálogo de bloques ----------

def test_block_catalog(client):
    response = client.get(f"{API}/blocks", headers=login(client, ADMIN))
    assert response.status_code == 200
    assert [b["type"] for b in response.json()] == ["heading", "paragraph", "image", "quote", "list", "code", "divider"]


def test_block_catalog_forbidden_for_reader(client):
    response = client.get(f"{API}/blocks", headers=login(client, READER))
    assert response.status_code == 403
    assert response.json()["error"] == "FORBIDDEN"


# ---------- Imágenes ----------

def test_upload_image(client, tmp_path):
    response = client.post(f"{API}/images", headers=login(client, ADMIN),
                           files={"file": ("foto.png", PNG_BYTES, "image/png")})
    assert response.status_code == 201
    assert response.json()["url"].startswith("http://testserver/static/img/")
    assert len(list(tmp_path.iterdir())) == 1


def test_upload_image_forbidden_for_reader(client):
    response = client.post(f"{API}/images", headers=login(client, READER),
                           files={"file": ("foto.png", PNG_BYTES, "image/png")})
    assert response.status_code == 403


def test_upload_image_invalid_format(client):
    response = client.post(f"{API}/images", headers=login(client, ADMIN),
                           files={"file": ("doc.pdf", b"%PDF-1.4", "application/pdf")})
    assert response.status_code == 400
    assert response.json()["error"] == "INVALID_FORMAT"


def test_upload_image_too_large(client):
    big = b"0" * (5 * 1024 * 1024 + 1)
    response = client.post(f"{API}/images", headers=login(client, ADMIN), files={"file": ("big.jpg", big, "image/jpeg")})
    assert response.status_code == 413


# ---------- Posts ----------

def test_create_post_with_blocks(client):
    headers = login(client, ADMIN)
    body = create_post(client, headers)
    assert body["slug"] == "mi-viaje"
    assert body["status"] == "draft"
    assert body["author"] == {"id": 1, "name": "Hector"}
    assert "blocks" not in body  # PostCreatedOut no incluye los bloques

    full = client.get(f"{API}/posts/{body['id']}", headers=headers).json()
    assert [b["type"] for b in full["blocks"]] == ["paragraph", "heading", "image", "list", "quote", "code", "divider"]
    assert full["blocks"][3]["items"] == ["Llevar suéter", "Probar el café"]
    assert full["coverImage"] == NEW_POST["coverImage"]


def test_block_defaults(client):
    headers = login(client, ADMIN)
    post = create_post(client, headers, blocks=[{"type": "heading", "text": "H"}, {"type": "list", "items": ["a"]}])
    blocks = client.get(f"{API}/posts/{post['id']}", headers=headers).json()["blocks"]
    assert blocks[0]["level"] == 2
    assert blocks[1]["style"] == "bullet"


def test_reader_cannot_create_post(client):
    response = client.post(f"{API}/posts", json=NEW_POST, headers=login(client, READER))
    assert response.status_code == 403


def test_duplicate_slug_gets_number(client):
    headers = login(client, ADMIN)
    create_post(client, headers)
    assert create_post(client, headers)["slug"] == "mi-viaje-2"


def test_post_without_blocks(client):
    response = client.post(f"{API}/posts", json={**NEW_POST, "blocks": []}, headers=login(client, ADMIN))
    assert response.status_code == 400
    assert response.json()["fields"] == ["blocks"]


def test_unknown_block_type(client):
    blocks = [{"type": "paragraph", "text": "ok"}, {"type": "video", "url": "x"}]
    response = client.post(f"{API}/posts", json={**NEW_POST, "blocks": blocks}, headers=login(client, ADMIN))
    assert response.status_code == 400
    assert response.json()["message"] == "Hay bloques de un tipo que no existe o sin tipo"
    assert response.json()["fields"] == ["blocks.1"]


def test_block_missing_field_reports_position(client):
    blocks = [{"type": "paragraph", "text": "ok"}, {"type": "paragraph", "text": "ok"}, {"type": "image"}]
    response = client.post(f"{API}/posts", json={**NEW_POST, "blocks": blocks}, headers=login(client, ADMIN))
    assert response.status_code == 400
    assert response.json()["fields"] == ["blocks.2.url"]


def test_missing_post_fields(client):
    response = client.post(f"{API}/posts", json={"title": "Solo título"}, headers=login(client, ADMIN))
    assert response.status_code == 400
    assert response.json()["fields"] == ["subtitle", "blocks"]


def test_list_posts_pagination_and_filter(client):
    headers = login(client, ADMIN)
    for i in range(3):
        create_post(client, headers, title=f"Post {i}")
    page = client.get(f"{API}/posts?page=1&limit=2", headers=headers).json()
    assert page["total"] == 4  # 3 nuevos + el de ejemplo
    assert len(page["posts"]) == 2
    assert "blocks" not in page["posts"][0]
    assert client.get(f"{API}/posts?status=draft", headers=headers).json()["total"] == 3


def test_reader_only_sees_published(client):
    create_post(client, login(client, ADMIN))  # borrador
    reader = login(client, READER)
    listed = client.get(f"{API}/posts", headers=reader).json()
    assert listed["total"] == 1  # solo el post de ejemplo, que está publicado
    assert client.get(f"{API}/posts/2", headers=reader).status_code == 404


def test_admin_publishes_and_reader_sees_it(client):
    admin = login(client, ADMIN)
    post = create_post(client, admin)
    response = client.put(f"{API}/posts/{post['id']}", headers=admin, json={**NEW_POST, "status": "published"})
    assert response.status_code == 200
    assert response.json()["slug"] == "mi-viaje"
    assert client.get(f"{API}/posts/{post['id']}", headers=login(client, READER)).status_code == 200


def test_reader_cannot_edit_or_delete(client):
    reader = login(client, READER)
    assert client.put(f"{API}/posts/1", headers=reader, json=NEW_POST).status_code == 403
    assert client.delete(f"{API}/posts/1", headers=reader).status_code == 403


def test_delete_post(client):
    admin = login(client, ADMIN)
    post = create_post(client, admin)
    response = client.delete(f"{API}/posts/{post['id']}", headers=admin)
    assert response.status_code == 204
    assert client.get(f"{API}/posts/{post['id']}", headers=admin).status_code == 404
    assert post["id"] not in [p["id"] for p in client.get(f"{API}/posts", headers=admin).json()["posts"]]
    assert client.delete(f"{API}/posts/{post['id']}", headers=admin).status_code == 404  # ya no existe para el CMS
    assert client.put(f"{API}/posts/{post['id']}", headers=admin, json=NEW_POST).status_code == 404


def test_delete_post_keeps_views_in_metrics(client):
    """Eliminar oculta el post, pero no se borra: sus visitas y su título siguen en las métricas."""
    admin = login(client, ADMIN)
    post = create_post(client, admin)
    for _ in range(3):
        data.add_view(post["slug"], now())
    before = client.get(f"{API}/metrics", headers=admin).json()
    assert client.delete(f"{API}/posts/{post['id']}", headers=admin).status_code == 204

    after = client.get(f"{API}/metrics", headers=admin).json()
    assert after["views"]["total"] == before["views"]["total"] == 3
    assert after["posts"]["total"] == before["posts"]["total"] - 1
    top = after["topPosts"][0]
    assert (top["slug"], top["title"], top["views"], top["postId"]) == (post["slug"], post["title"], 3, None)
    assert data.deleted_titles() == {post["slug"]: post["title"]}  # sigue en la base


def test_deleted_post_slug_is_not_reused(client):
    """Un post nuevo con el mismo título no hereda las visitas del eliminado."""
    admin = login(client, ADMIN)
    old = create_post(client, admin)
    client.delete(f"{API}/posts/{old['id']}", headers=admin)
    assert create_post(client, admin)["slug"] == f"{old['slug']}-2"


def test_deleted_post_leaves_next_build(client, github):
    admin = login(client, ADMIN)
    post = create_post(client, admin, status="published")
    client.delete(f"{API}/posts/{post['id']}", headers=admin)
    build = start_build(client, admin)
    assert build["status"] == "ready"
    assert build["postCount"] == 1  # solo el post de bienvenida


def test_unknown_route_uses_standard_error(client):
    response = client.get("/no-existe")
    assert response.status_code == 404
    assert response.json() == {"error": "NOT_FOUND", "message": "Recurso no encontrado"}


# ---------- Generador de sitios (GitHub Pages) ----------

class FakeGitHub:
    """Imita la API de GitHub: guarda lo que se sube en lugar de mandarlo a internet."""

    def __init__(self, fail_status=None):
        self.fail_status = fail_status
        self.calls = []
        self.blobs = {}
        self.tree = None
        self.commit = None

    def __call__(self, cfg, method, path, body=None):
        self.calls.append((method, path))
        if self.fail_status:
            raise github_pages.PublishError(github_pages._friendly_error(cfg, self.fail_status, ""))
        if path.endswith(f"/git/ref/heads/{cfg.branch}"):
            return {"object": {"sha": "a" * 40}}
        if path.endswith("/git/blobs"):
            sha = f"blob{len(self.blobs)}"
            self.blobs[sha] = base64.b64decode(body["content"])
            return {"sha": sha}
        if path.endswith("/git/trees"):
            self.tree = {item["path"]: self.blobs[item["sha"]] for item in body["tree"]}
            return {"sha": "t" * 40}
        if path.endswith("/git/commits"):
            self.commit = body
            return {"sha": "c0ffee" + "0" * 34}
        if method == "PATCH":
            return {"object": {"sha": "c0ffee" + "0" * 34}}
        raise AssertionError(f"llamada inesperada {method} {path}")


@pytest.fixture
def github(monkeypatch):
    """GitHub Pages configurado con un repo de prueba y la API de GitHub simulada."""
    monkeypatch.setenv("GITHUB_PAGES_TOKEN", "token-de-prueba")
    monkeypatch.setenv("GITHUB_PAGES_REPO", "hector/zukedevblog")
    fake = FakeGitHub()
    monkeypatch.setattr(github_pages, "_request", fake)
    return fake


def start_build(client, headers) -> dict:
    response = client.post(f"{API}/builds", json={"siteId": 1}, headers=headers)
    assert response.status_code == 202, response.json()
    return client.get(f"{API}/builds/{response.json()['buildId']}", headers=headers).json()


def test_database_starts_without_example_data(client):
    admin = login(client, ADMIN)
    assert client.get(f"{API}/builds", headers=admin).json() == []  # ninguna generación inventada
    assert data.list_views() == []  # ninguna visita inventada
    assert data.get_site() == {}  # el blog público está vacío hasta la primera generación


def test_build_publishes_to_github_pages(client, github):
    admin = login(client, ADMIN)
    create_post(client, admin, status="published")
    build = start_build(client, admin)
    assert build["status"] == "ready", build
    assert build["url"] == "https://hector.github.io/zukedevblog/"
    assert build["commitUrl"] == "https://github.com/hector/zukedevblog/commit/c0ffee" + "0" * 34
    assert all(s["status"] == "done" for s in build["steps"])
    assert build["postCount"] == 2
    # Un solo commit con todo el sitio
    assert {"index.html", "404.html", "assets/style.css", ".nojekyll", "posts/mi-viaje/index.html",
            "posts/bienvenido-a-zukedevblog/index.html"} <= set(github.tree)
    assert github.commit["message"] == f"Generación #{build['id']}: 2 posts"
    assert github.calls[-1][0] == "PATCH"
    index = github.tree["index.html"].decode()
    assert "Mi viaje" in index and 'href="posts/mi-viaje/index.html"' in index
    assert 'href="/zukedevblog/assets/style.css"' in github.tree["404.html"].decode()


def test_build_html_content(client, github):
    admin = login(client, ADMIN)
    create_post(client, admin, status="published", title="<script>alert(1)</script>")
    start_build(client, admin)
    page = github.tree["posts/script-alert-1-script/index.html"].decode()
    assert "<script>alert(1)" not in page and "&lt;script&gt;" in page  # el HTML se escapa
    assert '<h2 class="art-h2">El Cañón del Sumidero</h2>' in page
    assert "<ol class=\"art-list\"><li>Llevar suéter</li>" in page
    assert '<blockquote class="art-quote"><p>“Volveremos.”</p><cite>— Hector</cite>' in page
    assert 'href="../../assets/style.css"' in page


def test_build_copies_uploaded_images(client, github, tmp_path):
    admin = login(client, ADMIN)
    upload = client.post(f"{API}/images", files={"file": ("foto.png", PNG_BYTES, "image/png")}, headers=admin)
    url = upload.json()["url"]
    name = url.rsplit("/", 1)[1]
    create_post(client, admin, status="published", coverImage=url,
                blocks=[{"type": "image", "url": url, "caption": "Mi foto"}])
    build = start_build(client, admin)
    assert github.tree[f"img/{name}"] == PNG_BYTES
    page = github.tree["posts/mi-viaje/index.html"].decode()
    assert f'src="../../img/{name}"' in page and "127.0.0.1" not in page and "testserver" not in page
    assert f'src="img/{name}"' in github.tree["index.html"].decode()
    assert (generator.SITE_DIR / "img" / name).exists()  # también queda la copia local en site/
    assert build["status"] == "ready"


def test_build_without_github_config(client):
    admin = login(client, ADMIN)
    build = start_build(client, admin)
    assert build["status"] == "failed"
    assert "GITHUB_PAGES_TOKEN" in build["message"]
    assert [s["status"] for s in build["steps"]] == ["done", "done", "failed"]
    assert (generator.SITE_DIR / "index.html").exists()  # las páginas sí se generan
    assert build["url"] is None


def test_build_github_error_is_readable(client, github):
    github.fail_status = 401
    build = start_build(client, login(client, ADMIN))
    assert build["status"] == "failed"
    assert "token" in build["message"]
    assert "token-de-prueba" not in " ".join(build["log"])  # el token nunca aparece


def test_build_fails_without_published_posts(client, github):
    admin = login(client, ADMIN)
    client.delete(f"{API}/posts/1", headers=admin)  # el único publicado
    build = start_build(client, admin)
    assert build["status"] == "failed"
    assert "No hay posts publicados" in build["message"]
    assert [s["status"] for s in build["steps"]] == ["failed", "pending", "pending"]
    assert github.calls == []


def test_only_one_build_at_a_time(client, github):
    admin = login(client, ADMIN)
    data.insert_build({"status": "in_progress", "started_at": now(), "finished_at": None, "message": None,
                       "posts": [], "steps": None, "log": []})
    response = client.post(f"{API}/builds", json={"siteId": 1}, headers=admin)
    assert response.status_code == 409
    assert response.json()["error"] == "BUILD_IN_PROGRESS"


def test_interrupted_build_is_marked_failed(client):
    build = data.insert_build({"status": "in_progress", "started_at": now(), "finished_at": None, "message": None,
                               "posts": [], "steps": [{"name": "Leer posts publicados del CMS", "status": "running"}],
                               "log": []})
    generator.recover_interrupted()  # lo que pasa al encender la API
    out = client.get(f"{API}/builds/{build['id']}", headers=login(client, ADMIN)).json()
    assert out["status"] == "failed"
    assert "se apagó" in out["message"]


def test_site_info(client, github):
    site = client.get(f"{API}/sites/1", headers=login(client, ADMIN)).json()
    assert site == {"id": 1, "name": "ZukeDevBlog", "provider": "GitHub Pages", "repo": "hector/zukedevblog",
                    "branch": "main", "url": "https://hector.github.io/zukedevblog/", "configured": True}
    assert client.get(f"{API}/sites/3", headers=login(client, ADMIN)).status_code == 404


def test_site_info_not_configured(client):
    site = client.get(f"{API}/sites/1", headers=login(client, ADMIN)).json()
    assert site["configured"] is False


def test_pages_url_for_user_site():
    cfg = config.PagesConfig(token="x", repo="Hector/hector.github.io", branch="main")
    assert cfg.url == "https://hector.github.io/"


def test_build_unknown_site(client):
    response = client.post(f"{API}/builds", json={"siteId": 9}, headers=login(client, ADMIN))
    assert response.status_code == 404


def test_build_forbidden_for_reader(client):
    response = client.post(f"{API}/builds", json={"siteId": 1}, headers=login(client, READER))
    assert response.status_code == 403


# ---------- Blog público ----------

def test_public_posts_without_token(client, github):
    assert client.get(f"{API}/public/posts").json()["total"] == 0  # aún no hay generación
    start_build(client, login(client, ADMIN))
    response = client.get(f"{API}/public/posts")  # sin token
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["posts"][0]["slug"] == "bienvenido-a-zukedevblog"


def test_public_site_changes_only_after_build(client, github):
    admin = login(client, ADMIN)
    create_post(client, admin, status="published")
    assert client.get(f"{API}/public/posts/mi-viaje").status_code == 404  # aún no se genera

    start_build(client, admin)
    post = client.get(f"{API}/public/posts/mi-viaje").json()
    assert post["title"] == "Mi viaje"
    assert post["author"] == {"name": "Hector"}
    assert len(post["blocks"]) == 7


def test_public_post_not_found(client):
    response = client.get(f"{API}/public/posts/no-existe")
    assert response.status_code == 404
    assert response.json()["error"] == "NOT_FOUND"


# ---------- Métricas ----------

def test_metrics_overview(client, github):
    admin = login(client, ADMIN)
    start_build(client, admin)
    client.post(f"{API}/public/posts/bienvenido-a-zukedevblog/views")
    m = client.get(f"{API}/metrics", headers=admin).json()
    assert m["posts"] == {"total": 1, "published": 1, "drafts": 0}
    assert m["views"]["periodDays"] == 14
    assert len(m["views"]["byDay"]) == 14
    assert m["views"]["total"] == len(data.list_views()) == 1
    assert m["topPosts"][0]["slug"] == "bienvenido-a-zukedevblog"
    assert m["content"]["byType"]["paragraph"] == 1
    assert m["content"]["words"] > 0
    assert m["builds"]["ready"] == 1


def test_metrics_empty_at_start(client):
    m = client.get(f"{API}/metrics", headers=login(client, ADMIN)).json()
    assert m["views"]["total"] == 0
    assert m["topPosts"] == []
    assert m["builds"]["ready"] == 0


def test_purge_removes_old_example_data_once(client):
    """Una base creada por la versión anterior tenía la generación #1 y 91 visitas inventadas."""
    from datetime import datetime, timezone
    with data.connect() as conn:
        conn.execute("DELETE FROM settings WHERE key = 'example_data_purged'")
    data.insert_build({"status": "ready", "started_at": now(), "finished_at": now(), "message": None, "posts": [],
                       "steps": [], "log": [data.OLD_EXAMPLE_BUILD_LOG]})
    for i in range(data.OLD_EXAMPLE_VIEWS):
        data.add_view(data.WELCOME_SLUG, datetime(2026, 10, 1, 12, i % 60, 0, tzinfo=timezone.utc))
    data.add_view(data.WELCOME_SLUG, datetime(2026, 10, 2, 12, 0, 7, tzinfo=timezone.utc))  # una visita real
    real_build = data.insert_build({"status": "failed", "started_at": now(), "finished_at": now(), "message": "x",
                                    "posts": [], "steps": [], "log": ["una generación real"]})

    data.purge_example_data()
    assert [b["id"] for b in data.list_builds()] == [real_build["id"]]
    assert len(data.list_views()) == 1  # solo la real

    data.add_view(data.WELCOME_SLUG, now())
    data.purge_example_data()  # no vuelve a borrar nada
    assert len(data.list_views()) == 2


def test_purge_keeps_real_data_when_no_example_build(client):
    with data.connect() as conn:
        conn.execute("DELETE FROM settings WHERE key = 'example_data_purged'")
    for _ in range(3):
        data.add_view(data.WELCOME_SLUG, now())
    data.purge_example_data()
    assert len(data.list_views()) == 3


def test_metrics_days_param(client):
    admin = login(client, ADMIN)
    assert len(client.get(f"{API}/metrics?days=30", headers=admin).json()["views"]["byDay"]) == 30
    assert client.get(f"{API}/metrics?days=3", headers=admin).status_code == 400


def test_register_view_counts(client, github):
    admin = login(client, ADMIN)
    start_build(client, admin)  # las visitas solo se cuentan en posts que ya están en el sitio generado
    before = client.get(f"{API}/metrics", headers=admin).json()["views"]
    response = client.post(f"{API}/public/posts/bienvenido-a-zukedevblog/views")
    assert response.status_code == 204
    after = client.get(f"{API}/metrics", headers=admin).json()["views"]
    assert after["total"] == before["total"] + 1
    assert after["byDay"][-1]["views"] == before["byDay"][-1]["views"] + 1


def test_register_view_unknown_post(client):
    assert client.post(f"{API}/public/posts/no-existe/views").status_code == 404


def test_metrics_forbidden_for_reader(client):
    assert client.get(f"{API}/metrics", headers=login(client, READER)).status_code == 403
    assert client.get(f"{API}/metrics").status_code == 401


def test_metrics_local_timezone(client):
    """Una visita a las 00:30 UTC es del día anterior en Guatemala (UTC-6)."""
    admin = login(client, ADMIN)
    current = now()
    visit = current.replace(hour=0, minute=30, second=0)
    data.clear_views()
    data.add_view("bienvenido-a-zukedevblog", visit)
    utc = client.get(f"{API}/metrics", headers=admin).json()["views"]["byDay"]
    gt = client.get(f"{API}/metrics?tzOffset=-360", headers=admin).json()["views"]["byDay"]
    assert utc[-1] == {"date": visit.date().isoformat(), "views": 1}
    local_visit_day = (visit - timedelta(hours=6)).date().isoformat()  # el día anterior
    assert [d["views"] for d in gt if d["date"] == local_visit_day] == [1]
    assert sum(d["views"] for d in gt) == 1


# ---------- Plantillas ----------

TEMPLATE = {
    "name": "Mi plantilla",
    "description": "Para posts de prueba",
    "blocks": [
        {"type": "heading", "text": "Introducción"},
        {"type": "paragraph", "text": "", "hint": "Escribe aquí"},
        {"type": "image", "url": "", "hint": "Una foto"},
        {"type": "list", "items": [""]},
    ],
}


def test_built_in_templates(client):
    templates = client.get(f"{API}/templates", headers=login(client, ADMIN)).json()
    assert [t["name"] for t in templates] == ["Diario de viaje", "Tutorial", "Reseña", "Notas rápidas"]
    assert all(t["builtIn"] for t in templates)
    assert templates[0]["blockTypes"][:2] == ["paragraph", "image"]


def test_get_template_with_hints(client):
    t = client.get(f"{API}/templates/1", headers=login(client, ADMIN)).json()
    assert t["blocks"][0] == {"type": "paragraph", "text": "", "hint": "Cuenta a dónde fuiste y cómo empezó el viaje"}


def test_create_template_allows_empty_fields(client):
    admin = login(client, ADMIN)
    response = client.post(f"{API}/templates", json=TEMPLATE, headers=admin)
    assert response.status_code == 201
    body = response.json()
    assert body["builtIn"] is False
    assert body["blocks"][2]["url"] == "" and body["blocks"][2]["hint"] == "Una foto"
    listed = client.get(f"{API}/templates", headers=admin).json()
    assert listed[-1]["name"] == "Mi plantilla"


def test_template_validation(client):
    admin = login(client, ADMIN)
    bad = client.post(f"{API}/templates", json={**TEMPLATE, "name": "", "blocks": [{"type": "video"}]}, headers=admin)
    assert bad.status_code == 400
    assert "name" in bad.json()["fields"]
    assert client.post(f"{API}/templates", json={**TEMPLATE, "blocks": []}, headers=admin).status_code == 400


def test_post_blocks_stay_strict(client):
    """Una plantilla puede tener textos vacíos, pero un post no."""
    response = client.post(f"{API}/posts", json={**NEW_POST, "blocks": TEMPLATE["blocks"]}, headers=login(client, ADMIN))
    assert response.status_code == 400


def test_update_and_delete_custom_template(client):
    admin = login(client, ADMIN)
    created = client.post(f"{API}/templates", json=TEMPLATE, headers=admin).json()
    updated = client.put(f"{API}/templates/{created['id']}", json={**TEMPLATE, "name": "Renombrada"}, headers=admin)
    assert updated.status_code == 200 and updated.json()["name"] == "Renombrada"
    assert client.delete(f"{API}/templates/{created['id']}", headers=admin).status_code == 204
    assert client.get(f"{API}/templates/{created['id']}", headers=admin).status_code == 404


def test_built_in_templates_are_protected(client):
    admin = login(client, ADMIN)
    assert client.put(f"{API}/templates/1", json=TEMPLATE, headers=admin).status_code == 403
    assert client.delete(f"{API}/templates/1", headers=admin).status_code == 403


def test_templates_forbidden_for_reader(client):
    reader = login(client, READER)
    assert client.get(f"{API}/templates", headers=reader).status_code == 403
    assert client.post(f"{API}/templates", json=TEMPLATE, headers=reader).status_code == 403


# ---------- Base de datos (SQLite) ----------

def test_data_survives_restart(client):
    """Lo guardado sigue ahí al volver a encender la API (init no borra ni duplica nada)."""
    admin = login(client, ADMIN)
    post = create_post(client, admin)
    template = client.post(f"{API}/templates", json={"name": "Persistente", "blocks": [{"type": "divider"}]},
                           headers=admin).json()
    data.init()  # lo mismo que pasa al reiniciar el servidor
    assert client.get(f"{API}/posts/{post['id']}", headers=admin).json()["title"] == "Mi viaje"
    assert client.get(f"{API}/templates/{template['id']}", headers=admin).status_code == 200
    assert len(client.get(f"{API}/templates", headers=admin).json()) == 5  # 4 incluidas + 1, sin duplicar
    assert client.get(f"{API}/posts", headers=admin).status_code == 200  # el token también se conserva


def test_database_file_is_temporary():
    """Las pruebas nunca usan la base real del proyecto."""
    assert data.DB_PATH.name == "test.db"
    assert data.DB_PATH.exists()


# ---------- JWT y bcrypt ----------

def test_login_returns_signed_jwt(client):
    token = client.post(f"{API}/auth/login", json=ADMIN).json()["token"]
    claims = jwt.decode(token, "clave-solo-para-pruebas-0123456789abcdef", algorithms=["HS256"], issuer="zukedevblog")
    assert claims["sub"] == "1" and claims["role"] == "admin" and claims["name"] == "Hector"
    assert claims["exp"] - claims["iat"] == 3600


def test_tampered_token_is_rejected(client):
    token = client.post(f"{API}/auth/login", json=READER).json()["token"]
    header, payload, signature = token.split(".")
    # El lector intenta hacerse pasar por el admin cambiando el sub sin poder firmarlo
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["sub"] = "1"
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    response = client.get(f"{API}/posts", headers={"Authorization": f"Bearer {header}.{forged}.{signature}"})
    assert response.status_code == 401
    assert response.json()["error"] == "UNAUTHORIZED"


def test_token_signed_with_other_secret(client):
    token = jwt.encode({"sub": "1", "iss": "zukedevblog", "iat": now(), "exp": now() + timedelta(hours=1)},
                       "otra-clave-que-no-es-la-de-la-api-0123456789", algorithm="HS256")
    assert client.get(f"{API}/posts", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_unsigned_token_is_rejected(client):
    token = jwt.encode({"sub": "1", "iss": "zukedevblog", "iat": now(), "exp": now() + timedelta(hours=1)},
                       None, algorithm="none")
    assert client.get(f"{API}/posts", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_passwords_are_bcrypt(client):
    stored = data.get_user(1).password_hash
    assert stored.startswith("$2b$") and "admin123" not in stored
    assert data.get_user(2).password_hash != stored


def test_old_sha256_password_is_upgraded(client):
    data.update_password_hash(1, hashlib.sha256(b"admin123").hexdigest())  # como en la versión anterior
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 200
    assert data.get_user(1).password_hash.startswith("$2b$")
    assert client.post(f"{API}/auth/login", json=ADMIN).status_code == 200


def test_very_long_password_is_just_wrong(client):
    response = client.post(f"{API}/auth/login", json={"email": "hector@mail.com", "password": "x" * 200})
    assert response.status_code == 401


def test_secret_is_created_when_missing(client, monkeypatch):
    monkeypatch.delenv("JWT_SECRET")
    first = security.jwt_secret()
    assert len(first) > 40 and security.jwt_secret() == first  # se guarda y se reutiliza
    headers = login(client, ADMIN)
    assert client.get(f"{API}/posts", headers=headers).status_code == 200


def test_health_checks_database(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
