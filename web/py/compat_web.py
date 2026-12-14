"""Ajustes para que el motor dé en el navegador lo mismo que en Windows, sin tocar motor/.

Pyodide 314 trae shapely 2.1.2 con GEOS 3.12.1; la versión de escritorio usa GEOS 3.13.
Se aplican al importar este módulo (puente.py lo importa antes que el motor).
"""

import shapely
from shapely.geometry import LinearRing, LineString


def _como_linea(geometria):
    return LineString(geometria.coords) if isinstance(geometria, LinearRing) else geometria


def _hausdorff(self, other, densify=None):
    # Con GEOS 3.12.1 (WebAssembly), la distancia de Hausdorff entre dos LinearRing da mal:
    # dos anillos idénticos de 300 × 120 dan 323,1 en vez de 0. Con LineString da bien, y el
    # conjunto de puntos es el mismo (el anillo ya repite el primer punto al final).
    # core/dxf.py la usa para verificar el DXF exportado.
    return float(shapely.hausdorff_distance(_como_linea(self), _como_linea(other), densify=densify))


LinearRing.hausdorff_distance = _hausdorff
