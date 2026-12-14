"""Salida DXF R12 y R2010 con arcos y relectura geométrica."""

from dataclasses import dataclass
import logging
from math import atan, atan2, cos, isfinite, sin
from pathlib import Path
from tempfile import NamedTemporaryFile

import ezdxf
from ezdxf.addons import r12export
from ezdxf.math import arc_segment_count, bulge_center, bulge_radius
from shapely.geometry import LinearRing, MultiPolygon, Polygon

from core.arcfit import MIN_TRAMOS, TOL_ARCOS, ajustar_arcos
from core.spec import SignResult


LAYERS = {"inner": "CUT_INNER", "outer": "CUT_OUTER"}
DXF_VERSIONS = {"R12": "AC1009", "R2010": "AC1024"}
DIMENSION_TOL_MM = 0.001
ARC_READ_TOL_MM = 0.0002
PROFILE_TOL_MM = TOL_ARCOS + ARC_READ_TOL_MM
OUTER_BOUNDS_TOL_MM = 1e-6


@dataclass(frozen=True)
class DxfCheck:
    contours: int
    components: int
    bounds: tuple[float, float, float, float]
    vertices: int
    arcs: int
    max_deviation_mm: float


def _vertices(entity):
    if entity.dxftype() == "LWPOLYLINE":
        return list(entity.get_points("xyb"))
    return [(v.dxf.location.x, v.dxf.location.y, v.dxf.get("bulge", 0.0)) for v in entity.vertices]


def _same_bounds(first, second):
    return all(abs(a - b) <= DIMENSION_TOL_MM for a, b in zip(first, second))


def flatten_polyline(entity) -> LinearRing:
    """Reconstruye el recorrido incluyendo el arco del último vértice al primero."""
    vertices = _vertices(entity)
    if len(vertices) < 2 or not all(isfinite(value) for vertex in vertices for value in vertex):
        raise ValueError("El DXF contiene vértices inválidos.")
    points = []
    for index, (x, y, bulge) in enumerate(vertices):
        start = (x, y)
        points.append(start)
        if not bulge:
            continue
        end = vertices[(index + 1) % len(vertices)][:2]
        if start == end:
            raise ValueError("El DXF contiene un arco sin extremos distintos.")
        center = bulge_center(start, end, bulge)
        radius = bulge_radius(start, end, bulge)
        start_angle = atan2(y - center.y, x - center.x)
        sweep = 4 * atan(bulge)
        count = max(2, arc_segment_count(radius, abs(sweep), ARC_READ_TOL_MM))
        for step in range(1, count):
            angle = start_angle + sweep * step / count
            points.append((center.x + radius * cos(angle), center.y + radius * sin(angle)))
    return LinearRing(points)


def verify_dxf(path: Path, expected: SignResult, *, version: str = "R12") -> DxfCheck:
    """Relee el archivo y reconstruye la chapa a partir de las entidades escritas."""
    doc = ezdxf.readfile(path)
    entities = list(doc.modelspace())
    if doc.dxfversion != DXF_VERSIONS.get(version) or len(entities) != len(expected.cut_paths):
        raise ValueError(f"El DXF debe ser {version} y conservar todos los contornos.")
    if version == "R2010" and doc.units != 4:
        raise ValueError("El DXF R2010 debe declarar milímetros.")

    polygons = []
    max_deviation = 0.0
    for entity, cut in zip(entities, expected.cut_paths):
        if version == "R12":
            closed = entity.dxftype() == "POLYLINE" and entity.is_2d_polyline and entity.is_closed
        else:
            closed = entity.dxftype() == "LWPOLYLINE" and entity.closed
        if not closed or entity.dxf.layer != LAYERS[cut.kind]:
            raise ValueError("El DXF contiene un corte abierto, inesperado o fuera de orden.")
        ring = flatten_polyline(entity)
        polygon = Polygon(ring)
        deviation = ring.hausdorff_distance(cut.ring)
        if (not ring.is_simple or not polygon.is_valid or polygon.area <= 0
                or ring.is_ccw != (cut.kind == "outer")
                or deviation > PROFILE_TOL_MM):
            raise ValueError("El DXF contiene un contorno inválido o distinto de la vista previa.")
        max_deviation = max(max_deviation, deviation)
        for previous in polygons:
            if polygon.equals(previous):
                raise ValueError("El DXF contiene contornos duplicados.")
            if not (polygon.contains_properly(previous) or polygon.disjoint(previous)):
                raise ValueError("El DXF contiene cortes cruzados o un interior fuera de orden.")
        polygons.append(polygon)

    material = Polygon()
    for entity, polygon in zip(reversed(entities), reversed(polygons)):
        if entity.dxf.layer == LAYERS["outer"]:
            material = material.union(polygon)
        else:
            material = material.difference(polygon)
    components = len(material.geoms) if isinstance(material, MultiPolygon) else int(not material.is_empty)
    if (not material.is_valid or components != len(expected.material.geoms)
            or not _same_bounds(material.bounds, expected.bbox)
            or material.symmetric_difference(expected.material).area > expected.material.length * PROFILE_TOL_MM):
        raise ValueError("El DXF no conserva las dimensiones o la conectividad de la chapa.")
    vertices = [v for entity in entities for v in _vertices(entity)]
    arcs = sum(1 for v in vertices if v[2] != 0.0)
    return DxfCheck(len(entities), components, material.bounds, len(vertices), arcs, max_deviation)


