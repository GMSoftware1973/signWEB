"""Puente entre la página y el motor de SignForge. Corre dentro de Pyodide (en un Web Worker).

Todo lo que entra y sale es texto JSON o bytes, para pasarlo fácil a JavaScript.
El motor (core/) se usa sin cambios: escribe sus archivos en el disco en memoria de Pyodide
y de ahí se leen los bytes para que el navegador los descargue.

El proyecto completo vive acá (`_estado["spec"]`): la página solo ve y cambia los campos de `CAMPOS`.
Lo que la página todavía no edita (capas agregadas, grupos, puentes a mano, diámetros por agujero)
se conserva tal cual al abrir y guardar un .sfg.
"""

from base64 import b64decode, b64encode
from dataclasses import replace
from io import BytesIO
import json
from pathlib import Path
import re
import time

import compat_web  # noqa: F401  (antes que el motor)
import extras_web
from extras_web import OPCIONES, POR_DEFECTO, opciones_por_defecto
from core.autocorrect import autocorrect
from core.dxf import export_dxf
from core.bridges import remap_component_bridges
from core.figuras import FRAME_FAMILIES, artwork_viewport, in_viewport
from extras_web import frame_shape
from core.groups import group_frame, remap_groups, remap_layer_states, transform_group
from core.pictograms import GRUPOS, pictogram_placement
from core.pipeline import generate
from core.png import export_png
from core.storage import load_project, save_project
from core.svg import export_svg
from core.spec import MAX_LOGO_PAYLOAD, ComponentGroup, LogoSpec, ManualBridge, PictogramSpec, TextLayerSpec, graphic_key, layer_width_limits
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
    # Propios de SignWEB (extras_web.py)
    "radio_puntas": (0, 500, .5), "ancho_borde": (.5, 50, .5),
    **{f"{k}_scale_pct": (5, 200, 1) for k in COMPONENTES},
    **{f"{k}_rotation": (-180, 180, 1) for k in COMPONENTES},
    **{f"{k}_d{eje}": (-100, 100, .5) for k in COMPONENTES for eje in "xy"},
}
# Gráficos agregados (pictogramas, logos y textos copiados). La página los ve como campos «capa:i:campo».
RANGOS_CAPA = {
    "x": (0, 100, .5), "y": (0, 100, .5), "ancho": (1, 100, .5), "giro": (-180, 180, 1),
    "umbral": (-100, 100, 1), "suavizado": (0, 5, .1), "area_minima": (0, 10_000, .5),
}
MASCARAS = {"auto": "Quitar fondo", "dark": "Lo oscuro", "light": "Lo claro", "color": "Un color"}
# Campo de la página → atributo del motor (logo / pictograma / texto).
CAMPOS_CAPA = {"ancho": "width_pct", "giro": "rotation", "mascara": "mask", "umbral": "threshold",
               "suavizado": "smooth", "area_minima": "min_area", "color": "color",
               "reemplaza_adorno": "replace_ornament", "texto": "text", "fuente": "font"}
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
        "pictogramas": [{"grupo": grupo, "iconos": [{"clave": k, "nombre": v[0]} for k, v in iconos.items()]}
                        for grupo, iconos in GRUPOS.items()],
        "rangos_capa": RANGOS_CAPA,
        "mascaras": MASCARAS,
        "marcos_con_puntas": extras_web.MARCOS_CON_PUNTAS,
    }, ensure_ascii=False)


def _datos() -> dict:
    spec = _estado["spec"]
    plantilla = TEMPLATES[spec.template]
    datos = {clave: getattr(spec, clave) for clave in CAMPOS}
    datos.update(OPCIONES)
    for i, (dx, dy) in enumerate(OPCIONES["agujeros"]):
        datos[f"agujero:{i}:dx"], datos[f"agujero:{i}:dy"] = dx, dy
    for k in COMPONENTES:
        dx, dy = getattr(spec, f"{k}_offset")
        datos[f"{k}_dx"], datos[f"{k}_dy"] = round(dx * 100, 6), round(dy * 100, 6)
    datos.update(template=spec.template, plantilla_nombre=plantilla.name, marco_plantilla=plantilla.frame,
                 tiene_adorno=plantilla.ornament is not None,
                 capas_extra=0, capas=[],
                 # Puentes a mano: extremos como fracción del ancho y alto del diseño (como el escritorio).
                 puentes_manuales=[[list(b.start), list(b.end)] for b in spec.manual_bridges],
                 grupos=[list(g.members) for g in spec.groups])
    for i, capa in enumerate(spec.graphics):
        tipo = "logo" if isinstance(capa, LogoSpec) else "pictograma" if isinstance(capa, PictogramSpec) else "texto"
        nombre = (capa.name if tipo == "logo" else _nombre_pictograma(capa.icon) if tipo == "pictograma"
                  else capa.text)
        datos["capas"].append({"clave": graphic_key(i), "tipo": tipo, "nombre": nombre,
                               "icono": capa.icon if tipo == "pictograma" else None,
                               "ancho_limites": list(layer_width_limits(capa))})
        datos[f"capa:{i}:x"], datos[f"capa:{i}:y"] = (round(v * 100, 4) for v in capa.center)
        for campo, atributo in CAMPOS_CAPA.items():
            if hasattr(capa, atributo):
                datos[f"capa:{i}:{campo}"] = getattr(capa, atributo)
    return datos


