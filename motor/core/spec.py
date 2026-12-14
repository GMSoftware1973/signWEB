"""Datos de proyecto. Las longitudes de esta versión se expresan en mm."""

from dataclasses import dataclass
from math import isfinite
import re
from typing import Literal

from shapely.geometry import LinearRing, MultiPolygon, Polygon
from shapely.geometry.base import BaseGeometry

from core.figuras import FRAMES

SCHEMA = "signforge/13"
EXPORT_BLOCKED = "Exportación bloqueada: quedaron islas sin unir a la chapa."
MAX_LOGO_PAYLOAD = 3_000_000
TEXT_SCALE_LIMITS = (5, 400)
TEMPLATE_COMPONENTS = ("text", "subtitle", "ornament")
LAYER_TEXT_WIDTH_LIMITS = (1e-10, 400)
MAX_MOUNTING_HOLES = 24


@dataclass(frozen=True)
class ManualBridge:
    """Extremos como fracciones del ancho y alto del diseño."""

    start: tuple[float, float]
    end: tuple[float, float]

    def __post_init__(self):
        for point in (self.start, self.end):
            if (not isinstance(point, tuple) or len(point) != 2
                    or any(type(v) not in (int, float) or not 0 <= v <= 1 for v in point)):
                raise ValueError("Los extremos del puente deben estar dentro del diseño.")
        if self.start == self.end:
            raise ValueError("El puente necesita dos extremos distintos.")


@dataclass(frozen=True)
class LocalBridge:
    """Extremos en el marco orientado del objeto. Pueden quedar fuera de su caja."""
    start: tuple[float, float]
    end: tuple[float, float]

    def __post_init__(self):
        for point in (self.start, self.end):
            if (not isinstance(point, tuple) or len(point) != 2
                    or any(type(value) not in (int, float) or not -1e9 <= value <= 1e9 for value in point)):
                raise ValueError("La posición del puente del objeto es inválida.")
        if self.start == self.end:
            raise ValueError("El puente necesita dos extremos distintos.")


@dataclass(frozen=True)
class ComponentBridges:
    key: str
    automatic: bool | None = None
    mode: str | None = None
    width_mm: float | None = None
    manual: tuple[LocalBridge, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.key, str) or (self.automatic is not None and type(self.automatic) is not bool)
                or self.mode not in (None, "auto", "1", "2")
                or (self.width_mm is not None and (type(self.width_mm) not in (int, float)
                                                  or not 0 < self.width_mm <= 1e6))
                or not isinstance(self.manual, tuple) or any(not isinstance(item, LocalBridge) for item in self.manual)):
            raise ValueError("Los ajustes de puentes del objeto son inválidos.")


def _point(point, low, high):
    if (not isinstance(point, tuple) or len(point) != 2
            or any(type(v) not in (int, float) or not low <= v <= high for v in point)):
        raise ValueError("La posición del elemento está fuera del rango del diseño.")


@dataclass(frozen=True)
class LogoSpec:
    name: str
    png: str
    center: tuple[float, float] = (.5, .74)
    width_pct: float = 23
    rotation: float = 0
    mask: str = "auto"
    threshold: float = 0
    smooth: float = 0.7
    min_area: float = 0.5
    color: str = "#000000"
    replace_ornament: bool = True

    def __post_init__(self):
        if (not isinstance(self.name, str) or not self.name or len(self.name) > 255
                or not isinstance(self.png, str) or not 0 < len(self.png) <= MAX_LOGO_PAYLOAD):
            raise ValueError("El PNG guardado es inválido o demasiado grande.")
        _point(self.center, 0, 1)
        ranges = ((self.width_pct, 1, 100), (self.rotation, -180, 180),
                  (self.threshold, -100, 100), (self.smooth, 0, 5), (self.min_area, 0, 10_000))
        if (any(type(value) not in (int, float) or not low <= value <= high for value, low, high in ranges)
                or self.mask not in ("auto", "dark", "light", "color")
                or type(self.replace_ornament) is not bool or not isinstance(self.color, str)
                or re.fullmatch(r"#[0-9A-Fa-f]{6}", self.color) is None):
            raise ValueError("Revisá el tamaño, la rotación y las opciones de vectorización del PNG.")


