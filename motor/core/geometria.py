"""Geometría de letras y puentes adaptada de optiMAX, desarrollos/letras.py (11563fd)."""

import math
ISLA_DOS = 6.0
TOL = 1e-4


def _pen(gs, paso):
    """Pen que aproxima las curvas con tramos de largo ≤ paso (unidades de la fuente). anillos = contornos cerrados."""
    from fontTools.pens.basePen import BasePen

    class Pen(BasePen):
        def __init__(self):
            super().__init__(gs)
            self.anillos, self.act = [], None

        def _moveTo(self, p):
            self.act = [p]

        def _lineTo(self, p):
            self.act.append(p)

        def _curveToOne(self, p1, p2, p3):
            p0 = self._getCurrentPoint()
            n = max(2, min(200, math.ceil((math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)) / paso)))
            for i in range(1, n + 1):
                t = i / n
                a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                self.act.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                                 a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))

        def _qCurveToOne(self, p1, p2):
            p0 = self._getCurrentPoint()
            n = max(2, min(200, math.ceil((math.dist(p0, p1) + math.dist(p1, p2)) / paso)))
            for i in range(1, n + 1):
                t = i / n
                a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
                self.act.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))

        def _closePath(self):
            if self.act and len(self.act) >= 3:
                self.anillos.append(self.act)
            self.act = None

        def _endPath(self):                          # contorno abierto: no encierra nada
            self.act = None

    return Pen()


def contornos_texto(texto, gs, cmap, upem, hmtx, *, tracking_percent=0.0):
    """Anillos del texto en unidades de la fuente (las letras una al lado de la otra, con su avance + espaciado)
    y los caracteres que la fuente no tiene."""
    paso, espaciado = upem / 200, upem * (0.025 + tracking_percent / 100)
    x, anillos, faltan = 0.0, [], []
    for ch in texto:
        gn = cmap.get(ord(ch))
        if gn is None:
            if not ch.isspace():
                faltan.append(ch)
            gn = cmap.get(32)
            x += (hmtx[gn][0] if gn else upem * 0.3) + espaciado
            continue
        pen = _pen(gs, paso)
        gs[gn].draw(pen)
        anillos += [[(px + x, py) for px, py in r] for r in pen.anillos]
        x += hmtx[gn][0] + espaciado
    return anillos, faltan


def _vueltas(anillo, xy, caja):
    """Número de vueltas de un anillo alrededor del punto (regla de relleno «distinto de cero» de TrueType)."""
    x, y = xy
    if not (caja[0] <= x <= caja[2] and caja[1] <= y <= caja[3]):
        return 0
    w, n = 0, len(anillo)
    for i in range(n):
        x1, y1 = anillo[i]
        x2, y2 = anillo[(i + 1) % n]
        if y1 <= y:
            if y2 > y and (x2 - x1) * (y - y1) - (x - x1) * (y2 - y1) > 0:
                w += 1
        elif y2 <= y and (x2 - x1) * (y - y1) - (x - x1) * (y2 - y1) < 0:
            w -= 1
    return w


