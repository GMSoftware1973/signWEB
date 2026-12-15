"""Prueba del editor web: el motor de SignForge corriendo en Chromium con Pyodide.

    python pruebas/prueba_navegador.py

Necesita: Python con las dependencias del motor (pruebas/requirements.txt), Playwright con Chromium
y acceso a cdn.jsdelivr.net (de ahí se baja Pyodide).

1. Arma dist/ y lo sirve en un puerto local.
2. Abre la página, espera que cargue el motor y anota las mediciones.
3. Con cada ejemplo: genera el cartel y exporta DXF R12, DXF R2010, SVG y PNG desde el navegador.
4. Genera lo mismo con Python de escritorio (el mismo motor/) y compara cada archivo: DXF y SVG por
   geometría (desvío máximo 0,01 mm), PNG por píxeles (máximo 0,1 % distintos).
5. Recorre el editor (modelo, marco, campos, fuente, avisos, corrección, guardar, exportar).
6. Vuelve a abrir la página para medir el arranque con la caché.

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


def editar_como_persona(pagina, cambios: dict) -> None:
    """Escribe en el formulario como lo haría una persona (coma decimal; la fuente con su selector) y
    espera que la página recalcule sola."""
    for campo, valor in cambios.items():
        # Primero la pestaña de la columna izquierda donde está el campo.
        pagina.evaluate("""(campo) => {
            const el = document.querySelector(`[data-campo="${campo}"], [data-fuente="${campo}"]`);
            const hoja = el && el.closest('#hojas details');
            if (hoja && !hoja.open) document.querySelector(`[data-pestana="${hoja.dataset.hoja}"]`).click();
        }""", campo)
        if campo in ("font", "subtitle_font"):
            pagina.click(f'[data-fuente="{campo}"] > button')
            pagina.click(f'[data-fuente="{campo}"] li:text-is("{valor}")')
        else:
            texto = str(valor).replace(".", ",") if isinstance(valor, float) else str(valor)
            pagina.fill(f'[data-campo="{campo}"]', texto)
    pagina.wait_for_timeout(450)  # la página espera 350 ms después de la última tecla
    pagina.evaluate("window.signweb.esperar()")


def exportar_en_navegador(pagina) -> dict:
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
    return archivos


def generar_en_navegador(pagina, nombre: str, cambios: dict | None = None) -> dict:
    pagina.evaluate("""async (nombre) => {
        const texto = await (await fetch(`ejemplos/${nombre}.sfg`)).text();
        await window.signweb.abrir(texto, nombre);
    }""", nombre)
    t0 = time.perf_counter()
    if cambios:
        editar_como_persona(pagina, cambios)
    datos = pagina.evaluate("({ ...window.signweb.ultimo, svg: undefined })")
    datos["total_ms"] = (time.perf_counter() - t0) * 1000
    datos["archivos"] = exportar_en_navegador(pagina)
    return datos


def probar_interfaz(pagina) -> list[str]:
    """Recorrido del editor: modelo, marco, campos, fuente, avisos, corrección, guardar y exportar."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Interfaz: " + texto)

    datos = lambda: pagina.evaluate("window.signweb.datos")
    ultimo = lambda: pagina.evaluate("({ ...window.signweb.ultimo, svg: undefined })")
    esperar = lambda: pagina.evaluate("window.signweb.esperar()")
    pagina.on("dialog", lambda d: d.accept())

    # Pestañas de la columna izquierda: 8 íconos cuadrados en 4 × 2, una hoja abierta a la vez.
    cajas = pagina.evaluate("""[...document.querySelectorAll('#pestanas [data-pestana]')]
        .map((b) => { const r = b.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })""")
    revisar(len(cajas) == 8, f"hay {len(cajas)} pestañas en lugar de 8")
    revisar(len({round(c[1]) for c in cajas}) == 2 and len({round(c[0]) for c in cajas}) == 4, "las pestañas no forman 4 × 2")
    revisar(all(abs(c[2] - c[3]) <= 1 for c in cajas), "las pestañas no son cuadradas")
    for clave in ("marco", "corte", "texto"):
        pagina.click(f'[data-pestana="{clave}"]')
        abiertas = pagina.evaluate("[...document.querySelectorAll('#hojas details')].filter((d) => d.open)"
                                   ".map((d) => d.dataset.hoja)")
        revisar(abiertas == [clave], f"la pestaña {clave} abrió {abiertas}")
    revisar(pagina.is_visible("#btn-rendimiento") and not pagina.is_visible("#mediciones"),
            "Rendimiento no quedó como ícono en la barra")
    pagina.click("#btn-rendimiento")
    revisar(pagina.is_visible("#mediciones"), "el ícono de Rendimiento no abre las mediciones")
    pagina.click("#dialogo-rendimiento [data-cerrar]")

    # Reglas en mm alrededor de la vista previa.
    reglas = pagina.evaluate("window.signweb.reglas")
    revisar(bool(reglas) and reglas["paso"] > 0, "no se dibujaron las reglas")

    # Zoom: + acerca, Ajustar vuelve al cartel entero.
    caja = lambda: [float(v) for v in pagina.get_attribute("#lienzo svg", "viewBox").split()]
    entero = caja()
    pagina.click("#zoom-mas")
    revisar(caja()[2] < entero[2] - 1, "el botón + no acercó la vista")
    pagina.click("#zoom-ajustar")
    revisar(all(abs(a - b) < .01 for a, b in zip(caja(), entero)), f"Ajustar no volvió al cartel entero: {caja()} vs {entero}")

    # Opciones propias de SignWEB: radio de las puntas y ancho del borde decorativo (van en «signweb» del .sfg).
    pagina.click('[data-pestana="marco"]')
    pagina.fill('[data-campo="radio_puntas"]', "20")
    pagina.wait_for_timeout(450)
    esperar()
    pagina.click('[data-pestana="modelo"]')
    pagina.check('[data-campo="border"]')
    esperar()
    pagina.fill('[data-campo="ancho_borde"]', "2,5")
    pagina.wait_for_timeout(450)
    esperar()
    revisar(datos()["radio_puntas"] == 20 and datos()["ancho_borde"] == 2.5, "no se aplicaron radio y ancho del borde")
    guardado = pagina.evaluate("""async () => new TextDecoder().decode((await window.signweb.pedir("guardar_sfg")).bytes)""")
    revisar(json.loads(guardado).get("signweb") == {"radio_puntas": 20, "ancho_borde": 2.5},
            "el .sfg no guardó las opciones de SignWEB")
    pagina.click('[data-pestana="marco"]')
    pagina.fill('[data-campo="radio_puntas"]', "0")
    pagina.click('[data-pestana="modelo"]')
    pagina.fill('[data-campo="ancho_borde"]', "")
    pagina.uncheck('[data-campo="border"]')
    pagina.wait_for_timeout(450)
    esperar()

    # Perforaciones de fijación: cada una se elige y se arrastra sola; «Volver a su lugar» las devuelve.
    caja = pagina.locator('[data-elemento="agujero:1"] polygon').bounding_box()
    revisar(caja is not None, "las perforaciones no se pueden elegir en la vista")
    if caja:
        cx, cy = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
        pagina.mouse.move(cx, cy)
        pagina.mouse.down()
        pagina.mouse.move(cx - 60, cy + 30, steps=8)
        pagina.mouse.up()
        pagina.wait_for_timeout(100)
        esperar()
        corridos = datos()["agujeros"]
        revisar(len(corridos) == 2 and corridos[0] == [0, 0] and corridos[1][0] < -5 and corridos[1][1] < -5,
                f"arrastrar la perforación 2 no la movió sola: {corridos}")
        pagina.keyboard.press("ArrowRight")
        esperar()
        revisar(abs(datos()["agujeros"][1][0] - corridos[1][0] - 1) < .01, "la flecha no movió la perforación 1 mm")
        revisar(not ultimo().get("bloqueo"), "mover la perforación bloqueó la exportación")
        pagina.click('[data-pestana="marco"]')
        pagina.click("#btn-agujeros-lugar")
        esperar()
        revisar(datos()["agujeros"] == [], "«Volver a su lugar» no devolvió las perforaciones")

    # Para llenar los campos de todas las hojas, se abren todas a la vez.
    pagina.evaluate("document.querySelectorAll('#panel details').forEach((d) => { d.open = true; })")

    # Modelo desde la galería (categoría distinta de «Todos»).
    pagina.click("#btn-modelo")
    pagina.click("#dialogo-galeria .categorias button:nth-child(3)")
    boton = pagina.locator("#dialogo-galeria .grilla button").nth(1)
    nombre_modelo = boton.inner_text()
    boton.click()
    pagina.wait_for_function("!document.getElementById('dialogo-galeria').open")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(pagina.inner_text("#nombre-modelo") == nombre_modelo, f"no cambió al modelo {nombre_modelo!r}")
    revisar("<path" in pagina.inner_html("#lienzo"), "la vista previa quedó vacía al cambiar de modelo")

    # Marco desde la galería.
    pagina.click("#btn-marco")
    pagina.click("#dialogo-galeria .categorias button:nth-child(2)")
    marco = pagina.locator("#dialogo-galeria .grilla button:not([aria-current])").first
    nombre_marco = marco.inner_text()
    marco.click()
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["frame"] and pagina.inner_text("#nombre-marco").startswith(nombre_marco),
            f"no cambió al marco {nombre_marco!r}")

    # Número con coma decimal, fuera de rango y con letras.
    editar_como_persona(pagina, {"width": 512.5, "text": "PRUEBA"})
    revisar(datos()["width"] == 512.5 and datos()["text"] == "PRUEBA", "no tomó el ancho con coma o el texto")
    revisar(abs(ultimo()["ancho"] - 512.5) < 0.01, f"el cartel no mide 512,5 de ancho ({ultimo()['ancho']})")
    pagina.fill('[data-campo="width"]', "abc")
    revisar(pagina.locator('.numero:has([data-campo="width"]).invalido').count() == 1, "«abc» no se marcó como inválido")
    revisar("número" in pagina.inner_text("#estado"), "«abc» no avisó")
    pagina.fill('[data-campo="width"]', "99999")
    revisar("entre" in pagina.inner_text("#estado"), "un ancho fuera de rango no avisó")
    pagina.fill('[data-campo="width"]', "400")
    pagina.wait_for_timeout(450)
    esperar()
    revisar(datos()["width"] == 400, "no volvió a tomar un ancho válido")

    # Botones − / + y campo automático (vacío = automático).
    antes = datos()["thickness"]
    pagina.click('.numero:has([data-campo="thickness"]) button[aria-label="Más"]')
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["thickness"] > antes, "el botón + no subió el espesor")
    pagina.fill('[data-campo="cap_height_mm"]', "")
    pagina.wait_for_timeout(450)
    esperar()
    revisar(datos()["cap_height_mm"] is None, "vaciar la mayúscula no la dejó en automático")
    revisar(pagina.get_attribute('[data-campo="cap_height_mm"]', "placeholder").startswith("Auto ("),
            "el campo automático no muestra el valor calculado")

    # Arrastrar el texto con el mouse y moverlo con las flechas.
    caja = pagina.locator('#lienzo [data-elemento="text"] polygon').bounding_box()
    revisar(caja is not None, "el texto no se puede elegir en la vista previa")
    if caja:
        antes = datos()
        x, y = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
        pagina.mouse.move(x, y)
        pagina.mouse.down()
        pagina.mouse.move(x + 30, y + 10, steps=5)
        pagina.mouse.move(x + 60, y + 20, steps=5)
        pagina.mouse.up()
        pagina.wait_for_timeout(100)
        esperar()
        despues = datos()
        revisar(despues["text_dx"] > antes["text_dx"] and despues["text_dy"] < antes["text_dy"],
                f"arrastrar a la derecha y abajo no movió el texto ({antes['text_dx']}, {antes['text_dy']} → "
                f"{despues['text_dx']}, {despues['text_dy']})")
        nueva = pagina.locator('#lienzo [data-elemento="text"] polygon').bounding_box()
        movido = nueva["x"] + nueva["width"] / 2 - x
        revisar(abs(movido - 60) < 3 + 8, f"el texto quedó corrido {movido:.1f} px en vez de 60 px (± imán de 8 px)")
        revisar(pagina.locator('#lienzo [data-elemento="text"].elegido').count() == 1, "el texto no quedó elegido")
        dy = despues["text_dy"]
        pagina.keyboard.press("ArrowUp")
        pagina.keyboard.press("ArrowUp")
        pagina.wait_for_timeout(100)
        esperar()
        esperado = dy + 2 * 100 / despues["height"]
        revisar(abs(datos()["text_dy"] - esperado) < 0.02,
                f"dos flechas arriba no subieron 2 mm ({dy} → {datos()['text_dy']}, esperaba {esperado:.2f})")
        pagina.click('[data-restablecer="text"]')
        pagina.wait_for_timeout(100)
        esperar()
        revisar(datos()["text_dx"] == 0 and datos()["text_dy"] == 0, "«Restablecer posición» no volvió al centro")

        # Imán: soltar el texto a 5 px del centro lo deja centrado.
        caja = pagina.locator('#lienzo [data-elemento="text"] polygon').bounding_box()
        x, y = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
        pagina.mouse.move(x, y)
        pagina.mouse.down()
        pagina.mouse.move(x + 40, y, steps=4)
        pagina.mouse.move(x + 5, y, steps=4)
        revisar(pagina.locator("#lienzo .guias line").count() >= 1, "no se ve la guía del imán")
        pagina.mouse.up()
        pagina.wait_for_timeout(100)
        esperar()
        revisar(datos()["text_dx"] == 0, f"el imán no dejó el texto centrado (Despl. X = {datos()['text_dx']})")

        # Manija de una esquina: alejarla 1,5 veces del centro agranda el texto 1,5 veces.
        escala = datos()["text_scale_pct"]
        pagina.locator('#lienzo [data-elemento="text"] polygon').click()
        manija = pagina.locator('#lienzo .manijas [data-manija="escalar"]').nth(2).bounding_box()
        caja = pagina.locator('#lienzo [data-elemento="text"] polygon').bounding_box()
        cx, cy = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
        mx, my = manija["x"] + manija["width"] / 2, manija["y"] + manija["height"] / 2
        pagina.mouse.move(mx, my)
        pagina.mouse.down()
        pagina.mouse.move(cx + (mx - cx) * 1.5, cy + (my - cy) * 1.5, steps=6)
        pagina.mouse.up()
        pagina.wait_for_timeout(100)
        esperar()
        revisar(abs(datos()["text_scale_pct"] / escala - 1.5) < 0.02,
                f"la manija no agrandó 1,5 veces ({escala} → {datos()['text_scale_pct']})")

        # Manija de giro: llevarla del lado de arriba al lado derecho gira 90° en el sentido del reloj (‑90°).
        manija = pagina.locator('#lienzo .manijas [data-manija="girar"]').bounding_box()
        caja = pagina.locator('#lienzo [data-elemento="text"] polygon').bounding_box()
        cx, cy = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
        mx, my = manija["x"] + manija["width"] / 2, manija["y"] + manija["height"] / 2
        radio = cy - my
        pagina.mouse.move(mx, my)
        pagina.mouse.down()
        pagina.mouse.move(cx + radio * 0.7, cy - radio * 0.7, steps=4)
        pagina.mouse.move(cx + radio, cy, steps=4)
        pagina.mouse.up()
        pagina.wait_for_timeout(100)
        esperar()
        revisar(abs(datos()["text_rotation"] + 90) < 1, f"la manija no giró ‑90° ({datos()['text_rotation']})")
        editar_como_persona(pagina, {"text_rotation": 0, "text_scale_pct": escala})

    # Deshacer / rehacer (botones y teclado).
    texto_antes, ancho_antes = datos()["text"], datos()["width"]
    editar_como_persona(pagina, {"text": "DESHACER"})
    editar_como_persona(pagina, {"width": 333.0})
    pagina.click("#btn-deshacer")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["width"] == ancho_antes and datos()["text"] == "DESHACER", "Deshacer no volvió el ancho")
    pagina.click("#lienzo")
    pagina.keyboard.press("Control+z")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["text"] == texto_antes, f"Ctrl + Z no volvió el texto ({datos()['text']!r})")
    pagina.click("#btn-rehacer")
    pagina.wait_for_timeout(100)
    esperar()
    pagina.keyboard.press("Control+y")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["text"] == "DESHACER" and datos()["width"] == 333.0, "Rehacer no repitió los dos cambios")
    revisar(pagina.is_disabled("#btn-rehacer"), "Rehacer sigue activo sin nada para rehacer")
    revisar(pagina.input_value('[data-campo="width"]') == "333", "el formulario no muestra lo rehecho")

    # Fuente con el selector.
    editar_como_persona(pagina, {"font": "Bebas Neue"})
    revisar(datos()["font"] == "Bebas Neue", "el selector de fuentes no cambió la fuente")

    # Avisos y corrección automática: un cartel chico con texto largo.
    editar_como_persona(pagina, {"width": 150.0, "height": 80.0, "text": "TEXTO MUY LARGO PARA PROBAR"})
    if ultimo()["avisos"] or ultimo()["bloqueo"]:
        revisar(pagina.is_visible("#avisos"), "hay avisos pero no se muestran")
        espaciado = datos()["tracking_percent"]
        pagina.check("#permitir-medidas")
        pagina.click("#btn-corregir")
        pagina.wait_for_timeout(100)
        esperar()
        revisar(pagina.inner_text("#estado") != "Buscando correcciones…", "la corrección no terminó")
        revisar(datos()["tracking_percent"] > espaciado, "Corregir no cambió nada (en escritorio sube el espaciado)")
    else:
        problemas.append("Interfaz: el cartel chico con texto largo no dio avisos (no se probó Corregir)")

    # Guardar .sfg y exportar desde los botones (descargas reales).
    with pagina.expect_download() as descarga:
        pagina.click("#btn-guardar")
    revisar(descarga.value.suggested_filename.endswith(".sfg"), "Guardar no bajó un .sfg")
    sfg = Path(descarga.value.path()).read_text(encoding="utf-8")
    revisar("TEXTO MUY LARGO" in sfg or datos()["text"] in sfg, "el .sfg guardado no tiene el texto")
    if not ultimo()["bloqueo"]:
        pagina.click("#btn-exportar")
        with pagina.expect_download() as descarga:
            pagina.click('[data-formato="dxf-r12"]')
        revisar(descarga.value.suggested_filename.endswith(".dxf"), "Exportar no bajó un .dxf")

    revisar(not pagina.is_visible("#menu-exportar .desplegable"), "el menú Exportar quedó abierto")
    pagina.screenshot(path=str(SALIDA / "editor.png"))

    # Al recargar, vuelve el último diseño.
    texto = datos()["text"]
    pagina.reload()
    esperar_motor(pagina)
    revisar(datos()["text"] == texto, "al recargar no se recuperó el último diseño")
    return problemas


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


