"""Generación de carteles calados o en relieve, en mm y sin interfaz."""

from shapely import affinity, remove_repeated_points
from shapely.errors import GEOSException
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

from core.bridges import apply_axes, apply_manual, bridge_in_board, join_relief
from core.cutorder import inside_first
from core.fabricability import check_fabricability
from core.figuras import artwork_viewport, frame_shape, in_viewport
from core.geometria import _poligonos, con_puentes
from core.logo import logo_placement
from core.pictograms import pictogram_placement
from core.spec import CutPath, Issue, LogoSpec, SignResult, SignSpec, TextLayerSpec, component_status, graphic_key
from core.templates import get_template
from core.typography import compose_text


def _fit(geometry, bounds, width, height, *, scale=None):
    x0, y0, x1, y1 = geometry.bounds
    left, bottom, right, top = bounds
    factor = min((right - left) * width / (x1 - x0), (top - bottom) * height / (y1 - y0))
    if scale is not None:
        if scale > factor * (1 + 1e-12):
            return None, factor
        factor = scale
    scaled = affinity.scale(geometry, factor, factor, origin="center")
    return affinity.translate(
        scaled, (left + right) * width / 2 - (x0 + x1) / 2,
        (bottom + top) * height / 2 - (y0 + y1) / 2,
    ), factor


def _pose(geometry, angle, offset, origin="center"):
    x0, y0, x1, y1 = geometry.bounds
    if origin != "center":
        cx, cy = origin
        half_width = max(abs(x0 - cx), abs(x1 - cx))
        half_height = max(abs(y0 - cy), abs(y1 - cy))
        x0, x1 = cx - half_width, cx + half_width
        y0, y1 = cy - half_height, cy + half_height
    frame = Polygon([(x0, y1), (x1, y1), (x1, y0), (x0, y0)])
    dx, dy = offset
    transformed_frame = affinity.translate(affinity.rotate(frame, angle, origin=origin), dx, dy)
    transformed = geometry
    if angle:
        transformed = affinity.rotate(transformed, angle, origin=origin)
    if dx or dy:
        transformed = affinity.translate(transformed, dx, dy)
    return transformed, tuple(transformed_frame.exterior.coords)[:-1]


def _main_text(spec, template, rail_top, bounds):
    width, height = spec.width, spec.height
    text, cap_units = compose_text(spec.text, spec.font, shaping=spec.shaping, tracking_percent=spec.tracking_percent)
    scale = None if spec.cap_height_mm is None else spec.cap_height_mm / cap_units
    fitted, factor = _fit(text, bounds, width, height, scale=scale)
    if fitted is None:
        maximum = f"{cap_units * factor:.2f}".replace(".", ",")
        raise ValueError(f"El texto no entra con ese alto de mayúscula. Máximo para este cartel: {maximum} mm.")
    if rail_top and not spec.subtitle.strip() and template.ornament is None:
        base = min(rail_top * .80, height - (fitted.bounds[3] - fitted.bounds[1]))
        fitted = affinity.translate(fitted, yoff=base - fitted.bounds[1])
    if spec.text_scale_pct != 100:
        scale = spec.text_scale_pct / 100
        fitted = affinity.scale(fitted, scale, scale, origin="center")
    return fitted, cap_units * factor * spec.text_scale_pct / 100


