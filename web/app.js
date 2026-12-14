// Página de la prueba técnica: formulario, vista previa, exportación y mediciones.
// El cálculo lo hace el motor de SignForge en worker.js (Pyodide).

const worker = new Worker("worker.js", { type: "module" });
const pendientes = new Map();
let siguienteId = 1;
let nombreDiseno = "cartel";
const t0Pagina = performance.now();

const $ = (id) => document.getElementById(id);
const numero = new Intl.NumberFormat("es", { maximumFractionDigits: 1 });
const CAMPOS = ["text", "subtitle", "font", "width", "height"];

function pedir(op, ...args) {
  const id = siguienteId++;
  return new Promise((resolver, rechazar) => {
    pendientes.set(id, { resolver, rechazar });
    worker.postMessage({ id, op, args });
  });
}

function estado(texto, error = false) {
  $("estado").textContent = texto;
  $("estado").classList.toggle("error", error);
}

function medir(paso, valor) {
  const fila = document.createElement("tr");
  fila.innerHTML = "<td></td><td></td>";
  fila.cells[0].textContent = paso;
  fila.cells[1].textContent = valor;
  $("mediciones").tBodies[0].append(fila);
  window.signweb.mediciones.push({ paso, valor });
}

const segundos = (ms) => (ms < 1000 ? new Intl.NumberFormat("es", { maximumFractionDigits: 2 }).format(ms / 1000)
                                     : numero.format(ms / 1000)) + " s";

const megas = (bytes) => numero.format(bytes / 1e6) + " MB";

function descargaPagina() {
  return performance.getEntriesByType("resource").reduce((suma, r) => suma + (r.transferSize || 0), 0);
}

function habilitar(si) {
  document.querySelectorAll("input, select, button").forEach((el) => { el.disabled = !si; });
  if (si) document.querySelectorAll(".botones button").forEach((el) => { el.disabled = !window.signweb.generado; });
}

function mostrarSpec(spec) {
  for (const campo of CAMPOS) {
    const valor = spec[campo];
    $(campo).value = typeof valor === "number" ? String(valor).replace(".", ",") : valor;
  }
}

function leerNumero(texto, nombre) {
  const valor = Number(String(texto).trim().replace(",", "."));
  if (!Number.isFinite(valor) || valor <= 0) throw new Error(`Revisá el ${nombre}: tiene que ser un número mayor que 0.`);
  return valor;
}

async function generar() {
  habilitar(false);
  estado("Generando…");
  try {
    const cambios = { text: $("text").value, subtitle: $("subtitle").value, font: $("font").value,
                      width: leerNumero($("width").value, "ancho"), height: leerNumero($("height").value, "alto") };
    await pedir("cambiar", cambios);
    const t0 = performance.now();
    const r = await pedir("generar");
    const total = performance.now() - t0;
    $("vista").innerHTML = r.svg;
    $("datos").textContent = `${numero.format(r.ancho)} × ${numero.format(r.alto)} mm · ` +
      `${r.contornos} contornos · ${r.puentes} puentes`;
    const avisos = $("avisos");
    avisos.replaceChildren();
    for (const texto of [r.bloqueo, ...r.avisos].filter(Boolean)) {
      const li = document.createElement("li");
      li.textContent = texto;
      if (texto === r.bloqueo) li.className = "bloqueo";
      avisos.append(li);
    }
    window.signweb.generado = true;
    window.signweb.ultimo = r;
    medir(`Generar «${nombreDiseno}» (motor / total)`, `${segundos(r.ms)} / ${segundos(total)}`);
    estado("Listo.");
  } catch (error) {
    estado(error.message, true);
  } finally {
    habilitar(true);
  }
}

