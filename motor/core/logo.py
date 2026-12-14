"""Vectorización PNG adaptada de desarrollos/logo.py y foto.py de optiMAX."""

from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union

from core.geometria import _poligonos
from core.spec import MAX_LOGO_PAYLOAD, LogoSpec


def _check_png(image):
    if image.format != "PNG" or getattr(image, "n_frames", 1) != 1:
        raise ValueError("Elegí un archivo PNG de una sola imagen.")
    if image.width * image.height > 20_000_000:
        raise ValueError("El PNG supera los 20 megapíxeles. Reducí su tamaño para importarlo.")


def load_logo(path: Path) -> LogoSpec:
    try:
        with Image.open(path) as image:
            _check_png(image)
            rgba = image.convert("RGBA")
    except (OSError, Image.DecompressionBombError):
        raise ValueError("No se pudo abrir el PNG.") from None
    for side in (1400, 900, 700):
        rgba.thumbnail((side, side), Image.Resampling.LANCZOS)
        with BytesIO() as buffer:
            rgba.save(buffer, format="PNG", optimize=True)
            payload = b64encode(buffer.getvalue()).decode("ascii")
        if len(payload) <= MAX_LOGO_PAYLOAD:
            return LogoSpec(path.stem, payload)
    raise ValueError("El PNG es demasiado grande para guardarlo en el proyecto.")


def _foreground(cv2, rgba, mode, adjustment, color):
    alpha = rgba[:, :, 3]
    visible = alpha >= 128
    transparent = bool((alpha < 250).any())
    rgb = np.ascontiguousarray(rgba[:, :, :3])
    if mode == "auto" and transparent:
        return alpha >= np.clip(128 + adjustment, 1, 254)
    if mode in ("dark", "light"):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        if not visible.any():
            return visible
        samples = np.where(visible, gray, 255).astype(np.uint8)
        otsu, _ = cv2.threshold(samples, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        dark = gray <= np.clip(otsu + adjustment, 0, 254)
        return visible & (dark if mode == "dark" else ~dark)
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    if mode == "color":
        rgb_color = np.array([[list(bytes.fromhex(color[1:]))]], dtype=np.uint8)
        target = cv2.cvtColor(rgb_color, cv2.COLOR_RGB2LAB)[0, 0]
        distance = np.linalg.norm(lab - target, axis=2)
        return visible & (distance <= max(1, 32 + adjustment))
    edge = np.concatenate([lab[:2].reshape(-1, 3), lab[-2:].reshape(-1, 3),
                           lab[:, :2].reshape(-1, 3), lab[:, -2:].reshape(-1, 3)])
    distance = np.linalg.norm(lab - np.median(edge, axis=0), axis=2)
    foreground = distance[distance > 20]
    threshold = max(12.0, 0.5 * float(np.percentile(foreground, 90))) if foreground.size else 20
    return distance > max(1, threshold + adjustment)


def _smooth(points, sigma):
    radius = int(3 * sigma) + 1
    weights = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    weights /= weights.sum()
    padded = np.pad(points, ((radius, radius), (0, 0)), mode="wrap")
    return np.column_stack([np.convolve(padded[:, axis], weights, "valid") for axis in (0, 1)])


@lru_cache(maxsize=8)
def _vectorize(payload, mode, adjustment, smooth, color):
    import cv2

    try:
        with Image.open(BytesIO(b64decode(payload, validate=True))) as image:
            _check_png(image)
            rgba = image.convert("RGBA")
    except (Base64Error, OSError, Image.DecompressionBombError):
        raise ValueError("El PNG del proyecto está dañado.") from None
    factor = min(4.0, 1400 / max(rgba.size))
    if factor > 1:
        rgba = rgba.resize(tuple(round(d * factor) for d in rgba.size), Image.Resampling.LANCZOS)
    mask = _foreground(cv2, np.asarray(rgba), mode, adjustment, color)
    contours, hierarchy = cv2.findContours(mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    if hierarchy is None:
        raise ValueError("El PNG no produce un dibujo. Probá otro modo o ajustá la máscara.")
    if len(contours) > 1000:
        raise ValueError("El PNG tiene demasiadas manchas. Ajustá la máscara o usá un dibujo con menos detalle.")
    hierarchy = hierarchy[0]
    sigma = smooth * max(mask.shape) / 1000

    def points(contour):
        values = contour.reshape(-1, 2).astype(float)
        if len(values) >= 8 and sigma > 0:
            values = _smooth(values, sigma)
        values[:, 1] = mask.shape[0] - values[:, 1]
        return values

    areas = []
    for index, contour in enumerate(contours):
        if hierarchy[index][3] != -1 or len(contour) < 3:
            continue
        holes, child = [], hierarchy[index][2]
        while child != -1:
            if len(contours[child]) >= 3:
                holes.append(points(contours[child]))
            child = hierarchy[child][0]
        areas.append(Polygon(points(contour), holes).buffer(0))
    geometry = unary_union(areas).buffer(.5, join_style=2).simplify(.3, preserve_topology=True)
    if geometry.is_empty:
        raise ValueError("El PNG no tiene contornos aprovechables.")
    return geometry


def logo_placement(logo: LogoSpec, width: float, height: float):
    geometry = _vectorize(logo.png, logo.mask, logo.threshold, logo.smooth, logo.color)
    x0, y0, x1, y1 = geometry.bounds
    factor = width * logo.width_pct / (100 * (x1 - x0))
    sized = affinity.scale(geometry, factor, factor, origin="center")
    filtered = unary_union([Polygon(part.exterior, [ring for ring in part.interiors if Polygon(ring).area >= logo.min_area])
                            for part in _poligonos(sized) if part.area >= logo.min_area])
    if filtered.is_empty:
        raise ValueError("El filtro de manchas quitó todo el PNG. Reducí el área mínima o agrandá el gráfico.")
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return filtered, (cx, cy), (logo.center[0] * width - cx, logo.center[1] * height - cy)


def place_logo(logo: LogoSpec, width: float, height: float):
    filtered, (cx, cy), (dx, dy) = logo_placement(logo, width, height)
    graphic = affinity.rotate(filtered, logo.rotation, origin=(cx, cy))
    return affinity.translate(graphic, dx, dy)
