// SignWEB · editor básico (Etapa 1): formulario, galerías de modelos y marcos, vista previa automática,
// avisos con corrección automática, abrir / guardar .sfg y exportar. El cálculo lo hace el motor de
// SignForge en worker.js (Pyodide); acá solo se arma la página.

const worker = new Worker("worker.js?v=__VERSION__", { type: "module" });
const pendientes = new Map();
let siguienteId = 1;
const t0Pagina = performance.now();

const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];
const numero = new Intl.NumberFormat("es", { maximumFractionDigits: 2 });
const numeroFino = new Intl.NumberFormat("es", { maximumFractionDigits: 4, useGrouping: false });
const GUARDADO = "signweb.diseno";
// Campos que, vacíos, quedan en automático: el valor calculado se muestra como sugerencia.
const AUTOMATICOS = { cap_height_mm: "mayuscula", bridge_width_mm: "ancho_puente", hole_diameter_mm: "diametro_agujero" };

let catalogo = null;
let datos = null;          // Estado del proyecto que devuelve Python (puente.estado)
let ultimo = null;         // Último resultado de generar
let nombreDiseno = "cartel";
let modificado = false;

// ---------------------------------------------------------------- Comunicación con el worker

function pedir(op, ...args) {
  const id = siguienteId++;
  return new Promise((resolver, rechazar) => {
    pendientes.set(id, { resolver, rechazar });
    worker.postMessage({ id, op, args });
  });
}

function estado(texto, error = false) {
  $("#estado").textContent = texto;
  $("#estado").classList.toggle("error", error);
}

const segundos = (ms) => (ms < 1000 ? new Intl.NumberFormat("es", { maximumFractionDigits: 2 }).format(ms / 1000)
                                     : numero.format(ms / 1000)) + " s";
const megas = (bytes) => numero.format(bytes / 1e6) + " MB";

function medir(paso, valor) {
  const fila = $("#mediciones").tBodies[0].insertRow();
  fila.insertCell().textContent = paso;
  fila.insertCell().textContent = valor;
  window.signweb.mediciones.push({ paso, valor });
}

// ---------------------------------------------------------------- Números con coma decimal

function mostrarNumero(valor) {
  return valor === null || valor === undefined ? "" : numeroFino.format(valor);
}

function leerNumero(texto) {
  const limpio = String(texto).trim().replace(/\s/g, "").replace(",", ".");
  if (limpio === "") return null;
  const valor = Number(limpio);
  return Number.isFinite(valor) ? valor : NaN;
}

// ---------------------------------------------------------------- Formulario

function armarCamposNumericos() {
  for (const grupo of $$("[data-campos]")) {
    for (const item of grupo.dataset.campos.split("|")) {
      const [clave, rotulo] = item.split("=");
      const [minimo, maximo, paso] = catalogo.rangos[clave];
      const caja = document.createElement("label");
      caja.className = "numero";
      caja.innerHTML = `<span></span><span class="control"><input type="text" inputmode="decimal" autocomplete="off">` +
        `<button type="button" tabindex="-1" aria-label="Menos">−</button>` +
        `<button type="button" tabindex="-1" aria-label="Más">+</button></span>`;
      caja.firstChild.textContent = rotulo;
      const entrada = $("input", caja);
      entrada.dataset.campo = clave;
      entrada.dataset.numero = "";
      entrada.dataset.minimo = minimo;
      entrada.dataset.maximo = maximo;
      const [menos, mas] = $$("button", caja);
      const sumar = (signo) => {
        const actual = leerNumero(entrada.value);
        const base = Number.isFinite(actual) && actual !== null ? actual
          : (AUTOMATICOS[clave] && ultimo ? ultimo[AUTOMATICOS[clave]] : minimo) ?? minimo;
        const pasos = Math.round(base / paso) + signo;
        entrada.value = mostrarNumero(Math.min(maximo, Math.max(minimo, +(pasos * paso).toFixed(6))));
        campoCambiado(entrada, 0);
      };
      menos.addEventListener("click", () => sumar(-1));
      mas.addEventListener("click", () => sumar(1));
      grupo.append(caja);
    }
  }
}

