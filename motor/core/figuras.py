"""Marcos y adornos vectoriales para los carteles."""

import math
from fontTools.svgLib.path import parse_path
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from core.geometria import _pen

RED = 48
FRAME_FAMILIES = {
    "Rectas y poligonales": {
        "Rectángulo": "rect",
        "Esquinas redondeadas": "round",
        "Esquinas en chaflán": "chamfer",
        "Hexágono alargado": "hex",
        "Octógono": "octagon",
        "Rombo": "diamond",
    },
    "Curvas y arcos": {
        "Arco arriba": "arc",
        "Arco escalonado": "family",
        "Arco doble": "double_arc",
        "Círculo": "circle",
        "Óvalo": "oval",
        "Cápsula": "capsule",
    },
    "Placas y escudos": {
        "Esquinas invertidas": "inverted",
        "Ticket": "ticket",
        "Placa vintage": "vintage",
        "Placa escalonada": "stepped",
        "Escudo": "shield",
        "Escudo heráldico": "crest",
        "Medallón con placa": "golf",
    },
    "Direccionales y especiales": {
        "Flecha a la derecha": "arrow_right",
        "Flecha a la izquierda": "arrow_left",
        "Banderín": "pennant",
        "Estaca": "stake",
    },
}
FRAMES = {label: kind for family in FRAME_FAMILIES.values() for label, kind in family.items()}

_POLYGON_FRAMES = {
    "octagon": ((.27, 0), (.73, 0), (1, .27), (1, .73), (.73, 1), (.27, 1), (0, .73), (0, .27)),
    "diamond": ((.5, 0), (1, .5), (.5, 1), (0, .5)),
    "stepped": ((.14, 0), (.86, 0), (.86, .14), (1, .14), (1, .86), (.86, .86), (.86, 1),
                (.14, 1), (.14, .86), (0, .86), (0, .14), (.14, .14)),
    "crest": ((0, .86), (.23, .90), (.5, 1), (.77, .90), (1, .86), (.95, .39),
              (.82, .19), (.5, 0), (.18, .19), (.05, .39)),
    "arrow_right": ((0, .19), (.73, .19), (.73, 0), (1, .5), (.73, 1), (.73, .81), (0, .81)),
    "pennant": ((0, .20), (.5, 0), (1, .20), (1, 1), (0, 1)),
}


def _C(x, y, r):
    from shapely.geometry import Point
    return Point(x, y).buffer(r, quad_segs=RED)


def _R(x0, y0, x1, y1, r=0.0):
    """Rectángulo con esquinas redondeadas de radio r."""
    from shapely.geometry import LineString, box
    b = box(x0, y0, x1, y1)
    m = min(x1 - x0, y1 - y0) / 2
    if r <= 0:
        return b
    if r >= m - 1e-6:                                    # punta redonda entera (cápsula)
        if x1 - x0 >= y1 - y0:
            eje = [(x0 + m, (y0 + y1) / 2), (x1 - m, (y0 + y1) / 2)]
        else:
            eje = [((x0 + x1) / 2, y0 + m), ((x0 + x1) / 2, y1 - m)]
        if math.dist(*eje) < 1e-9:
            return _C(eje[0][0], eje[0][1], m)
        return LineString(eje).buffer(m, quad_segs=RED)
    return b.buffer(-r, join_style=2).buffer(r, quad_segs=RED)


def _S(pts, w, punta="redonda"):
    """Trazo de ancho w por los puntos (punta redonda o recta)."""
    from shapely.geometry import LineString
    return LineString(pts).buffer(w / 2, quad_segs=RED, cap_style=1 if punta == "redonda" else 2, join_style=1)


def _U(*g):
    from shapely.ops import unary_union
    return unary_union([x for x in g if x is not None and not x.is_empty]).buffer(0)


def _perfil_curvo(path):
    """Convierte un perfil SVG cerrado en un polígono con el eje vertical de corte."""
    pen = _pen(None, .8)
    parse_path(path, pen)
    return affinity.scale(Polygon(pen.anillos[0]), yfact=-1, origin=(0, 50))


