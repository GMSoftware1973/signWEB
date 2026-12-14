"""SVG a escala real con perfiles nominales cerrados y orden de corte."""

from itertools import groupby
from pathlib import Path
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET

from core.spec import SignResult


SVG_NS = "http://www.w3.org/2000/svg"


def _number(value):
    return format(value, ".15g")


def export_svg(path: Path, result: SignResult) -> None:
    if result.export_blocker:
        raise ValueError(result.export_blocker)
    x0, y0, x1, y1 = result.bbox
    w, h = _number(x1 - x0), _number(y1 - y0)
    root = ET.Element("svg", xmlns=SVG_NS, width=w + "mm", height=h + "mm", viewBox=f"0 0 {w} {h}",
                      fill="none", stroke="black", attrib={"stroke-width": "0.1"})
    seen = {}
    for kind, cuts in groupby(result.cut_paths, key=lambda cut: cut.kind):
        seen[kind] = seen.get(kind, 0) + 1
        suffix = "" if seen[kind] == 1 else f"_{seen[kind]}"
        group = ET.SubElement(root, "g", id=f"cut_{kind}{suffix}")
        for cut in cuts:
            points = [f"{_number(x - x0)},{_number(y1 - y)}" for x, y in list(cut.ring.coords)[:-1]]
            ET.SubElement(group, "path", d="M " + " L ".join(points) + " Z")
    tree = ET.ElementTree(root)
    ET.indent(tree)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            tree.write(stream, encoding="utf-8", xml_declaration=True)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
