"""Puentes manuales y unión positiva adaptada de optiMAX."""

from dataclasses import replace

from shapely.geometry import LineString, Point
from shapely.ops import nearest_points, unary_union

from core.geometria import _poligonos
from core.spec import Issue, LocalBridge


def apply_manual(material, allowed, bridges, size, width):
    w, h = size
    axes = (([(x * w, y * h) for x, y in (bridge.start, bridge.end)], width, None, str(index))
            for index, bridge in enumerate(bridges, 1))
    return apply_axes(material, allowed, axes)


def apply_axes(material, allowed, axes, *, restrict_cutout=False, on_bridge=None):
    drawn, issues = [], []
    for (start, end), width, owner, label in axes:
        axis = LineString((start, end))
        strip = axis.buffer(width / 2, cap_style=2).intersection(allowed)
        added = strip.difference(material)
        if (not all(material.covers(Point(point)) for point in (start, end))
                or (owner is not None and axis.intersection(owner).length <= 1e-6)
                or (restrict_cutout and added.difference(owner).area > 1e-6)
                or added.area <= 1e-6):
            issues.append(Issue("MANUAL_BRIDGE_INVALID",
                                f"Puente manual {label}: cruzá el calado y apoyá ambos extremos en chapa.",
                                axis.buffer(width / 2, cap_style=2)))
            continue
        material = material.union(strip)
        parts = _poligonos(strip)
        drawn.extend(parts)
        if on_bridge is not None:
            on_bridge(parts, width)
    return material, drawn, issues


def join_relief(material, allowed, width, *, part_width=None, anchor=None, on_bridge=None):
    """Une la silueta por los puntos más cercanos, como la unión positiva de optiMAX."""
    bridges = []
    while True:
        parts = sorted(_poligonos(material), key=lambda part: -part.area)
        if len(parts) <= 1:
            break
        main = parts[0] if anchor is None else max(parts, key=lambda part: part.intersection(anchor).area)
        others = (part for part in parts if part is not main)
        for part in sorted(others, key=main.distance):
            span = width if part_width is None else part_width(part)
            if span is None:
                continue
            start, end = nearest_points(main, part)
            d = start.distance(end)
            if d <= 1e-6:
                strip = start.buffer(span / 2, quad_segs=8)
            else:
                ux, uy = (end.x - start.x) / d, (end.y - start.y) / d
                extra = span / 2 + 0.5
                strip = LineString([(start.x - ux * extra, start.y - uy * extra),
                                    (end.x + ux * extra, end.y + uy * extra)]).buffer(span / 2, cap_style=2)
            strip = strip.intersection(allowed)
            candidate = unary_union([material, strip])
            if len(_poligonos(candidate)) < len(parts):
                material = candidate
                pieces = _poligonos(strip)
                bridges.extend(pieces)
                if on_bridge is not None:
                    on_bridge(pieces, span)
                break
        else:
            break
    return material, bridges


def bridge_in_board(bridge, frame, size):
    """Proyecta extremos locales a fracciones del cartel, incluso fuera de la chapa."""
    origin, right, _, bottom = frame
    def point(uv):
        u, v = uv
        return tuple((a + u * (b - a) + v * (c - a)) / length
                     for a, b, c, length in zip(origin, right, bottom, size))
    return LocalBridge(point(bridge.start), point(bridge.end))


def bridge_in_object(bridge, frame, size):
    origin, right, _, bottom = frame
    axes = tuple(tuple(b - a for a, b in zip(origin, end)) for end in (right, bottom))
    def point(xy):
        delta = tuple(value * length - start for value, length, start in zip(xy, size, origin))
        return tuple(sum(a * b for a, b in zip(delta, axis)) / sum(value * value for value in axis)
                     for axis in axes)
    return LocalBridge(point(bridge.start), point(bridge.end))


def remap_component_bridges(entries, mapping):
    return tuple(replace(entry, key=key) for entry in entries
                 if (key := mapping.get(entry.key, entry.key)) is not None)