def probar_graficos(pagina) -> list[str]:
    """Pictogramas y logos: agregar, mover, agrandar, cambiar, borrar y comparar el DXF con escritorio."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Gráficos: " + texto)

    datos = lambda: pagina.evaluate("window.signweb.datos")
    esperar = lambda: pagina.evaluate("window.signweb.esperar()")
    pagina.evaluate("window.signweb.plantilla('rectangular')")
    esperar()

    # Pictograma desde la galería (en la pestaña Gráficos).
    pagina.click('[data-pestana="graficos"]')
    pagina.click("#btn-pictograma")
    pagina.click("#dialogo-galeria .categorias button:nth-child(2)")
    item = pagina.locator("#dialogo-galeria .grilla button").first
    nombre = item.inner_text()
    item.click()
    pagina.wait_for_timeout(100)
    esperar()
    capas = datos()["capas"]
    revisar(len(capas) == 1 and capas[0]["nombre"] == nombre, f"no se agregó el pictograma {nombre!r} ({capas})")
    revisar(pagina.locator('#lienzo [data-elemento="logo"]').count() == 1, "el pictograma no aparece en la vista previa")
    revisar(pagina.locator("#lista-capas li").count() == 1, "el pictograma no aparece en la lista")
    revisar(pagina.is_visible("#capa-elegida"), "el pictograma agregado no quedó elegido")

    # Moverlo con el mouse y agrandarlo desde el panel.
    x0 = datos()["capa:0:x"]
    caja = pagina.locator('#lienzo [data-elemento="logo"] polygon').bounding_box()
    cx, cy = caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2
    pagina.mouse.move(cx, cy)
    pagina.mouse.down()
    pagina.mouse.move(cx - 25, cy, steps=4)
    pagina.mouse.move(cx - 50, cy, steps=4)
    pagina.keyboard.down("Shift")
    pagina.mouse.move(cx - 50, cy + 2, steps=1)
    pagina.mouse.up()
    pagina.keyboard.up("Shift")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["capa:0:x"] < x0, f"arrastrar a la izquierda no movió el pictograma ({x0} → {datos()['capa:0:x']})")
    editar_como_persona(pagina, {"capa:0:ancho": 12.5, "capa:0:giro": 30})
    revisar(datos()["capa:0:ancho"] == 12.5 and datos()["capa:0:giro"] == 30, "el panel no cambió ancho y giro")

    # Logo PNG: un círculo negro con un agujero.
    from io import BytesIO
    from PIL import Image, ImageDraw

    imagen = Image.new("RGB", (400, 300), "white")
    dibujo = ImageDraw.Draw(imagen)
    dibujo.ellipse((60, 20, 340, 280), fill="black")
    dibujo.rectangle((170, 110, 230, 190), fill="white")
    contenido = BytesIO()
    imagen.save(contenido, "PNG")
    pagina.set_input_files("#logo", files=[{"name": "circulo.png", "mimeType": "image/png",
                                             "buffer": contenido.getvalue()}])
    pagina.wait_for_function("window.signweb.datos.capas.length === 2", timeout=120_000)
    esperar()
    capas = datos()["capas"]
    revisar(capas[1]["tipo"] == "logo" and capas[1]["nombre"] == "circulo", f"no se agregó el logo ({capas})")
    revisar(pagina.locator('#lienzo [data-elemento="graphic:1"]').count() == 1, "el logo no aparece en la vista previa")
    pagina.select_option('[data-campo="capa:1:mascara"]', "dark")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(datos()["capa:1:mascara"] == "dark", "no cambió «Qué se corta» del logo")
    # Cada gráfico a un costado, chico, para que el cartel se pueda exportar.
    # (el panel muestra los campos del gráfico elegido en la lista)
    editar_como_persona(pagina, {"capa:1:x": 85.0, "capa:1:y": 50.0, "capa:1:ancho": 12.0})
    pagina.click("#lista-capas li >> nth=0")
    editar_como_persona(pagina, {"capa:0:x": 15.0, "capa:0:y": 50.0, "capa:0:giro": 0})
    ultimo = pagina.evaluate("({ ...window.signweb.ultimo, svg: undefined })")
    revisar(not ultimo["bloqueo"], f"el cartel con los gráficos quedó bloqueado: {ultimo['bloqueo']}")

    # El DXF con los dos gráficos tiene que dar lo mismo que en escritorio.
    import puente

    pagina.screenshot(path=str(SALIDA / "graficos.png"))
    if ultimo["bloqueo"]:
        return problemas
    sfg = pagina.evaluate("""async () => new TextDecoder().decode((await window.signweb.pedir("guardar_sfg")).bytes)""")
    web = exportar_en_navegador(pagina)
    puente.abrir_sfg(sfg)
    escritorio = json.loads(puente.generar())
    ultimo = pagina.evaluate("({ ...window.signweb.ultimo, svg: undefined })")
    escritorio["archivos"] = {formato: bytes(puente.exportar(formato)) for formato in FORMATOS}
    falla, _ = comparar("Gráficos", {**ultimo, "archivos": web}, escritorio)
    problemas += falla

    # Borrar con el botón del panel y con la tecla Suprimir.
    pagina.click("#lista-capas li >> nth=1")
    pagina.click("#capa-elegida .acciones-capa button")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(len(datos()["capas"]) == 1, "«Borrar» no sacó el logo")
    pagina.click('#lista-capas li')
    pagina.focus("#lienzo")
    pagina.keyboard.press("Delete")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(not datos()["capas"], "Suprimir no borró el pictograma")
    pagina.click("#btn-deshacer")
    pagina.wait_for_timeout(100)
    esperar()
    revisar(len(datos()["capas"]) == 1, "Deshacer no volvió el pictograma borrado")
    return problemas


def _caja(pagina, clave):
    return pagina.locator(f'#lienzo [data-elemento="{clave}"] polygon').first.bounding_box()


def _centro(caja):
    return caja["x"] + caja["width"] / 2, caja["y"] + caja["height"] / 2


def _arrastrar(pagina, desde, hasta, pasos=8):
    pagina.mouse.move(*desde)
    pagina.mouse.down()
    pagina.mouse.move(*hasta, steps=pasos)
    pagina.mouse.up()
    pagina.wait_for_timeout(100)
    pagina.evaluate("window.signweb.esperar()")


def probar_grupos_y_puentes(pagina) -> list[str]:
    """Agrupar con Mayúsculas + clic y mover el grupo; puentes a mano: dibujar, mover, borrar y deshacer."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Grupos y puentes: " + texto)

    datos = lambda clave: pagina.evaluate(f"window.signweb.datos[{clave!r}]")  # noqa: E731
    pagina.evaluate("window.signweb.plantilla('familiar')")
    pagina.evaluate("window.signweb.esperar()")

    # Agrupar texto y subtítulo.
    pagina.mouse.click(*_centro(_caja(pagina, "text")))
    pagina.keyboard.down("Shift")
    pagina.mouse.click(*_centro(_caja(pagina, "subtitle")))
    pagina.keyboard.up("Shift")
    revisar(pagina.is_enabled("#btn-agrupar"), "con dos elegidos, «Agrupar» sigue apagado")
    pagina.click("#btn-agrupar")
    pagina.evaluate("window.signweb.esperar()")
    revisar(datos("grupos") == [["text", "subtitle"]], f"no quedó el grupo: {datos('grupos')}")
    revisar(pagina.locator('#lienzo [data-elemento="grupo:0"]').count() == 1
            and pagina.locator('#lienzo [data-elemento="text"]').count() == 0,
            "la vista no muestra el grupo como un solo elemento")
    revisar(pagina.is_visible("#btn-desagrupar"), "falta «Desagrupar» con el grupo elegido")
    pagina.screenshot(path=str(SALIDA / "grupo.png"))

    # Moverlo con el mouse: los dos se corren lo mismo.
    antes = [datos(k) for k in ("text_dx", "subtitle_dx", "text_dy", "subtitle_dy")]
    x, y = _centro(_caja(pagina, "grupo:0"))
    _arrastrar(pagina, (x, y), (x + 60, y))
    despues = [datos(k) for k in ("text_dx", "subtitle_dx", "text_dy", "subtitle_dy")]
    corrido = [b - a for a, b in zip(antes, despues)]
    revisar(corrido[0] > 1 and abs(corrido[0] - corrido[1]) < .05 and abs(corrido[2]) < .3 and abs(corrido[3]) < .3,
            f"el grupo no se movió junto: {corrido}")

    # Agrandarlo desde una esquina.
    escalas = [datos(k) for k in ("text_scale_pct", "subtitle_scale_pct")]
    esquina = pagina.locator('#lienzo .manijas [data-manija="escalar"]').nth(1).bounding_box()
    ex, ey = _centro(esquina)
    _arrastrar(pagina, (ex, ey), (ex + 25, ey - 12))
    nuevas = [datos(k) for k in ("text_scale_pct", "subtitle_scale_pct")]
    revisar(nuevas[0] > escalas[0] and abs(nuevas[0] / escalas[0] - nuevas[1] / escalas[1]) < .01,
            f"el grupo no se agrandó parejo: {escalas} → {nuevas}")

    # Flechas y separar.
    dx = datos("text_dx")
    pagina.keyboard.press("ArrowLeft")
    pagina.evaluate("window.signweb.esperar()")
    revisar(datos("text_dx") < dx, "las flechas no mueven el grupo")
    pagina.click("#btn-desagrupar")
    pagina.evaluate("window.signweb.esperar()")
    revisar(datos("grupos") == [] and pagina.locator('#lienzo [data-elemento="text"]').count() == 1,
            "«Desagrupar» no separó el grupo")
    pagina.keyboard.press("Control+g")  # siguen elegidos los dos: Ctrl + G vuelve a agrupar
    pagina.evaluate("window.signweb.esperar()")
    revisar(datos("grupos") == [["text", "subtitle"]], "Ctrl + G no agrupó")
    pagina.keyboard.press("Control+z")
    pagina.evaluate("window.signweb.esperar()")
    revisar(datos("grupos") == [], "deshacer no sacó el grupo")

    # Puentes a mano sobre la «O» de un cartel con una sola letra: del lado de afuera a la isla del medio.
    pagina.evaluate("window.signweb.plantilla('rectangular')")
    pagina.evaluate("window.signweb.esperar()")
    editar_como_persona(pagina, {"text": "O"})
    pagina.evaluate("""() => { const c = document.querySelector('[data-campo="automatic_bridges"]');
        if (c.checked) c.click(); }""")
    pagina.wait_for_timeout(450)
    pagina.evaluate("window.signweb.esperar()")
    puentes_antes = pagina.evaluate("window.signweb.ultimo.puentes")
    letra = _caja(pagina, "text")
    medio_y = letra["y"] + letra["height"] / 2
    inicio = (letra["x"] - 20, medio_y)
    fin = (letra["x"] + letra["width"] / 2, medio_y)
    pagina.click("#btn-puentes")
    revisar(pagina.get_attribute("#btn-puentes", "aria-pressed") == "true", "no se activó el modo de puentes")
    _arrastrar(pagina, inicio, fin)
    lista = datos("puentes_manuales")
    revisar(len(lista) == 1 and abs(lista[0][0][1] - lista[0][1][1]) < .02, f"no quedó el puente dibujado: {lista}")
    ultimo = pagina.evaluate("window.signweb.ultimo")
    invalidos = [a for a in ultimo["avisos"] if a["codigo"] == "MANUAL_BRIDGE_INVALID"]
    revisar(ultimo["puentes"] == puentes_antes + 1 and not invalidos,
            f"el puente no se aplicó: {puentes_antes} → {ultimo['puentes']} puentes, avisos {invalidos}")
    pagina.screenshot(path=str(SALIDA / "puente_a_mano.png"))

    # Mover el puente entero desde su manija del medio (sigue cruzando el trazo de la letra).
    medio = pagina.locator('#lienzo .puentes-mano [data-extremo="2"]').first.bounding_box()
    mx, my = _centro(medio)
    _arrastrar(pagina, (mx, my), (mx, my + 8))
    movido = datos("puentes_manuales")
    revisar(len(movido) == 1 and movido[0][0][1] < lista[0][0][1], f"el puente no se movió: {lista} → {movido}")

    # Un puente que no cruza nada avisa; Supr lo borra; Esc sale del modo.
    _arrastrar(pagina, (letra["x"] - 60, letra["y"] - 5), (letra["x"] - 30, letra["y"] - 5))
    avisos = pagina.evaluate("window.signweb.ultimo.avisos.map(a => a.codigo)")
    revisar("MANUAL_BRIDGE_INVALID" in avisos, f"un puente que no cruza el calado no avisa: {avisos}")
    revisar(pagina.is_visible("#btn-borrar-puente"), "falta «Borrar puente» con un puente elegido")
    pagina.keyboard.press("Delete")
    pagina.evaluate("window.signweb.esperar()")
    revisar(len(datos("puentes_manuales")) == 1, "Supr no borró el puente elegido")
    pagina.keyboard.press("Escape")
    revisar(pagina.get_attribute("#btn-puentes", "aria-pressed") == "false"
            and pagina.locator("#lienzo .puentes-mano").count() == 0, "Esc no terminó el modo de puentes")
    sfg = pagina.evaluate("window.signweb.pedir('guardar_sfg').then((r) => new TextDecoder().decode(r.bytes))")
    revisar('"manual_bridges"' in sfg and "signweb" not in json.loads(sfg),
            "el .sfg no guarda los puentes a mano como el escritorio")
    return problemas