def _artwork(spec, template, rail_top, envelope, viewport, hidden):
    width, height = spec.width, spec.height
    main_box, sub_box = template.text_box, template.subtitle_box
    has_text = bool(spec.text.strip())
    if has_text and spec.subtitle.strip() and sub_box is None:
        x0, y0, x1, y1 = main_box
        span = y1 - y0
        sub_box = (x0, y0, x1, y0 + 0.26 * span)
        main_box = (x0, y0 + 0.35 * span, x1, y1)
    shapes, frames = {}, {}
    cap_height, text_height = 0.0, 0.0
    if has_text:
        try:
            fitted, cap_height = _main_text(spec, template, rail_top, in_viewport(main_box, viewport))
            text_height = fitted.bounds[3] - fitted.bounds[1]
            shapes["text"], frames["text"] = _pose(
                fitted, spec.text_rotation, (spec.text_offset[0] * width, spec.text_offset[1] * height))
        except (ValueError, GEOSException):
            if "text" not in hidden:
                raise
    if spec.subtitle.strip():
        try:
            subtitle, _ = compose_text(spec.subtitle, spec.subtitle_font or spec.font, shaping=spec.shaping,
                                       tracking_percent=spec.tracking_percent)
            subtitle = _fit(subtitle, in_viewport(sub_box if sub_box is not None else main_box, viewport), width, height)[0]
            if spec.subtitle_scale_pct != 100:
                scale = spec.subtitle_scale_pct / 100
                subtitle = affinity.scale(subtitle, scale, scale, origin="center")
            shapes["subtitle"], frames["subtitle"] = _pose(
                subtitle, spec.subtitle_rotation, (spec.subtitle_offset[0] * width, spec.subtitle_offset[1] * height))
        except (ValueError, GEOSException):
            if "subtitle" not in hidden:
                raise
    if spec.template_ornament and template.ornament is not None and not any(
            isinstance(layer, LogoSpec) and layer.replace_ornament and graphic_key(i) not in hidden
            for i, layer in enumerate(spec.graphics)):
        ornament, _ = _fit(template.ornament(), in_viewport(template.ornament_box, viewport), width, height)
        if spec.ornament_scale_pct != 100:
            scale = spec.ornament_scale_pct / 100
            ornament = affinity.scale(ornament, scale, scale, origin="center")
        shapes["ornament"], frames["ornament"] = _pose(
            ornament, spec.ornament_rotation, (spec.ornament_offset[0] * width, spec.ornament_offset[1] * height))
    overlaps = []
    for index, layer in enumerate(spec.graphics):
        key = graphic_key(index)
        placement = (logo_placement if isinstance(layer, LogoSpec) else
                     _text_placement if isinstance(layer, TextLayerSpec) else pictogram_placement)
        try:
            graphic, center, shift = placement(layer, width, height)
        except (ValueError, OSError, GEOSException):
            if key in hidden:
                continue
            raise
        posed, frames[key] = _pose(graphic, layer.rotation, shift, origin=center)
        if key not in hidden:
            for other_key, other in shapes.items():
                if other_key not in hidden:
                    overlap = posed.intersection(other)
                    if overlap.area > .1:
                        overlaps.append(overlap)
        shapes[key] = posed
    components = tuple((key, shapes[key]) for key in frames)
    layout = tuple((key, shape.bounds) for key, shape in components)
    issues = []
    artwork = unary_union([shape for key, shape in shapes.items() if key not in hidden])
    if not artwork.is_empty and not envelope.contains_properly(artwork):
        inner = envelope.buffer(-min(.01, width * .01, height * .01))
        issues.append(Issue("OUTSIDE_FRAME", "Hay elementos que sobresalen del área de diseño.",
                            artwork.difference(inner)))
        artwork = artwork.intersection(inner)
    if overlaps:
        issues.append(Issue("ARTWORK_OVERLAP", "Hay gráficos superpuestos en la composición.", unary_union(overlaps)))
    return artwork, cap_height, text_height, layout, tuple(frames.items()), components, issues


def _text_placement(layer, width, height):
    shape, _ = compose_text(layer.text, layer.font, shaping=layer.shaping, tracking_percent=layer.tracking_percent)
    x0, y0, x1, y1 = shape.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    scale = layer.width_pct * width / (100 * (x1 - x0))
    return (affinity.scale(shape, scale, scale, origin=(cx, cy)), (cx, cy),
            (layer.center[0] * width - cx, layer.center[1] * height - cy))


def _mounting(spec, template, plate, rail_top):
    if not spec.mounting_holes:
        return None, ()
    width, height = spec.width, spec.height
    short_side = min(width, height)
    diameter = spec.hole_diameter_mm or min(8.0, short_side * 0.06)
    count = spec.mounting_count
    if rail_top:
        diameter = spec.hole_diameter_mm or min(diameter, rail_top * 0.56)
    diameters = [(spec.mounting_diameters[i] if i < len(spec.mounting_diameters) else None) or diameter
                 for i in range(count)]
    biggest = max(diameters)
    support = box(0, 0, width, rail_top) if rail_top else plate
    if count != 2:
        centers = _custom_mounting_centers(count, support, biggest, rail_top)
    elif rail_top:
        offset, y = width * .09, rail_top / 2
        centers = [Point(x, y) for x in (offset, width - offset)]
    elif spec.frame is not None:
        # Igual que agujeros_marco de optiMAX: proyectar al perímetro seguro.
        x0, y0, x1, y1 = plate.bounds
        margin = max(biggest * .6, min(x1 - x0, y1 - y0) * .10)
        inner = plate.buffer(-margin)
        if inner.is_empty:
            raise ValueError("El marco no deja espacio para los agujeros. Reducí el diámetro.")
        y = (y0 + y1) / 2 if template.side_holes else y1
        centers = [nearest_points(inner.boundary, Point(x, y))[0] for x in (x0, x1)]
    else:
        if template.side_holes:
            offset, y = width * .09, height * (.53 if template.frame != "stake" else .57)
        else:
            offset = short_side * 0.10
            y = height - offset
        centers = [Point(x, y) for x in (offset, width - offset)]
    circles = tuple((d, center.buffer(d / 2, quad_segs=32)) for d, center in zip(diameters, centers))
    if (not all(support.contains_properly(hole) for _, hole in circles)
            or any(not hole.disjoint(other) for i, (_, hole) in enumerate(circles) for _, other in circles[:i])):
        raise ValueError("Las perforaciones no entran o se pisan. Reducí la cantidad o el diámetro.")
    return diameter, circles