def _nombre_pictograma(clave):
    return next((iconos[clave][0] for iconos in GRUPOS.values() if clave in iconos), clave)


def _con_capas(spec, capas, **otros):
    # El motor viejo guardaba un solo logo en `logo`; acá todo va en `layers`.
    return replace(spec, logo=None, layers=tuple(capas), **otros)


def _ubicar(grafico):
    """Lugar libre para un gráfico nuevo, como _guess_graphic_placement del escritorio."""
    from shapely.geometry import box

    spec = _estado["spec"]
    plantilla = TEMPLATES[spec.template]
    chapa = frame_shape(spec.frame or plantilla.frame, spec.width, spec.height)
    if spec.mode == "relief":
        chapa = box(0, 0, spec.width, spec.height)
    reemplaza = isinstance(grafico, LogoSpec) and grafico.replace_ornament
    if reemplaza and plantilla.ornament_box is not None:
        vista = artwork_viewport(chapa, spec.width, spec.height, spec.frame)
        x0, y0, x1, y1 = in_viewport(plantilla.ornament_box, vista)
        candidatos = [((x0 + x1) / 2, (y0 + y1) / 2)]
    else:
        candidatos = [grafico.center, *((x, y) for y in (.82, .68, .50, .32, .18) for x in (.5, .25, .75, .15, .85))]
    if isinstance(grafico, LogoSpec):
        from core.logo import logo_placement
        forma, _, _ = logo_placement(grafico, spec.width, spec.height)
    else:
        forma, _, _ = pictogram_placement(grafico, spec.width, spec.height)
    x0, y0, x1, y1 = forma.bounds
    proporcion = (y1 - y0) / (x1 - x0)
    resultado = _estado["result"] or generate(spec)
    ocupado = [box(*b).buffer(3) for clave, b in resultado.layout
               if clave not in resultado.hidden_layers and not (clave == "ornament" and reemplaza)]
    for tam in (grafico.width_pct, 19, 15, 11, 8):
        medio = tam * spec.width / 200
        for x, y in candidatos:
            cx, cy = x * spec.width, y * spec.height
            caja = box(cx - medio, cy - medio * proporcion, cx + medio, cy + medio * proporcion)
            if chapa.contains_properly(caja) and not any(caja.intersects(item) for item in ocupado):
                return replace(grafico, center=(x, y), width_pct=tam)
    return grafico


def _agregar(grafico) -> str:
    spec = _estado["spec"]
    try:
        grafico = _ubicar(grafico)
    except (ValueError, ModuleNotFoundError):
        pass  # como en el escritorio: si no se puede medir (logo sin dibujo, OpenCV sin cargar), queda donde está
    _estado["spec"] = _con_capas(spec, (*spec.graphics, grafico))
    _estado["result"] = None
    return estado()


def agregar_pictograma(clave: str) -> str:
    if not any(clave in iconos for iconos in GRUPOS.values()):
        raise ValueError("El pictograma no está disponible.")
    return _agregar(PictogramSpec(clave))