CACHES_JS = """async () => {
  const salida = {};
  for (const nombre of await caches.keys()) {
    salida[nombre] = (await (await caches.open(nombre)).keys()).map((r) => r.url);
  }
  return salida;
}"""


def probar_cotizar(pagina) -> list[str]:
    """Datos para cotizar: que estén en la hoja Corte y que coincidan con lo que da el motor."""
    problemas = []
    r = pagina.evaluate("window.signweb.ultimo")
    c = (r or {}).get("cotizar")
    if not c:
        return ["Cotizar: la respuesta del motor no trae los datos"]
    if c["perforaciones"] != r["contornos"]:
        problemas.append(f"Cotizar: {c['perforaciones']} perforaciones para {r['contornos']} contornos")
    if not (0 < c["neta_mm2"] <= c["chapa_mm2"]):
        problemas.append(f"Cotizar: chapa del cartel {c['neta_mm2']} y chapa necesaria {c['chapa_mm2']}")
    if c["corte_mm"] < 2 * (c["chapa_ancho"] + c["chapa_alto"]) * .9:
        problemas.append(f"Cotizar: {c['corte_mm']} mm de corte es menos que el borde del cartel")
    filas = pagina.evaluate("[...document.querySelectorAll('#cotizar dt')].map((e) => e.textContent)")
    if len(filas) != 5:
        problemas.append(f"Cotizar: la hoja Corte muestra {filas}")
    if "corte " not in pagina.inner_text("#datos"):
        problemas.append("Cotizar: el largo de corte no aparece en la línea de datos")
    return problemas