def _custom_mounting_centers(count, support, diameter, rail_top):
    x0, y0, x1, y1 = support.bounds
    if rail_top:
        inset = max(diameter * .6, (x1 - x0) * .09)
        if x1 - x0 <= 2 * inset:
            raise ValueError("Las perforaciones no entran en el riel. Reducí el diámetro.")
        if count == 1:
            return [Point((x0 + x1) / 2, rail_top / 2)]
        return [Point(x0 + inset + (x1 - x0 - 2 * inset) * i / (count - 1), rail_top / 2)
                for i in range(count)]
    margin = max(diameter * .6, min(x1 - x0, y1 - y0) * .075)
    parts = _poligonos(support.buffer(-margin))
    if not parts:
        raise ValueError("El marco no deja espacio para las perforaciones. Reducí el diámetro.")
    ring = max(parts, key=lambda part: part.area).exterior
    origin = ring.project(Point((x0 + x1) / 2, y1))
    return [ring.interpolate((origin + i * ring.length / count) % ring.length) for i in range(count)]


def _decorative_cut(plate, short_side):
    inset = short_side * .045
    width = short_side * .016
    outer = plate.buffer(-inset, join_style=2)
    inner = plate.buffer(-(inset + width), join_style=2)
    return outer.difference(inner)


def _component_bridge_axes(spec, frames, components, width, *, relief):
    size = spec.width, spec.height
    for option in spec.component_bridges:
        if option.key not in components:
            continue
        for i, bridge in enumerate(option.manual, 1):
            posed = bridge_in_board(bridge, frames[option.key], size)
            points = [(x * size[0], y * size[1]) for x, y in (posed.start, posed.end)]
            owner = components[option.key].buffer(.001) if relief else components[option.key]
            yield points, option.width_mm or width, owner, f"{i} del objeto"


def _automatic_bridge_settings(spec, components, width):
    overrides = {item.key: item for item in spec.component_bridges
                 if any(value is not None for value in (item.automatic, item.mode, item.width_mm))}
    if not overrides.keys() & components.keys():
        return None
    default = spec.automatic_bridges, width, spec.bridge_mode
    front_to_back = tuple(reversed(components.items()))

    def resolve(zone):
        # Un calado compartido sigue al objeto que aporta más material alrededor de la isla.
        # En un empate tiene prioridad el objeto que está delante.
        scores = ((shape.intersection(zone).area, key) for key, shape in front_to_back
                  if shape.intersects(zone))
        area, key = max(scores, key=lambda item: item[0], default=(0, None))
        entry = overrides.get(key) if area > 0 else None
        if entry is None:
            return default
        return (default[0] if entry.automatic is None else entry.automatic,
                entry.width_mm or width, entry.mode or spec.bridge_mode)

    return resolve


def _cutout(spec, plate, artwork, mounting, width, frames, components, settings, on_bridge):
    if spec.border:
        artwork = artwork.union(_decorative_cut(plate, min(spec.width, spec.height)))
    if not artwork.is_empty and not plate.contains_properly(artwork):
        raise ValueError("Los calados se salen del marco. Revisá el texto y las medidas.")
    allowed = plate.difference(mounting)
    manual_material, manual, issues = apply_manual(
        allowed.difference(artwork), allowed, spec.manual_bridges, (spec.width, spec.height), width)
    on_bridge(manual, width)
    manual_material, local, local_issues = apply_axes(
        manual_material, allowed, _component_bridge_axes(spec, frames, components, width, relief=False),
        restrict_cutout=True, on_bridge=on_bridge)
    manual.extend(local)
    issues.extend(local_issues)
    if manual:
        artwork = artwork.difference(unary_union(manual))
    if spec.automatic_bridges or settings is not None:
        per_island = (lambda island: settings(island.boundary.buffer(.01))) if settings is not None else None
        holes, auto = con_puentes(artwork, width, spec.bridge_mode, por_isla=per_island, on_bridge=on_bridge)
        cutout = unary_union(holes)
        if any(part.intersection(cutout).area <= 0 for part in _poligonos(artwork)):
            raise ValueError("Algún calado desaparece al agregar los puentes. Revisá las medidas o el ancho de puente.")
        # Sustraer en una sola operación conserva el orden histórico de los perfiles.
        return plate.difference(unary_union([*holes, *_poligonos(mounting)])), cutout, manual + auto, issues
    return manual_material, artwork, manual, issues


