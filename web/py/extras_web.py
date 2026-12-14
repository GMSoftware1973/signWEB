"""Opciones propias de SignWEB que el motor de escritorio no tiene, agregadas sin tocar motor/.

- Radio de las puntas: redondea las esquinas convexas de 90° del marco (rectángulo, placa escalonada, estaca…),
  con el radio que pone el usuario en mm. Las demás esquinas (chaflán, punta de flecha, rombo) no cambian.
- Ancho del borde decorativo (calado): el escritorio usa 1,6 % del lado corto; acá se puede fijar en mm.

El motor no conoce estos datos: viven en `OPCIONES` (puente.py los cambia) y se aplican reemplazando
`pipeline.frame_shape` y `pipeline._decorative_cut`. Con los valores por defecto (0 y automático) el resultado es
idéntico al del escritorio. En el .sfg van en la clave «signweb», que puente.py saca antes de abrirlo con el motor.
"""

import math

from shapely.geometry import Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from core import pipeline
from core.figuras import FRAMES, RED, frame_shape as _marco_original

OPCIONES = {"radio_puntas": 0.0, "ancho_borde": None}
POR_DEFECTO = dict(OPCIONES)
TOL_RECTO = math.cos(math.radians(88))  # 88° a 92° cuenta como esquina recta


def _esquinas_rectas(poligono):
    """(vértice, dirección 1, largo 1, dirección 2, largo 2) de cada esquina convexa de 90°."""
    anillo = list(orient(poligono, 1.0).exterior.coords)[:-1]
    esquinas = []
    n = len(anillo)
    for i, v in enumerate(anillo):
        a, b = anillo[i - 1], anillo[(i + 1) % n]
        e1 = (a[0] - v[0], a[1] - v[1])
        e2 = (b[0] - v[0], b[1] - v[1])
        l1, l2 = math.hypot(*e1), math.hypot(*e2)
        if l1 < 1e-9 or l2 < 1e-9:
            continue
        u1, u2 = (e1[0] / l1, e1[1] / l1), (e2[0] / l2, e2[1] / l2)
        convexa = (v[0] - a[0]) * (b[1] - v[1]) - (v[1] - a[1]) * (b[0] - v[0]) > 0
        if convexa and abs(u1[0] * u2[0] + u1[1] * u2[1]) <= TOL_RECTO:
            esquinas.append((v, u1, l1, u2, l2))
    return esquinas


def redondear_puntas(forma, radio):
    """Cambia cada esquina convexa de 90° por un arco de `radio` mm (tangente a los dos lados).
    El radio de cada esquina se limita a la mitad del lado más corto, para que dos arcos no se pisen."""
    if radio <= 0 or forma.geom_type != "Polygon":
        return forma
    cortes = []
    for v, u1, l1, u2, l2 in _esquinas_rectas(forma):
        r = min(radio, l1 / 2, l2 / 2)
        if r <= 1e-6:
            continue
        centro = (v[0] + r * (u1[0] + u2[0]), v[1] + r * (u1[1] + u2[1]))
        cuadrado = Polygon([v, (v[0] + r * u1[0], v[1] + r * u1[1]), centro, (v[0] + r * u2[0], v[1] + r * u2[1])])
        cortes.append(cuadrado.difference(Point(centro).buffer(r, quad_segs=RED)))
    if not cortes:
        return forma
    return forma.difference(unary_union(cortes))


def tiene_puntas_rectas(clave):
    return bool(_esquinas_rectas(_marco_original(clave, 300, 200)))


MARCOS_CON_PUNTAS = [clave for clave in FRAMES.values() if tiene_puntas_rectas(clave)]


def frame_shape(kind, width, height):
    return redondear_puntas(_marco_original(kind, width, height), OPCIONES["radio_puntas"] or 0)


_borde_original = pipeline._decorative_cut


def _borde(plate, short_side):
    ancho = OPCIONES["ancho_borde"]
    if not ancho:
        return _borde_original(plate, short_side)
    inset = short_side * .045  # misma separación del canto que el escritorio
    return plate.buffer(-inset, join_style=2).difference(plate.buffer(-(inset + ancho), join_style=2))


pipeline.frame_shape = frame_shape
pipeline._decorative_cut = _borde