function descargar(bytes, nombre, tipo) {
  const url = URL.createObjectURL(new Blob([bytes], { type: tipo }));
  const a = document.createElement("a");
  a.href = url;
  a.download = nombre;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

const FORMATOS = {
  "dxf-r12": [".dxf", "application/dxf"],
  "dxf-r2010": ["-R2010.dxf", "application/dxf"],
  svg: [".svg", "image/svg+xml"],
  png: [".png", "image/png"],
};

async function exportar(formato) {
  habilitar(false);
  estado("Exportando…");
  try {
    const { bytes, ms } = await pedir("exportar", formato);
    const [sufijo, tipo] = FORMATOS[formato];
    descargar(bytes, nombreDiseno + sufijo, tipo);
    medir(`Exportar ${formato.toUpperCase()}`, segundos(ms));
    estado("Listo.");
  } catch (error) {
    estado(error.message, true);
  } finally {
    habilitar(true);
  }
}

async function abrir(texto, nombre) {
  habilitar(false);
  try {
    nombreDiseno = nombre;
    mostrarSpec(await pedir("abrir_sfg", texto));
    window.signweb.generado = false;
  } catch (error) {
    estado(error.message, true);
    habilitar(true);
    return;
  }
  await generar();
}

worker.onmessage = ({ data }) => {
  if (data.tipo === "respuesta") {
    const { resolver, rechazar } = pendientes.get(data.id);
    pendientes.delete(data.id);
    if (data.error) rechazar(new Error(data.error));
    else resolver(data.resultado);
  } else if (data.tipo === "progreso") {
    estado(`Cargando: ${data.paso}…`);
  } else if (data.tipo === "medicion") {
    medir(data.paso, segundos(data.ms));
  } else if (data.tipo === "descarga_extra") {
    medir(`Descarga extra: ${data.paso}`, megas(data.bytes));
  } else if (data.tipo === "listo") {
    medir("Arranque total", segundos(performance.now() - t0Pagina));
    const red = descargaPagina() + data.descarga.red;
    medir("Descarga por la red", megas(red));
    medir("Tamaño de lo cargado (comprimido)", megas(data.descarga.archivos));
    window.signweb.descarga = { red, archivos: data.descarga.archivos };
    const { plantillas, fuentes } = data.catalogo;
    for (const p of plantillas) $("plantilla").append(new Option(p.nombre, p.clave));
    for (const f of fuentes) $("font").append(new Option(f, f));
    window.signweb.listo = true;
    habilitar(true);
    estado("Motor listo. Elegí un ejemplo o una plantilla.");
  } else if (data.tipo === "error_inicio") {
    estado("No se pudo cargar el motor: " + data.mensaje, true);
    window.signweb.errorInicio = data.mensaje;
  }
};

$("ejemplo").addEventListener("change", async (e) => {
  if (!e.target.value) return;
  const nombre = e.target.value;
  const texto = await (await fetch(`ejemplos/${nombre}.sfg`)).text();
  await abrir(texto, nombre);
});

$("plantilla").addEventListener("change", async (e) => {
  if (!e.target.value) return;
  habilitar(false);
  try {
    nombreDiseno = e.target.value;
    mostrarSpec(await pedir("nueva_plantilla", e.target.value));
  } catch (error) {
    estado(error.message, true);
    habilitar(true);
    return;
  }
  await generar();
});

$("abrir").addEventListener("change", async (e) => {
  const archivo = e.target.files[0];
  if (archivo) await abrir(await archivo.text(), archivo.name.replace(/\.sfg$/i, ""));
});

$("generar").addEventListener("click", generar);
document.querySelectorAll(".botones button[data-formato]").forEach((b) => {
  b.addEventListener("click", () => exportar(b.dataset.formato));
});
$("guardar").addEventListener("click", async () => {
  const { bytes } = await pedir("guardar_sfg");
  descargar(bytes, nombreDiseno + ".sfg", "application/json");
});

// Para las pruebas automáticas (pruebas/prueba_navegador.py).
window.signweb = { pedir, mediciones: [], listo: false, generado: false, abrir, generar };