function validarNumero(entrada) {
  const valor = leerNumero(entrada.value);
  const clave = entrada.dataset.campo;
  let error = "";
  if (valor === null) {
    if (!AUTOMATICOS[clave]) error = "Completá este campo.";
  } else if (Number.isNaN(valor)) {
    error = "Escribí un número (con coma o punto decimal).";
  } else if (valor < +entrada.dataset.minimo || valor > +entrada.dataset.maximo) {
    error = `Tiene que estar entre ${mostrarNumero(+entrada.dataset.minimo)} y ${mostrarNumero(+entrada.dataset.maximo)}.`;
  } else if (clave === "mounting_count" && !Number.isInteger(valor)) {
    error = "Tiene que ser un número entero.";
  }
  entrada.closest(".numero").classList.toggle("invalido", Boolean(error));
  entrada.title = error;
  return error ? undefined : valor;
}

function valorDe(entrada) {
  if (entrada.type === "checkbox") return entrada.checked;
  if ("numero" in entrada.dataset) return validarNumero(entrada);
  return entrada.value;
}

function campoCambiado(entrada, demora = 350) {
  const valor = valorDe(entrada);
  if (valor === undefined) {
    estado(`Revisá «${entrada.closest(".numero").firstChild.textContent}»: ${entrada.title}`, true);
    return;
  }
  programar({ [entrada.dataset.campo]: valor }, demora);
}

function mostrarDatos() {
  for (const entrada of $$("[data-campo]")) {
    const clave = entrada.dataset.campo;
    if (!(clave in datos)) continue;
    if (entrada.type === "checkbox") entrada.checked = Boolean(datos[clave]);
    else if (document.activeElement === entrada) continue;  // no pisar lo que la persona está escribiendo
    else if ("numero" in entrada.dataset) {
      entrada.value = mostrarNumero(datos[clave]);
      entrada.closest(".numero").classList.remove("invalido");
    } else entrada.value = datos[clave] ?? "";
  }
  for (const selector of $$("[data-fuente]")) selector.mostrar(datos[selector.dataset.fuente]);
  const plantilla = catalogo.plantillas.find((p) => p.clave === datos.template);
  $("#nombre-modelo").textContent = plantilla.nombre;
  $("#img-modelo").src = `miniaturas/modelos/${datos.template}.svg`;
  const marco = datos.frame || datos.marco_plantilla;
  const nombreMarco = catalogo.marcos.flatMap((f) => f.marcos).find((m) => m.clave === marco)?.nombre ?? marco;
  $("#nombre-marco").textContent = datos.frame ? nombreMarco : `${nombreMarco} (de la plantilla)`;
  $("#img-marco").src = `miniaturas/marcos/${marco}.svg`;
  $("#seccion-adorno").hidden = !datos.tiene_adorno;
  for (const entrada of $$('[data-campo="mounting_count"], [data-campo="hole_diameter_mm"]')) {
    entrada.disabled = !datos.mounting_holes;
  }
}

function mostrarAutomaticos() {
  for (const [clave, dato] of Object.entries(AUTOMATICOS)) {
    const entrada = $(`[data-campo="${clave}"]`);
    const valor = ultimo?.[dato];
    entrada.placeholder = valor ? `Auto (${mostrarNumero(+valor.toFixed(2))})` : "Auto";
  }
}

// ---------------------------------------------------------------- Selector de fuentes

const fuentesCargadas = new Set();

function cargarFuente(nombre) {
  if (fuentesCargadas.has(nombre)) return;
  fuentesCargadas.add(nombre);
  const { archivo } = catalogo.fuentes.find((f) => f.nombre === nombre);
  const cara = new FontFace(`SF ${nombre}`, `url(fuentes/${encodeURIComponent(archivo)})`);
  document.fonts.add(cara);
  cara.load().catch(() => {});
}

function armarSelectorFuente(caja) {
  const clave = caja.dataset.fuente;
  const opciones = [...(caja.dataset.igual ? [{ valor: null, texto: caja.dataset.igual }] : []),
                    ...catalogo.fuentes.map((f) => ({ valor: f.nombre, texto: f.nombre }))];
  const boton = document.createElement("button");
  boton.type = "button";
  boton.setAttribute("aria-haspopup", "listbox");
  const lista = document.createElement("ul");
  lista.setAttribute("role", "listbox");
  lista.hidden = true;
  for (const opcion of opciones) {
    const item = document.createElement("li");
    item.setAttribute("role", "option");
    item.textContent = opcion.texto;
    if (opcion.valor) item.style.fontFamily = `"SF ${opcion.valor}", system-ui`;
    item.addEventListener("click", () => {
      lista.hidden = true;
      caja.mostrar(opcion.valor);
      programar({ [clave]: opcion.valor }, 0);
    });
    lista.append(item);
  }
  boton.addEventListener("click", () => {
    lista.hidden = !lista.hidden;
    if (!lista.hidden) catalogo.fuentes.forEach((f) => cargarFuente(f.nombre));
  });
  document.addEventListener("click", (e) => { if (!caja.contains(e.target)) lista.hidden = true; });
  caja.append(boton, lista);
  caja.mostrar = (valor) => {
    const opcion = opciones.find((o) => o.valor === valor) ?? { valor, texto: valor };
    boton.innerHTML = "<span></span><span aria-hidden=\"true\">▾</span>";
    boton.firstChild.textContent = opcion.texto;
    boton.firstChild.style.fontFamily = valor ? `"SF ${valor}", system-ui` : "";
    if (valor) cargarFuente(valor);
    lista.querySelectorAll("li").forEach((li, i) => li.setAttribute("aria-selected", opciones[i].valor === valor));
  };
}