def probar_cache(navegador, url: str, dist: Path) -> list[str]:
    """Service worker: la segunda visita no baja nada, sin conexión carga igual y una versión nueva borra los
    archivos «?v=» de la anterior."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Caché: " + texto)

    contexto = navegador.new_context()
    pagina = contexto.new_page()
    pagina.goto(url)
    esperar_motor(pagina)
    version = pagina.evaluate("[...document.scripts].map((s) => s.src).find((s) => s.includes('app.js'))")
    version = version.split("v=")[1]
    # Esperar que el service worker termine de guardar lo de la primera visita (lo hace por detrás).
    guardado = {}
    for _ in range(90):
        guardado = pagina.evaluate(CACHES_JS)
        pyodide = guardado.get("signweb-pyodide-314.0.8", [])
        sitio = guardado.get("signweb-sitio", [])
        if any(u.endswith("pyodide.asm.wasm") for u in pyodide) and any("/ruedas/" in u for u in sitio):
            break
        pagina.wait_for_timeout(1000)
    revisar(any(u.endswith("pyodide.asm.wasm") for u in guardado.get("signweb-pyodide-314.0.8", [])),
            f"no guardó Pyodide ({list(guardado)})")
    revisar(any(f"motor.zip?v={version}" in u for u in guardado.get("signweb-sitio", [])), "no guardó el motor")

    pagina.reload()
    esperar_motor(pagina)
    revisar(pagina.evaluate("!!navigator.serviceWorker.controller"), "la segunda visita no la atiende el service worker")
    red = pagina.evaluate("window.signweb.descarga.red")
    revisar(red < 50_000, f"la segunda visita bajó {red} bytes por la red")

    contexto.set_offline(True)
    pagina.reload()
    esperar_motor(pagina)
    pagina.wait_for_function("window.signweb.generado", timeout=60_000)
    revisar(pagina.locator("#lienzo svg .elementos").count() == 1, "sin conexión no dibujó el cartel")
    contexto.set_offline(False)

    # Publicación nueva: otro sw.js con otra versión. Tiene que guardar la página nueva y borrar los «?v=» viejos.
    sw = dist / "sw.js"
    original = sw.read_text(encoding="utf-8")
    try:
        sw.write_text(original.replace(f'const VERSION = "{version}"', 'const VERSION = "prueba-nueva"'),
                      encoding="utf-8")
        pagina.evaluate("navigator.serviceWorker.getRegistration().then((r) => r.update())")
        for _ in range(60):
            urls = pagina.evaluate(CACHES_JS).get("signweb-sitio", [])
            if any("v=prueba-nueva" in u for u in urls) and not any(f"v={version}" in u for u in urls):
                break
            pagina.wait_for_timeout(500)
        urls = pagina.evaluate(CACHES_JS).get("signweb-sitio", [])
        revisar(any("motor.zip?v=prueba-nueva" in u for u in urls), "la versión nueva no guardó sus archivos")
        revisar(not any(f"v={version}" in u for u in urls), "quedaron archivos de la versión anterior")
    finally:
        sw.write_text(original, encoding="utf-8")
    revisar(pagina.evaluate("!!document.querySelector('link[rel=manifest]')"), "falta el manifest")
    contexto.close()
    return problemas


def probar_tactil(p, navegador, url) -> list[str]:
    """Celular (iPhone 13 emulado, con pantalla táctil): que entre sin correrse de costado, arrastrar con el dedo,
    pellizcar para acercar (y que el segundo dedo cancele el arrastre del primero) y agrupar con «Varios»."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Celular: " + texto)

    contexto = navegador.new_context(**p.devices["iPhone 13"])
    pagina = contexto.new_page()
    pagina.goto(url)
    esperar_motor(pagina)
    pagina.wait_for_timeout(600)  # que se vaya la pantalla de carga
    cdp = contexto.new_cdp_session(pagina)

    def tocar(tipo, *puntos):
        cdp.send("Input.dispatchTouchEvent", {"type": tipo, "touchPoints": [
            {"x": x, "y": y, "id": i} for i, (x, y) in enumerate(puntos)]})

    def deslizar(desde, hasta, pasos=8):
        tocar("touchStart", desde)
        for k in range(1, pasos + 1):
            tocar("touchMove", (desde[0] + (hasta[0] - desde[0]) * k / pasos, desde[1] + (hasta[1] - desde[1]) * k / pasos))
        tocar("touchEnd")
        pagina.wait_for_timeout(100)
        pagina.evaluate("window.signweb.esperar()")

    ancho = pagina.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    revisar(ancho[0] <= ancho[1], f"la página se sale de costado: {ancho[0]} px en {ancho[1]}")
    lienzo = pagina.locator("#lienzo").bounding_box()
    revisar(lienzo["height"] >= 250, f"el dibujo queda muy chico: {lienzo['height']:.0f} px de alto")
    revisar(pagina.is_visible("#btn-varios"), "falta «Varios» en la pantalla táctil")
    # En un Android real la regla vertical crecía sin fin (su lienzo en píxeles del aparato agrandaba la fila) y el
    # cartel quedaba fuera de la vista. Se fuerza un lienzo enorme y la regla no tiene que cambiar de tamaño.
    alto_regla = pagina.evaluate("""async () => { const r = document.querySelector('#regla-y');
        const antes = r.getBoundingClientRect().height; r.height = 6000;
        await new Promise((f) => setTimeout(f, 300));
        return [antes, r.getBoundingClientRect().height]; }""")
    revisar(abs(alto_regla[0] - alto_regla[1]) < 1, f"la regla agranda la vista: {alto_regla}")
    svg = pagina.locator("#lienzo svg").bounding_box()
    revisar(svg and svg["y"] >= lienzo["y"] - 1 and svg["y"] + svg["height"] <= lienzo["y"] + lienzo["height"] + 1,
            f"el dibujo queda fuera de la vista: {svg} en {lienzo}")
    pagina.screenshot(path=str(SALIDA / "celular.png"))

    # Arrastrar el texto con el dedo.
    dx = pagina.evaluate("window.signweb.datos.text_dx")
    x, y = _centro(_caja(pagina, "text"))
    deslizar((x, y), (x + 40, y))
    revisar(pagina.evaluate("window.signweb.datos.text_dx") > dx + 1, "arrastrar con el dedo no mueve el texto")

    # Pellizcar: el primer dedo sobre el texto, el segundo cancela el arrastre y los dos acercan.
    dx = pagina.evaluate("window.signweb.datos.text_dx")
    x, y = _centro(_caja(pagina, "text"))
    tocar("touchStart", (x - 20, y))
    tocar("touchMove", (x - 30, y))
    tocar("touchStart", (x - 30, y), (x + 20, y))
    for k in range(1, 9):
        tocar("touchMove", (x - 30 - 8 * k, y), (x + 20 + 8 * k, y))
    tocar("touchEnd")
    pagina.wait_for_timeout(500)
    pagina.evaluate("window.signweb.esperar()")
    zoom = pagina.evaluate("parseInt(document.querySelector('#zoom-valor').textContent)")
    revisar(zoom > 150, f"pellizcar no acercó: {zoom} %")
    revisar(pagina.evaluate("window.signweb.datos.text_dx") == dx, "pellizcar movió el texto")
    pagina.tap("#zoom-ajustar")

    # Agrupar con «Varios» (sin Mayúsculas).
    pagina.evaluate("window.signweb.plantilla('familiar')")
    pagina.evaluate("window.signweb.esperar()")
    caja = pagina.locator("#lienzo").bounding_box()
    pagina.touchscreen.tap(caja["x"] + 8, caja["y"] + caja["height"] / 2)  # tocar el fondo: no queda nada elegido
    pagina.tap("#btn-varios")
    pagina.touchscreen.tap(*_centro(_caja(pagina, "text")))
    pagina.touchscreen.tap(*_centro(_caja(pagina, "subtitle")))
    revisar(pagina.is_enabled("#btn-agrupar"), "con «Varios» y dos toques, «Agrupar» sigue apagado")
    pagina.tap("#btn-agrupar")
    pagina.evaluate("window.signweb.esperar()")
    revisar(pagina.evaluate("window.signweb.datos.grupos") == [["text", "subtitle"]], "«Varios» + «Agrupar» no agrupó")
    revisar(pagina.get_attribute("#btn-varios", "aria-pressed") == "false", "«Varios» quedó prendido después de agrupar")
    pagina.screenshot(path=str(SALIDA / "celular_grupo.png"))
    contexto.close()
    return problemas


