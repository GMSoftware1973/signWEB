// Web Worker: carga Pyodide y el motor de SignForge, y atiende los pedidos de la página.
// Corre aparte para que la página no se congele mientras Python calcula. Es un worker de tipo módulo:
// Pyodide se carga con import() desde el CDN.

const PYODIDE_VERSION = "314.0.8";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
// Paquetes que trae Pyodide. OpenCV se carga recién cuando un diseño tiene un logo PNG.
const PAQUETES = ["numpy", "shapely", "pillow", "fonttools", "pyparsing", "typing-extensions", "micropip"];
// Ruedas que no vienen con Pyodide: se sirven desde el mismo sitio (ver herramientas/armar.py).
const RUEDAS = ["ezdxf-1.4.5-py3-none-any.whl", "uharfbuzz-0.57.0-cp311-abi3-pyemscripten_2026_0_wasm32.whl"];

let pyodide = null;
let puente = null;
const cargados = new Set();

function avisar(tipo, datos) {
  postMessage({ tipo, ...datos });
}

async function medir(paso, tarea) {
  const t0 = performance.now();
  avisar("progreso", { paso });
  const salida = await tarea();
  avisar("medicion", { paso, ms: Math.round(performance.now() - t0) });
  return salida;
}

// Bytes que bajó el worker (Pyodide, librerías, ruedas, motor). Lo que estaba en la caché suma 0.
function descargado() {
  const recursos = performance.getEntriesByType("resource");
  return {
    red: recursos.reduce((suma, r) => suma + (r.transferSize || 0), 0),
    archivos: recursos.reduce((suma, r) => suma + (r.encodedBodySize || 0), 0),
  };
}

// Direcciones que bajó el worker: la página se las pasa al service worker para guardarlas (ver sw.js).
function recursos() {
  return performance.getEntriesByType("resource").map((r) => r.name);
}

async function iniciar() {
  const base = new URL("./", self.location.href).href;
  pyodide = await medir("Python (Pyodide)", async () => {
    const { loadPyodide } = await import(PYODIDE_URL + "pyodide.mjs");
    return loadPyodide({ indexURL: PYODIDE_URL });
  });
  await medir("Librerías (numpy, shapely, Pillow, fontTools)", () => pyodide.loadPackage(PAQUETES));
  await medir("ezdxf y uharfbuzz", async () => {
    const micropip = pyodide.pyimport("micropip");
    await micropip.install(RUEDAS.map((r) => base + "ruedas/" + r), { deps: false });
  });
  await medir("Motor de SignForge", async () => {
    const zip = await (await fetch(base + "motor.zip?v=__VERSION__")).arrayBuffer();
    pyodide.unpackArchive(zip, "zip", { extractDir: "/home/pyodide/signweb" });
    pyodide.runPython("import sys; sys.path.insert(0, '/home/pyodide/signweb')");
    puente = pyodide.pyimport("puente");
  });
  avisar("listo", { catalogo: JSON.parse(puente.catalogo()), descarga: descargado(), recursos: recursos() });
}

async function cargarPaquete(nombre) {
  if (cargados.has(nombre)) return;
  const antes = descargado().red;
  await medir(`Carga extra: ${nombre}`, () => pyodide.loadPackage([nombre]));
  avisar("descarga_extra", { paso: nombre, bytes: descargado().red - antes, recursos: recursos() });
  cargados.add(nombre);
}

const OPERACIONES = {
  abrir_sfg: (texto) => JSON.parse(puente.abrir_sfg(texto)),
  nueva_plantilla: (clave) => JSON.parse(puente.nueva_plantilla(clave)),
  cambiar: (cambios) => JSON.parse(puente.cambiar(JSON.stringify(cambios))),
  estado: () => JSON.parse(puente.estado()),
  agregar_pictograma: (clave) => JSON.parse(puente.agregar_pictograma(clave)),
  async agregar_logo(nombre, bytes) {
    await cargarPaquete("opencv-python");  // para ubicarlo en un lugar libre hay que vectorizarlo
    return JSON.parse(puente.agregar_logo(nombre, bytes));
  },
  borrar_capa: (indice) => JSON.parse(puente.borrar_capa(indice)),
  agrupar: (claves) => JSON.parse(puente.agrupar(JSON.stringify(claves))),
  desagrupar: (indice) => JSON.parse(puente.desagrupar(indice)),
  mover_grupo: (indice, x, y, factor, angulo) => JSON.parse(puente.mover_grupo(indice, x, y, factor, angulo)),
  corregir: (permitir) => JSON.parse(puente.corregir(Boolean(permitir))),
  async generar() {
    let salida = JSON.parse(puente.generar());
    if (salida.necesita) {
      await cargarPaquete(salida.necesita);
      salida = JSON.parse(puente.generar());
    }
    return salida;
  },
  exportar(formato, anchoPng) {
    const t0 = performance.now();
    const proxy = puente.exportar(formato, anchoPng || 2000);
    const bytes = proxy.toJs();
    proxy.destroy();
    return { bytes, ms: Math.round(performance.now() - t0) };
  },
  guardar_sfg() {
    const proxy = puente.guardar_sfg();
    const bytes = proxy.toJs();
    proxy.destroy();
    return { bytes };
  },
};

const inicio = iniciar().catch((error) => avisar("error_inicio", { mensaje: String(error) }));

onmessage = async ({ data }) => {
  await inicio;
  const { id, op, args } = data;
  try {
    const resultado = await OPERACIONES[op](...(args || []));
    const transferir = resultado && resultado.bytes ? [resultado.bytes.buffer] : [];
    postMessage({ tipo: "respuesta", id, resultado }, transferir);
  } catch (error) {
    // Los ValueError del motor traen mensajes para el usuario: mostrar solo la última línea.
    const texto = String(error.message || error).trim().split("\n").pop().replace(/^\w+Error: /, "");
    postMessage({ tipo: "respuesta", id, error: texto });
  }
};
