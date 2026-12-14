"""Pose común de los componentes agrupados, en coordenadas del cartel."""

from dataclasses import replace
from math import cos, radians, sin

from core.spec import TEMPLATE_COMPONENTS, TEXT_SCALE_LIMITS, graphic_key, layer_width_limits


def remap_groups(groups, mapping):
    result = []
    for group in groups:
        members = tuple(key for member in group.members if (key := mapping.get(member, member)) is not None)
        if len(members) >= 2:
            result.append(replace(group, members=members))
    return tuple(result)


def remap_layer_states(states, mapping):
    return tuple(replace(state, key=key) for state in states
                 if (key := mapping.get(state.key, state.key)) is not None)


def _rotation(angle):
    c, s = cos(radians(angle)), sin(radians(angle))
    return lambda x, y: (c * x - s * y, s * x + c * y)


def group_frame(layout_frames, group):
    frames = dict(layout_frames)
    unrotate, rotate = _rotation(-group.rotation), _rotation(group.rotation)
    points = [unrotate(*point) for key in group.members for point in frames.get(key, ())]
    if not points:
        return ()
    xs, ys = zip(*points)
    left, right, bottom, top = min(xs), max(xs), min(ys), max(ys)
    return tuple(rotate(x, y) for x, y in ((left, top), (right, top), (right, bottom), (left, bottom)))


def _scale_limits(spec, key, graphic_indices):
    if key in TEMPLATE_COMPONENTS:
        low, high = TEXT_SCALE_LIMITS
        size = getattr(spec, f"{key}_scale_pct")
    else:
        layer = spec.graphics[graphic_indices[key]]
        low, high = layer_width_limits(layer)
        size = layer.width_pct
    return low / size, high / size


def group_scale_limits(spec, group, frames):
    indices = {graphic_key(i): i for i in range(len(spec.graphics))}
    limits = [_scale_limits(spec, key, indices) for key in group.members if key in frames]
    return (max(low for low, _ in limits), min(high for _, high in limits)) if limits else (1, 1)


def _wrapped(angle):
    return (angle + 180) % 360 - 180


def transform_group(spec, result, index, *, offset=(0, 0), factor=1, angle=0):
    group = spec.groups[index]
    frames = dict(result.layout_frames)
    corners = group_frame(result.layout_frames, group)
    if not corners:
        return spec
    low, high = group_scale_limits(spec, group, frames)
    factor = min(high, max(low, factor))
    pivot = tuple((a + b) / 2 for a, b in zip(corners[0], corners[2]))
    rotate = _rotation(angle)
    layers = list(spec.graphics)
    indices = {graphic_key(i): i for i in range(len(layers))}
    fields = {}
    for key in group.members:
        if key not in frames:
            continue
        frame = frames[key]
        center = tuple((a + b) / 2 for a, b in zip(frame[0], frame[2]))
        x, y = rotate(*(factor * (v - p) for v, p in zip(center, pivot)))
        delta = tuple((d + p - v) / length + off for d, p, v, length, off in
                      zip((x, y), pivot, center, result.design_size, offset))
        if key in TEMPLATE_COMPONENTS:
            low, high = TEXT_SCALE_LIMITS
            old_scale = getattr(spec, f"{key}_scale_pct")
            fields[f"{key}_offset"] = tuple(a + b for a, b in zip(getattr(spec, f"{key}_offset"), delta))
            fields[f"{key}_scale_pct"] = min(high, max(low, old_scale * factor))
            fields[f"{key}_rotation"] = _wrapped(getattr(spec, f"{key}_rotation") + angle)
        else:
            i = indices[key]
            layer = layers[i]
            low, high = layer_width_limits(layer)
            layers[i] = replace(layer, center=tuple(a + b for a, b in zip(layer.center, delta)),
                                width_pct=min(high, max(low, layer.width_pct * factor)),
                                rotation=_wrapped(layer.rotation + angle))
    updated = replace(group, rotation=_wrapped(group.rotation + angle))
    return replace(spec, logo=None, layers=tuple(layers), groups=(*spec.groups[:index], updated, *spec.groups[index + 1:]),
                   **fields)