def cafeteria():
    taza = _perfil_curvo("""
        M 15 34 C 34 37 56 37 73 34 C 77 34 78 37 77 41
        C 74 60 67 72 56 75 C 49 77 39 77 33 75
        C 22 71 16 57 12 41 C 11 37 12 34 15 34 Z
    """)
    asa = _R(67, 42, 94, 64, 10).difference(_R(74, 48, 87, 58, 4))
    plato = _perfil_curvo("""
        M 8 81 C 28 84 63 86 86 81 C 92 79 93 84 87 87
        C 72 94 25 94 10 89 C 3 87 2 82 8 81 Z
    """)
    vapor = _perfil_curvo("""
        M 35 29 C 27 24 24 19 30 13 C 34 9 35 6 34 3
        C 42 6 42 11 37 16 C 32 21 34 24 39 27
        C 41 29 38 31 35 29 Z
    """)
    return _U(taza, asa, plato, vapor, affinity.translate(vapor, 19, 2))


def _P(points, radius):
    return Polygon(points).buffer(-radius, join_style=2).buffer(radius, quad_segs=RED)


def taller_mecanico():
    llave = _perfil_curvo("""
        M 12 34 C 22 33 27 38 30 44 L 74 44 C 82 44 85 39 90 39
        C 96 39 99 45 99 50 C 99 58 92 64 85 60 L 74 55 L 29 55
        C 25 65 12 69 5 60 L 17 55 L 19 48 L 15 43 L 4 45 C 5 39 8 36 12 34 Z
    """)
    destornillador = _perfil_curvo("""
        M 5 50 C 5 42 10 40 16 40 L 34 41 C 40 41 44 44 45 46
        L 82 46 L 95 43 L 98 48 L 98 52 L 82 54 L 45 54
        C 43 58 39 59 34 59 L 16 60 C 9 60 5 57 5 50 Z
    """)
    return _U(affinity.rotate(llave, -43, origin=(50, 50)),
              affinity.rotate(destornillador, 43, origin=(50, 50)))


def montanas():
    cordillera = _perfil_curvo("""
        M 2 73 C 12 64 19 53 26 41 C 28 38 30 38 33 41
        L 45 54 C 50 48 57 38 67 24 C 69 21 72 21 74 24
        C 80 32 89 49 98 60 C 101 65 107 69 110 73
        C 90 77 66 75 55 78 C 34 83 16 82 2 78 C -1 77 -1 75 2 73 Z
    """)
    nieve_oeste = _perfil_curvo("""
        M 39 54 C 48 46 58 40 63 41 C 67 42 67 46 64 47
        C 58 49 50 55 44 59 Z
    """)
    nieve_este = _perfil_curvo("""
        M 76 34 C 82 39 87 39 94 40 L 96 47 C 88 49 80 45 76 42
        C 73 40 72 36 76 34 Z
    """)
    return cordillera.difference(_U(nieve_oeste, nieve_este))


def hojas():
    return _perfil_curvo("""
        M 5 80 C 16 78 20 76 27 73 C 18 64 17 53 22 44
        C 33 47 42 55 39 66 L 50 62 C 42 53 42 41 52 31
        C 61 34 68 42 63 55 L 73 49 C 68 35 77 25 95 23
        C 93 38 88 49 77 53 L 66 61 C 77 59 86 62 91 70
        C 81 76 67 74 59 66 L 44 73 C 54 72 63 77 66 84
        C 55 90 41 86 34 77 C 24 81 15 84 8 85 C 3 86 1 82 5 80 Z
    """)


def pinos():
    tree = _perfil_curvo("""
        M 50 12 C 56 25 60 34 69 41 C 65 42 62 41 60 40
        C 64 50 71 56 77 60 C 72 62 68 61 65 60
        C 68 68 75 73 82 78 C 73 81 62 77 55 78
        L 54 89 C 52 91 48 91 46 89 L 46 78
        C 35 80 24 80 18 77 C 25 71 33 65 36 58
        C 31 61 27 61 23 59 C 32 52 37 45 41 37
        C 37 40 34 40 32 39 C 41 31 46 22 50 12 Z
    """)
    left = affinity.translate(affinity.scale(tree, .72, .72, origin=(50, 10)), -49)
    right = affinity.translate(affinity.scale(tree, .81, .81, origin=(50, 10)), 54, 3)
    return _U(left, tree, right)


