"""Arma el sitio estático en dist/.

    python herramientas/armar.py

- Copia web/ (página, estilos, worker).
- Empaqueta motor/ (core + fuentes + pictogramas) y web/py/ (puente y ajustes) en dist/motor.zip.
- Copia los ejemplos .sfg y las fuentes (para el selector de fuentes).
- Baja de PyPI las dos ruedas que no trae Pyodide (ezdxf y uharfbuzz) y comprueba su SHA-256.

Pyodide y sus librerías (numpy, shapely, Pillow, fontTools, OpenCV) se cargan desde cdn.jsdelivr.net.
"""

from hashlib import sha256
from pathlib import Path
import shutil
import urllib.request
import zipfile


RAIZ = Path(__file__).resolve().parents[1]
DIST = RAIZ / "dist"
CACHE = RAIZ / ".cache" / "ruedas"
RUEDAS = {
    "ezdxf-1.4.5-py3-none-any.whl":
        "https://files.pythonhosted.org/packages/py3/e/ezdxf/ezdxf-1.4.5-py3-none-any.whl",
    "uharfbuzz-0.57.0-cp311-abi3-pyemscripten_2026_0_wasm32.whl":
        "https://files.pythonhosted.org/packages/cp311/u/uharfbuzz/"
        "uharfbuzz-0.57.0-cp311-abi3-pyemscripten_2026_0_wasm32.whl",
}
HUELLAS = {
    "ezdxf-1.4.5-py3-none-any.whl": "70a79ec7d40990f60453e3c87ffe9f668907ee061cf6f4c0a3794d032ec2b40e",
    "uharfbuzz-0.57.0-cp311-abi3-pyemscripten_2026_0_wasm32.whl":
        "430b78efc0cff3365461ff79e0d0a944cda17253171d5a4f8cf4615ebde08541",
}

# Firebase (cuentas): se sirve desde el mismo sitio. Del paquete npm se toman las versiones «CDN» (módulos ES ya
# armados) y se cambia la dirección de gstatic por la copia local.
FIREBASE_VERSION = "13.5.0"
FIREBASE_URL = f"https://registry.npmjs.org/firebase/-/firebase-{FIREBASE_VERSION}.tgz"
FIREBASE_SHA512 = "9UzXCKt0Gei0zrrU5C0jGx8huEfgtcjGmKezd+a43QgPe0/E3IK4G5r8Pl76CbaurPuPFLV8N1xVK/IX+mPfkg=="
FIREBASE_ARCHIVOS = ("firebase-app.js", "firebase-auth.js", "firebase-firestore-lite.js")


def _firebase(destino: Path) -> None:
    import base64
    from hashlib import sha512
    import tarfile

    CACHE.mkdir(parents=True, exist_ok=True)
    paquete = CACHE / f"firebase-{FIREBASE_VERSION}.tgz"
    if not paquete.is_file():
        print("Bajando Firebase", FIREBASE_VERSION)
        with urllib.request.urlopen(FIREBASE_URL, timeout=120) as respuesta:
            paquete.write_bytes(respuesta.read())
    if base64.b64encode(sha512(paquete.read_bytes()).digest()).decode() != FIREBASE_SHA512:
        paquete.unlink()
        raise SystemExit("El paquete de Firebase no coincide con la huella esperada.")
    destino.mkdir(parents=True)
    gstatic = f"https://www.gstatic.com/firebasejs/{FIREBASE_VERSION}/"
    with tarfile.open(paquete) as tar:
        for nombre in FIREBASE_ARCHIVOS:
            texto = tar.extractfile(f"package/{nombre}").read().decode("utf-8")
            texto = texto.replace(gstatic, "./")
            texto = texto.split("\n//# sourceMappingURL=")[0] + "\n"
            if "gstatic.com" in texto:
                raise SystemExit(f"{nombre} todavía pide algo a gstatic.com.")
            (destino / nombre).write_text(texto, encoding="utf-8")


def _rueda(nombre: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    ruta = CACHE / nombre
    if not ruta.is_file():
        print("Bajando", nombre)
        with urllib.request.urlopen(RUEDAS[nombre], timeout=60) as respuesta:
            ruta.write_bytes(respuesta.read())
    huella = sha256(ruta.read_bytes()).hexdigest()
    if HUELLAS[nombre] and huella != HUELLAS[nombre]:
        ruta.unlink()
        raise SystemExit(f"La rueda {nombre} no coincide con la huella esperada.")
    return ruta


def _zip_motor(destino: Path) -> None:
    motor = RAIZ / "motor"
    if not (motor / "core" / "pipeline.py").is_file():
        raise SystemExit("Falta motor/: corré herramientas/sincronizar_motor.py primero.")
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for ruta in sorted(motor.rglob("*")):
            if ruta.is_file() and "__pycache__" not in ruta.parts and ruta.name != "ORIGEN.txt":
                z.write(ruta, ruta.relative_to(motor).as_posix())
        for ruta in sorted((RAIZ / "web" / "py").glob("*.py")):
            z.write(ruta, ruta.name)


# Archivos que se piden con «?v=versión»: así el navegador nunca mezcla los de un despliegue anterior que tenga en
# caché (GitHub Pages los deja 10 minutos) con los nuevos. sw.js lleva la misma versión: cada publicación instala un
# service worker nuevo, que borra de su caché los archivos «?v=» de las anteriores.
CON_VERSION = ("index.html", "estilos.css", "app.js", "worker.js", "motor.zip", "cuentas.js", "nube.js", "sw.js")


def _poner_version() -> str:
    huella = sha256()
    for nombre in CON_VERSION:
        huella.update((DIST / nombre).read_bytes())
    version = huella.hexdigest()[:12]
    for nombre in ("index.html", "app.js", "worker.js", "cuentas.js", "nube.js", "sw.js"):
        ruta = DIST / nombre
        ruta.write_text(ruta.read_text(encoding="utf-8").replace("__VERSION__", version), encoding="utf-8")
    return version


def armar() -> Path:
    if DIST.exists():
        shutil.rmtree(DIST)
    shutil.copytree(RAIZ / "web", DIST, ignore=shutil.ignore_patterns("py", "__pycache__"))
    _zip_motor(DIST / "motor.zip")
    shutil.copytree(RAIZ / "ejemplos", DIST / "ejemplos")
    # Las fuentes también sueltas, para mostrar cada nombre con su letra en el selector de fuentes.
    (DIST / "fuentes").mkdir()
    for fuente in sorted((RAIZ / "motor" / "data" / "fonts").glob("*.ttf")):
        shutil.copy2(fuente, DIST / "fuentes" / fuente.name)
    _firebase(DIST / "firebase" / FIREBASE_VERSION)
    (DIST / "ruedas").mkdir()
    for nombre in RUEDAS:
        shutil.copy2(_rueda(nombre), DIST / "ruedas" / nombre)
    _poner_version()
    total = sum(p.stat().st_size for p in DIST.rglob("*") if p.is_file())
    print(f"Sitio armado en {DIST} ({total / 1e6:.1f} MB propios; Pyodide viene aparte del CDN)")
    return DIST


if __name__ == "__main__":
    armar()
