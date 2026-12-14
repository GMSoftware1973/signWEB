"""Genera las miniaturas SVG de los modelos y los marcos en web/miniaturas/ con el motor de motor/.

    python herramientas/miniaturas.py

Se corre de nuevo después de sincronizar el motor (los archivos generados van al repo, así el sitio
se arma sin instalar el motor). Necesita las dependencias de pruebas/requirements.txt.
"""

from pathlib import Path
import sys


RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "web" / "miniaturas"
sys.path.insert(0, str(RAIZ / "motor"))

from core.figuras import FRAMES, frame_shape  # noqa: E402
from core.pictograms import PICTOGRAMS, pictogram_shape  # noqa: E402
from core.pipeline import generate  # noqa: E402
from core.templates import TEMPLATES  # noqa: E402


def svg(geometria, lado=200.0) -> str:
    """Geometría escalada a `lado` en su medida más larga, con 1 decimal (alcanza para una miniatura)."""
    x0, y0, x1, y1 = geometria.bounds
    escala = lado / max(x1 - x0, y1 - y0)
    ancho, alto = (x1 - x0) * escala, (y1 - y0) * escala
    partes = []
    for poligono in getattr(geometria, "geoms", [geometria]):
        for anillo in (poligono.exterior, *poligono.interiors):
            simple = anillo.simplify(.15 / escala)
            puntos = " ".join(f"{(x - x0) * escala:.1f},{(y1 - y) * escala:.1f}" for x, y in list(simple.coords)[:-1])
            partes.append(f"M{puntos}Z")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho:.1f} {alto:.1f}">'
            f'<path fill="#2d3740" fill-rule="evenodd" d="{"".join(partes)}"/></svg>\n')


def main():
    for carpeta, piezas in (
        ("modelos", {clave: generate(t.default).material for clave, t in TEMPLATES.items()}),
        ("marcos", {clave: frame_shape(clave, 300, 200) for clave in FRAMES.values()}),
        ("pictogramas", {clave: pictogram_shape(clave) for clave in PICTOGRAMS}),
    ):
        destino = DESTINO / carpeta
        destino.mkdir(parents=True, exist_ok=True)
        for viejo in destino.glob("*.svg"):
            viejo.unlink()
        for clave, geometria in piezas.items():
            (destino / f"{clave}.svg").write_text(svg(geometria), encoding="utf-8")
        print(f"{len(piezas)} miniaturas en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