def _relief(spec, plate, artwork, mounting, rail_top, width, frames, components, settings, on_bridge):
    envelope = box(0, 0, spec.width, spec.height)
    allowed = envelope.difference(mounting)
    support = box(0, 0, spec.width, rail_top)
    if spec.border or spec.frame is not None:
        support = support.union(plate.difference(plate.buffer(-min(spec.width, spec.height) * .055, join_style=2)))
    material = support.union(artwork).intersection(allowed)
    material, bridges, issues = apply_manual(material, allowed, spec.manual_bridges,
                                              (spec.width, spec.height), width)
    on_bridge(bridges, width)
    material, local, local_issues = apply_axes(
        material, allowed, _component_bridge_axes(spec, frames, components, width, relief=True), on_bridge=on_bridge)
    bridges.extend(local)
    issues.extend(local_issues)
    if spec.automatic_bridges or settings is not None:
        def part_width(part):
            enabled, span, _ = settings(part)
            return span if enabled else None
        material, connections = join_relief(material, allowed, width,
                                            part_width=part_width if settings is not None else None,
                                            anchor=support if settings is not None else None, on_bridge=on_bridge)
        bridges.extend(connections)
    cutout = unary_union([Polygon(ring) for part in _poligonos(material) for ring in part.interiors])
    return material, cutout, bridges, issues


def generate(spec: SignSpec) -> SignResult:
    template = get_template(spec.template)
    width = spec.bridge_width_mm or max(3.0, 1.5 * spec.thickness)
    plate = frame_shape(spec.frame or template.frame, spec.width, spec.height)
    rail_top = (min(spec.height * .18, max(spec.height * .08, spec.thickness * 2, width))
                if spec.mode == "relief" else 0)
    envelope = box(0, 0, spec.width, spec.height) if rail_top else plate
    viewport = artwork_viewport(plate, spec.width, spec.height, spec.frame)
    hidden = component_status(spec.layer_states, spec.groups, "hidden")
    artwork, cap_height, text_height, layout, frames, components, layout_issues = _artwork(
        spec, template, rail_top, envelope, viewport, hidden)
    visible = {key: shape for key, shape in components if key not in hidden}
    settings = _automatic_bridge_settings(spec, visible, width)
    thin_bridges = []

    def on_bridge(regions, span):
        if span < spec.thickness:
            thin_bridges.extend(regions)

    diameter, mounting = _mounting(spec, template, plate, rail_top)
    holes = unary_union([hole for _, hole in mounting])
    if rail_top:
        geometry, cutout, bridges, issues = _relief(spec, plate, artwork, holes, rail_top, width,
                                                   dict(frames), visible, settings, on_bridge)
    else:
        geometry, cutout, bridges, issues = _cutout(spec, plate, artwork, holes, width,
                                                   dict(frames), visible, settings, on_bridge)
    material = MultiPolygon(_poligonos(remove_repeated_points(geometry)))
    if material.is_empty or not material.is_valid:
        raise ValueError("El cartel no genera contornos válidos con esas medidas.")
    paths = []
    for polygon in material.geoms:
        polygon = orient(polygon, sign=1)
        paths.extend(CutPath(ring, "inner") for ring in polygon.interiors)
        paths.append(CutPath(polygon.exterior, "outer"))
    order = inside_first([path.ring for path in paths])
    if len(material.geoms) > 1:
        islands = sorted(material.geoms, key=lambda part: part.area, reverse=True)[1:]
        issues.insert(0, Issue("ISLAND_UNRESOLVED", f"Quedaron {len(islands)} zonas de chapa sin unir.",
                               unary_union(islands)))
    issues.extend(layout_issues)
    if not rail_top:
        merged = [hole for _, hole in mounting if hole.intersection(cutout).area > 1e-7]
        if merged:
            issues.append(Issue("MOUNTING_OVERLAP", "Una perforación de fijación se une a otro calado.",
                                unary_union(merged)))
    issues.extend(check_fabricability(material, cutout, bridges, spec.thickness, width,
                                      mounting=mounting, thin_bridges=thin_bridges))
    return SignResult(material, tuple(paths[i] for i in order), tuple(bridges), tuple(issues),
                      cap_height, text_height, width, (spec.width, spec.height), diameter, layout, frames, components,
                      hidden, mounting)
