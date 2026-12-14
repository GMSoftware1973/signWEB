"""Prueba de la Etapa 0: el motor de SignForge corriendo en Chromium con Pyodide.

    python pruebas/prueba_navegador.py

Necesita: Python con las dependencias del motor (pruebas/requirements.txt), Playwright con Chromium
y acceso a cdn.jsdelivr.net (de ahí se baja Pyodide).

1. Arma dist/ y lo sirve en un puerto local.
2. Abre la página, espera que cargue el motor y anota las mediciones.
3. Con cada ejemplo: genera el cartel y exporta DXF R12, DXF R2010, SVG y PNG desde el navegador.
4. Genera lo mismo con Python de escritorio (el mismo motor/) y compara cada archivo: DXF y SVG por
   geometría (desvío máximo 0,01 mm), PNG por píxeles (máximo 0,1 % distintos).
5. Vuelve a abrir la página para medir el arranque con la caché.

Deja los archivos y resultado.json en pruebas/salida/. Sale con error si algo no coincide.
"""

import base64
from functools import partial
import http.server
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright


RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "pruebas" / "salida"
EJEMPLOS = ["OB8", "Familiar", "Monograma", "Medallon-golf", "Estancia-con-logo"]
# Ejemplo abierto y después cambiado desde el formulario: (nombre del caso, ejemplo, cambios).
EDITADOS = [("OB8-editado", "OB8", {"text": "HOLA MUNDO", "width": 420.5, "font": "Bebas Neue"})]
FORMATOS = {"dxf-r12": ".dxf", "dxf-r2010": "-R2010.dxf", "svg": ".svg", "png": ".png"}
ESPERA_MOTOR_MS = 300_000

sys.path.insert(0, str(RAIZ / "herramientas"))
sys.path.insert(0, str(RAIZ / "motor"))
sys.path.insert(0, str(RAIZ / "web" / "py"))


def servir(carpeta: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    class Silencioso(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Silencioso, directory=str(carpeta)))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, servidor.server_address[1]


def lanzar(p):
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    opciones = {"proxy": {"server": proxy, "bypass": "127.0.0.1,localhost"}} if proxy else {}
    if os.environ.get("SIGNWEB_CHROMIUM"):  # Un Chromium ya instalado, en vez del de Playwright.
        opciones["executable_path"] = os.environ["SIGNWEB_CHROMIUM"]
    return p.chromium.launch(**opciones)


def esperar_motor(pagina) -> None:
    pagina.wait_for_function("window.signweb && (window.signweb.listo || window.signweb.errorInicio)",
                             timeout=ESPERA_MOTOR_MS)
    error = pagina.evaluate("window.signweb.errorInicio")
    if error:
        raise SystemExit("El motor no cargó en el navegador: " + error)


def generar_en_navegador(pagina, nombre: str, cambios: dict | None = None) -> dict:
    datos = pagina.evaluate("""async ([nombre, cambios]) => {
        const texto = await (await fetch(`ejemplos/${nombre}.sfg`)).text();
        await window.signweb.abrir(texto, nombre);
        const t0 = performance.now();
        if (cambios) {
            // Como lo haría una persona: escribe en el formulario (con coma decimal) y toca Generar.
            for (const [campo, valor] of Object.entries(cambios)) {
                document.getElementById(campo).value = typeof valor === "number" ? String(valor).replace(".", ",") : valor;
            }
            await window.signweb.generar();
        }
        return { ...window.signweb.ultimo, total_ms: performance.now() - t0, svg: undefined };
    }""", [nombre, cambios])
    archivos = {}
    for formato in FORMATOS:
        archivos[formato] = pagina.evaluate("""async (formato) => {
            const { bytes, ms } = await window.signweb.pedir("exportar", formato);
            let binario = "";
            for (let i = 0; i < bytes.length; i += 0x8000) {
                binario += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
            }
            return { b64: btoa(binario), ms };
        }""", formato)
    datos["archivos"] = archivos
    return datos


def generar_en_escritorio(nombre: str, cambios: dict | None = None) -> dict:
    """El mismo motor/, con el Python de esta máquina."""
    import puente

    texto = (RAIZ / "ejemplos" / f"{nombre}.sfg").read_text(encoding="utf-8")
    puente.abrir_sfg(texto)
    if cambios:
        puente.cambiar(json.dumps(cambios))
    datos = json.loads(puente.generar())
    datos["archivos"] = {formato: bytes(puente.exportar(formato)) for formato in FORMATOS}
    return datos


TOLERANCIA_MM = 0.01  # Desvío máximo admitido entre navegador y escritorio (la mesa no ve 0,01 mm).
TOLERANCIA_PIXELES = 0.001  # Fracción de píxeles distintos admitida en el PNG.


def _leer_dxf(contenido: bytes):
    import ezdxf

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as archivo:
        archivo.write(contenido)
    try:
        return list(ezdxf.readfile(archivo.name).modelspace())
    finally:
        os.unlink(archivo.name)


def comparar_dxf(web: bytes, pc: bytes) -> tuple[float, str]:
    """Desvío máximo entre contornos (Hausdorff, con los arcos aplanados). El DXF lleva la fecha de
    creación, así que nunca es idéntico byte a byte."""
    from core.dxf import flatten_polyline

    a, b = _leer_dxf(web), _leer_dxf(pc)
    if [(e.dxftype(), e.dxf.layer) for e in a] != [(e.dxftype(), e.dxf.layer) for e in b]:
        return float("inf"), "otra cantidad, tipo o capa de entidades"
    desvio = max(flatten_polyline(x).hausdorff_distance(flatten_polyline(y)) for x, y in zip(a, b))
    vertices = (sum(len(e.vertices) if e.dxftype() == "POLYLINE" else len(e) for e in a),
                sum(len(e.vertices) if e.dxftype() == "POLYLINE" else len(e) for e in b))
    return desvio, f"{len(a)} contornos, {vertices[0]} / {vertices[1]} vértices"


