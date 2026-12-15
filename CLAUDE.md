# SignWEB — contexto para Claude

SignForge (diseño de carteles calados para plasma / láser / CNC, de GMSoftware) en el navegador. El cálculo corre en
la PC del usuario con Pyodide. **Producto independiente** de SignForge de escritorio (decisión de Max, 14-dic-2026):
no reconoce compras de escritorio ni usa sus claves, código de PC, clave maestra ni el servicio de licencias de
Railway; tendrá su propio producto en Polar, su propio webhook y su propia base de cuentas.

## Cómo trabajar con Max
- Todo en **español** rioplatense (código, comentarios, textos de la página). Coma decimal en pantalla.
- Cambios en **rama aparte** y con PR; Max revisa y pasa a `main`.
- Ser honesto: qué está medido, qué es estimación y qué no se pudo probar.
- El repo `signforge` (escritorio) es de **solo lectura** desde acá: el motor se copia con
  `herramientas/sincronizar_motor.py`; nunca se edita `motor/`.

## Plan (ver el documento «SignForge en la web: análisis de factibilidad»)
- Etapa 0 · prueba técnica (hecha, 14-dic): Pyodide + motor sin cambios + exportar los 4 formatos.
- Etapa 1 · editor básico (plantillas, texto, fuentes, marcos, vista previa, avisos, .sfg, exportar). Hecha (14-dic).
- Etapa 2 · cuentas (Firebase, Google y correo) + cupo de 3 diseños y Pro por cuenta verificados en el servidor.
- Etapa 3 · paridad con el escritorio (manijas, guías, puentes manuales, grupos, logos, pictogramas, historial).
- Etapa 4 · publicación (Netlify u otro estático; GitHub Pages pide plan pago con repo privado).

## Lo aprendido en la Etapa 0 (14-dic-2026)
- Pyodide 314.0.8 (Python 3.14, ABI `pyemscripten_2026_0`) trae shapely 2.1.2 / **GEOS 3.12.1**, numpy 2.4.6,
  Pillow 12.2.0, OpenCV 4.11, fontTools 4.62.1. ezdxf 1.4.5 (rueda pura) y uharfbuzz 0.57.0 (rueda wasm) van en
  `dist/ruedas/`.
- **GEOS 3.12.1 en WebAssembly calcula mal la distancia de Hausdorff entre dos LinearRing** (dos anillos
  idénticos dan 323,1 en vez de 0): rompía la verificación del DXF. `web/py/compat_web.py` la calcula sobre
  LineString. Cualquier otro ajuste de Pyodide va ahí, no en `motor/`.
- El worker es **de tipo módulo** y carga `pyodide.mjs` con `import()`: `importScripts` de `pyodide.js` falló en
  Chromium (headless, detrás del proxy de la nube) aunque la respuesta era 200.
- Medido en Chromium (nube): arranque ~7 s (con o sin caché: lo domina iniciar Python e importar el motor), 16,2 MB
  de descarga + 10,7 MB de OpenCV si hay logo; generar 1,5 a 8 veces más lento que el escritorio (OB8: 0,4 s vs
  0,05 s); exportar DXF 0,3 a 1,3 s. Desvío máximo con el escritorio: 0,0005 mm (Medallón; GEOS 3.12 vs 3.13).

## Cómo probar
- `python herramientas/armar.py` → `dist/`; `python -m http.server -d dist`.
- `python pruebas/prueba_navegador.py` (dependencias en `pruebas/requirements.txt`; en la nube de Claude:
  venv aparte, `SIGNWEB_CHROMIUM=/opt/pw-browsers/chromium`, y `cdn.jsdelivr.net` permitido en la red del entorno).
  Tiene que terminar en «OK: 6 casos × 4 formatos coinciden».

## Etapa 1 (14-dic-2026)
- `puente.py` expone `CAMPOS` / `RANGOS` (los del escritorio, `ADJUSTMENTS`); desplazamientos en % como en la UI de
  escritorio. Campos vacíos = automático (mayúscula, puente, agujero) con el valor calculado de sugerencia.
- La página recalcula sola 350 ms después de la última tecla; un pedido a la vez (`aplicar` con cola).
- Si cambian los modelos o marcos del motor: `python herramientas/miniaturas.py` y subir `web/miniaturas/`.
- Un `.sfg` con logo o capas agregadas se abre y se conserva, pero esas capas todavía no se editan.
- «Corregir automáticamente» es `core.autocorrect` del escritorio: da los mismos cambios (comprobado con Taller
  mecánico a 150 × 80: sube el espaciado y los avisos siguen, igual que en escritorio).