def agregar_logo(nombre: str, contenido) -> str:
    """Imagen PNG o JPG → logo (se guarda como PNG dentro del proyecto, igual que el escritorio)."""
    from PIL import Image

    try:
        crudo = contenido.to_bytes() if hasattr(contenido, "to_bytes") else bytes(contenido)  # Uint8Array de JS
        with Image.open(BytesIO(crudo)) as imagen:
            if imagen.format not in ("PNG", "JPEG") or getattr(imagen, "n_frames", 1) != 1:
                raise ValueError("Elegí una imagen PNG o JPG de una sola imagen.")
            if imagen.width * imagen.height > 20_000_000:
                raise ValueError("La imagen supera los 20 megapíxeles. Reducí su tamaño para importarla.")
            rgba = imagen.convert("RGBA")
    except (OSError, Image.DecompressionBombError):
        raise ValueError("No se pudo abrir la imagen.") from None
    for lado in (1400, 900, 700):
        rgba.thumbnail((lado, lado), Image.Resampling.LANCZOS)
        with BytesIO() as salida:
            rgba.save(salida, format="PNG", optimize=True)
            datos = b64encode(salida.getvalue()).decode("ascii")
        if len(datos) <= MAX_LOGO_PAYLOAD:
            break
    else:
        raise ValueError("La imagen es demasiado grande para guardarla en el proyecto.")
    spec = _estado["spec"]
    plantilla = TEMPLATES[spec.template]
    reemplaza = not spec.graphics and plantilla.ornament is not None and spec.template_ornament
    base = Path(nombre).stem[:255] or "logo"
    return _agregar(LogoSpec(base, datos, replace_ornament=reemplaza))


def borrar_capa(indice: int) -> str:
    spec = _estado["spec"]
    capas = list(spec.graphics)
    if not 0 <= indice < len(capas):
        raise ValueError("El gráfico ya no está.")
    del capas[indice]
    mapa = {graphic_key(j): graphic_key(j - 1) for j in range(indice + 1, len(spec.graphics))}
    mapa[graphic_key(indice)] = None
    _estado["spec"] = _con_capas(
        spec, capas, groups=remap_groups(spec.groups, mapa), layer_states=remap_layer_states(spec.layer_states, mapa),
        component_bridges=remap_component_bridges(spec.component_bridges, mapa))
    _estado["result"] = None
    return estado()


def _cambios_de_capas(spec, cambios):
    por_capa = {}
    for clave, valor in cambios.items():
        if m := re.fullmatch(r"capa:(\d+):(\w+)", clave):
            por_capa.setdefault(int(m[1]), {})[m[2]] = valor
    if not por_capa:
        return {}
    capas = list(spec.graphics)
    for i, campos in por_capa.items():
        if not 0 <= i < len(capas):
            raise ValueError("El gráfico ya no está.")
        capa, nuevos = capas[i], {}
        if "x" in campos or "y" in campos:
            x, y = capa.center
            nuevos["center"] = (float(campos.get("x", x * 100)) / 100, float(campos.get("y", y * 100)) / 100)
        for campo, valor in campos.items():
            atributo = CAMPOS_CAPA.get(campo)
            if atributo and hasattr(capa, atributo):
                actual = getattr(capa, atributo)
                nuevos[atributo] = (bool(valor) if isinstance(actual, bool) else float(valor)
                                    if isinstance(actual, (int, float)) else str(valor))
        capas[i] = replace(capa, **nuevos)
    return {"logo": None, "layers": tuple(capas)}


def estado() -> str:
    return json.dumps(_datos(), ensure_ascii=False)


def _opciones_web(datos):
    """Lee las opciones propias de SignWEB (clave «signweb» del .sfg) y las valida."""
    nuevas = opciones_por_defecto()
    if not isinstance(datos, dict):
        datos = {}
    for clave in nuevas:
        valor = datos.get(clave)
        if clave == "agujeros":
            nuevas[clave] = _corridos(valor)
            continue
        if valor is None or valor == "" or (clave == "ancho_borde" and not valor):
            continue
        valor = float(valor)
        bajo, alto, _ = RANGOS[clave]
        if not bajo <= valor <= alto:
            raise ValueError("El proyecto tiene opciones de SignWEB fuera de rango.")
        nuevas[clave] = valor
    return nuevas


def _corridos(valor):
    """Lista de [dx, dy] en mm por perforación; sin los ceros del final."""
    if valor in (None, ""):
        return []
    if not isinstance(valor, list) or len(valor) > 24:
        raise ValueError("El proyecto tiene perforaciones movidas inválidas.")
    lista = []
    for par in valor:
        if not isinstance(par, (list, tuple)) or len(par) != 2:
            raise ValueError("El proyecto tiene perforaciones movidas inválidas.")
        dx, dy = (round(float(v), 4) for v in par)
        if not (abs(dx) <= 2000 and abs(dy) <= 2000):
            raise ValueError("El proyecto tiene perforaciones movidas fuera de rango.")
        lista.append([dx, dy])
    while lista and lista[-1] == [0, 0]:
        lista.pop()
    return lista