// ---------------------------------------------------------------- Cálculo (con cola: un pedido a la vez)

let cambiosPendientes = {};
let enCamino = {};  // cambios ya mandados al motor que todavía no volvieron
let temporizador = null;
let ocupado = false;
let otraVez = false;
let alTerminar = [];

function programar(cambios, demora = 350) {
  Object.assign(cambiosPendientes, cambios);
  clearTimeout(temporizador);
  temporizador = setTimeout(aplicar, demora);
}

async function aplicar() {
  clearTimeout(temporizador);
  if (ocupado) { otraVez = true; return; }
  ocupado = true;
  try {
    const cambios = cambiosPendientes;
    cambiosPendientes = {};
    if (Object.keys(cambios).length) {
      enCamino = cambios;
      try {
        datos = await pedir("cambiar", cambios);
      } finally {
        enCamino = {};
      }
      modificado = true;
      mostrarDatos();
    }
    await generar();
  } catch (error) {
    estado(error.message, true);
    datos = await pedir("estado");
    mostrarDatos();
  } finally {
    ocupado = false;
    if (otraVez || Object.keys(cambiosPendientes).length) {
      otraVez = false;
      aplicar();
    } else {
      alTerminar.splice(0).forEach((f) => f());
    }
  }
}

function esperar() {
  // Para las pruebas: se resuelve cuando no queda nada por calcular.
  if (!ocupado && !Object.keys(cambiosPendientes).length) return Promise.resolve();
  return new Promise((resolver) => alTerminar.push(resolver));
}

function mostrarResultado(r) {
  ultimo = r;
  $("#lienzo").innerHTML = r.svg;
  marcarElegido();
  const partes = [`${numero.format(r.ancho)} × ${numero.format(r.alto)} mm`];
  if (r.mayuscula_real) partes.push(`mayúscula ${numero.format(r.mayuscula_real)} mm`);
  partes.push(`${r.contornos} contornos`, `${r.puentes} puentes de ${numero.format(r.ancho_puente)} mm`);
  $("#datos").textContent = partes.join(" · ");
  const lista = $("#avisos ul");
  lista.replaceChildren();
  if (r.bloqueo) {
    const li = document.createElement("li");
    li.className = "bloqueo";
    li.textContent = r.bloqueo;
    lista.append(li);
  }
  for (const aviso of r.avisos) {
    const li = document.createElement("li");
    li.textContent = aviso.texto;
    lista.append(li);
  }
  $("#avisos").hidden = !lista.children.length;
  for (const b of $$(".desplegable [data-formato]")) {
    b.disabled = Boolean(b.dataset.formato === "png" ? r.bloqueo_png : r.bloqueo);
    b.title = b.disabled ? (b.dataset.formato === "png" ? r.bloqueo_png : r.bloqueo) : "";
  }
  mostrarAutomaticos();
  window.signweb.generado = true;
  window.signweb.ultimo = r;
}

async function generar() {
  $("#lienzo").classList.add("calculando");
  estado("Calculando…");
  const t0 = performance.now();
  try {
    const r = await pedir("generar");
    mostrarResultado(r);
    estado(r.bloqueo ? "No se puede exportar todavía: revisá los avisos." : "Listo.", Boolean(r.bloqueo));
    window.signweb.tiempos.push({ diseno: nombreDiseno, motor: r.ms, total: performance.now() - t0 });
    guardarEnNavegador();
  } finally {
    $("#lienzo").classList.remove("calculando");
  }
}

async function guardarEnNavegador() {
  try {
    const { bytes } = await pedir("guardar_sfg");
    localStorage.setItem(GUARDADO, JSON.stringify({ nombre: nombreDiseno, sfg: new TextDecoder().decode(bytes) }));
  } catch {
    // Sin lugar o sin permiso: no se guarda, pero el editor sigue.
  }
}