# Tolerancias que se prueban por contorno, de la de optiMAX a la más fina.
# Un contorno que no cumple con ninguna sale con sus tramos originales.
TOLERANCIAS = (TOL_ARCOS, TOL_ARCOS / 2, TOL_ARCOS / 4, TOL_ARCOS / 10, TOL_ARCOS / 20)
TOLERANCIAS_ESTRICTAS = TOLERANCIAS[3:]


def _fit_anchored(points, tol):
    """Ajusta por tramos que empiezan y terminan en los extremos de la caja del contorno."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    anchors = sorted({0, xs.index(min(xs)), xs.index(max(xs)), ys.index(min(ys)), ys.index(max(ys))})
    adjusted = []
    for start, end in zip(anchors, anchors[1:] + [len(points)]):
        chain = points[start:end + 1] if end < len(points) else points[start:] + points[:1]
        if len(chain) < 3:
            adjusted.append((chain[0][0], chain[0][1], 0.0))
        else:
            adjusted.extend(ajustar_arcos(chain, cerrado=False, tol=tol)[:-1])
    return adjusted


def _fits_contour(adjusted, cut) -> bool:
    """Controla un contorno ajustado con los mismos criterios que la relectura."""
    doc = ezdxf.new("R2000")
    entity = doc.modelspace().add_lwpolyline(adjusted, format="xyb", close=True)
    try:
        ring = flatten_polyline(entity)
    except ValueError:
        return False
    if not ring.is_simple or ring.is_ccw != (cut.kind == "outer"):
        return False
    polygon = Polygon(ring)
    if not polygon.is_valid or polygon.area <= 0 or ring.hausdorff_distance(cut.ring) > PROFILE_TOL_MM:
        return False
    # Un arco puede conservar el perfil pero cambiar una cota exterior:
    # el contorno exterior tiene que conservar sus medidas exactas.
    return cut.kind == "inner" or all(abs(a - b) <= OUTER_BOUNDS_TOL_MM
                                      for a, b in zip(ring.bounds, cut.ring.bounds))


def fit_contour(cut, tolerances=TOLERANCIAS):
    """Vértices con arcos (x, y, bulge) del contorno, o None si conviene dejar sus tramos."""
    points = [tuple(p) for p in list(cut.ring.coords)[:-1]]
    if len(points) < MIN_TRAMOS:
        return None
    for tol in tolerances:
        for fit in (lambda: ajustar_arcos(points, cerrado=True, tol=tol), lambda: _fit_anchored(points, tol)):
            adjusted = fit()
            if 2 <= len(adjusted) < len(points) and _fits_contour(adjusted, cut):
                return adjusted
    return None


def _write_dxf(path: Path, result: SignResult, *, version: str, fit_arcs) -> None:
    # El exportador R12 de ezdxf convierte LWPOLYLINE a POLYLINE y conserva
    # el orden de inserción. R12 guarda las coordenadas sin declarar la unidad.
    # fit_arcs: True (todas las tolerancias), una tupla de tolerancias o False.
    tolerances = TOLERANCIAS if fit_arcs is True else (fit_arcs or ())
    doc = ezdxf.new("R2000" if version == "R12" else version)
    doc.units = 4
    for layer in LAYERS.values():
        doc.layers.add(layer)
    model = doc.modelspace()
    for cut in result.cut_paths:
        adjusted = fit_contour(cut, tolerances) if tolerances else None
        if adjusted is not None:
            model.add_lwpolyline(adjusted, format="xyb", close=True, dxfattribs={"layer": LAYERS[cut.kind]})
        else:
            model.add_lwpolyline(list(cut.ring.coords)[:-1], close=True, dxfattribs={"layer": LAYERS[cut.kind]})
    if version == "R2010":
        doc.saveas(path)
        return
    with path.open("w", encoding="cp1252") as stream:
        level = r12export.logger.level
        r12export.logger.setLevel(logging.ERROR)
        try:
            r12export.write(doc, stream)
        finally:
            r12export.logger.setLevel(level)


def export_dxf(path: Path, result: SignResult, *, version: str = "R12") -> DxfCheck:
    if version not in DXF_VERSIONS:
        raise ValueError("Elegí DXF R12 o R2010.")
    if result.export_blocker:
        raise ValueError(result.export_blocker)

    temp_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp_path = Path(stream.name)
        _write_dxf(temp_path, result, version=version, fit_arcs=True)
        try:
            check = verify_dxf(temp_path, result, version=version)
        except ValueError:
            # Algunas separaciones son menores que el desvío admisible de
            # un arco por separado: probá con arcos más ajustados y, si
            # tampoco alcanza, conservá la geometría original.
            try:
                _write_dxf(temp_path, result, version=version, fit_arcs=TOLERANCIAS_ESTRICTAS)
                check = verify_dxf(temp_path, result, version=version)
            except ValueError:
                _write_dxf(temp_path, result, version=version, fit_arcs=False)
                check = verify_dxf(temp_path, result, version=version)
        temp_path.replace(path)
        return check
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