def abrir_sfg(texto: str) -> str:
    ruta = TMP / "proyecto.sfg"
    try:
        datos = json.loads(texto.lstrip("\ufeff"))
    except ValueError:
        datos = None  # que lo rechace el motor, con su mensaje
    opciones = _opciones_web(datos.pop("signweb", None) if isinstance(datos, dict) else None)
    ruta.write_text(texto if datos is None else json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    _estado["spec"] = load_project(ruta)
    OPCIONES.update(opciones)
    _estado["result"] = None
    return estado()


def nueva_plantilla(clave: str) -> str:
    plantilla = TEMPLATES.get(clave)
    if plantilla is None:
        raise ValueError("El modelo no está disponible.")
    _estado["spec"] = plantilla.default
    OPCIONES.update(opciones_por_defecto())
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
    propias = {clave: valor for clave, valor in cambios.items() if clave in OPCIONES}
    for clave, valor in cambios.items():
        if m := re.fullmatch(r"agujero:(\d+):(dx|dy)", clave):
            lista = [list(par) for par in propias.get("agujeros", OPCIONES["agujeros"])]
            i = int(m[1])
            lista.extend([0, 0] for _ in range(i + 1 - len(lista)))
            lista[i][{"dx": 0, "dy": 1}[m[2]]] = float(valor)
            propias["agujeros"] = lista
    if propias:
        OPCIONES.update(_opciones_web({**OPCIONES, **propias}))
    for k in COMPONENTES:
        if f"{k}_dx" in cambios or f"{k}_dy" in cambios:
            dx, dy = getattr(spec, f"{k}_offset")
            dx = float(cambios.get(f"{k}_dx", dx * 100)) / 100
            dy = float(cambios.get(f"{k}_dy", dy * 100)) / 100
            valores[f"{k}_offset"] = (dx, dy)
    valores.update(_cambios_de_capas(spec, cambios))
    if "puentes_manuales" in cambios:
        valores["manual_bridges"] = _puentes_manuales(cambios["puentes_manuales"])
    cantidad = valores.get("mounting_count", spec.mounting_count)
    if len(spec.mounting_diameters) > cantidad:
        valores["mounting_diameters"] = spec.mounting_diameters[:cantidad]
    _estado["spec"] = replace(spec, **valores)
    _estado["result"] = None
    return estado()


def _puentes_manuales(lista):
    if not isinstance(lista, list) or len(lista) > 200:
        raise ValueError("La lista de puentes a mano es inválida.")
    puentes = []
    for par in lista:
        if not isinstance(par, list) or len(par) != 2:
            raise ValueError("La lista de puentes a mano es inválida.")
        inicio, fin = (tuple(min(1.0, max(0.0, round(float(v), 6))) for v in punto) for punto in par)
        if inicio != fin:
            puentes.append(ManualBridge(inicio, fin))
    return tuple(puentes)


# ---------------------------------------------------------------- Grupos (como «Agrupar» del escritorio)

def _resultado():
    if _estado["result"] is None:
        _estado["result"] = generate(_estado["spec"])
    return _estado["result"]


def agrupar(claves_json: str) -> str:
    """Agrupa los elementos elegidos. Si alguno ya estaba en un grupo, ese grupo se deshace (como el escritorio)."""
    claves = tuple(dict.fromkeys(json.loads(claves_json)))
    spec = _estado["spec"]
    result = _resultado()
    visibles = set(dict(result.layout_frames)).difference(result.hidden_layers)
    if len(claves) < 2 or not visibles.issuperset(claves):
        raise ValueError("Elegí dos o más textos o gráficos visibles para agrupar.")
    grupos = tuple(g for g in spec.groups if set(claves).isdisjoint(g.members))
    _estado["spec"] = replace(spec, logo=None, layers=spec.graphics, groups=(*grupos, ComponentGroup(claves)))
    _estado["result"] = None
    return estado()


def desagrupar(indice: int) -> str:
    spec = _estado["spec"]
    if not 0 <= indice < len(spec.groups):
        raise ValueError("El grupo ya no está.")
    _estado["spec"] = replace(spec, groups=(*spec.groups[:indice], *spec.groups[indice + 1:]))
    _estado["result"] = None
    return estado()


def mover_grupo(indice: int, mm_x: float = 0, mm_y: float = 0, factor: float = 1, angulo: float = 0) -> str:
    """Mueve (mm, y hacia arriba), agranda (factor desde el centro) o gira (°) todo el grupo junto."""
    spec = _estado["spec"]
    if not 0 <= indice < len(spec.groups):
        raise ValueError("El grupo ya no está.")
    result = _resultado()
    ancho, alto = result.design_size
    _estado["spec"] = transform_group(spec, result, indice, offset=(float(mm_x) / ancho, float(mm_y) / alto),
                                      factor=float(factor), angle=float(angulo))
    _estado["result"] = None
    return estado()


def guardar_sfg() -> bytes:
    ruta = TMP / "guardado.sfg"
    save_project(ruta, _estado["spec"])
    if OPCIONES == POR_DEFECTO:
        return ruta.read_bytes()  # igual que el escritorio: se abre también allá
    datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
    datos["signweb"] = {clave: valor for clave, valor in OPCIONES.items() if valor != POR_DEFECTO[clave]}
    return json.dumps(datos, ensure_ascii=False, indent=2).encode("utf-8")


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
    puntos = lambda esquinas: " ".join(f"{x - x0:.3f},{y1 - y:.3f}" for x, y in esquinas)  # noqa: E731
    grupo_de = {clave: i for i, g in enumerate(_estado["spec"].groups) for clave in g.members}
    elementos, dibujos_grupo = [], {}
    for clave, forma in result.layout_artwork:
        movible = clave in COMPONENTES or clave == "logo" or clave.startswith("graphic:")
        if not movible or clave in result.hidden_layers or clave not in marcos:
            continue
        if clave in grupo_de:
            dibujos_grupo.setdefault(grupo_de[clave], []).append(f'<path d="{_trazo(forma, x0, y1)}"/>')
            continue
        elementos.append(f'<g data-elemento="{clave}"><path d="{_trazo(forma, x0, y1)}"/>'
                         f'<polygon points="{puntos(marcos[clave])}"/></g>')
    # Un grupo se elige, se mueve, se agranda y se gira entero: un solo recuadro para todos sus miembros.
    for i, dibujos in dibujos_grupo.items():
        esquinas = group_frame(result.layout_frames, _estado["spec"].groups[i])
        if esquinas:
            elementos.append(f'<g data-elemento="grupo:{i}" class="grupo">{"".join(dibujos)}'
                             f'<polygon points="{puntos(esquinas)}"/></g>')
    # Perforaciones de fijación: cada una se elige y se arrastra sola (se mueve en mm, extras_web.py).
    for i, (_, agujero) in enumerate(result.mounting_holes):
        a0, b0, a1, b1 = agujero.bounds
        caja = " ".join(f"{x - x0:.3f},{y1 - y:.3f}" for x, y in ((a0, b1), (a1, b1), (a1, b0), (a0, b0)))
        elementos.append(f'<g data-elemento="agujero:{i}" class="agujero"><path d="{_trazo(agujero, x0, y1)}"/>'
                         f'<polygon points="{caja}"/></g>')
    if elementos:
        capas.append('<g class="elementos">' + "".join(elementos) + "</g>")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho:.3f} {alto:.3f}" '
            f'preserveAspectRatio="xMidYMid meet">{"".join(capas)}</svg>')


