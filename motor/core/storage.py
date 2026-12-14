"""Lectura y escritura de proyectos SignForge versionados."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from core.spec import (
    SCHEMA, ComponentBridges, ComponentGroup, LayerState, LocalBridge, LogoSpec, ManualBridge, PictogramSpec,
    SignSpec, TextLayerSpec,
)
from core.templates import get_template
from core.typography import FONTS


LEGACY_FIELDS = {"template", "text", "width", "height", "thickness", "mounting_holes"}
PHASE2_FIELDS = LEGACY_FIELDS | {"font", "cap_height_mm", "shaping", "bridge_mode", "bridge_width_mm"}
PHASE12_FIELDS = SignSpec.__dataclass_fields__.keys() - {"component_bridges"}
PHASE11_FIELDS = PHASE12_FIELDS - {"ornament_offset", "ornament_scale_pct", "ornament_rotation"}
PHASE10_FIELDS = PHASE11_FIELDS - {"template_ornament"}
PHASE9_FIELDS = PHASE10_FIELDS - {"layer_states", "mounting_count", "mounting_diameters"}
PHASE7_FIELDS = PHASE9_FIELDS - {"groups"}
PHASE6_FIELDS = PHASE7_FIELDS - {"layers"}
PHASE5_FIELDS = PHASE6_FIELDS - {"text_scale_pct", "subtitle_scale_pct", "text_rotation", "subtitle_rotation"}
PHASE4_FIELDS = PHASE5_FIELDS - {"frame", "subtitle_font"}
PHASE3_FIELDS = PHASE4_FIELDS - {"logo", "text_offset", "subtitle_offset"}


def load_project(path: Path) -> SignSpec:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    field_sets = {"signforge/1": LEGACY_FIELDS, "signforge/2": PHASE2_FIELDS, "signforge/3": PHASE3_FIELDS,
                  "signforge/4": PHASE4_FIELDS, "signforge/5": PHASE5_FIELDS, "signforge/6": PHASE6_FIELDS,
                  "signforge/7": PHASE7_FIELDS,
                  "signforge/8": PHASE9_FIELDS, "signforge/9": PHASE9_FIELDS,
                  "signforge/10": PHASE10_FIELDS, "signforge/11": PHASE11_FIELDS, "signforge/12": PHASE12_FIELDS,
                  SCHEMA: SignSpec.__dataclass_fields__.keys()}
    if (not isinstance(data, dict) or not isinstance(data.get("schema"), str)
            or data["schema"] not in field_sets or data.get("units") != "mm"):
        raise ValueError("El archivo no es un proyecto SignForge compatible en mm.")
    fields = {key: value for key, value in data.items() if key not in ("schema", "units")}
    if fields.keys() != field_sets[data["schema"]]:
        raise ValueError("Faltan datos del cartel o hay campos desconocidos.")
    if data["schema"] == "signforge/1":
        fields["shaping"] = False
    if "ornament_offset" in fields:
        if not isinstance(fields["ornament_offset"], list):
            raise ValueError("La posición guardada del adorno es inválida.")
        fields["ornament_offset"] = tuple(fields["ornament_offset"])
    if "manual_bridges" in fields:
        try:
            fields["manual_bridges"] = tuple(
                ManualBridge(tuple(item["start"]), tuple(item["end"])) for item in fields["manual_bridges"]
            )
        except (TypeError, KeyError):
            raise ValueError("La lista de puentes manuales es inválida.") from None
    if "component_bridges" in fields:
        try:
            if not isinstance(fields["component_bridges"], list):
                raise TypeError
            fields["component_bridges"] = tuple(
                ComponentBridges(**{**item, "manual": tuple(
                    LocalBridge(tuple(bridge["start"]), tuple(bridge["end"])) for bridge in item["manual"]
                )}) for item in fields["component_bridges"]
            )
        except (TypeError, KeyError):
            raise ValueError("Los puentes por objeto guardados son inválidos.") from None
    if "logo" in fields:
        try:
            for key in ("text_offset", "subtitle_offset"):
                fields[key] = tuple(fields[key])
            if fields["logo"] is not None:
                fields["logo"] = _layer(fields["logo"], LogoSpec)
            if "layers" in fields:
                if not isinstance(fields["layers"], list):
                    raise TypeError
                fields["layers"] = tuple(_layer(item) for item in fields["layers"])
        except (TypeError, KeyError):
            raise ValueError("El gráfico PNG o su posición guardada son inválidos.") from None
    if "groups" in fields:
        try:
            if not isinstance(fields["groups"], list):
                raise TypeError
            groups = fields["groups"]
            if any(not isinstance(item, dict) or not isinstance(item.get("members"), list) for item in groups):
                raise TypeError
            fields["groups"] = tuple(ComponentGroup(**{**item, "members": tuple(item["members"])}) for item in groups)
        except TypeError:
            raise ValueError("La lista de grupos guardada es inválida.") from None
    if "layer_states" in fields:
        try:
            if not isinstance(fields["layer_states"], list) or not isinstance(fields["mounting_diameters"], list):
                raise TypeError
            fields["layer_states"] = tuple(LayerState(**item) for item in fields["layer_states"])
            fields["mounting_diameters"] = tuple(fields["mounting_diameters"])
        except TypeError:
            raise ValueError("Los estados de capas o las perforaciones guardadas son inválidos.") from None
    spec = SignSpec(**fields)
    get_template(spec.template)
    _check_fonts(spec)
    return spec


def _layer(data, cls=None):
    if not isinstance(data, dict):
        raise TypeError
    kind = cls or (PictogramSpec if "icon" in data else TextLayerSpec if "text" in data else LogoSpec)
    return kind(**{**data, "center": tuple(data["center"])})


def save_project(path: Path, spec: SignSpec) -> None:
    get_template(spec.template)
    _check_fonts(spec)
    data = {"schema": SCHEMA, "units": "mm", **asdict(spec)}
    if not spec.component_bridges:
        data["schema"] = "signforge/12"
        del data["component_bridges"]
    temp_path = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temp_path = Path(stream.name)
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
        temp_path.replace(path)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def _check_fonts(spec):
    fonts = [spec.font, *(layer.font for layer in spec.layers if isinstance(layer, TextLayerSpec))]
    if spec.subtitle_font is not None:
        fonts.append(spec.subtitle_font)
    if any(font not in FONTS for font in fonts):
        raise ValueError("La fuente del proyecto no está disponible.")
