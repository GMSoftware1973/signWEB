"""Catálogo local de motivos vectorizados y sus condiciones de prueba."""

import json
from pathlib import Path


CATALOG = Path(__file__).resolve().parents[1] / "data" / "pictograms" / "catalogo.json"

with CATALOG.open(encoding="utf-8") as stream:
    MOTIVOS = {entry["id"]: entry for entry in json.load(stream)}
