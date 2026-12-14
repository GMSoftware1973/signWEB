"""Copia el motor de SignForge (core/ + fuentes + pictogramas) a motor/.

El motor se usa tal cual: SignWEB no lo modifica. Para traer una versión nueva:

    python herramientas/sincronizar_motor.py RUTA/AL/REPO/signforge

Anota en motor/ORIGEN.txt el commit de signforge del que salió la copia.
"""

from pathlib import Path
import shutil
import subprocess
import sys


RAIZ = Path(__file__).resolve().parents[1]
DESTINO = RAIZ / "motor"
CARPETAS_DATOS = ("fonts", "pictograms")


def sincronizar(origen: Path) -> str:
    if not (origen / "core" / "pipeline.py").is_file():
        raise SystemExit(f"{origen} no parece un repositorio de SignForge (falta core/pipeline.py).")
    if DESTINO.exists():
        shutil.rmtree(DESTINO)
    (DESTINO / "core").mkdir(parents=True)
    for archivo in sorted((origen / "core").glob("*.py")):
        shutil.copy2(archivo, DESTINO / "core" / archivo.name)
    for carpeta in CARPETAS_DATOS:
        shutil.copytree(origen / "data" / carpeta, DESTINO / "data" / carpeta)
    try:
        commit = subprocess.run(["git", "-C", str(origen), "rev-parse", "HEAD"], check=True,
                                capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "desconocido"
    (DESTINO / "ORIGEN.txt").write_text(
        "Copia sin cambios del motor de SignForge (core/, data/fonts, data/pictograms).\n"
        f"Repositorio: GMSoftware1973/signforge\nCommit: {commit}\n"
        "No editar acá: los cambios del motor se hacen en signforge y se vuelven a copiar con\n"
        "herramientas/sincronizar_motor.py.\n", encoding="utf-8")
    return commit


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python herramientas/sincronizar_motor.py RUTA/AL/REPO/signforge")
    print("Motor copiado desde el commit", sincronizar(Path(sys.argv[1]).resolve()))