def herradura():
    hierro = _perfil_curvo("""
        M 25 12 C 29 11 36 13 39 18 C 30 31 25 44 26 58
        C 27 72 36 79 50 79 C 64 79 73 72 74 58
        C 75 44 70 31 61 18 C 64 13 71 11 75 12 C 84 23 89 41 89 57
        C 89 79 72 94 50 94 C 28 94 11 79 11 57 C 11 41 16 23 25 12 Z
    """)
    return hierro.difference(_U(
        _R(18, 52, 24, 62, 2.5), _R(76, 52, 82, 62, 2.5),
        _R(22, 35, 28, 45, 2.5), _R(72, 35, 78, 45, 2.5),
    ))


def trigo():
    grano = _perfil_curvo("""
        M 51 39 C 39 39 26 31 26 18 C 39 19 53 28 51 39 Z
    """)
    pares = _U(grano, affinity.scale(grano, xfact=-1, origin=(50, 50)))
    guia = _perfil_curvo("""
        M 51 5 C 62 15 61 24 56 31 L 53 91 C 53 95 46 95 46 91
        L 48 31 C 42 25 41 15 51 5 Z
    """)
    return _U(guia, *(affinity.translate(pares, yoff=-offset) for offset in (2, 18, 34)))


def panaderia():
    pan = _perfil_curvo("""
        M 3 74 C 3 56 19 45 35 43 C 50 39 72 44 90 53
        C 105 61 109 79 97 85 C 84 93 19 93 7 85 C 4 82 3 78 3 74 Z
    """)
    hendidura = _perfil_curvo("""
        M 31 46 C 27 49 21 59 21 65 C 21 70 26 70 28 66
        C 32 59 35 56 40 51 C 44 47 36 42 31 46 Z
    """)
    marcas = _U(hendidura, affinity.translate(hendidura, 22, -1), affinity.translate(hendidura, 44, -6))
    espiga = affinity.translate(affinity.rotate(affinity.scale(trigo(), .54, .54), -25), 10, 31)
    return _U(pan.difference(marcas), espiga)


def uvas():
    uvas_del_racimo = (_C(x, y, radius) for x, y, radius in
                       ((50, 20, 10), (42, 35, 11), (60, 36, 10), (32, 51, 12),
                        (50, 53, 12), (69, 53, 11)))
    hoja = _perfil_curvo("""
        M 49 40 C 31 39 22 26 21 12 C 38 10 50 17 53 29
        C 54 21 62 12 73 11 L 77 16 C 65 20 60 26 56 39 Z
    """)
    return _U(hoja, *uvas_del_racimo)


def fuego():
    return _perfil_curvo("""
        M 48 94 C 21 93 11 73 16 56 C 19 44 25 40 27 31
        C 29 42 34 45 38 47 C 31 30 48 20 51 7
        C 66 19 66 33 60 45 C 68 43 76 39 77 31
        C 89 47 90 63 84 76 C 80 86 65 94 54 94
        C 63 84 61 74 52 65 C 52 73 43 77 44 84 C 44 91 47 91 48 94 Z
    """)


def amanecer():
    rays = [_S([(50 + math.cos(a) * 25, 29 + math.sin(a) * 25),
                (50 + math.cos(a) * 36, 29 + math.sin(a) * 36)], 5)
            for a in (math.pi * i / 4 for i in range(5))]
    horizonte = _perfil_curvo("""
        M 6 81 C 27 77 41 76 54 78 C 68 80 81 78 93 75
        C 97 74 99 80 95 82 C 83 87 68 88 54 86 C 37 84 24 86 8 88
        C 3 88 1 82 6 81 Z
    """)
    sol = _C(50, 31, 17).intersection(box(30, 31, 70, 50))
    return _U(sol, horizonte, *rays)


