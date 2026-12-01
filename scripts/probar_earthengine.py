"""Prueba de Earth Engine: elevación SRTM en el centro de Chosica.

La primera vez abre el navegador para autorizar tu cuenta de Google.
Correr: uv run python scripts/probar_earthengine.py
"""
import os
from pathlib import Path

import ee
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
proyecto = os.getenv("EE_PROJECT")
if not proyecto or proyecto.startswith("id-de"):
    raise SystemExit("Falta EE_PROJECT en .env (el ID del proyecto de Google Cloud)")

ee.Authenticate()          # solo pide login la primera vez
ee.Initialize(project=proyecto)

chosica = ee.Geometry.Point([-76.6969, -11.9370])
altura = ee.Image("USGS/SRTMGL1_003").sample(chosica, 30).first().get("elevation").getInfo()
print(f"Earth Engine OK. Elevación en Chosica: {altura} m s. n. m.")