// ---------------------------------------------------------------- Mover textos y adorno con el mouse

// Como en el escritorio: el desplazamiento se guarda en % del ancho y del alto del cartel (‑100 a 100).
let elegido = null;
let arrastre = null;

function marcarElegido() {
  for (const g of $$("#lienzo [data-elemento]")) g.classList.toggle("elegido", g.dataset.elemento === elegido);
}

function puntoSvg(evento) {
  const svg = $("#lienzo svg");
  const p = new DOMPoint(evento.clientX, evento.clientY).matrixTransform(svg.getScreenCTM().inverse());
  return { x: p.x, y: p.y };
}

function mover(clave, mmX, mmY) {
  // mmY hacia arriba (como el cartel), mmX hacia la derecha.
  const limitar = (v) => Math.round(Math.min(100, Math.max(-100, v)) * 100) / 100;
  // Si todavía hay un movimiento sin calcular (flechas seguidas), se suma a ese.
  const actual = (k) => cambiosPendientes[k] ?? enCamino[k] ?? datos[k];
  programar({
    [`${clave}_dx`]: limitar(actual(`${clave}_dx`) + (mmX / datos.width) * 100),
    [`${clave}_dy`]: limitar(actual(`${clave}_dy`) + (mmY / datos.height) * 100),
  }, 0);
}

