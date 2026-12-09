"""Inicio de sesión en Earth Engine, pensado para que el mismo script sirva en las PCs y en el servidor.

    from ee_sesion import iniciar
    iniciar()

- En las PCs no cambia nada: sin la variable EE_SERVICE_ACCOUNT_JSON se usa la sesión que quedó guardada
  con "earthengine authenticate" (lo de siempre) y el proyecto de EE_PROJECT.
- En el servidor publicado no hay nadie que inicie sesión en un navegador. Ahí se entra con una CUENTA DE
  SERVICIO: un usuario "robot" del proyecto de Google Cloud. Su clave es un archivo JSON; el contenido
  completo de ese archivo se pega en la variable EE_SERVICE_ACCOUNT_JSON, en el panel del hosting.
  También se acepta en base64, por si el panel no deja pegar un texto de varias líneas.

La clave se usa solo en memoria: no se escribe en disco ni aparece en los mensajes de error.
Cómo crear la cuenta de servicio, paso a paso: docs/despliegue.md.
"""
import base64
import binascii
import json
import os

import ee
from google.auth.exceptions import GoogleAuthError

VARIABLE = "EE_SERVICE_ACCOUNT_JSON"


def _clave_del_entorno():
    """Devuelve (texto JSON de la clave, sus datos) o (None, None) si la variable no está puesta."""
    texto = (os.getenv(VARIABLE) or "").strip().strip("'")
    if not texto or texto.startswith("pega_"):
        return None, None
    if not texto.startswith("{"):          # no parece JSON: se prueba como base64
        try:
            texto = base64.b64decode(texto, validate=True).decode("utf-8").strip()
        except (binascii.Error, UnicodeDecodeError):
            pass                           # tampoco es base64: abajo sale el mensaje de error
    try:
        datos = json.loads(texto)
        datos["client_email"], datos["private_key"]     # los dos campos que hacen falta
    except (ValueError, KeyError, TypeError):
        raise SystemExit(f"{VARIABLE} no trae la clave completa de la cuenta de servicio: pega TODO el contenido "
                         "del archivo .json (de la primera llave a la última). Ver docs/despliegue.md")
    return texto, datos


def iniciar(proyecto: str = None) -> str:
    """Inicia Earth Engine. Devuelve con qué entró: "sesión local" o "cuenta de servicio"."""
    proyecto = proyecto or os.getenv("EE_PROJECT")
    texto, datos = _clave_del_entorno()
    if texto is None:
        ee.Initialize(project=proyecto)    # igual que siempre en las PCs
        return "sesión local"
    try:
        credenciales = ee.ServiceAccountCredentials(datos["client_email"], key_data=texto)
        ee.Initialize(credenciales, project=proyecto or datos.get("project_id"))
    except ValueError:
        # No se muestra el detalle del error: podría traer un trozo de la clave
        raise SystemExit(f"Earth Engine: la clave privada de {VARIABLE} no se pudo leer. Crea una clave nueva "
                         "(docs/despliegue.md) y pégala completa")
    except (ee.EEException, GoogleAuthError) as e:
        # Lo que responde Google (cuenta borrada, clave revocada, falta un rol...) no trae la clave
        raise SystemExit(f"Earth Engine no aceptó la cuenta de servicio de {VARIABLE}: {str(e)[:120]}")
    return "cuenta de servicio"
