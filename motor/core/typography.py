"""Composición OpenType con HarfBuzz y geometría de glifos de optiMAX."""

from functools import lru_cache
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.ttLib import TTFont
from shapely import affinity
from shapely.ops import unary_union
import uharfbuzz as hb

from core.geometria import _pen, _relleno, contornos_texto


FONT_DIR = Path(__file__).resolve().parents[1] / "data" / "fonts"
FONTS = {
    "Archivo Black": "ArchivoBlack-Regular.ttf",
    "Alfa Slab One": "AlfaSlabOne-Regular.ttf",
    "Anton": "Anton-Regular.ttf",
    "Bebas Neue": "BebasNeue-Regular.ttf",
    "Black Ops One": "BlackOpsOne-Regular.ttf",
    "Bree Serif": "BreeSerif-Regular.ttf",
    "DM Serif Display": "DMSerifDisplay-Regular.ttf",
    "Lilita One": "LilitaOne-Regular.ttf",
    "Limelight": "Limelight-Regular.ttf",
    "Lobster": "Lobster-Regular.ttf",
    "Montserrat ExtraBold": "Montserrat-ExtraBold.ttf",
    "Oleo Script Bold": "OleoScript-Bold.ttf",
    "Pacifico": "Pacifico-Regular.ttf",
    "Rye": "Rye-Regular.ttf",
    "Saira Stencil One": "SairaStencilOne-Regular.ttf",
    "Sniglet ExtraBold": "Sniglet-ExtraBold.ttf",
}


@lru_cache(maxsize=len(FONTS))
def _font(name):
    if name not in FONTS:
        raise ValueError("Elegí una fuente disponible.")
    path = FONT_DIR / FONTS[name]
    font = TTFont(path)
    hb_font = hb.Font(hb.Face(path.read_bytes()))
    hb.ot_font_set_funcs(hb_font)
    return font, font.getGlyphSet(), hb_font


def cap_height(font, glyphs):
    """Métrica OpenType usada por optiMAX, con el alto de la H como respaldo."""
    height = getattr(font.get("OS/2"), "sCapHeight", 0) or 0
    if height > 0:
        return height
    glyph = font.getBestCmap().get(ord("H"))
    if glyph is not None:
        pen = BoundsPen(glyphs)
        glyphs[glyph].draw(pen)
        if pen.bounds and pen.bounds[3] > pen.bounds[1]:
            return pen.bounds[3] - pen.bounds[1]
    raise ValueError("La fuente no define una altura de mayúscula válida.")


def shape_run(font_name, text, *, features=None, tracking_percent=0.0):
    font, _, hb_font = _font(font_name)
    buffer = hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(hb_font, buffer, features)
    glyphs, missing = [], []
    x = y = 0
    previous_cluster = None
    spacing = font["head"].unitsPerEm * tracking_percent / 100
    for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
        if previous_cluster is not None and info.cluster != previous_cluster:
            x += spacing
        previous_cluster = info.cluster
        if info.codepoint == 0:
            missing.append(text[info.cluster])
        else:
            glyphs.append((font.getGlyphName(info.codepoint), x + position.x_offset, y + position.y_offset))
        x += position.x_advance
        y += position.y_advance
    return glyphs, missing


@lru_cache(maxsize=768)
def _glyph_outline(font_name, name):
    font, glyphs, _ = _font(font_name)
    pen = _pen(glyphs, font["head"].unitsPerEm / 200)
    glyphs[name].draw(pen)
    return _relleno(pen.anillos)


def compose_text(text, font_name, *, shaping=True, tracking_percent=0.0):
    font, glyphs, _ = _font(font_name)
    text = text.strip()
    if shaping:
        positions, missing = shape_run(font_name, text, tracking_percent=tracking_percent)
        outlines = []
        for name, x, y in positions:
            glyph = _glyph_outline(font_name, name)
            if glyph is not None:
                outlines.append(affinity.translate(glyph, x, y))
        geometry = unary_union(outlines)
    else:
        # Los proyectos /1 conservan el avance y espaciado con los que se guardaron.
        rings, missing = contornos_texto(
            text, glyphs, font.getBestCmap(), font["head"].unitsPerEm, font["hmtx"],
            tracking_percent=tracking_percent)
        geometry = _relleno(rings)
    if missing:
        raise ValueError("La fuente no tiene estos caracteres: " + " ".join(dict.fromkeys(missing)))
    if geometry is None or geometry.is_empty:
        raise ValueError("Escribí un texto con contornos para calar.")
    return geometry, cap_height(font, glyphs)