## Caché del navegador (14-dic-2026)
- GitHub Pages deja los archivos 10 minutos en caché: justo después de publicar, Edge mezcló el `index.html` nuevo
  con el `app.js` viejo y la página quedó en «Cargando…». `armar.py` reemplaza `__VERSION__` (huella de
  index / estilos / app / worker / motor.zip) en las direcciones de `estilos.css`, `app.js`, `worker.js` y
  `motor.zip`. Cualquier archivo nuevo que dependa de la versión de la página tiene que pedirse con `?v=__VERSION__`.

## Mover con el mouse (14-dic-2026)
- La vista previa trae `<g class="elementos">` con el dibujo y el recuadro (`layout_frames`) de texto, subtítulo y
  adorno. Arrastrar = desplazamiento en % del ancho / alto del cartel, igual que el escritorio (`_move_layout`);
  Mayúsculas = un solo eje y sin imán; flechas = 1 mm (con Mayúsculas 10 mm) sobre el elegido.
- Imán como `align_layout` del escritorio (8 px, centro del cartel y bordes / centros de los otros). Manijas: esquinas
  = escala desde el centro (5–400 %), punto de arriba = giro (Mayúsculas: de a 15°), mismas fórmulas que
  `app/ui/preview.py` / `handles.py`.
- Deshacer / rehacer: pila de `.sfg` enteros (100 pasos). Ctrl + Z dentro de un campo es el del navegador.

## Pictogramas y logos (14-dic-2026)
- `puente.py`: `agregar_pictograma`, `agregar_logo` (PNG o JPG → PNG en el proyecto, como `load_logo`), `borrar_capa`
  (con `remap_groups` / `remap_layer_states` / `remap_component_bridges`, como `_delete_component`), ubicación libre
  = `_guess_graphic_placement` del escritorio. Todo va a `layers` (el `logo` viejo se pasa ahí al editar).
- La página ve cada gráfico como campos `capa:i:x|y|ancho|giro|mascara|umbral|suavizado|area_minima|color|
  reemplaza_adorno|texto|fuente` (centro en % del cartel, y hacia arriba). Se arrastran como los textos.
- Agregar un logo carga OpenCV antes (10,7 MB, una vez) para ubicarlo en un lugar libre.
- Miniaturas de los 113 pictogramas en `web/miniaturas/pictogramas/` (`herramientas/miniaturas.py`).

## Cuentas (14-dic-2026)
- Firebase `signweb-46d46` (Authentication con Google y correo; dominio autorizado gmsoftware1973.github.io). La
  configuración web está en `web/cuentas.js` (no es secreta). **Decisión de Max: por ahora solo ingreso**, sin cupo
  ni Pro; el editor anda igual con o sin cuenta.
- Firebase 13.5.0 se sirve desde el sitio: `armar.py` baja el paquete npm (huella SHA-512), toma
  `firebase-app.js` / `firebase-auth.js` y cambia las direcciones de gstatic por `./`.
- La prueba manda un ingreso con un correo que no existe y espera «El correo o la contraseña no coinciden.» (llega
  de identitytoolkit.googleapis.com, permitido en la nube). No crea cuentas. Google (ventana emergente) no se prueba.

