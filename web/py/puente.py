"""Puente entre la página y el motor de SignForge. Corre dentro de Pyodide (en un Web Worker).

Todo lo que entra y sale es texto JSON o bytes, para pasarlo fácil a JavaScript.
El motor (core/) se usa sin cambios: escribe sus archivos en el disco en memoria de Pyodide
y de ahí se leen los bytes para que el navegador los descargue.

El proyecto completo vive acá (`_estado["spec"]`): la página solo ve y cambia los campos de `CAMPOS`.
Lo que la página todavía no edita (capas agregadas, grupos, puentes a mano, diámetros por agujero)
se conserva tal cual al abrir y guardar un .sfg.
"""

from dataclasses import replace
import json
from pathlib import Path
import time

import compat_web  # noqa: F401  (antes que el motor)
from core.autocorrect import autocorrect
from core.dxf import export_dxf
from core.figuras import FRAME_FAMILIES
from core.pipeline import generate
from core.png import export_png
from core.storage import load_project, save_project
from core.svg import export_svg
from core.templates import TEMPLATES
from core.typography import FONTS


TMP = Path("/tmp/signweb")
TMP.mkdir(parents=True, exist_ok=True)

COMPONENTES = ("text", "subtitle", "ornament")
# Campos que edita la página: clave → (tipo, se permite vacío = automático o «igual a la principal»).
CAMPOS = {
    "text": (str, False), "subtitle": (str, False), "font": (str, False), "subtitle_font": (str, True),
    "frame": (str, True), "width": (float, False), "height": (float, False), "thickness": (float, False),
    "mode": (str, False), "border": (bool, False), "template_ornament": (bool, False),
    "mounting_holes": (bool, False), "mounting_count": (int, False), "hole_diameter_mm": (float, True),
    "cap_height_mm": (float, True), "tracking_percent": (float, False), "shaping": (bool, False),
    "automatic_bridges": (bool, False), "bridge_mode": (str, False), "bridge_width_mm": (float, True),
    **{f"{k}_{c}": (float, False) for k in COMPONENTES for c in ("scale_pct", "rotation")},
}
# Rangos de los campos numéricos: (mínimo, máximo, paso), los mismos de la versión de escritorio.
RANGOS = {
    "width": (10, 1600, 1), "height": (10, 1000, 1), "thickness": (.2, 20, .1), "cap_height_mm": (1, 150, .5),
    "hole_diameter_mm": (.5, 50, .5), "mounting_count": (1, 24, 1), "bridge_width_mm": (.5, 30, .25),
    "tracking_percent": (0, 100, 1),
    **{f"{k}_scale_pct": (5, 200, 1) for k in COMPONENTES},
    **{f"{k}_rotation": (-180, 180, 1) for k in COMPONENTES},
    **{f"{k}_d{eje}": (-100, 100, .5) for k in COMPONENTES for eje in "xy"},
}
_estado = {"spec": TEMPLATES["rectangular"].default, "result": None}


def catalogo() -> str:
    """Modelos, marcos, fuentes y rangos para armar la página."""
    return json.dumps({
        "plantillas": [{"clave": clave, "nombre": t.name, "categoria": t.category, "marco": t.frame}
                       for clave, t in TEMPLATES.items()],
        "marcos": [{"familia": familia, "marcos": [{"nombre": n, "clave": k} for n, k in marcos.items()]}
                   for familia, marcos in FRAME_FAMILIES.items()],
        "fuentes": [{"nombre": nombre, "archivo": archivo} for nombre, archivo in FONTS.items()],
        "rangos": RANGOS,
    }, ensure_ascii=False)


def _datos() -> dict:
    spec = _estado["spec"]
    plantilla = TEMPLATES[spec.template]
    datos = {clave: getattr(spec, clave) for clave in CAMPOS}
    for k in COMPONENTES:
        dx, dy = getattr(spec, f"{k}_offset")
        datos[f"{k}_dx"], datos[f"{k}_dy"] = round(dx * 100, 6), round(dy * 100, 6)
    datos.update(template=spec.template, plantilla_nombre=plantilla.name, marco_plantilla=plantilla.frame,
                 tiene_adorno=plantilla.ornament is not None,
                 capas_extra=len(spec.layers) + (spec.logo is not None))
    return datos


def estado() -> str:
    return json.dumps(_datos(), ensure_ascii=False)


def abrir_sfg(texto: str) -> str:
    ruta = TMP / "proyecto.sfg"
    ruta.write_text(texto, encoding="utf-8")
    _estado["spec"] = load_project(ruta)
    _estado["result"] = None
    return estado()


def nueva_plantilla(clave: str) -> str:
    plantilla = TEMPLATES.get(clave)
    if plantilla is None:
        raise ValueError("El modelo no está disponible.")
    _estado["spec"] = plantilla.default
    _estado["result"] = None
    return estado()


def _valor(clave, valor):
    tipo, vacio = CAMPOS[clave]
    if valor is None or valor == "":
        if vacio:
            return None
        if tipo is str and clave in ("text", "subtitle"):
            return ""
        raise ValueError("Completá todos los campos obligatorios.")
    if tipo is bool:
        return bool(valor)
    if tipo is int:
        if float(valor) != int(float(valor)):
            raise ValueError("La cantidad de agujeros tiene que ser un número entero.")
        return int(float(valor))
    return tipo(valor)


