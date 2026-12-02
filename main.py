from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import config
import data
import generator
from errors import register_error_handlers
from routes import auth, blocks, builds, images, landing, metrics, posts, public, sites, templates
from landing_builder import TEMPLATE_DIR
from utils import BASE_DIR, IMAGES_DIR, STATIC_DIR

API_PREFIX = "/api/v1"

IMAGES_DIR.mkdir(parents=True, exist_ok=True)
config.load_env_file()  # GITHUB_PAGES_TOKEN y GITHUB_PAGES_REPO para publicar en GitHub Pages
data.init()  # crea zukedev.db con los datos de ejemplo si todavía no existe
generator.recover_interrupted()

app = FastAPI(
    title="ZukeDevBlog - API del CMS",
    version="2.0.0",
    description=(
        "API de ZukeDevBlog: CMS (autenticación, imágenes, posts con editor por bloques, plantillas y métricas), contenido de la landing, generador de sitios (blog y landing) que publica en GitHub Pages, y vista previa del blog. "
        "Solo el administrador escribe; el lector solo ve los posts publicados. Los datos se guardan en SQLite (zukedev.db).\n\n"
        "**Usuarios:** `hector@mail.com` / `admin123` (admin) · `lector@mail.com` / `lector123` (reader)."
    ),
)

register_error_handlers(app)

# Permite que el front (ZukeDevBlog-Front, Vite en el puerto 5173) llame a la API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(images.router, prefix=API_PREFIX)
app.include_router(posts.router, prefix=API_PREFIX)
app.include_router(blocks.router, prefix=API_PREFIX)
app.include_router(templates.router, prefix=API_PREFIX)
app.include_router(builds.router, prefix=API_PREFIX)
app.include_router(landing.router, prefix=API_PREFIX)
app.include_router(sites.router, prefix=API_PREFIX)
app.include_router(public.router, prefix=API_PREFIX)
app.include_router(metrics.router, prefix=API_PREFIX)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
# Imágenes e iconos que trae la plantilla de la landing (para mostrarlos en el editor)
app.mount("/landing-assets", StaticFiles(directory=TEMPLATE_DIR / "assets"), name="landing-assets")
# Vista previa de la landing: la última copia generada (carpeta site_landing/)
app.mount("/landing-preview", StaticFiles(directory=BASE_DIR / "site_landing", html=True, check_dir=False),
          name="landing-preview")


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"message": "API del CMS de ZukeDevBlog funcionando", "docs": "/docs"}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", reload=True)
