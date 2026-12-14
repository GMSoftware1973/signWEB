"""Correcciones geométricas que se aceptan tras regenerar y comparar."""

from dataclasses import replace

from shapely.errors import GEOSException

from core.fabricability import minimum_hole
from core.pipeline import generate


def _score(result):
    warnings = [issue for issue in result.issues if issue.code != "ISLAND_UNRESOLVED"]
    marked_area = sum(issue.geometry.area for issue in warnings if issue.geometry is not None)
    return len(result.material.geoms) - 1, len(warnings), round(marked_area, 3)


def autocorrect(spec, *, allow_resize=False):
    """Devuelve el proyecto corregido, la geometría verificada y los cambios aceptados."""
    result = generate(spec)
    changes = []

    def consider(candidate, message):
        nonlocal spec, result
        try:
            trial = generate(candidate)
        except (ValueError, GEOSException):
            return
        if _score(trial) < _score(result):
            spec, result = candidate, trial
            changes.append(message)

    if result.has_islands and not spec.automatic_bridges:
        consider(replace(spec, automatic_bridges=True), "Activé los puentes automáticos.")
    if result.has_islands and spec.bridge_mode != "2":
        consider(replace(spec, bridge_mode="2"), "Probé dos puentes por isla.")
    target_bridge = max(3.0, spec.thickness, 1.5 * spec.thickness)
    if result.bridge_width_mm < target_bridge and (result.has_islands or
            any(issue.code in ("THIN_BRIDGE", "NARROW_WEB") for issue in result.issues)):
        consider(replace(spec, bridge_width_mm=target_bridge), f"Ajusté el ancho de puente a {target_bridge:g} mm.")
    if result.hole_diameter_mm is not None and result.hole_diameter_mm < minimum_hole(spec.thickness):
        target_hole = minimum_hole(spec.thickness)
        consider(replace(spec, hole_diameter_mm=target_hole), f"Ajusté los agujeros a Ø {target_hole:g} mm.")
    if spec.mode == "cutout" and any(issue.code == "NARROW_WEB" for issue in result.issues):
        base = spec
        starting_count = len(changes)
        for increment in (3, 6, 10):
            target = min(100, base.tracking_percent + increment)
            consider(replace(base, tracking_percent=target), f"Aumenté el espaciado a {target:g} %.")
            if not any(issue.code == "NARROW_WEB" for issue in result.issues):
                break
        if len(changes) > starting_count:
            changes[starting_count:] = changes[-1:]
    if allow_resize and result.issues:
        base = spec
        for factor in (1.15, 1.30):
            if max(base.width, base.height) * factor > 1e6:
                break
            candidate = replace(base, width=round(base.width * factor, 2), height=round(base.height * factor, 2))
            consider(candidate, f"Aumenté el tamaño a {candidate.width:g} × {candidate.height:g} mm.")
            if not result.issues:
                break
    return spec, result, tuple(changes)
