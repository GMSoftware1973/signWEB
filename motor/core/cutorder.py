"""Orden por profundidad adaptado de orden_adentro_primero de optiMAX."""

from collections.abc import Sequence

from shapely.geometry import LinearRing, Polygon


def inside_first(rings: Sequence[LinearRing]) -> list[int]:
    polygons = [Polygon(ring) for ring in rings]
    areas = [polygon.area for polygon in polygons]
    depths = []
    for index, polygon in enumerate(polygons):
        point = polygon.representative_point()
        depths.append(sum(
            area > areas[index] and parent.contains(point)
            for parent, area in zip(polygons, areas)
        ))
    return sorted(range(len(rings)), key=depths.__getitem__, reverse=True)
