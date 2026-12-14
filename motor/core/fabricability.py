"""Avisos geométricos básicos a partir de la apertura de optiMAX."""

import shapely
from shapely.errors import GEOSException
from shapely.ops import unary_union

from core.geometria import _poligonos
from core.spec import Issue


def _narrow(geometry, width):
    # Una micra en la dilatación evita restar dos bordes casi coincidentes.
    opened = geometry.buffer(-width / 2, join_style=2).buffer(width / 2 + 0.001, join_style=2)
    if not opened.is_valid:
        # GEOS puede devolver una dilatación en inglete que se corta a sí misma (se vio en 12 de
        # ~6000 combinaciones de modelo × marco × medida). Un aviso no debe impedir generar el cartel.
        opened = unary_union(_poligonos(shapely.make_valid(opened)))
    try:
        narrow = geometry.difference(opened)
    except GEOSException:
        narrow = shapely.difference(geometry, opened, grid_size=1e-4)
    return unary_union([part for part in _poligonos(narrow) if part.area >= (width / 2) ** 2])


def minimum_hole(thickness):
    """Umbral de partida para plasma, pendiente de calibración de taller."""
    return max(3.0, 2 * thickness)


def check_fabricability(material, cutout, bridges, thickness, bridge_width, *, mounting=(), thin_bridges=None):
    threshold = max(thickness, 3.0)
    limit = f"{threshold:g}".replace(".", ",")
    zones = []
    slots = _narrow(cutout, threshold)
    if slots.area > 0.02 * cutout.area:
        zones.append(Issue("NARROW_SLOT", f"Hay zonas de calado de menos de {limit} mm.", slots))
    webs = _narrow(material, threshold)
    if not webs.is_empty:
        zones.append(Issue("NARROW_WEB", f"Hay zonas de chapa de menos de {limit} mm.", webs))
    narrow_bridges = (bridges if bridge_width < thickness else ()) if thin_bridges is None else thin_bridges
    if narrow_bridges:
        zones.append(Issue("THIN_BRIDGE", "El ancho de puente es menor que el espesor de la chapa.",
                           unary_union(narrow_bridges)))
    if mounting:
        minimum = minimum_hole(thickness)
        small = [hole for diameter, hole in mounting if diameter < minimum]
        if small:
            zones.append(Issue("SMALL_HOLE", f"Hay agujeros de fijación de menos de {minimum:g} mm.",
                               unary_union(small)))
        # El calado de relieve incluye los agujeros en su geometría interior.
        if not cutout.is_empty:
            artwork = cutout.difference(unary_union([hole for _, hole in mounting]))
            close = [hole for _, hole in mounting if hole.distance(artwork) < max(2.0, thickness)]
            if close:
                zones.append(Issue("HOLE_CLEARANCE", "Un agujero queda demasiado cerca de un calado.",
                                   unary_union(close)))
    return zones