function armarArrastre() {
  const lienzo = $("#lienzo");
  lienzo.addEventListener("pointerdown", (e) => {
    const g = e.target.closest("[data-elemento]");
    elegido = g ? g.dataset.elemento : null;
    marcarElegido();
    if (!g || e.button !== 0) return;
    e.preventDefault();
    lienzo.focus();
    lienzo.setPointerCapture(e.pointerId);
    arrastre = { clave: elegido, g, inicio: puntoSvg(e), dx: 0, dy: 0 };
    g.classList.add("arrastrando");
  });
  lienzo.addEventListener("pointermove", (e) => {
    if (!arrastre) return;
    const p = puntoSvg(e);
    let dx = p.x - arrastre.inicio.x;
    let dy = p.y - arrastre.inicio.y;
    if (e.shiftKey) {  // Con Mayúsculas, solo horizontal o solo vertical.
      if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0;
    }
    Object.assign(arrastre, { dx, dy });
    arrastre.g.setAttribute("transform", `translate(${dx} ${dy})`);
  });
  const soltar = () => {
    if (!arrastre) return;
    const { clave, dx, dy } = arrastre;
    arrastre = null;
    if (Math.hypot(dx, dy) > 0.2) mover(clave, dx, -dy);
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
  lienzo.addEventListener("keydown", (e) => {
    const flechas = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
    if (!elegido || !flechas[e.key] || !$(`#lienzo [data-elemento="${elegido}"]`)) return;
    e.preventDefault();
    const paso = e.shiftKey ? 10 : 1;
    mover(elegido, flechas[e.key][0] * paso, flechas[e.key][1] * paso);
  });
}

// ---------------------------------------------------------------- Abrir, nuevo, guardar, exportar

async function cargar(op, valor, nombre) {
  await esperar();
  ocupado = true;
  try {
    datos = await pedir(op, valor);
    nombreDiseno = nombre;
    modificado = op === "abrir_sfg" ? false : modificado;
    mostrarDatos();
    if (datos.capas_extra) {
      estado(`Este diseño tiene ${datos.capas_extra} gráfico(s) agregados: se conservan, pero todavía no se editan acá.`);
    }
    await generar();
  } catch (error) {
    estado(error.message, true);
  } finally {
    ocupado = false;
    alTerminar.splice(0).forEach((f) => f());
  }
}

function confirmarReemplazo() {
  return !modificado || confirm("Se reemplaza el diseño actual. Si lo querés conservar, primero guardalo como .sfg.");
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
  cerrarMenu();
  await esperar();
  let anchoPng = 2000;
  if (formato === "png") {
    anchoPng = leerNumero($("#ancho-png").value);
    if (!Number.isInteger(anchoPng) || anchoPng < 64 || anchoPng > 10000) {
      estado("Ingresá un ancho entero entre 64 y 10 000 píxeles para el PNG.", true);
      return;
    }
  }
  estado("Exportando…");
  try {
    const { bytes, ms } = await pedir("exportar", formato, anchoPng);
    const [sufijo, tipo] = FORMATOS[formato];
    descargar(bytes, nombreDiseno + sufijo, tipo);
    medir(`Exportar ${formato.toUpperCase()}`, segundos(ms));
    estado(`Exportado: ${nombreDiseno}${sufijo}`);
  } catch (error) {
    estado(error.message, true);
  }
}

function nombreDesdeTexto() {
  const base = (datos?.text || "cartel").normalize("NFD").replace(/[̀-ͯ]/g, "");
  return base.replace(/[^A-Za-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "cartel";
}

function cerrarMenu() {
  $("#menu-exportar .desplegable").hidden = true;
  $("#btn-exportar").setAttribute("aria-expanded", "false");
}

// ---------------------------------------------------------------- Galería (modelos y marcos)

function abrirGaleria(titulo, categorias, actual, elegir) {
  const dialogo = $("#dialogo-galeria");
  $("#titulo-galeria").textContent = titulo;
  const pestanas = $(".categorias", dialogo);
  const grilla = $(".grilla", dialogo);
  pestanas.replaceChildren();
  const mostrar = (categoria) => {
    $$("button", pestanas).forEach((b) => b.setAttribute("aria-selected", b.textContent === categoria.nombre));
    grilla.replaceChildren();
    for (const item of categoria.items) {
      const b = document.createElement("button");
      b.innerHTML = `<img alt="" loading="lazy"><span></span>`;
      $("img", b).src = item.imagen;
      $("span", b).textContent = item.nombre;
      if (item.clave === actual) b.setAttribute("aria-current", "true");
      b.addEventListener("click", () => { dialogo.close(); elegir(item.clave); });
      grilla.append(b);
    }
  };
  for (const categoria of categorias) {
    const b = document.createElement("button");
    b.setAttribute("role", "tab");
    b.textContent = categoria.nombre;
    b.addEventListener("click", () => mostrar(categoria));
    pestanas.append(b);
  }
  const inicial = categorias.find((c) => c.inicial) ?? categorias[0];
  mostrar(inicial);
  dialogo.showModal();
}

function galeriaModelos() {
  const items = catalogo.plantillas.map((p) => ({ clave: p.clave, nombre: p.nombre, categoria: p.categoria,
                                                  imagen: `miniaturas/modelos/${p.clave}.svg` }));
  const categorias = [{ nombre: "Todos los modelos", items }];
  for (const item of items) {
    let c = categorias.find((x) => x.nombre === item.categoria);
    if (!c) categorias.push(c = { nombre: item.categoria, items: [] });
    c.items.push(item);
  }
  abrirGaleria("Modelos de carteles", categorias, datos.template, async (clave) => {
    if (clave === datos.template || !confirmarReemplazo()) return;
    await cargar("nueva_plantilla", clave, clave);
    modificado = false;
  });
}

function galeriaMarcos() {
  const categorias = catalogo.marcos.map((familia) => {
    const items = familia.marcos.map((m) => ({ clave: m.clave, nombre: m.nombre, imagen: `miniaturas/marcos/${m.clave}.svg` }));
    const deLaPlantilla = familia.marcos.some((m) => m.clave === datos.marco_plantilla);
    if (deLaPlantilla) {
      items.unshift({ clave: "", nombre: "De la plantilla", imagen: `miniaturas/marcos/${datos.marco_plantilla}.svg` });
    }
    return { nombre: familia.familia, items, inicial: familia.marcos.some((m) => m.clave === (datos.frame || datos.marco_plantilla)) };
  });
  abrirGaleria("Marco exterior", categorias, datos.frame ?? "", (clave) => programar({ frame: clave || null }, 0));
}

// ---------------------------------------------------------------- Mensajes del worker

worker.onmessage = async ({ data }) => {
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
    const red = performance.getEntriesByType("resource").reduce((s, r) => s + (r.transferSize || 0), 0) + data.descarga.red;
    medir("Descarga por la red", megas(red));
    window.signweb.descarga = { red, archivos: data.descarga.archivos };
    catalogo = data.catalogo;
    if (!catalogo) {
      // Pasa si el navegador mezcla archivos de una versión anterior que tenía en caché.
      fallaInicio("La página se actualizó y el navegador mezcló archivos viejos. Recargá con Ctrl + F5.");
      return;
    }
    iniciarPagina().catch((error) => fallaInicio(error.message));
  } else if (data.tipo === "error_inicio") {
    fallaInicio(data.mensaje);
  }
};

function fallaInicio(mensaje) {
  estado("No se pudo cargar el motor: " + mensaje, true);
  const aviso = document.createElement("p");
  aviso.className = "vacio";
  aviso.textContent = `No se pudo cargar el motor (${mensaje}). Probá recargar la página con Ctrl + F5.`;
  $("#lienzo").replaceChildren(aviso);
  window.signweb.errorInicio = mensaje;
}

async function iniciarPagina() {
  armarCamposNumericos();
  armarArrastre();
  $$("[data-fuente]").forEach(armarSelectorFuente);
  for (const entrada of $$("[data-campo]")) {
    if (entrada.type === "checkbox" || entrada.tagName === "SELECT") {
      entrada.addEventListener("change", () => campoCambiado(entrada, 0));
    } else {
      entrada.addEventListener("input", () => campoCambiado(entrada));
      entrada.addEventListener("keydown", (e) => { if (e.key === "Enter") campoCambiado(entrada, 0); });
    }
  }
  for (const b of $$("[data-restablecer]")) {
    const k = b.dataset.restablecer;
    b.addEventListener("click", () => programar({ [`${k}_dx`]: 0, [`${k}_dy`]: 0 }, 0));
  }
  $("#btn-modelo").addEventListener("click", galeriaModelos);
  $("#btn-marco").addEventListener("click", galeriaMarcos);
  $("#dialogo-galeria [data-cerrar]").addEventListener("click", () => $("#dialogo-galeria").close());
  $("#btn-nuevo").addEventListener("click", async () => {
    if (!confirmarReemplazo()) return;
    await cargar("nueva_plantilla", "rectangular", "cartel");
    modificado = false;
  });
  $("#abrir").addEventListener("change", async (e) => {
    const archivo = e.target.files[0];
    e.target.value = "";
    if (archivo && confirmarReemplazo()) await cargar("abrir_sfg", await archivo.text(), archivo.name.replace(/\.sfg$/i, ""));
  });
  $("#btn-guardar").addEventListener("click", async () => {
    await esperar();
    const { bytes } = await pedir("guardar_sfg");
    if (nombreDiseno === "cartel" || nombreDiseno === datos.template) nombreDiseno = nombreDesdeTexto();
    descargar(bytes, nombreDiseno + ".sfg", "application/json");
    modificado = false;
    estado(`Guardado: ${nombreDiseno}.sfg`);
  });
  $("#btn-exportar").addEventListener("click", (e) => {
    e.stopPropagation();
    const menu = $("#menu-exportar .desplegable");
    menu.hidden = !menu.hidden;
    $("#btn-exportar").setAttribute("aria-expanded", String(!menu.hidden));
  });
  document.addEventListener("click", (e) => { if (!$("#menu-exportar").contains(e.target)) cerrarMenu(); });
  for (const b of $$(".desplegable [data-formato]")) b.addEventListener("click", () => exportar(b.dataset.formato));
  $("#btn-corregir").addEventListener("click", async () => {
    await esperar();
    ocupado = true;
    estado("Buscando correcciones…");
    try {
      const r = await pedir("corregir", $("#permitir-medidas").checked);
      datos = r.estado;
      modificado = true;
      mostrarDatos();
      mostrarResultado(r);
      estado(r.cambios.length ? r.cambios.join(" ") : "No encontré una corrección que mejore el diseño.", !r.cambios.length);
      guardarEnNavegador();
    } catch (error) {
      estado(error.message, true);
    } finally {
      ocupado = false;
      alTerminar.splice(0).forEach((f) => f());
    }
  });

  $$(".acciones button, .acciones input, .eleccion").forEach((el) => { el.disabled = false; });
  $("#btn-abrir").classList.remove("apagado");

  // Al volver a la página se recupera el último diseño (queda guardado en este navegador).
  const guardado = JSON.parse(localStorage.getItem(GUARDADO) || "null");
  if (guardado) {
    await cargar("abrir_sfg", guardado.sfg, guardado.nombre);
    if (window.signweb.generado) estado("Recuperé tu último diseño.");
  }
  if (!window.signweb.generado) await cargar("nueva_plantilla", "rectangular", "cartel");
  window.signweb.listo = true;
}

// Para las pruebas automáticas (pruebas/prueba_navegador.py).
window.signweb = {
  pedir, esperar, mediciones: [], tiempos: [], listo: false, generado: false,
  abrir: (texto, nombre) => cargar("abrir_sfg", texto, nombre),
  plantilla: (clave) => cargar("nueva_plantilla", clave, clave),
  get datos() { return datos; },
};
