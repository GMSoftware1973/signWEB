# SignWEB · GMSoftware

SignForge en el navegador: el diseño de carteles calados para plasma, láser y CNC corre en la PC del usuario,
sin instalar nada. Es un producto aparte de SignForge de escritorio, con sus propias cuentas y su propia licencia.

**Estado: Etapa 1 (editor básico).** El motor de SignForge corre con [Pyodide](https://pyodide.org) (Python en
WebAssembly). La página tiene los 49 modelos y los 23 marcos con miniaturas, texto principal y secundario con las
fuentes del escritorio, medidas, escala / giro / desplazamiento de cada elemento, calado o relieve, agujeros,
puentes, vista previa que se recalcula sola, avisos con «Corregir automáticamente», abrir / guardar `.sfg`
(el último diseño queda guardado en el navegador) y exportar DXF R12, DXF R2010, SVG y PNG. Además se mueve,
agranda y gira con el mouse (con imán), se deshace / rehace, y se agregan pictogramas (113) y logos PNG / JPG.
Todavía no tiene login ni Pro, ni puentes manuales ni grupos.

## Cómo está armado

```
motor/            Copia SIN CAMBIOS de core/, data/fonts y data/pictograms de signforge (ver motor/ORIGEN.txt)
web/              La página: index.html, app.js (editor, galerías, vista previa, descargas), worker.js (Pyodide), estilos.css
web/miniaturas/   SVG de los modelos y marcos para las galerías (los arma herramientas/miniaturas.py con el motor)
web/py/           Python propio de la web: puente.py (lo que llama la página) y compat_web.py (ajustes de Pyodide)
ejemplos/         Proyectos .sfg de muestra (los de signforge)
herramientas/     sincronizar_motor.py (trae el motor de signforge), miniaturas.py y armar.py (arma dist/)
pruebas/          prueba_navegador.py: la página en Chromium comparada con el mismo motor en Python de escritorio
```

- El motor corre en un **Web Worker** para que la página no se congele.
- Pyodide 314.0.8 y sus librerías (numpy, shapely, Pillow, fontTools, OpenCV) vienen de `cdn.jsdelivr.net`.
  ezdxf y uharfbuzz no vienen con Pyodide: `armar.py` baja sus ruedas de PyPI (con huella SHA-256) y las sirve
  el mismo sitio.
- **OpenCV (10,7 MB) se baja recién cuando un diseño tiene un logo PNG.**

## Armar y probar

```bash
python herramientas/armar.py                     # deja el sitio en dist/
python -m http.server -d dist 8000               # abrir http://localhost:8000
```

Prueba completa (necesita las dependencias de `pruebas/requirements.txt` y Chromium de Playwright):

```bash
pip install -r pruebas/requirements.txt
python -m playwright install chromium
python pruebas/prueba_navegador.py
```

Abre la página, genera los 5 ejemplos y uno editado desde el formulario, recorre el editor (modelo, marco,
números con coma, fuera de rango, − / +, automático, fuente, avisos y corrección, guardar, exportar, recargar), exporta los 4 formatos y los compara con
lo que da el mismo motor en Python de escritorio: DXF y SVG por geometría (desvío máximo 0,01 mm), PNG por
píxeles. Deja los archivos y `resultado.json` en `pruebas/salida/`. Con `SIGNWEB_CHROMIUM=ruta` usa otro Chromium.

## Publicar

`.github/workflows/pages.yml` arma `dist/` y lo publica en GitHub Pages con cada cambio en `main` (o a mano desde
**Actions → Publicar en GitHub Pages → Run workflow**). En **Settings → Pages**, la fuente tiene que ser
**GitHub Actions**: con «Deploy from a branch», Pages muestra este README en vez de la página.

Lo publicado en Pages es público aunque el repo sea privado: cualquiera puede bajar el motor desde el navegador.

## Traer una versión nueva del motor

```bash
python herramientas/sincronizar_motor.py RUTA/AL/REPO/signforge
python pruebas/prueba_navegador.py
```

No se edita `motor/`: los cambios del motor se hacen en signforge y se vuelven a copiar.
