"""Configuración de pytest: se carga antes que las pruebas."""

import os
import tempfile
from pathlib import Path

# Las pruebas usan su propia base temporal, nunca zukedev.db
os.environ["ZUKEDEV_DB"] = str(Path(tempfile.mkdtemp(prefix="zukedev-test-")) / "test.db")

# Vacías a propósito: así el .env real (con tu token) no se usa y las pruebas nunca suben nada a GitHub
os.environ["GITHUB_PAGES_TOKEN"] = ""
os.environ["GITHUB_PAGES_REPO"] = ""
os.environ["GITHUB_LANDING_REPO"] = ""

# bcrypt más rápido y clave JWT fija solo para las pruebas
# Vacío a propósito: así el ADMIN_EMAIL de tu .env real no cambia el correo con el que prueban las pruebas
os.environ["ADMIN_EMAIL"] = ""

os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["JWT_SECRET"] = "clave-solo-para-pruebas-0123456789abcdef"
