"""Puente entre la página y el motor de SignForge. Corre dentro de Pyodide (en un Web Worker).

Todo lo que entra y sale es texto JSON o bytes, para pasarlo fácil a JavaScript.
El motor (core/) se usa sin cambios: escribe sus archivos en el disco en memoria de Pyodide
y de ahí se leen los bytes para que el navegador los descargue.
"""

from dataclasses import replace
import json
from pathlib import Path
import time

import compat_web  # noqa: F401  (antes que el motor)
from core.dxf import export_dxf
from core.pipeline import generate
from core.png import export_png
from core.spec import SignSpec
from core.storage import load_project, save_project
from core.svg import export_svg
from core.templates import TEMPLATES
from core.typography import FONTS


TMP = Path("/tmp/signweb")
TMP.mkdir(parents=True, exist_ok=True)
EDITABLES = {"text": str, "subtitle": str, "width": float, "height": float, "font": str}
_estado = {"spec": SignSpec(), "result": None}


def catalogo() -> str:
    """Plantillas y fuentes para los desplegables."""
    return json.dumps({
        "plantillas": [{"clave": clave, "nombre": t.name} for clave, t in TEMPLATES.items()],
        "fuentes": sorted(FONTS),
    }, ensure_ascii=False)


def _datos_spec() -> dict:
    spec = _estado["spec"]
    return {"template": spec.template, "text": spec.text, "subtitle": spec.subtitle,
            "width": spec.width, "height": spec.height, "font": spec.font}


def abrir_sfg(texto: str) -> str:
    ruta = TMP / "proyecto.sfg"
    ruta.write_text(texto, encoding="utf-8")
    _estado["spec"] = load_project(ruta)
    _estado["result"] = None
    return json.dumps(_datos_spec(), ensure_ascii=False)


def nueva_plantilla(clave: str) -> str:
    plantilla = TEMPLATES.get(clave)
    if plantilla is None:
        raise ValueError("La plantilla no está disponible.")
    _estado["spec"] = plantilla.default
    _estado["result"] = None
    return json.dumps(_datos_spec(), ensure_ascii=False)


def cambiar(cambios_json: str) -> str:
    cambios = json.loads(cambios_json)
    valores = {}
    for clave, valor in cambios.items():
        if clave not in EDITABLES:
            raise ValueError(f"No se puede cambiar «{clave}» desde esta página.")
        valores[clave] = EDITABLES[clave](valor)
    _estado["spec"] = replace(_estado["spec"], **valores)
    _estado["result"] = None
    return json.dumps(_datos_spec(), ensure_ascii=False)


def guardar_sfg() -> bytes:
    ruta = TMP / "guardado.sfg"
    save_project(ruta, _estado["spec"])
    return ruta.read_bytes()


def _vista_svg(result) -> str:
    """Vista previa: la chapa rellena (regla par / impar), sin depender de que se pueda exportar."""
    x0, y0, x1, y1 = result.bbox
    trazos = []
    for cut in result.cut_paths:
        puntos = " L ".join(f"{x - x0:.3f},{y1 - y:.3f}" for x, y in list(cut.ring.coords)[:-1])
        trazos.append(f"M {puntos} Z")
    ancho, alto = x1 - x0, y1 - y0
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho:.3f} {alto:.3f}">'
            f'<path d="{" ".join(trazos)}" fill-rule="evenodd" class="chapa"/></svg>')


def generar() -> str:
    """Genera el cartel. Si hace falta OpenCV (logos PNG), avisa para que la página lo cargue."""
    inicio = time.perf_counter()
    try:
        result = generate(_estado["spec"])
    except ModuleNotFoundError as error:
        if error.name == "cv2":
            return json.dumps({"necesita": "opencv-python"})
        raise
    _estado["result"] = result
    ms = (time.perf_counter() - inicio) * 1000
    x0, y0, x1, y1 = result.bbox
    return json.dumps({
        "ms": round(ms, 1),
        "ancho": round(x1 - x0, 3), "alto": round(y1 - y0, 3),
        "contornos": len(result.cut_paths), "puentes": len(result.bridges),
        "avisos": [issue.message for issue in result.issues],
        "bloqueo": result.export_blocker,
        "svg": _vista_svg(result),
    }, ensure_ascii=False)


def exportar(formato: str, ancho_png: int = 2000) -> bytes:
    """Devuelve el archivo listo para descargar. formato: dxf-r12, dxf-r2010, svg o png."""
    result = _estado["result"]
    if result is None:
        raise ValueError("Primero generá el cartel.")
    if formato in ("dxf-r12", "dxf-r2010"):
        ruta = TMP / "cartel.dxf"
        export_dxf(ruta, result, version="R12" if formato == "dxf-r12" else "R2010")
    elif formato == "svg":
        ruta = TMP / "cartel.svg"
        export_svg(ruta, result)
    elif formato == "png":
        ruta = TMP / "cartel.png"
        export_png(ruta, result, int(ancho_png))
    else:
        raise ValueError("Formato desconocido.")
    return ruta.read_bytes()
