"""Documentos legales de la app de pasajeros.

Se sirven desde el backend y no desde el sitio web: son específicos de la APP
(distintos de los términos generales de la compañía y de los del conductor) y
así pueden corregirse sin publicar una versión nueva de la aplicación.

Son públicos a propósito: el usuario debe poder leerlos ANTES de registrarse,
cuando todavía no tiene sesión.
"""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

router = APIRouter(tags=["legal"])

_LEGAL_DIR = Path(__file__).resolve().parent.parent / "legal"

# El nombre público no expone el del archivo en disco.
_DOCUMENTS = {
    "terms": ("terminos-y-condiciones.pdf", "Terminos_y_Condiciones_APP_ESIVANS.pdf"),
    "privacy": ("politica-de-privacidad.pdf", "Politica_de_Privacidad_APP_ESIVANS.pdf"),
}


def _serve(key: str) -> FileResponse:
    filename, download_name = _DOCUMENTS[key]
    path = _LEGAL_DIR / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Documento no disponible.")
    return FileResponse(
        path,
        media_type="application/pdf",
        # inline: el visor del dispositivo lo abre en pantalla en vez de
        # descargarlo, que es lo que espera quien viene del enlace del login.
        headers={"Content-Disposition": f'inline; filename="{download_name}"'},
    )


@router.get("/legal/terms/")
async def terms_and_conditions() -> FileResponse:
    return _serve("terms")


@router.get("/legal/privacy/")
async def privacy_policy() -> FileResponse:
    return _serve("privacy")
