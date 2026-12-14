"""Copias editables de componentes para el portapapeles de SignForge."""

from dataclasses import dataclass, replace
from math import dist

from core.bridges import remap_component_bridges
from core.groups import remap_groups, remap_layer_states
from core.spec import ComponentBridges, ComponentGroup, GraphicLayer, LayerState, TextLayerSpec, graphic_key


@dataclass(frozen=True)
class ComponentClip:
    layers: tuple[GraphicLayer, ...]
    groups: tuple[ComponentGroup, ...]
    states: tuple[LayerState, ...]
    size: tuple[float, float]
    bounds: tuple[float, float, float, float]
    bridges: tuple[ComponentBridges, ...] = ()


def copy_components(spec, result, selection):
    chosen = set(selection)
    if "ornament" in chosen:
        raise ValueError("El adorno de plantilla se edita en su cartel. Desagrupalo para copiar los demás componentes.")
    bounds = {key: rect for key, rect in result.layout if key in chosen}
    if not bounds:
        raise ValueError("Seleccioná componentes visibles para copiar.")
    size = result.design_size
    frames = dict(result.layout_frames)
    graphics = {graphic_key(i): layer for i, layer in enumerate(spec.graphics)}
    layers = []
    for key in bounds:
        if key in graphics:
            layers.append(graphics[key])
            continue
        frame = frames[key]
        center = tuple((a + b) / (2 * length) for a, b, length in zip(frame[0], frame[2], size))
        font = spec.subtitle_font if key == "subtitle" and spec.subtitle_font else spec.font
        layers.append(TextLayerSpec(getattr(spec, key), font, center, 100 * dist(*frame[:2]) / size[0],
                                    getattr(spec, f"{key}_rotation"), spec.tracking_percent, spec.shaping))
    mapping = {key: graphic_key(i) for i, key in enumerate(bounds)}
    present_groups = tuple(group for group in spec.groups if chosen.issuperset(group.members))
    present_groups = remap_groups(present_groups, {key: mapping.get(key) for group in present_groups
                                                   for key in group.members})
    states = remap_layer_states(spec.layer_states, {state.key: mapping.get(state.key) for state in spec.layer_states})
    bounds_mm = tuple((min if i < 2 else max)(rect[i] for rect in bounds.values()) for i in range(4))
    bridges = remap_component_bridges(tuple(item for item in spec.component_bridges if item.key in mapping), mapping)
    return ComponentClip(tuple(layers), present_groups, states, size, bounds_mm, bridges)


def paste_components(spec, clip, step=1):
    """Pega a tamaño real, conservando la posición relativa y el orden de las capas."""
    target = spec.width, spec.height
    offsets = []
    for axis, (length, sign) in enumerate(zip(target, (1, -1))):
        low, high = -clip.bounds[axis], length - clip.bounds[axis + 2]
        if low > high + 1e-9:
            raise ValueError("La copia no entra en las medidas de este cartel.")
        offset = max(low, min(high, sign * min(8, length * .045) * step))
        if abs(offset) < 1e-10:
            offset = max(low, min(high, -sign * min(8, length * .045) * step))
        offsets.append(offset)
    clones = []
    for layer in clip.layers:
        center = tuple((value * original + offset) / length for value, original, offset, length in
                       zip(layer.center, clip.size, offsets, target))
        if not isinstance(layer, TextLayerSpec) and any(not -1e-9 <= value <= 1 + 1e-9 for value in center):
            raise ValueError("El centro de la copia quedaría fuera del cartel.")
        if not isinstance(layer, TextLayerSpec):
            center = tuple(max(0, min(1, value)) for value in center)
        clones.append(replace(layer, center=center, width_pct=layer.width_pct * clip.size[0] / target[0]))
    at = len(spec.graphics)
    selection = tuple(graphic_key(at + i) for i in range(len(clones)))
    mapping = {graphic_key(i): name for i, name in enumerate(selection)}
    groups = remap_groups(clip.groups, mapping)
    states = remap_layer_states(clip.states, mapping)
    return replace(spec, logo=None, layers=(*spec.graphics, *clones), groups=(*spec.groups, *groups),
                   layer_states=(*spec.layer_states, *states),
                   component_bridges=(*spec.component_bridges, *remap_component_bridges(clip.bridges, mapping))), selection