@dataclass(frozen=True)
class PictogramSpec:
    icon: str
    center: tuple[float, float] = (.5, .74)
    width_pct: float = 23
    rotation: float = 0

    def __post_init__(self):
        from core.pictograms import PICTOGRAMS

        _point(self.center, 0, 1)
        if (not isinstance(self.icon, str) or self.icon not in PICTOGRAMS
                or type(self.width_pct) not in (int, float) or not 1 <= self.width_pct <= 100
                or type(self.rotation) not in (int, float) or not -180 <= self.rotation <= 180):
            raise ValueError("Revisá el pictograma, su tamaño y su giro.")


@dataclass(frozen=True)
class TextLayerSpec:
    """Texto independiente de las dos líneas que define la plantilla."""

    text: str
    font: str
    center: tuple[float, float]
    width_pct: float
    rotation: float = 0
    tracking_percent: float = 0
    shaping: bool = True

    def __post_init__(self):
        _point(self.center, -1, 2)
        if (not isinstance(self.text, str) or not self.text.strip() or any(
                char.isspace() and char != " " for char in self.text)
                or not isinstance(self.font, str) or not self.font
                or type(self.shaping) is not bool
                or any(type(value) not in (int, float) or not low <= value <= high for value, low, high in (
                    (self.width_pct, *LAYER_TEXT_WIDTH_LIMITS), (self.rotation, -180, 180),
                    (self.tracking_percent, 0, 100),
                ))):
            raise ValueError("Revisá el contenido, la fuente y las medidas del texto copiado.")


GraphicLayer = LogoSpec | PictogramSpec | TextLayerSpec


def layer_width_limits(layer):
    return LAYER_TEXT_WIDTH_LIMITS if isinstance(layer, TextLayerSpec) else (1, 100)


def graphic_key(index: int) -> str:
    # Se conserva la clave del primer gráfico para los consumidores del núcleo.
    return "logo" if index == 0 else f"graphic:{index}"


@dataclass(frozen=True)
class LayerState:
    key: str
    name: str = ""
    hidden: bool = False
    locked: bool = False

    def __post_init__(self):
        if not isinstance(self.key, str):
            raise ValueError("La capa del proyecto es inválida.")
        _validate_layer_state(self.name, self.hidden, self.locked)


def _validate_layer_state(name, hidden, locked):
    if (not isinstance(name, str) or len(name) > 64 or any(ord(char) < 32 for char in name)
            or type(hidden) is not bool or type(locked) is not bool):
        raise ValueError("El nombre o el estado de la capa es inválido.")


def component_status(states, groups, attribute):
    keys = {state.key for state in states if getattr(state, attribute)}
    keys.update(key for group in groups if getattr(group, attribute) for key in group.members)
    return frozenset(keys)


@dataclass(frozen=True)
class ComponentGroup:
    members: tuple[str, ...]
    rotation: float = 0
    name: str = ""
    hidden: bool = False
    locked: bool = False

    def __post_init__(self):
        _validate_layer_state(self.name, self.hidden, self.locked)
        if (not isinstance(self.members, tuple) or len(self.members) < 2
                or any(not isinstance(key, str) for key in self.members)
                or len(set(self.members)) != len(self.members)
                or type(self.rotation) not in (int, float) or not -180 <= self.rotation <= 180):
            raise ValueError("El grupo de componentes es inválido.")