def probar_cuenta(pagina) -> list[str]:
    """Ingreso: el botón, el diálogo y un error real del servidor de Firebase (sin crear cuentas)."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Cuenta: " + texto)

    pagina.wait_for_function("window.cuentas && !document.getElementById('btn-cuenta').disabled", timeout=30_000)
    revisar(pagina.inner_text("#btn-cuenta") == "Ingresar", "el botón no dice «Ingresar» sin cuenta")
    pagina.click("#btn-cuenta")
    revisar(pagina.is_visible("#dialogo-cuenta") and pagina.is_visible("#cuenta-google"), "no se abrió el diálogo")
    pagina.fill("#cuenta-correo", "no-existe-signweb-prueba@example.com")
    pagina.fill("#cuenta-clave", "clave-equivocada")
    pagina.click("#cuenta-form button[type=submit]")
    pagina.wait_for_selector("#cuenta-aviso:not([hidden])", timeout=30_000)
    aviso = pagina.inner_text("#cuenta-aviso")
    revisar(aviso == "El correo o la contraseña no coinciden.", f"el error del servidor no se tradujo: {aviso!r}")
    pagina.fill("#cuenta-clave", "123")
    pagina.click("#cuenta-crear")
    pagina.wait_for_function("document.getElementById('cuenta-aviso').textContent.includes('6 caracteres')",
                             timeout=30_000)
    pagina.screenshot(path=str(SALIDA / "cuenta.png"))
    pagina.click("#dialogo-cuenta [data-cerrar]")
    return problemas


EMULADOR = "http://127.0.0.1:8085/v1/projects/demo-signweb/databases/(default)/documents"


def emulador_activo() -> bool:
    import socket

    with socket.socket() as conexion:
        conexion.settimeout(.5)
        return conexion.connect_ex(("127.0.0.1", 8085)) == 0 and socket.create_connection(("127.0.0.1", 9099), .5)


def _documentos(ruta, token="owner"):
    """Documentos de una colección en el emulador de Firestore («owner» saltea las reglas)."""
    import urllib.error
    import urllib.request

    pedido = urllib.request.Request(f"{EMULADOR}/{ruta}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as respuesta:
            return json.loads(respuesta.read()).get("documents", [])
    except urllib.error.HTTPError as error:
        return error.code


def probar_nube(contexto, url) -> list[str]:
    """«Mis diseños» contra los emuladores de Firebase (firebase emulators:start --only auth,firestore)."""
    problemas = []

    def revisar(condicion, texto):
        if not condicion:
            problemas.append("Mis diseños: " + texto)

    from io import BytesIO

    import numpy as np
    from PIL import Image

    pagina = contexto.new_page()
    pagina.on("dialog", lambda d: d.accept())
    pagina.goto(url + "?emulador")
    esperar_motor(pagina)
    pagina.evaluate("window.signweb.plantilla('rectangular')")
    pagina.click("#btn-nube")
    revisar(pagina.is_visible("#nube-fuera"), "sin cuenta no pide ingresar")
    pagina.click("#nube-ingresar")
    pagina.fill("#cuenta-correo", f"prueba{time.time_ns()}@ejemplo.com")
    pagina.fill("#cuenta-clave", "secreta123")
    pagina.click("#cuenta-crear")
    pagina.wait_for_function("window.cuentas.usuario", timeout=30_000)
    pagina.click("#dialogo-cuenta [data-cerrar]")
    uid = pagina.evaluate("window.cuentas.usuario.uid")

    # Diseño simple, desde la ventana.
    pagina.click("#btn-nube")
    pagina.fill("#nube-nombre", "Taller de prueba")
    pagina.click("#nube-guardar")
    pagina.wait_for_selector(".tarjeta-nube", timeout=30_000)
    revisar("Guardado" in pagina.inner_text("#nube-aviso"), f"no avisó que guardó: {pagina.inner_text('#nube-aviso')!r}")
    pagina.screenshot(path=str(SALIDA / "nube.png"))
    pagina.click("#dialogo-nube [data-cerrar]")

    # Con un logo de más de 900 000 caracteres: va aparte, en pedazos, y una sola vez aunque se guarde dos veces.
    lienzo = np.full((1200, 1200, 3), 245, np.int16)
    lienzo[300:900, 200:1000] = 20
    lienzo += np.random.default_rng(1).integers(-4, 5, lienzo.shape)
    imagen = BytesIO()
    Image.fromarray(lienzo.clip(0, 255).astype("uint8")).save(imagen, "PNG")
    archivo = SALIDA / "logo_grande.png"
    archivo.write_bytes(imagen.getvalue())
    pagina.click('[data-pestana="graficos"]')
    pagina.set_input_files("#logo", str(archivo))
    pagina.wait_for_function("window.signweb.datos.capas.length === 1", timeout=180_000)
    pagina.evaluate("window.signweb.esperar()")
    png = pagina.evaluate("""window.signweb.pedir('guardar_sfg')
        .then((r) => JSON.parse(new TextDecoder().decode(r.bytes)).layers[0].png)""")
    pagina.evaluate("window.nube.guardar(true)")
    pagina.evaluate("window.nube.guardar(true)")
    logos = _documentos(f"usuarios/{uid}/logos")
    revisar(isinstance(logos, list) and len(logos) == 1, f"el logo no quedó una sola vez: {logos if isinstance(logos, int) else len(logos)}")
    if isinstance(logos, list) and logos:
        partes = int(logos[0]["fields"]["partes"]["integerValue"])
        revisar(partes == -(-len(png) // 900_000) and partes >= 2, f"el logo de {len(png)} caracteres quedó en {partes} pedazos")
    disenos = pagina.evaluate("window.nube.listar()")
    revisar(len(disenos) == 3, f"hay {len(disenos)} diseños en vez de 3")
    revisar(all(len(d["sfg"]) < 50_000 for d in disenos), "el logo quedó dentro del documento del diseño")
    revisar(all(d["miniatura"].startswith("data:image/") for d in disenos), "falta la miniatura")

    # Abrir trae el logo entero.
    con_logo = next(d["id"] for d in disenos if d["logos"])
    pagina.evaluate("window.signweb.plantilla('rectangular')")
    pagina.evaluate("(id) => window.nube.abrir(id)", con_logo)
    vuelto = pagina.evaluate("""window.signweb.pedir('guardar_sfg')
        .then((r) => JSON.parse(new TextDecoder().decode(r.bytes)).layers[0]?.png)""")
    revisar(vuelto == png, "al abrir, el logo no volvió igual")

    # Reglas: otra cuenta no puede leer lo de esta.
    token = pagina.evaluate("window.cuentas.token()")
    revisar(_documentos(f"usuarios/{uid}/disenos", token) != 403, "la cuenta no puede leer lo suyo")
    revisar(_documentos("usuarios/otra-persona/disenos", token) == 403, "las reglas dejan leer lo de otra cuenta")

    # Borrar: el logo se va con el último diseño que lo usa.
    for d in disenos:
        pagina.evaluate("(id) => window.nube.borrar(id)", d["id"])
    revisar(pagina.evaluate("window.nube.listar().then((l) => l.length)") == 0, "no se borraron los diseños")
    revisar(_documentos(f"usuarios/{uid}/logos") == [], "quedó el logo después de borrar los diseños que lo usaban")
    pagina.close()
    return problemas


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
            contexto = navegador.new_context(accept_downloads=True, viewport={"width": 1366, "height": 768})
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
            resultado["problemas"] += probar_interfaz(pagina)
            resultado["problemas"] += probar_graficos(pagina)
            resultado["problemas"] += probar_grupos_y_puentes(pagina)
            resultado["problemas"] += probar_cuenta(pagina)
            resultado["problemas"] += probar_cotizar(pagina)
            resultado["problemas"] += probar_tactil(p, navegador, url)
            resultado["problemas"] += probar_cache(navegador, url, dist)
            if emulador_activo():
                resultado["problemas"] += probar_nube(contexto, url)
            else:
                print("Mis diseños: sin probar (no están los emuladores de Firebase en 8085 y 9099).")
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