def cambiar(cambios_json: str) -> str:
    """Aplica los campos que mandó la página. Los desplazamientos llegan en % (como en el escritorio)."""
    cambios = json.loads(cambios_json)
    spec = _estado["spec"]
    valores = {clave: _valor(clave, valor) for clave, valor in cambios.items() if clave in CAMPOS}
    for k in COMPONENTES:
        if f"{k}_dx" in cambios or f"{k}_dy" in cambios:
            dx, dy = getattr(spec, f"{k}_offset")
            dx = float(cambios.get(f"{k}_dx", dx * 100)) / 100
            dy = float(cambios.get(f"{k}_dy", dy * 100)) / 100
            valores[f"{k}_offset"] = (dx, dy)
    cantidad = valores.get("mounting_count", spec.mounting_count)
    if len(spec.mounting_diameters) > cantidad:
        valores["mounting_diameters"] = spec.mounting_diameters[:cantidad]
    _estado["spec"] = replace(spec, **valores)
    _estado["result"] = None
    return estado()


def guardar_sfg() -> bytes:
    ruta = TMP / "guardado.sfg"
    save_project(ruta, _estado["spec"])
    return ruta.read_bytes()


def _trazo(geometria, x0, y1) -> str:
    """Contornos de un polígono o multipolígono como trazo SVG (y hacia abajo)."""
    partes = []
    for poligono in getattr(geometria, "geoms", [geometria]):
        if poligono.geom_type != "Polygon" or poligono.is_empty:
            continue
        for anillo in (poligono.exterior, *poligono.interiors):
            puntos = " L ".join(f"{x - x0:.3f},{y1 - y:.3f}" for x, y in list(anillo.coords)[:-1])
            partes.append(f"M {puntos} Z")
    return " ".join(partes)


def _vista_svg(result) -> str:
    """Vista previa: la chapa, los puentes y las zonas con avisos, sin depender de que se pueda exportar."""
    x0, y0, x1, y1 = result.bbox
    ancho, alto = x1 - x0, y1 - y0
    marca = max(ancho, alto) * .004
    capas = [f'<path d="{_trazo(result.material, x0, y1)}" fill-rule="evenodd" class="chapa"/>']
    if result.bridges:
        capas.append('<g class="puentes">' + "".join(
            f'<path d="{_trazo(b, x0, y1)}"/>' for b in result.bridges) + "</g>")
    marcas = []
    for i, issue in enumerate(result.issues):
        g = issue.geometry
        if g is None or g.is_empty:
            continue
        if g.geom_type not in ("Polygon", "MultiPolygon"):
            g = g.buffer(marca)
        marcas.append(f'<path data-aviso="{i}" d="{_trazo(g, x0, y1)}"/>')
    if marcas:
        capas.append('<g class="avisos">' + "".join(marcas) + "</g>")
    # Elementos que se pueden arrastrar con el mouse: su dibujo y su recuadro (para elegirlos y moverlos).
    marcos = dict(result.layout_frames)
    elementos = []
    for clave, forma in result.layout_artwork:
        if clave not in COMPONENTES or clave in result.hidden_layers or clave not in marcos:
            continue
        esquinas = " ".join(f"{x - x0:.3f},{y1 - y:.3f}" for x, y in marcos[clave])
        elementos.append(f'<g data-elemento="{clave}"><path d="{_trazo(forma, x0, y1)}"/>'
                         f'<polygon points="{esquinas}"/></g>')
    if elementos:
        capas.append('<g class="elementos">' + "".join(elementos) + "</g>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho:.3f} {alto:.3f}" '
            f'preserveAspectRatio="xMidYMid meet">{"".join(capas)}</svg>')


def _respuesta(result, ms) -> dict:
    x0, y0, x1, y1 = result.bbox
    spec = _estado["spec"]
    return {
        "ms": round(ms, 1),
        "ancho": round(x1 - x0, 3), "alto": round(y1 - y0, 3),
        "contornos": len(result.cut_paths), "puentes": len(result.bridges),
        # Mayúscula base (sin la escala del texto), como el valor automático del escritorio.
        "mayuscula": round(result.cap_height_mm / (spec.text_scale_pct / 100), 2) if result.cap_height_mm else None,
        "mayuscula_real": round(result.cap_height_mm, 2) if result.cap_height_mm else None,
        "alto_texto": round(result.text_height_mm, 2) if result.text_height_mm else None,
        "ancho_puente": round(result.bridge_width_mm, 2),
        "diametro_agujero": round(result.hole_diameter_mm, 2) if result.hole_diameter_mm else None,
        "avisos": [{"codigo": issue.code, "texto": issue.message} for issue in result.issues],
        "bloqueo": result.export_blocker,
        "bloqueo_png": result.png_export_blocker,
        "svg": _vista_svg(result),
    }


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
    return json.dumps(_respuesta(result, (time.perf_counter() - inicio) * 1000), ensure_ascii=False)


def corregir(permitir_medidas: bool = False) -> str:
    """Corrección automática del escritorio: prueba puentes, agujeros, espaciado y, si se permite, el tamaño."""
    inicio = time.perf_counter()
    spec, result, cambios = autocorrect(_estado["spec"], allow_resize=bool(permitir_medidas))
    _estado["spec"], _estado["result"] = spec, result
    salida = _respuesta(result, (time.perf_counter() - inicio) * 1000)
    salida["cambios"] = list(cambios)
    salida["estado"] = _datos()
    return json.dumps(salida, ensure_ascii=False)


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