def _relleno(anillos):
    """Superficie de las letras: caras de todos los contornos cruzados entre sí con vueltas ≠ 0. Resuelve los
    contornos que se pisan (fuentes variables, letras enlazadas como en Pacifico) igual que la fuente."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    if not anillos:
        return None
    lineas = unary_union([LineString(list(r) + [r[0]]) for r in anillos])
    cajas = [(min(p[0] for p in r), min(p[1] for p in r), max(p[0] for p in r), max(p[1] for p in r))
             for r in anillos]
    llenas = []
    for cara in polygonize(lineas):
        if cara.area <= 0:
            continue
        q = cara.representative_point()
        if sum(_vueltas(r, (q.x, q.y), c) for r, c in zip(anillos, cajas)) != 0:
            llenas.append(cara)
    if not llenas:
        return None
    return unary_union(llenas).buffer(0)


def _poligonos(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for part in getattr(g, "geoms", ()) for p in _poligonos(part)]


DIRS = ((0, 1), (0, -1), (1, 0), (-1, 0))


def _candidatos(P, w, ajustes=None):
    """Puentes posibles de cada isla (hueco de P): por cada dirección (arriba, abajo, derecha, izquierda) y
    3 posiciones a lo ancho del hueco, el pedazo de trazo que cruza una tira de ancho w desde el borde del hueco.
    Devuelve [(costo, isla, destino, region, dir)]; destino 0 = afuera de la letra, j = otra isla."""
    from shapely.geometry import LineString, Point, Polygon
    huecos = [Polygon(r) for r in P.interiors]
    x0, y0, x1, y1 = P.bounds
    L = 2 * ((x1 - x0) + (y1 - y0)) + 10
    out = []
    for h, H in enumerate(huecos, 1):
        if ajustes is not None:
            habilitado, w, _ = ajustes[h - 1]
            if not habilitado:
                continue
        hx0, hy0, hx1, hy1 = H.bounds
        for d in DIRS:
            for f in (0.3, 0.5, 0.7):
                if d[0] == 0:
                    x = hx0 + f * (hx1 - hx0)
                    linea = LineString([(x, hy0 - 1), (x, hy1 + 1)])
                else:
                    y = hy0 + f * (hy1 - hy0)
                    linea = LineString([(hx0 - 1, y), (hx1 + 1, y)])
                s = linea.intersection(H)
                segs = [g for g in getattr(s, "geoms", [s]) if g.geom_type == "LineString" and g.length > TOL]
                if not segs:
                    continue
                seg = max(segs, key=lambda g: g.length)
                # punto del borde del hueco en la dirección d (el extremo de ese tramo del lado de d)
                (ax, ay), (bx, by) = seg.coords[0], seg.coords[-1]
                a = (ax, ay) if (ax - bx) * d[0] + (ay - by) * d[1] > 0 else (bx, by)
                atras = min(w, seg.length / 2)               # la tira arranca un poco adentro del hueco
                ini = (a[0] - d[0] * atras, a[1] - d[1] * atras)
                tira = LineString([ini, (a[0] + d[0] * L, a[1] + d[1] * L)]).buffer(w / 2, cap_style=2)
                partes = _poligonos(tira.intersection(P))
                pa = Point(a)
                toca = [g for g in partes if g.distance(pa) < 1e-3]
                if not toca:
                    continue
                reg = toca[0]
                # salida: el punto más lejano de la región sobre el eje de la tira
                eje = LineString([a, (a[0] + d[0] * L, a[1] + d[1] * L)]).intersection(reg)
                tramos = [g for g in getattr(eje, "geoms", [eje]) if g.geom_type == "LineString"]
                if not tramos:
                    continue
                tr = min(tramos, key=lambda g: g.distance(pa))
                b = max((Point(c) for c in tr.coords), key=lambda q: q.distance(pa))
                largo = b.distance(pa)
                if P.exterior.distance(b) < 1e-3:
                    destino = 0
                else:
                    cerca = [(Polygon(r).exterior.distance(b), j) for j, r in enumerate(P.interiors, 1) if j != h]
                    if not cerca or min(cerca)[0] > 1e-3:
                        continue
                    destino = min(cerca)[1]
                    if ajustes is not None and not ajustes[destino - 1][0]:
                        continue
                costo = largo * (1.0 if d[0] == 0 else 1.1)  # a igual trazo, puentes verticales (estilo stencil)
                out.append((costo, h, destino, reg, d))
    return out, huecos


def _elegir(cands, huecos, w, modo, ajustes=None):
    """Puentes que dejan cada isla unida a la chapa: árbol de costo mínimo (islas + afuera), y si corresponde un
    segundo puente por isla del lado opuesto. Devuelve (regiones, islas sin puente)."""
    padre = list(range(len(huecos) + 1))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    elegidos = []
    for c in sorted(cands, key=lambda c: c[0]):
        ra, rb = raiz(c[1]), raiz(c[2])
        if ra != rb:
            padre[ra] = rb
            elegidos.append(c)
    sueltas = [h for h in range(1, len(huecos) + 1) if raiz(h) != raiz(0)]
    extra = []
    for h, H in enumerate(huecos, 1):
        if ajustes is not None:
            habilitado, w, modo = ajustes[h - 1]
            if not habilitado:
                continue
        hx0, hy0, hx1, hy1 = H.bounds
        dos = modo == "2" or (modo == "Automático" and min(hx1 - hx0, hy1 - hy0) >= ISLA_DOS * w)
        if not dos:
            continue
        propias = [c for c in elegidos if c[1] == h] + [(c[0], c[2], c[1], c[3], (-c[4][0], -c[4][1]))
                                                         for c in elegidos if c[2] == h]
        if not propias or len(propias) >= 2:
            continue
        d0 = propias[0][4]
        mias = [c for c in cands if c[1] == h]
        opuesto = [c for c in mias if c[4] == (-d0[0], -d0[1])]
        otro = opuesto or [c for c in mias if c[4] != d0]
        if otro:
            extra.append(min(otro, key=lambda c: c[0]))
    return elegidos + extra, sueltas


def con_puentes(G, w, mode="auto", *, por_isla=None, on_bridge=None):
    """Calcula el calado y devuelve los polígonos a cortar y los puentes aplicados."""
    from shapely.ops import unary_union
    from shapely.geometry import Polygon
    salida, puentes = [], []
    pendientes = _poligonos(G)
    for _ in range(4):                               # por si una isla queda dentro de otra (se repasa)
        siguientes = []
        for P in pendientes:
            if not P.interiors:
                salida.append(P)
                continue
            ajustes = None if por_isla is None else tuple(por_isla(Polygon(ring)) for ring in P.interiors)
            cands, huecos = _candidatos(P, w, ajustes)
            elegidos, _ = _elegir(cands, huecos, w, "Automático" if mode == "auto" else mode, ajustes)
            regiones = [c[3] for c in elegidos]
            if not regiones:
                salida.append(P)
                continue
            puentes.extend(regiones)
            if on_bridge is not None:
                for _, origen, _, region, _ in elegidos:
                    on_bridge((region,), w if ajustes is None else ajustes[origen - 1][1])
            R = P.difference(unary_union([r.buffer(0.001, join_style=2) for r in regiones]))
            siguientes.extend(_poligonos(R))
        pendientes = siguientes
        if not pendientes:
            break
    salida.extend(pendientes)
    return salida, puentes