@dataclass(frozen=True)
class SignSpec:
    template: str = "rectangular"
    text: str = "OB8"
    width: float = 300.0
    height: float = 120.0
    thickness: float = 2.0
    mounting_holes: bool = True
    font: str = "Archivo Black"
    cap_height_mm: float | None = None
    shaping: bool = True
    bridge_mode: str = "auto"
    bridge_width_mm: float | None = None
    mode: str = "cutout"
    subtitle: str = ""
    border: bool = False
    automatic_bridges: bool = True
    manual_bridges: tuple[ManualBridge, ...] = ()
    hole_diameter_mm: float | None = None
    tracking_percent: float = 0.0
    logo: LogoSpec | None = None
    text_offset: tuple[float, float] = (0, 0)
    subtitle_offset: tuple[float, float] = (0, 0)
    frame: str | None = None
    subtitle_font: str | None = None
    text_scale_pct: float = 100
    subtitle_scale_pct: float = 100
    text_rotation: float = 0
    subtitle_rotation: float = 0
    layers: tuple[GraphicLayer, ...] = ()
    groups: tuple[ComponentGroup, ...] = ()
    layer_states: tuple[LayerState, ...] = ()
    mounting_count: int = 2
    mounting_diameters: tuple[float | None, ...] = ()
    template_ornament: bool = True
    ornament_offset: tuple[float, float] = (0, 0)
    ornament_scale_pct: float = 100
    ornament_rotation: float = 0
    component_bridges: tuple[ComponentBridges, ...] = ()

    @property
    def graphics(self) -> tuple[GraphicLayer, ...]:
        """Capas de atrás hacia adelante, incluida la representación anterior."""
        return (self.logo,) if self.logo is not None else self.layers

    def __post_init__(self):
        if not isinstance(self.template, str):
            raise ValueError("La plantilla del proyecto es inválida.")
        if not isinstance(self.text, str):
            raise ValueError("Escribí el texto del cartel.")
        if len(self.text.splitlines()) > 1 or any(ch.isspace() and ch != " " for ch in self.text):
            raise ValueError("Escribí el texto en una sola línea.")
        for value, label in (
            (self.width, "ancho"),
            (self.height, "alto"),
            (self.thickness, "espesor"),
        ):
            if type(value) not in (int, float) or not 0 < value <= 1e6 or not isfinite(value):
                raise ValueError(f"Ingresá un {label} válido en mm.")
        if type(self.mounting_holes) is not bool:
            raise ValueError("La opción de agujeros de fijación es inválida.")
        if not isinstance(self.font, str) or type(self.shaping) is not bool:
            raise ValueError("Las opciones tipográficas del proyecto son inválidas.")
        if self.subtitle_font is not None and (
            not isinstance(self.subtitle_font, str) or not self.subtitle_font.strip()
        ):
            raise ValueError("La fuente del texto secundario es inválida.")
        if self.frame is not None and self.frame not in FRAMES.values():
            raise ValueError("El marco seleccionado no está disponible.")
        if self.bridge_mode not in ("auto", "1", "2"):
            raise ValueError("Elegí la cantidad de puentes por isla.")
        if self.mode not in ("cutout", "relief"):
            raise ValueError("Elegí calado o relieve.")
        if not isinstance(self.subtitle, str) or any(ch.isspace() and ch != " " for ch in self.subtitle):
            raise ValueError("Escribí el texto secundario en una sola línea.")
        if type(self.border) is not bool or type(self.automatic_bridges) is not bool or type(self.template_ornament) is not bool:
            raise ValueError("Las opciones de composición son inválidas.")
        if type(self.tracking_percent) not in (int, float) or not 0 <= self.tracking_percent <= 100:
            raise ValueError("Ingresá un espaciado extra entre 0 y 100 %.")
        _point(self.text_offset, -1, 1)
        _point(self.subtitle_offset, -1, 1)
        _point(self.ornament_offset, -1, 1)
        if any(type(value) not in (int, float) or not low <= value <= high for value, low, high in (
            (self.text_scale_pct, *TEXT_SCALE_LIMITS), (self.subtitle_scale_pct, *TEXT_SCALE_LIMITS),
            (self.ornament_scale_pct, *TEXT_SCALE_LIMITS),
            (self.text_rotation, -180, 180), (self.subtitle_rotation, -180, 180), (self.ornament_rotation, -180, 180),
        )):
            raise ValueError("Revisá el tamaño o el giro de los componentes de la plantilla.")
        if self.logo is not None and not isinstance(self.logo, LogoSpec):
            raise ValueError("El gráfico PNG del proyecto es inválido.")
        if not isinstance(self.manual_bridges, tuple) or any(
            not isinstance(bridge, ManualBridge) for bridge in self.manual_bridges
        ):
            raise ValueError("La lista de puentes manuales es inválida.")
        if (not isinstance(self.layers, tuple) or (self.logo is not None and self.layers)
                or any(not isinstance(layer, (LogoSpec, PictogramSpec, TextLayerSpec)) for layer in self.layers)):
            raise ValueError("La lista de capas gráficas del proyecto es inválida.")
        if not isinstance(self.groups, tuple) or any(not isinstance(group, ComponentGroup) for group in self.groups):
            raise ValueError("La lista de grupos del proyecto es inválida.")
        allowed = {*TEMPLATE_COMPONENTS, *(graphic_key(i) for i in range(len(self.graphics)))}
        if (not isinstance(self.component_bridges, tuple)
                or any(not isinstance(item, ComponentBridges) or item.key not in allowed for item in self.component_bridges)
                or len({item.key for item in self.component_bridges}) != len(self.component_bridges)):
            raise ValueError("Los puentes hacen referencia a objetos repetidos o ausentes.")
        if (not isinstance(self.layer_states, tuple)
                or any(not isinstance(state, LayerState) or state.key not in allowed for state in self.layer_states)
                or len({state.key for state in self.layer_states}) != len(self.layer_states)):
            raise ValueError("Los estados de capas del proyecto son inválidos.")
        for group in self.groups:
            if not allowed.issuperset(group.members):
                raise ValueError("El grupo contiene componentes repetidos o ausentes.")
            allowed.difference_update(group.members)
        if type(self.mounting_count) is not int or not 1 <= self.mounting_count <= MAX_MOUNTING_HOLES:
            raise ValueError(f"Ingresá entre 1 y {MAX_MOUNTING_HOLES} agujeros de fijación.")
        if (not isinstance(self.mounting_diameters, tuple) or len(self.mounting_diameters) > self.mounting_count
                or any(value is not None and (type(value) not in (int, float) or not 0 < value <= 1e6)
                       for value in self.mounting_diameters)):
            raise ValueError("Ingresá diámetros de fijación positivos en mm.")
        for value, label in (
            (self.cap_height_mm, "alto de mayúscula"),
            (self.bridge_width_mm, "ancho de puente"),
            (self.hole_diameter_mm, "diámetro de agujero"),
        ):
            if value is not None and (type(value) not in (int, float) or not 0 < value <= 1e6):
                raise ValueError(f"Ingresá un {label} válido en mm o dejalo vacío para usar el valor automático.")