def frame_shape(kind, width, height):
    if kind in _POLYGON_FRAMES:
        return Polygon([(x * width, y * height) for x, y in _POLYGON_FRAMES[kind]])
    if kind == "arrow_left":
        return affinity.scale(frame_shape("arrow_right", width, height), xfact=-1)
    if kind == "capsule":
        return _R(0, 0, width, height, min(width, height) / 2)
    if kind == "double_arc":
        top = [(.5 + .5 * math.cos(math.pi * i / 48), .82 + .18 * math.sin(math.pi * i / 48))
               for i in range(49)]
        bottom = [(1 - x, 1 - y) for x, y in top]
        return Polygon([(x * width, y * height) for x, y in (*top, *bottom)])
    if kind == "vintage":
        radius = min(width, height) * .10
        horizontal = _R(0, height * .15, width, height * .85, radius)
        vertical = _R(width * .12, 0, width * .88, height, radius)
        return horizontal.union(vertical)
    if kind == "golf":
        disk = affinity.scale(_C(width / 2, height * .60, 1), width / 2, height * .40)
        plaque = _R(width * .07, 0, width * .93, height * .30, min(width, height) * .045)
        return disk.union(plaque)
    if kind == "inverted":
        radius = min(width, height) * .12
        corners = unary_union([Point(x, y).buffer(radius, quad_segs=24)
                               for x in (0, width) for y in (0, height)])
        return box(0, 0, width, height).difference(corners)
    if kind == "circle":
        return Point(width / 2, height / 2).buffer(min(width, height) / 2, quad_segs=64)
    if kind == "family":
        peak = [(0.5 + 0.20 * math.cos(math.pi * i / 48),
                 0.88 + 0.12 * math.sin(math.pi * i / 48)) for i in range(49)]
        points = [(0.06, 0), (0.94, 0), (0.94, .13), (1, .13), (1, .74), (.94, .74), (.94, .88)]
        points += [*peak, (.06, .88), (.06, .74), (0, .74), (0, .13), (.06, .13)]
        return Polygon([(x * width, y * height) for x, y in points])
    if kind == "stake":
        points = [(0, .41), (.455, .41), (.455, .08), (.5, 0), (.545, .08), (.545, .41),
                  (1, .41), (1, 1), (0, 1)]
        return Polygon([(x * width, y * height) for x, y in points])
    if kind == "chamfer":
        # Esquinas en chaflán de desarrollos/letras.py de optiMAX.
        c = min(width, height) * 0.12
        return Polygon([(c, 0), (width - c, 0), (width, c), (width, height - c),
                        (width - c, height), (c, height), (0, height - c), (0, c)])
    if kind == "round":
        return _R(0, 0, width, height, min(width, height) * .12)
    if kind == "arc":
        # Arco superior en planta, adaptado de forma_marco de optiMAX.
        rise = height * .24
        arc = [(width / 2 + width / 2 * math.cos(math.pi * i / 64),
                height - rise + rise * math.sin(math.pi * i / 64)) for i in range(65)]
        return Polygon([(0, 0), (width, 0), *arc])
    if kind == "oval":
        return affinity.scale(Point(width / 2, height / 2).buffer(1, quad_segs=64),
                              width / 2, height / 2)
    if kind == "hex":
        return Polygon([(width * x, height * y) for x, y in
                        ((.14, 0), (.86, 0), (1, .5), (.86, 1), (.14, 1), (0, .5))])
    if kind == "shield":
        return Polygon([(width * x, height * y) for x, y in
                        ((0, 1), (1, 1), (1, .53), (.93, .34), (.78, .15),
                         (.5, 0), (.22, .15), (.07, .34), (0, .53))])
    if kind == "ticket":
        depth = .07 * width
        left = [(depth * math.sin(math.pi * i / 32), height * (1 - i / 32)) for i in range(33)]
        right = [(width - depth * math.sin(math.pi * i / 32), height * i / 32) for i in range(33)]
        return Polygon([*right, *left])
    return box(0, 0, width, height)


def artwork_viewport(plate, width, height, frame):
    """Caja normalizada que recibe el contenido al seleccionar un marco alternativo."""
    if frame is None or frame == "rect":
        return 0, 0, 1, 1
    x0, y0, x1, y1 = plate.bounds
    if frame == "stake":
        y0 += (y1 - y0) * .41
    elif frame == "arrow_right":
        x1 = width * .76
    elif frame == "arrow_left":
        x0 = width * .24
    elif frame == "pennant":
        y0 = height * .20
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
    inner = plate.buffer(-min(rx, ry) * .08)
    low, high = 0.0, 1.0
    for _ in range(16):
        factor = (low + high) / 2
        if inner.covers(box(cx - factor * rx, cy - factor * ry, cx + factor * rx, cy + factor * ry)):
            low = factor
        else:
            high = factor
    if not low:
        raise ValueError("El marco no deja espacio para el diseño. Revisá el ancho y el alto.")
    return ((cx - low * rx) / width, (cy - low * ry) / height,
            (cx + low * rx) / width, (cy + low * ry) / height)


def in_viewport(bounds, viewport):
    x, y, right, top = viewport
    x0, y0, x1, y1 = bounds
    return x + x0 * (right - x), y + y0 * (top - y), x + x1 * (right - x), y + y1 * (top - y)