## Colores y pantalla de carga (14-dic-2026)
- `estilos.css` usa la paleta «Azul» del escritorio (`app/ui/paleta.py`): acento #1f5fae, tarjetas #ecf1f7, Exportar en
  ámbar (#ffbc37, clase `accion`), lienzo pizarra con grilla y la chapa clara (#e7eff3) como en la vista del escritorio.
- Pantalla de carga (`#carga`): barra con % que sigue los pasos del worker (`PASOS_CARGA` en app.js: tramos y segundos
  medidos; dentro de un paso avanza sola y frena antes del final). Se cierra justo antes de `signweb.listo = true`;
  si falla el arranque muestra el error y «Recargar la página».

## Reglas y pestañas (14-dic-2026)
- La vista previa va dentro de `.area` con dos reglas en mm (`#regla-x`, `#regla-y`, canvas): 0 en el borde izquierdo y en
  el de abajo del cartel, como el escritorio. `dibujarReglas()` usa `getScreenCTM` del SVG; la grilla del fondo de
  `#lienzo` se alinea con la regla (fuerte en cada número, fina a la mitad). Se redibuja al generar y al cambiar de tamaño.
- Columna izquierda = 8 hojas (`#hojas details[data-hoja]`) y 8 íconos cuadrados abajo en 4 × 2 (`#pestanas`); una hoja
  a la vez (`abrirHoja`). Agrupado para que entren en 8: Modelo + Composición, Marco + Perforaciones. Sin adorno en la
  plantilla, la pestaña Adorno se apaga. Rendimiento es el ícono `#btn-rendimiento` de la barra (diálogo).
- La prueba abre la pestaña del campo antes de escribir (`editar_como_persona`), como una persona.

## Puntas redondeadas, ancho del borde y zoom (14-dic-2026)
- **Se aparta del escritorio** (pedido de Max): `web/py/extras_web.py` agrega dos opciones que el motor no tiene, sin
  tocar `motor/`: reemplaza `pipeline.frame_shape` (redondea solo las esquinas convexas de 88°–92°, radio limitado a la
  mitad del lado más corto) y `pipeline._decorative_cut` (ancho del borde en mm; la separación del canto sigue igual).
  Los valores viven en `extras_web.OPCIONES`; con 0 y automático el resultado es el del escritorio (la prueba de los
  6 casos lo confirma). `MARCOS_CON_PUNTAS` = marcos con alguna esquina de 90° (la página muestra el campo solo ahí).
- En el .sfg van en la clave `"signweb"` **solo si se usan**; `abrir_sfg` la saca antes de `load_project`. Un .sfg con
  esa clave **no abre en el escritorio** (rechaza campos desconocidos).
- Zoom: `vista` en app.js cambia el `viewBox` del SVG (rueda = al cursor, botones + / −, «Ajustar» = cartel entero,
  teclas + − 0 con la vista elegida); arrastrar el fondo mueve la vista. Arrastre, manijas y reglas usan
  `getScreenCTM`, así que siguen andando con zoom. `.area` es `overflow: clip` (con `hidden` el foco la desplazaba).

## Perforaciones movibles (14-dic-2026)
- Otra opción propia de la web (`extras_web.OPCIONES["agujeros"]` = `[[dx, dy], …]` mm por perforación, desde donde la
  pone el motor): reemplaza `pipeline._mounting` y vuelve a controlar que cada una quede dentro del cartel y que no se
  pisen. La vista trae cada agujero como `data-elemento="agujero:i"` (se arrastra y se mueve con flechas, sin
  manijas de tamaño ni giro); la página manda `agujero:i:dx|dy`. «Volver a su lugar» = `agujeros: []`. Va en la clave
  `"signweb"` del .sfg como las otras.
- Imán y guías usan el tamaño del cartel (`ultimo`), no el `viewBox` (con zoom el viewBox es solo lo que se ve).

## Mis diseños en la cuenta (14-dic-2026)
- **Todo gratis** (decisión de Max): Firestore en el plan Spark del mismo proyecto `signweb-46d46`; sin Storage, sin Blaze,
  sin servidor. Límites Spark: 1 GiB guardado, 50 000 lecturas y 20 000 escrituras por día.
- `web/nube.js` (botón «Mis diseños», diálogo `#dialogo-nube`); Firestore lite se importa recién al usarlo.
- Datos: `usuarios/{uid}/disenos/{id}` = {nombre, sfg (cada logo cambiado por `@logo:<sha256>`), miniatura webp,
  logos[], ancho, alto, creado, actualizado}; `usuarios/{uid}/logos/{sha256}` = {partes, largo} y
  `.../partes/{n}` = {datos} de hasta 900 000 caracteres (el documento de Firestore tiene tope de 1 MB). Un logo que ya
  está no se vuelve a subir; al borrar un diseño se borran los logos que ningún otro usa.
- Reglas en `firestore.rules` (cada cuenta lee y escribe solo `usuarios/{su uid}/...`); se pegan en la consola.
- Prueba: con los emuladores levantados (`firebase emulators:start --only auth,firestore --project demo-signweb`,
  ver `firebase.json`; necesita Java) `prueba_navegador.py` abre la página con `?emulador` y prueba guardar, logo en
  pedazos sin duplicar, abrir, reglas y borrar. Sin emuladores lo saltea y lo dice.

## Grupos y puentes a mano (14-dic-2026)
- **Grupos** (`spec.groups`, como el escritorio): Mayúsculas / Ctrl + clic elige varios; «Agrupar» (Ctrl + G) y
  «Desagrupar» (Ctrl + Mayúsculas + G) en la barra de herramientas abajo a la izquierda de la vista. `puente.agrupar` /
  `desagrupar` / `mover_grupo` (este usa `core.groups.transform_group`: mover en mm, agrandar y girar desde el centro del
  recuadro). La vista dibuja cada grupo como un solo `data-elemento="grupo:i"` con el recuadro de `group_frame`.
- **Puentes a mano** (`spec.manual_bridges`, fracción del diseño): botón «Puentes a mano»; arrastrar de chapa a chapa
  cruzando el calado; manijas en los extremos y en el medio; Mayúsculas = horizontal / vertical; Supr borra; Esc sale.
  Ojo: la vista va desde la caja del dibujo (`bbox`), que puede no coincidir con el diseño (monograma: 90,7 vs 185 de
  alto): por eso la respuesta trae `origen` y `diseno` para pasar de una a otro. Se guardan en el .sfg como el escritorio.

## Celular y tablet (15-dic-2026)
- Hasta 900 px de ancho: el dibujo arriba, las 8 pestañas en una fila y la hoja abajo (panel 42 % del alto; 34 % en el
  celular); la página no se desplaza (`100dvh`). Hasta 480 px: textos cortos (`.largo` se esconde, `.corto` aparece),
  pestañas solo con ícono, sin leyenda ni Rendimiento, avisos de dos renglones con desplazamiento (si no, se comían el
  dibujo: con avisos el lienzo bajaba a 147 px).
- Táctil (`pointer: coarse`): manijas de 11 px (5 con mouse) y la de giro a 40 px; botón «Varios» = elegir varios sin
  Mayúsculas. Dos dedos = pellizcar (zoom al punto medio) y mover la vista: se escucha en la fase de captura del
  `#lienzo` y el segundo dedo cancela el arrastre del primero. `touchstart` / `touchmove` con `preventDefault` y
  `gesturestart` (Safari) para que el navegador no agrande la página entera.
- **Regla que crecía sin fin** (Android real de Max, 15-dic): el `<canvas>` de la regla tiene tamaño propio (sus píxeles
  del aparato); con filas `1fr` agrandaba la fila de la grilla → `ResizeObserver` → lienzo más grande → … y el cartel
  quedaba centrado fuera de la vista (lienzo vacío, regla en blanco). Arreglo: `contain: size` en `.regla` y filas /
  columnas `minmax(0, 1fr)` en `.area`. En el emulador no aparecía solo: la prueba fuerza un lienzo de 6000 px.
- Prueba `probar_tactil`: iPhone 13 emulado con toques de CDP (`Input.dispatchTouchEvent`). Safari / iOS real y
  Android real no se probaron.

## Caché sin conexión, app instalable y datos para cotizar (15-dic-2026)
- `web/sw.js` (service worker): dos cachés, `signweb-sitio` (lo del sitio) y `signweb-pyodide-314.0.8` (el CDN).
  Lleva `__VERSION__` como el resto: **cada publicación es un service worker nuevo** que al instalarse baja la página y
  los archivos `?v=versión` y al activarse borra los `?v=` de otras versiones (y cachés de otro Pyodide). Navegación =
  primero la red (la copia guardada solo sin conexión); `?v=`, Pyodide, `firebase/13.5.0/` y `ruedas/` = primero la
  caché (nunca cambian); fuentes, miniaturas y ejemplos = de la caché y se actualizan por detrás. Firebase (cuentas,
  Firestore) no se toca. Si cambia la versión de Pyodide, cambiarla también en `sw.js`.
- En la primera visita el SW todavía no atiende al worker: al terminar de cargar, la página le pasa las direcciones
  que bajaron ella y el worker (`recursos` en el mensaje `listo` / `descarga_extra`) y el SW las guarda (salen de la
  caché HTTP). Medido en Chromium: segunda visita 0 bytes por la red; sin conexión carga y dibuja. El arranque sigue en
  ~6 s (lo domina iniciar Python), lo que se ahorra es la descarga.
- Instalable: `manifest.webmanifest`, íconos en `web/iconos/` (`python herramientas/iconos.py`), botón «Instalar» que
  aparece con `beforeinstallprompt` (Chrome / Edge / Android; Safari se instala desde «Compartir → Agregar a inicio»).
- Datos para cotizar (`puente._cotizar`, hoja Corte + «Copiar los datos»): largo de corte = suma de los contornos del
  DXF; perforaciones = un contorno cerrado cada una (incluye agujeros de fijación y el borde); chapa necesaria = caja del
  dibujo; chapa del cartel = área de `material`; peso en acero 7,85 g/cm³.