DENSIDAD_ACERO = 7.85e-6  # kg / mm³ (7,85 g/cm³)


def _cotizar(result, spec) -> dict:
    """Datos para calcular tiempo y costo: los mismos contornos que salen en el DXF."""
    x0, y0, x1, y1 = result.bbox
    neta = result.material.area
    return {
        "corte_mm": round(sum(c.ring.length for c in result.cut_paths), 1),
        "perforaciones": len(result.cut_paths),  # una por contorno cerrado (letras, islas, agujeros y el borde)
        "chapa_ancho": round(x1 - x0, 1), "chapa_alto": round(y1 - y0, 1),
        "chapa_mm2": round((x1 - x0) * (y1 - y0), 1),  # rectángulo de chapa que hace falta
        "neta_mm2": round(neta, 1),  # lo que queda de chapa en el cartel terminado
        "espesor": spec.thickness,
        "peso_acero_kg": round(neta * spec.thickness * DENSIDAD_ACERO, 3),
    }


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
        "ancho_borde": round(min(spec.width, spec.height) * .016, 2),  # el automático del escritorio
        "cotizar": _cotizar(result, spec),
        "diametro_agujero": round(result.hole_diameter_mm, 2) if result.hole_diameter_mm else None,
        "avisos": [{"codigo": issue.code, "texto": issue.message} for issue in result.issues],
        "bloqueo": result.export_blocker,
        "bloqueo_png": result.png_export_blocker,
        "svg": _vista_svg(result),
        # Para pasar de la vista (mm, y hacia abajo, desde la caja del dibujo) al diseño (los puentes a mano).
        "origen": [round(x0, 6), round(y1, 6)], "diseno": [float(v) for v in result.design_size],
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