def comparar_svg(web: bytes, pc: bytes) -> tuple[float, str]:
    import re

    def puntos(contenido):
        return [[tuple(map(float, par.split(","))) for par in re.findall(r"-?[\d.e+-]+,-?[\d.e+-]+", d)]
                for d in re.findall(r' d="([^"]+)"', contenido.decode("utf-8"))]

    a, b = puntos(web), puntos(pc)
    if [len(c) for c in a] != [len(c) for c in b]:
        return float("inf"), "otra cantidad de trazos o puntos"
    desvio = max((abs(p - q) for ca, cb in zip(a, b) for pa, pb in zip(ca, cb) for p, q in zip(pa, pb)), default=0)
    return desvio, f"{len(a)} trazos"


def comparar_png(web: bytes, pc: bytes) -> tuple[float, str]:
    from io import BytesIO
    from PIL import Image, ImageChops

    a, b = Image.open(BytesIO(web)).convert("L"), Image.open(BytesIO(pc)).convert("L")
    if a.size != b.size:
        return float("inf"), f"tamaño {a.size} / {b.size}"
    distintos = sum(1 for v in ImageChops.difference(a, b).getdata() if v)
    return distintos / (a.width * a.height), f"{a.width} × {a.height}, {distintos} píxeles distintos"


def comparar(nombre: str, web: dict, escritorio: dict) -> tuple[list[str], dict]:
    problemas, detalle = [], {}
    for clave in ("ancho", "alto", "contornos", "puentes", "avisos", "bloqueo"):
        if web[clave] != escritorio[clave]:
            problemas.append(f"{nombre}: {clave} distinto ({web[clave]!r} en la web, {escritorio[clave]!r} en escritorio)")
    for formato, sufijo in FORMATOS.items():
        en_web = base64.b64decode(web["archivos"][formato]["b64"])
        en_pc = escritorio["archivos"][formato]
        (SALIDA / "navegador" / (nombre + sufijo)).write_bytes(en_web)
        (SALIDA / "escritorio" / (nombre + sufijo)).write_bytes(en_pc)
        if formato == "png":
            diferencia, texto = comparar_png(en_web, en_pc)
            mal = diferencia > TOLERANCIA_PIXELES
        else:
            diferencia, texto = (comparar_svg if formato == "svg" else comparar_dxf)(en_web, en_pc)
            mal = diferencia > TOLERANCIA_MM
        detalle[formato] = {"identico": en_web == en_pc, "diferencia": diferencia, "detalle": texto}
        if mal:
            problemas.append(f"{nombre}: el {formato} del navegador se aparta del de escritorio ({diferencia}; {texto})")
    return problemas, detalle


def main() -> int:
    from armar import armar

    for carpeta in ("navegador", "escritorio"):
        (SALIDA / carpeta).mkdir(parents=True, exist_ok=True)
    dist = armar()
    servidor, puerto = servir(dist)
    url = f"http://127.0.0.1:{puerto}/index.html"
    resultado = {"ejemplos": {}, "problemas": []}
    try:
        with sync_playwright() as p:
            navegador = lanzar(p)
            contexto = navegador.new_context(accept_downloads=True)
            pagina = contexto.new_page()
            errores = []
            pagina.on("pageerror", lambda e: errores.append(str(e)))
            t0 = time.perf_counter()
            pagina.goto(url)
            esperar_motor(pagina)
            resultado["arranque_s"] = round(time.perf_counter() - t0, 2)
            resultado["descarga"] = pagina.evaluate("window.signweb.descarga")
            casos = [(nombre, nombre, None) for nombre in EJEMPLOS] + EDITADOS
            for nombre, ejemplo, cambios in casos:
                web = generar_en_navegador(pagina, ejemplo, cambios)
                escritorio = generar_en_escritorio(ejemplo, cambios)
                resultado["ejemplos"][nombre] = {
                    "motor_web_ms": web["ms"], "motor_escritorio_ms": escritorio["ms"],
                    "total_web_ms": round(web["total_ms"]),
                    "exportar_ms": {f: web["archivos"][f]["ms"] for f in FORMATOS},
                    "bloqueo": web["bloqueo"], "avisos": web["avisos"],
                }
                problemas, detalle = comparar(nombre, web, escritorio)
                resultado["ejemplos"][nombre]["comparacion"] = detalle
                resultado["problemas"] += problemas
            resultado["mediciones_pagina"] = pagina.evaluate("window.signweb.mediciones")
            pagina.screenshot(path=str(SALIDA / "pagina.png"), full_page=True)

            # Segunda visita: Pyodide y las ruedas ya están en la caché del navegador.
            segunda = contexto.new_page()
            t0 = time.perf_counter()
            segunda.goto(url)
            esperar_motor(segunda)
            resultado["arranque_con_cache_s"] = round(time.perf_counter() - t0, 2)
            resultado["descarga_con_cache"] = segunda.evaluate("window.signweb.descarga")
            resultado["errores_js"] = errores
            navegador.close()
    finally:
        servidor.shutdown()
    resultado["problemas"] += [f"Error de JavaScript: {e}" for e in resultado.get("errores_js", [])]
    (SALIDA / "resultado.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    if resultado["problemas"]:
        print(f"\n{len(resultado['problemas'])} problemas")
        return 1
    print(f"\nOK: {len(EJEMPLOS) + len(EDITADOS)} casos × {len(FORMATOS)} formatos coinciden entre el navegador y escritorio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