@dataclass(frozen=True)
class CutPath:
    ring: LinearRing
    kind: Literal["inner", "outer"]


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    geometry: BaseGeometry | None = None


@dataclass(frozen=True)
class SignResult:
    material: MultiPolygon
    cut_paths: tuple[CutPath, ...]
    bridges: tuple[Polygon, ...]
    issues: tuple[Issue, ...]
    cap_height_mm: float
    text_height_mm: float
    bridge_width_mm: float
    design_size: tuple[float, float]
    hole_diameter_mm: float | None = None
    layout: tuple[tuple[str, tuple[float, float, float, float]], ...] = ()
    layout_frames: tuple[tuple[str, tuple[tuple[float, float], ...]], ...] = ()
    layout_artwork: tuple[tuple[str, Polygon | MultiPolygon], ...] = ()
    hidden_layers: frozenset[str] = frozenset()
    mounting_holes: tuple[tuple[float, Polygon], ...] = ()

    @property
    def has_islands(self) -> bool:
        return len(self.material.geoms) > 1

    @property
    def export_blocker(self) -> str:
        if self.has_islands:
            return EXPORT_BLOCKED
        return self.png_export_blocker

    @property
    def png_export_blocker(self) -> str:
        if any(issue.code == "OUTSIDE_FRAME" for issue in self.issues):
            return "Exportación bloqueada: ubicá todos los elementos dentro del área de diseño."
        if any(issue.code == "MOUNTING_OVERLAP" for issue in self.issues):
            return "Exportación bloqueada: una perforación se une a otro calado."
        return ""

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return self.material.bounds
