"""Lo que vale para todas las pruebas."""
import copy
import json
from pathlib import Path

import pytest

from app import db, herramientas

# El aviso del SENAMHI y el pronóstico de lluvia cambian cada día y no están en git (cada PC los baja sola,
# app/actualizar.py). Las pruebas usan siempre estas dos copias guardadas el 6 dic 2026, así dan lo mismo
# en cualquier PC y cualquier día. Ojo: pasado un día cuentan como "desactualizados"; la prueba que
# necesite datos frescos tiene que ponerlos ella (como hace "datos" en test_herramientas.py).
DATOS_DEL_DIA = {nombre: json.loads((Path(__file__).parent / "datos" / archivo).read_text(encoding="utf-8"))
                 for nombre, archivo in {"senamhi/aviso_hoy.json": "aviso_hoy.json",
                                         "pronostico.json": "pronostico.json"}.items()}


@pytest.fixture(autouse=True)
def base_de_prueba(tmp_path, monkeypatch):
    """Ninguna prueba toca la base de verdad (vigia.db): cada una usa un archivo temporal vacío."""
    monkeypatch.setattr(db, "RUTA", tmp_path / "prueba.db")


@pytest.fixture(autouse=True)
def datos_del_dia_fijos(monkeypatch):
    """Ninguna prueba lee el aviso ni el pronóstico de verdad de esta PC: usan las copias de pruebas/datos/."""
    de_verdad = herramientas._leer
    monkeypatch.setattr(herramientas, "_leer", lambda nombre: copy.deepcopy(DATOS_DEL_DIA[nombre])
                        if nombre in DATOS_DEL_DIA else de_verdad(nombre))
