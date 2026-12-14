"""Exportación de la pieza como imagen opaca de un bit por píxel."""

from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageDraw

from core.spec import SignResult


MIN_PNG_WIDTH = 64
MAX_PNG_WIDTH = 10_000
MAX_PNG_HEIGHT = 16_000
MAX_PNG_PIXELS = 32_000_000


def _png_layout(result: SignResult, width: int) -> tuple[int, int, float]:
    if type(width) is not int or not MIN_PNG_WIDTH <= width <= MAX_PNG_WIDTH:
        raise ValueError("Ingresá un ancho entero entre 64 y 10 000 píxeles.")
    x0, y0, x1, y1 = result.bbox
    if not all(isfinite(value) for value in (x0, y0, x1, y1)) or x1 <= x0 or y1 <= y0:
        raise ValueError("El cartel no tiene dimensiones válidas para exportar una imagen.")
    margin = max(1, round(width * .02))
    scale = (width - 2 * margin) / (x1 - x0)
    scaled_height = (y1 - y0) * scale
    if not isfinite(scaled_height) or scaled_height > MAX_PNG_HEIGHT:
        raise ValueError("El PNG quedaría demasiado alto. Reducí el ancho en píxeles.")
    height = max(1, round(scaled_height)) + 2 * margin
    if height > MAX_PNG_HEIGHT or width * height > MAX_PNG_PIXELS:
        raise ValueError("El PNG quedaría demasiado grande. Reducí el ancho en píxeles.")
    return margin, height, scale


def png_size(result: SignResult, width: int) -> tuple[int, int]:
    return width, _png_layout(result, width)[1]


def export_png(path: Path, result: SignResult, width: int) -> tuple[int, int]:
    if result.png_export_blocker:
        raise ValueError(result.png_export_blocker)
    margin, height, scale = _png_layout(result, width)
    x0, _, _, y1 = result.bbox
    bottom = height - margin - 1

    def pixels(ring):
        return [(min(width - margin - 1, margin + int((x - x0) * scale)),
                 min(bottom, margin + int((y1 - y) * scale))) for x, y in ring.coords]

    temporary = None
    try:
        with Image.new("1", (width, height), color=1) as image:
            draw = ImageDraw.Draw(image)
            # Del perímetro hacia adentro, para pintar también las islas dentro de los huecos.
            for cut in reversed(result.cut_paths):
                draw.polygon(pixels(cut.ring), fill=0 if cut.kind == "outer" else 1)
            with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                image.save(stream, format="PNG")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return width, height
