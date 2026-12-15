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
const metros = new Intl.NumberFormat("es", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const numeroFino = new Intl.NumberFormat("es", { maximumFractionDigits: 4, useGrouping: false });
const GUARDADO = "signweb.diseno";
// Campos que, vacíos, quedan en automático: el valor calculado se muestra como sugerencia.
const AUTOMATICOS = { cap_height_mm: "mayuscula", bridge_width_mm: "ancho_puente", hole_diameter_mm: "diametro_agujero",
                     ancho_borde: "ancho_borde" };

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
      grupo.append(crearNumero(clave, rotulo, catalogo.rangos[clave]));
    }
  }
}

function crearNumero(clave, rotulo, [minimo, maximo, paso]) {
  {
    {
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
      return caja;
    }
  }
}

function escuchar(entrada) {
  if (entrada.type === "checkbox" || entrada.tagName === "SELECT" || entrada.type === "color") {
    entrada.addEventListener("change", () => campoCambiado(entrada, 0));
  } else {
    entrada.addEventListener("input", () => campoCambiado(entrada));
    entrada.addEventListener("keydown", (e) => { if (e.key === "Enter") campoCambiado(entrada, 0); });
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
  actualizarPestanas();
  mostrarCapas();
  for (const entrada of $$('[data-campo="mounting_count"], [data-campo="hole_diameter_mm"]')) {
    entrada.disabled = !datos.mounting_holes;
  }
  $("#btn-agujeros-lugar").disabled = !datos.mounting_holes || !datos.agujeros.length;
  // Propios de SignWEB: el radio solo en marcos con esquinas de 90°; el ancho del borde, con el borde puesto (calado).
  const marcoActual = datos.frame || datos.marco_plantilla;
  $('[data-campo="radio_puntas"]').closest(".numero").hidden = !catalogo.marcos_con_puntas.includes(marcoActual);
  $('[data-campo="ancho_borde"]').disabled = !datos.border || datos.mode !== "cutout";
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
      recordar();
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
  aplicarZoom();
  const partes = [`${numero.format(r.ancho)} × ${numero.format(r.alto)} mm`];
  if (r.mayuscula_real) partes.push(`mayúscula ${numero.format(r.mayuscula_real)} mm`);
  partes.push(`${r.contornos} contornos`, `${r.puentes} puentes de ${numero.format(r.ancho_puente)} mm`);
  if (r.cotizar) partes.push(`corte ${metros.format(r.cotizar.corte_mm / 1000)} m`);
  mostrarCotizar(r.cotizar);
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

// ---------------------------------------------------------------- Datos para cotizar

function textosCotizar(c) {
  const m2 = new Intl.NumberFormat("es", { maximumFractionDigits: 4 });
  return [
    ["Largo de corte", `${metros.format(c.corte_mm / 1000)} m`],
    ["Perforaciones", String(c.perforaciones)],
    ["Chapa necesaria", `${numero.format(c.chapa_ancho)} × ${numero.format(c.chapa_alto)} mm (${m2.format(c.chapa_mm2 / 1e6)} m²)`],
    ["Chapa del cartel", `${m2.format(c.neta_mm2 / 1e6)} m²`],
    ["Peso en acero", `${numero.format(c.peso_acero_kg)} kg (${numero.format(c.espesor)} mm)`],
  ];
}

function mostrarCotizar(c) {
  const lista = $("#cotizar");
  if (!lista) return;
  lista.replaceChildren();
  $("#btn-copiar-cotizar").disabled = !c;
  if (!c) return;
  for (const [nombre, valor] of textosCotizar(c)) {
    const dt = document.createElement("dt");
    const dd = document.createElement("dd");
    dt.textContent = nombre;
    dd.textContent = valor;
    lista.append(dt, dd);
  }
}

async function copiarCotizar() {
  const c = ultimo?.cotizar;
  if (!c) return;
  const texto = textosCotizar(c).map(([n, v]) => `${n}: ${v}`).join("\n");
  try {
    await navigator.clipboard.writeText(texto);
    estado("Datos para cotizar copiados.");
  } catch {
    estado("No se pudo copiar: el navegador no lo permitió.", true);
  }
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
    await guardarEnNavegador();
  } finally {
    $("#lienzo").classList.remove("calculando");
  }
}

async function guardarEnNavegador() {
  try {
    const { bytes } = await pedir("guardar_sfg");
    sfgActual = new TextDecoder().decode(bytes);
    localStorage.setItem(GUARDADO, JSON.stringify({ nombre: nombreDiseno, sfg: sfgActual }));
  } catch {
    // Sin lugar o sin permiso: no se guarda, pero el editor sigue.
  }
}

// ---------------------------------------------------------------- Deshacer / rehacer

// Cada paso es el .sfg entero de antes del cambio (pocos KB). Escribir seguido cuenta como un solo paso,
// porque el cartel se recalcula después de la pausa.
const MAX_PASOS = 100;
let sfgActual = null;
const deshacerPila = [];
const rehacerPila = [];

function mostrarHistorial() {
  $("#btn-deshacer").disabled = !deshacerPila.length;
  $("#btn-rehacer").disabled = !rehacerPila.length;
}

function recordar() {
  if (sfgActual === null || deshacerPila.at(-1) === sfgActual) return;
  deshacerPila.push(sfgActual);
  if (deshacerPila.length > MAX_PASOS) deshacerPila.shift();
  rehacerPila.length = 0;
  mostrarHistorial();
}

async function volverA(desde, hacia, texto) {
  await esperar();
  if (!desde.length) return;
  ocupado = true;
  try {
    const sfg = desde.pop();
    if (sfgActual !== null) hacia.push(sfgActual);
    datos = await pedir("abrir_sfg", sfg);
    sfgActual = sfg;
    modificado = true;
    mostrarDatos();
    await generar();
    estado(texto);
  } catch (error) {
    estado(error.message, true);
  } finally {
    ocupado = false;
    mostrarHistorial();
    alTerminar.splice(0).forEach((f) => f());
  }
}

const deshacer = () => volverA(deshacerPila, rehacerPila, "Deshecho.");
const rehacer = () => volverA(rehacerPila, deshacerPila, "Rehecho.");

// ---------------------------------------------------------------- Mover, agrandar y girar con el mouse

// Como en el escritorio: el desplazamiento se guarda en % del ancho y del alto del cartel (‑100 a 100), el tamaño
// en «Escala (%)» (5 a 400) y el giro en «Giro (°)» (‑180 a 180). Las manijas de las esquinas agrandan desde el
// centro; la de arriba gira. Al mover, el elemento se imanta al centro del cartel y a los bordes y centros de
// los otros elementos (8 px); con Mayúsculas se mueve en un solo eje y sin imán.
const SVG = "http://www.w3.org/2000/svg";
const IMAN_PX = 8;
// Con el dedo, las manijas son más grandes y la de giro queda más lejos.
const tactil = () => matchMedia("(pointer: coarse)").matches;
const MANIJA_PX = () => (tactil() ? 11 : 5);
const ESCALA = [5, 400];
let elegido = null;
let elegidos = [];  // con Mayúsculas o Ctrl + clic se eligen varios (para agrupar)
let variosActivo = false;  // botón «Elegir varios» (pantallas táctiles)
let arrastre = null;

const svgLienzo = () => $("#lienzo svg");
const grupoDe = (clave) => $(`#lienzo [data-elemento="${clave}"]`);
const pxPorMm = () => svgLienzo().getScreenCTM().a;
const distancia = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const medio = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
const girarAngulo = (a) => ((a + 180) % 360 + 360) % 360 - 180;

function esquinas(clave) {
  const g = grupoDe(clave);
  if (!g) return null;
  return [...$("polygon", g).points].map((p) => ({ x: p.x, y: p.y }));
}

function manijaGiro(c) {
  // Arriba del lado superior, a 24 px (en la dirección «hacia arriba» del elemento, aunque esté girado).
  const arriba = medio(c[0], c[1]);
  const abajo = medio(c[2], c[3]);
  const largo = Math.max(distancia(arriba, abajo), 1e-6);
  const separacion = (tactil() ? 40 : 24) / pxPorMm();
  return { base: arriba, punta: { x: arriba.x + (arriba.x - abajo.x) * separacion / largo,
                                  y: arriba.y + (arriba.y - abajo.y) * separacion / largo } };
}

function dibujarManijas() {
  $("#lienzo .manijas")?.remove();
  const c = elegido && esquinas(elegido);
  const svg = svgLienzo();
  if (!c || !svg || esAgujero(elegido) || elegidos.length > 1) return;  // perforación: solo se mueve
  const r = MANIJA_PX() / pxPorMm();
  const capa = document.createElementNS(SVG, "g");
  capa.setAttribute("class", "manijas");
  const giro = manijaGiro(c);
  const linea = document.createElementNS(SVG, "line");
  for (const [k, v] of Object.entries({ x1: giro.base.x, y1: giro.base.y, x2: giro.punta.x, y2: giro.punta.y })) {
    linea.setAttribute(k, v);
  }
  capa.append(linea);
  const punto = (p, tipo) => {
    const circulo = document.createElementNS(SVG, "circle");
    circulo.setAttribute("cx", p.x);
    circulo.setAttribute("cy", p.y);
    circulo.setAttribute("r", r);
    circulo.dataset.manija = tipo;
    capa.append(circulo);
  };
  c.forEach((p) => punto(p, "escalar"));
  punto(giro.punta, "girar");
  svg.append(capa);
}

function marcarElegido() {
  if (elegido && !grupoDe(elegido) && !(esCapa(elegido) && datos?.capas.some((c) => c.clave === elegido))) {
    elegido = null;
  }
  elegidos = elegidos.filter((k) => grupoDe(k));
  if (elegido && !elegidos.includes(elegido)) elegidos = [elegido];
  if (datos) mostrarCapas();
  for (const g of $$("#lienzo [data-elemento]")) {
    g.classList.toggle("elegido", g.dataset.elemento === elegido || elegidos.includes(g.dataset.elemento));
  }
  dibujarManijas();
  dibujarPuentesMano();
  actualizarHerramientas();
}

function alternarEleccion(clave) {
  elegidos = elegidos.includes(clave) ? elegidos.filter((k) => k !== clave) : [...elegidos, clave];
  elegido = elegidos.length === 1 ? elegidos[0] : null;
  marcarElegido();
}

function puntoSvg(evento) {
  const p = new DOMPoint(evento.clientX, evento.clientY).matrixTransform(svgLienzo().getScreenCTM().inverse());
  return { x: p.x, y: p.y };
}

// Si todavía hay un cambio sin calcular (flechas seguidas), se suma a ese.
const valorActual = (k) => cambiosPendientes[k] ?? enCamino[k] ?? datos[k];
const redondear = (v) => Math.round(v * 100) / 100;

const esAgujero = (clave) => String(clave).startsWith("agujero:");

function mover(clave, mmX, mmY) {
  // mmY hacia arriba (como el cartel), mmX hacia la derecha.
  if (esGrupo(clave)) {
    operar("mover_grupo", indiceGrupo(clave), redondear(mmX), redondear(mmY), 1, 0);
    return;
  }
  if (esAgujero(clave)) {
    // Las perforaciones se corren en mm desde donde las pone el motor (opción propia de SignWEB).
    const i = clave.split(":")[1];
    const mm = (v) => Math.round(v * 100) / 100;
    programar({
      [`agujero:${i}:dx`]: mm((valorActual(`agujero:${i}:dx`) ?? 0) + mmX),
      [`agujero:${i}:dy`]: mm((valorActual(`agujero:${i}:dy`) ?? 0) + mmY),
    }, 0);
    return;
  }
  if (esCapa(clave)) {
    // Los gráficos guardan su centro en % del cartel (0 a 100; los textos copiados, ‑100 a 200).
    const i = indiceCapa(clave);
    const [bajo, alto] = datos.capas[i].tipo === "texto" ? [-100, 200] : [0, 100];
    const limitarCentro = (v) => redondear(Math.min(alto, Math.max(bajo, v)));
    programar({
      [`capa:${i}:x`]: limitarCentro(valorActual(`capa:${i}:x`) + (mmX / datos.width) * 100),
      [`capa:${i}:y`]: limitarCentro(valorActual(`capa:${i}:y`) + (mmY / datos.height) * 100),
    }, 0);
    return;
  }
  const limitar = (v) => redondear(Math.min(100, Math.max(-100, v)));
  programar({
    [`${clave}_dx`]: limitar(valorActual(`${clave}_dx`) + (mmX / datos.width) * 100),
    [`${clave}_dy`]: limitar(valorActual(`${clave}_dy`) + (mmY / datos.height) * 100),
  }, 0);
}

function camposTamanoGiro(clave) {
  // [campo del tamaño, campo del giro, límites del tamaño]
  if (esCapa(clave)) {
    const i = indiceCapa(clave);
    return [`capa:${i}:ancho`, `capa:${i}:giro`, datos.capas[i].ancho_limites];
  }
  return [`${clave}_scale_pct`, `${clave}_rotation`, ESCALA];
}

function transformar(clave, factor, angulo) {
  if (esGrupo(clave)) {  // el grupo entero, desde el centro de su recuadro (transform_group del escritorio)
    if (Math.abs(factor - 1) >= 1e-4 || Math.abs(angulo) >= 0.01) {
      operar("mover_grupo", indiceGrupo(clave), 0, 0, factor, redondear(angulo));
    }
    return;
  }
  const cambios = {};
  const [tamano, giro, [bajo, alto]] = camposTamanoGiro(clave);
  if (Math.abs(factor - 1) >= 1e-4) {
    cambios[tamano] = redondear(Math.min(alto, Math.max(bajo, valorActual(tamano) * factor)));
  }
  if (Math.abs(angulo) >= 0.01) {
    cambios[giro] = redondear(girarAngulo(valorActual(giro) + angulo));
  }
  if (Object.keys(cambios).length) programar(cambios, 0);
}

function cajas() {
  // Cajas de todos los elementos en mm de la vista (y hacia abajo): [x0, y0, x1, y1].
  const resultado = {};
  for (const g of $$("#lienzo [data-elemento]")) {
    const b = $("polygon", g).getBBox();
    resultado[g.dataset.elemento] = [b.x, b.y, b.x + b.width, b.y + b.height];
  }
  return resultado;
}

function imantar(clave, dx, dy) {
  // Igual que align_layout del escritorio: borde, centro o borde opuesto contra el centro del cartel y los
  // bordes y centros de los otros elementos, si quedan a menos de 8 px.
  const todas = cajas();
  const propia = todas[clave];
  delete todas[clave];
  const tolerancia = IMAN_PX / pxPorMm();
  const anclas = (a, b) => [a, (a + b) / 2, b];
  const guias = [];
  const resultado = [dx, dy].map((delta, eje) => {
    const mias = anclas(propia[eje], propia[eje + 2]);
    const destinos = [[1, (eje ? ultimo.alto : ultimo.ancho) / 2, "centro"]];  // centro del cartel, con o sin zoom
    for (const otra of Object.values(todas)) {
      anclas(otra[eje], otra[eje + 2]).forEach((valor, i) => destinos.push([i, valor, "elemento"]));
    }
    let mejor = null;
    for (const [i, valor] of destinos) {
      const correccion = valor - mias[i] - delta;
      if (Math.abs(correccion) <= tolerancia && (!mejor || Math.abs(correccion) < Math.abs(mejor.correccion))) {
        mejor = { correccion, valor };
      }
    }
    if (!mejor) return delta;
    guias.push({ eje, valor: mejor.valor });
    return delta + mejor.correccion;
  });
  return { dx: resultado[0], dy: resultado[1], guias };
}

function dibujarGuias(guias) {
  $("#lienzo .guias")?.remove();
  if (!guias.length) return;
  const caja = svgLienzo().viewBox.baseVal;  // lo que se ve (con zoom puede ser una parte del cartel)
  const capa = document.createElementNS(SVG, "g");
  capa.setAttribute("class", "guias");
  for (const { eje, valor } of guias) {
    const linea = document.createElementNS(SVG, "line");
    const [x1, y1, x2, y2] = eje === 0 ? [valor, caja.y, valor, caja.y + caja.height]
      : [caja.x, valor, caja.x + caja.width, valor];
    Object.entries({ x1, y1, x2, y2 }).forEach(([k, v]) => linea.setAttribute(k, v));
    capa.append(linea);
  }
  svgLienzo().append(capa);
}

function armarArrastre() {
  const lienzo = $("#lienzo");
  lienzo.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || !svgLienzo() || modoPuentes) return;
    const manija = e.target.closest("[data-manija]");
    const g = manija ? grupoDe(elegido) : e.target.closest("[data-elemento]");
    if (!manija && g && (e.shiftKey || e.ctrlKey || e.metaKey || variosActivo) && !esAgujero(g.dataset.elemento)) {
      alternarEleccion(g.dataset.elemento);  // elegir varios (para agrupar), sin mover
      return;
    }
    if (!manija) {
      elegido = g ? g.dataset.elemento : null;
      elegidos = elegido ? [elegido] : [];
      marcarElegido();
    }
    if (!g) return;
    e.preventDefault();
    lienzo.focus({ preventScroll: true });
    lienzo.setPointerCapture(e.pointerId);
    const c = esquinas(elegido);
    arrastre = { clave: elegido, g, accion: manija ? manija.dataset.manija : "mover", inicio: puntoSvg(e),
                 centro: medio(c[0], c[2]), dx: 0, dy: 0, factor: 1, angulo: 0 };
    g.classList.add("arrastrando");
  });
  lienzo.addEventListener("pointermove", (e) => {
    if (!arrastre) return;
    const p = puntoSvg(e);
    const a = arrastre;
    const { x: cx, y: cy } = a.centro;
    if (a.accion === "escalar") {
      const factor = distancia(a.centro, p) / Math.max(distancia(a.centro, a.inicio), 1e-6);
      if (esGrupo(a.clave)) {
        a.factor = Math.min(20, Math.max(.05, factor));  // el motor lo limita a lo que aguanta cada miembro
      } else {
        const [tamano, , [bajo, alto]] = camposTamanoGiro(a.clave);
        const actual = valorActual(tamano);
        a.factor = Math.min(alto / actual, Math.max(bajo / actual, factor));
      }
    } else if (a.accion === "girar") {
      const azimut = (q) => Math.atan2(cy - q.y, q.x - cx);
      if (distancia(a.centro, p) * pxPorMm() >= 4) {
        let angulo = girarAngulo((azimut(p) - azimut(a.inicio)) * 180 / Math.PI);
        if (e.shiftKey) angulo = Math.round(angulo / 15) * 15;  // con Mayúsculas, de a 15°
        a.angulo = angulo;
      }
    } else {
      let dx = p.x - a.inicio.x;
      let dy = p.y - a.inicio.y;
      let guias = [];
      if (e.shiftKey) {  // Con Mayúsculas, solo horizontal o solo vertical, sin imán.
        if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0;
      } else if (Math.hypot(dx, dy) * pxPorMm() >= 3) {
        ({ dx, dy, guias } = imantar(a.clave, dx, dy));
      }
      Object.assign(a, { dx, dy });
      dibujarGuias(guias);
    }
    // SVG gira en sentido horario con y hacia abajo: el ángulo del cartel (antihorario) va con signo cambiado.
    const transformacion = a.accion === "mover" ? `translate(${a.dx} ${a.dy})`
      : `translate(${cx} ${cy}) rotate(${-a.angulo}) scale(${a.factor}) translate(${-cx} ${-cy})`;
    a.g.setAttribute("transform", transformacion);
    $("#lienzo .manijas")?.setAttribute("transform", transformacion);
  });
  const soltar = () => {
    if (!arrastre) return;
    const { clave, accion, dx, dy, factor, angulo } = arrastre;
    arrastre = null;
    dibujarGuias([]);
    if (accion === "mover") {
      if (Math.hypot(dx, dy) * pxPorMm() >= 3) mover(clave, dx, -dy);
    } else {
      transformar(clave, factor, angulo);
    }
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
  lienzo.addEventListener("keydown", (e) => {
    const flechas = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
    if (!elegido || !flechas[e.key] || !grupoDe(elegido)) return;
    e.preventDefault();
    const paso = e.shiftKey ? 10 : 1;
    mover(elegido, flechas[e.key][0] * paso, flechas[e.key][1] * paso);
  });
}

// ---------------------------------------------------------------- Grupos

const esGrupo = (clave) => String(clave).startsWith("grupo:");
const indiceGrupo = (clave) => Number(String(clave).split(":")[1]);

function agrupables() {
  // Los elegidos, con los miembros de los grupos elegidos (como el escritorio: un grupo dentro de otro no existe).
  return [...new Set(elegidos.flatMap((k) => (esGrupo(k) ? datos.grupos[indiceGrupo(k)] ?? [] : esAgujero(k) ? [] : [k])))];
}

async function agrupar() {
  const claves = agrupables();
  if (claves.length < 2 || modoPuentes) return;
  if (await operar("agrupar", claves)) {
    variosActivo = false;
    elegido = `grupo:${datos.grupos.length - 1}`;
    elegidos = [elegido];
    marcarElegido();
    estado("Agrupados: se mueven, agrandan y giran juntos.");
  }
}

async function desagrupar() {
  if (!esGrupo(elegido) || modoPuentes) return;
  const miembros = datos.grupos[indiceGrupo(elegido)] ?? [];
  if (await operar("desagrupar", indiceGrupo(elegido))) {
    elegido = null;
    elegidos = miembros;
    marcarElegido();
    estado("Grupo separado.");
  }
}

function actualizarHerramientas() {
  if (!$("#btn-agrupar")) return;
  const grupo = esGrupo(elegido) && elegidos.length === 1;
  $("#btn-agrupar").hidden = grupo;
  $("#btn-agrupar").disabled = modoPuentes || !datos || agrupables().length < 2;
  $("#btn-desagrupar").hidden = !grupo;
  $("#btn-desagrupar").disabled = modoPuentes;
  $("#btn-puentes").setAttribute("aria-pressed", String(modoPuentes));
  $("#btn-varios").setAttribute("aria-pressed", String(variosActivo));
  $("#btn-varios").disabled = modoPuentes;
  $("#btn-borrar-puente").hidden = !modoPuentes || puenteElegido === null;
  $("#lienzo").classList.toggle("modo-puentes", modoPuentes);
}

// ---------------------------------------------------------------- Puentes a mano

// Como el escritorio (`manual_bridges`): se arrastra de chapa a chapa cruzando el calado. Los extremos se guardan
// como fracción del ancho y alto del diseño. Cada puente tiene tres manijas: los dos extremos y el medio (mueve
// el puente entero). Con Mayúsculas queda horizontal o vertical.
let modoPuentes = false;
let puenteElegido = null;
let trazo = null;

const limitar01 = (v) => Math.round(Math.min(1, Math.max(0, v)) * 1e6) / 1e6;
const aVista = ([fx, fy]) => ({ x: fx * ultimo.diseno[0] - ultimo.origen[0], y: ultimo.origen[1] - fy * ultimo.diseno[1] });
const aDiseno = (p) => [limitar01((p.x + ultimo.origen[0]) / ultimo.diseno[0]),
                        limitar01((ultimo.origen[1] - p.y) / ultimo.diseno[1])];
const puentesActuales = () => valorActual("puentes_manuales") ?? [];

function dibujarPuentesMano() {
  $("#lienzo .puentes-mano")?.remove();
  const svg = svgLienzo();
  if (!modoPuentes || !svg || !ultimo?.diseno) return;
  const capa = document.createElementNS(SVG, "g");
  capa.setAttribute("class", "puentes-mano");
  const r = MANIJA_PX() / pxPorMm();
  const dibujar = ([a, b], i) => {
    const [p, q] = [aVista(a), aVista(b)];
    const g = document.createElementNS(SVG, "g");
    if (i === puenteElegido || i === "nuevo") g.setAttribute("class", "elegido");
    const linea = document.createElementNS(SVG, "line");
    Object.entries({ x1: p.x, y1: p.y, x2: q.x, y2: q.y }).forEach(([k, v]) => linea.setAttribute(k, v));
    g.append(linea);
    [p, q, medio(p, q)].forEach((punto, extremo) => {
      const c = document.createElementNS(SVG, "circle");
      Object.entries({ cx: punto.x, cy: punto.y, r }).forEach(([k, v]) => c.setAttribute(k, v));
      if (i !== "nuevo") Object.assign(c.dataset, { puente: i, extremo });
      g.append(c);
    });
    capa.append(g);
  };
  puentesActuales().forEach((par, i) => dibujar(trazo?.indice === i ? trazo.par : par, i));
  if (trazo && trazo.indice === null) dibujar(trazo.par, "nuevo");
  svg.append(capa);
}

function modoDePuentes(activo) {
  modoPuentes = activo;
  puenteElegido = trazo = null;
  if (activo) {
    elegido = null;
    elegidos = [];
    estado("Puentes a mano: arrastrá de chapa a chapa cruzando el calado. Supr borra el elegido; Esc termina.");
  } else {
    estado("Listo.");
  }
  marcarElegido();
}

function borrarPuente() {
  if (puenteElegido === null) return;
  const lista = puentesActuales().filter((_, i) => i !== puenteElegido);
  puenteElegido = null;
  programar({ puentes_manuales: lista }, 0);
  dibujarPuentesMano();
  actualizarHerramientas();
}

function armarPuentes() {
  const lienzo = $("#lienzo");
  $("#btn-puentes").addEventListener("click", () => modoDePuentes(!modoPuentes));
  $("#btn-borrar-puente").addEventListener("click", borrarPuente);
  $("#btn-agrupar").addEventListener("click", agrupar);
  $("#btn-varios").addEventListener("click", () => { variosActivo = !variosActivo; actualizarHerramientas(); });
  $("#btn-desagrupar").addEventListener("click", desagrupar);
  lienzo.addEventListener("pointerdown", (e) => {
    if (!modoPuentes || e.button !== 0 || !svgLienzo() || !ultimo?.diseno) return;
    e.preventDefault();
    lienzo.focus({ preventScroll: true });
    lienzo.setPointerCapture(e.pointerId);
    const p = puntoSvg(e);
    const manija = e.target.closest("[data-puente]");
    if (manija) {
      const i = Number(manija.dataset.puente);
      const original = puentesActuales()[i];
      puenteElegido = i;
      trazo = { indice: i, extremo: Number(manija.dataset.extremo), inicio: p, original, par: original, id: e.pointerId };
    } else {
      puenteElegido = null;
      trazo = { indice: null, inicio: p, par: [aDiseno(p), aDiseno(p)], id: e.pointerId };
    }
    dibujarPuentesMano();
    actualizarHerramientas();
  });
  lienzo.addEventListener("pointermove", (e) => {
    if (!trazo || e.pointerId !== trazo.id) return;
    const q = puntoSvg(e);
    const recto = (fijo, movil) => {
      // Con Mayúsculas: horizontal o vertical respecto del otro extremo.
      if (!e.shiftKey) return movil;
      const a = aVista(fijo), b = aVista(movil);
      return Math.abs(b.x - a.x) > Math.abs(b.y - a.y) ? [movil[0], fijo[1]] : [fijo[0], movil[1]];
    };
    if (trazo.indice === null) {
      const inicio = aDiseno(trazo.inicio);
      trazo.par = [inicio, recto(inicio, aDiseno(q))];
    } else if (trazo.extremo < 2) {
      const otro = trazo.original[1 - trazo.extremo];
      const nuevo = recto(otro, aDiseno(q));
      trazo.par = trazo.extremo === 0 ? [nuevo, otro] : [otro, nuevo];
    } else {
      const [a, b] = trazo.original;
      const desde = aDiseno(trazo.inicio), hasta = aDiseno(q);
      const corrimiento = [0, 1].map((eje) => Math.max(-Math.min(a[eje], b[eje]),
        Math.min(1 - Math.max(a[eje], b[eje]), hasta[eje] - desde[eje])));
      trazo.par = [a, b].map((punto) => punto.map((v, eje) => limitar01(v + corrimiento[eje])));
    }
    dibujarPuentesMano();
  });
  const soltar = (e) => {
    if (!trazo || e.pointerId !== trazo.id) return;
    const { indice, par } = trazo;
    trazo = null;
    const largoPx = distancia(aVista(par[0]), aVista(par[1])) * pxPorMm();
    const cambio = indice === null ? largoPx >= 4 : JSON.stringify(par) !== JSON.stringify(puentesActuales()[indice]);
    if (cambio && largoPx >= 4) {
      const lista = puentesActuales().map((x) => x);
      if (indice === null) {
        puenteElegido = lista.length;
        lista.push(par);
      } else {
        lista[indice] = par;
      }
      programar({ puentes_manuales: lista }, 0);
    }
    dibujarPuentesMano();
    actualizarHerramientas();
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
  lienzo.addEventListener("keydown", (e) => {
    if (!modoPuentes) return;
    if (e.key === "Escape") { e.preventDefault(); modoDePuentes(false); }
    else if ((e.key === "Delete" || e.key === "Backspace") && puenteElegido !== null) { e.preventDefault(); borrarPuente(); }
  });
  document.addEventListener("keydown", (e) => {
    // Ctrl + G agrupa; Ctrl + Mayúsculas + G separa (como en los programas de dibujo).
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== "g" || e.target.closest("input, textarea, select")) return;
    e.preventDefault();
    if (e.shiftKey) desagrupar(); else agrupar();
  });
}

// ---------------------------------------------------------------- Pictogramas y logos

const esCapa = (clave) => clave === "logo" || String(clave).startsWith("graphic:");
const indiceCapa = (clave) => (clave === "logo" ? 0 : Number(clave.split(":")[1]));
let panelCapa = "";  // qué gráfico muestra el panel (para no rearmarlo en cada cálculo)

async function operar(op, ...args) {
  // Agregar o borrar gráficos: un paso de deshacer y recalcular.
  await esperar();
  ocupado = true;
  let bien = true;
  try {
    recordar();
    datos = await pedir(op, ...args);
    modificado = true;
  } catch (error) {
    estado(error.message, true);
    bien = false;
  }
  try {
    mostrarDatos();
    await generar();
  } catch (error) {
    estado(error.message, true);
  } finally {
    ocupado = false;
    alTerminar.splice(0).forEach((f) => f());
  }
  return bien;
}

async function agregarGrafico(op, ...args) {
  const antes = datos.capas.length;
  if (await operar(op, ...args) && datos.capas.length > antes) {
    elegido = datos.capas.at(-1).clave;
    marcarElegido();
  }
}

function mostrarCapas() {
  const lista = $("#lista-capas");
  lista.replaceChildren();
  for (const capa of datos.capas) {
    const li = document.createElement("li");
    li.setAttribute("aria-selected", String(capa.clave === elegido));
    li.dataset.capa = capa.clave;
    const imagen = document.createElement(capa.icono ? "img" : "b");
    if (capa.icono) imagen.src = `miniaturas/pictogramas/${capa.icono}.svg`;
    else imagen.textContent = capa.tipo === "logo" ? "🖼" : "T";
    const nombre = document.createElement("span");
    nombre.textContent = capa.nombre;
    const tipo = document.createElement("small");
    tipo.textContent = { logo: "logo", pictograma: "pictograma", texto: "texto" }[capa.tipo];
    li.append(imagen, nombre, tipo);
    li.addEventListener("click", () => { elegido = capa.clave; marcarElegido(); });
    lista.append(li);
  }
  const capa = esCapa(elegido ?? "") ? datos.capas.find((c) => c.clave === elegido) : null;
  const firma = capa ? `${capa.clave}|${capa.tipo}|${capa.nombre}|${datos.capas.length}` : "";
  const panel = $("#capa-elegida");
  panel.hidden = !capa;
  if (firma !== panelCapa) {
    panelCapa = firma;
    panel.replaceChildren();
    if (capa) armarPanelCapa(panel, capa, indiceCapa(capa.clave));
  }
  if (capa) {
    for (const entrada of $$("[data-campo]", panel)) {
      const clave = entrada.dataset.campo;
      if (!(clave in datos) || document.activeElement === entrada) continue;
      if (entrada.type === "checkbox") entrada.checked = Boolean(datos[clave]);
      else if ("numero" in entrada.dataset) entrada.value = mostrarNumero(datos[clave]);
      else entrada.value = datos[clave] ?? "";
    }
    const color = $('[data-fila="color"]', panel);
    if (color) color.hidden = datos[`capa:${indiceCapa(capa.clave)}:mascara`] !== "color";
  }
}

function armarPanelCapa(panel, capa, i) {
  const rangos = catalogo.rangos_capa;
  const titulo = document.createElement("p");
  titulo.className = "titulo-capa";
  titulo.textContent = capa.nombre;
  const numeros = document.createElement("div");
  numeros.className = "campos";
  const centro = capa.tipo === "texto" ? [-100, 200, 0.5] : rangos.x;
  numeros.append(
    crearNumero(`capa:${i}:x`, "Centro X (%)", centro),
    crearNumero(`capa:${i}:y`, "Centro Y (%)", centro),
    crearNumero(`capa:${i}:ancho`, "Ancho (% del cartel)", [...capa.ancho_limites, 0.5]),
    crearNumero(`capa:${i}:giro`, "Giro (°)", rangos.giro),
  );
  panel.append(titulo, numeros);
  const agregarCampo = (rotulo, entrada, fila) => {
    const caja = document.createElement("label");
    caja.className = entrada.type === "checkbox" ? "casilla" : "campo";
    if (fila) caja.dataset.fila = fila;
    if (entrada.type === "checkbox") caja.append(entrada, " " + rotulo);
    else caja.append(rotulo + " ", entrada);
    panel.append(caja);
  };
  if (capa.tipo === "logo") {
    const mascara = document.createElement("select");
    for (const [valor, texto] of Object.entries(catalogo.mascaras)) mascara.add(new Option(texto, valor));
    mascara.dataset.campo = `capa:${i}:mascara`;
    agregarCampo("Qué se corta", mascara);
    const color = document.createElement("input");
    color.type = "color";
    color.dataset.campo = `capa:${i}:color`;
    agregarCampo("Color a cortar", color, "color");
    const ajustes = document.createElement("div");
    ajustes.className = "campos";
    ajustes.append(
      crearNumero(`capa:${i}:umbral`, "Ajuste del corte", rangos.umbral),
      crearNumero(`capa:${i}:suavizado`, "Suavizado", rangos.suavizado),
      crearNumero(`capa:${i}:area_minima`, "Quitar manchas (mm²)", rangos.area_minima),
    );
    panel.append(ajustes);
    const reemplaza = document.createElement("input");
    reemplaza.type = "checkbox";
    reemplaza.dataset.campo = `capa:${i}:reemplaza_adorno`;
    agregarCampo("Reemplaza el adorno de la plantilla", reemplaza);
  } else if (capa.tipo === "texto") {
    const texto = document.createElement("input");
    texto.type = "text";
    texto.maxLength = 200;
    texto.dataset.campo = `capa:${i}:texto`;
    agregarCampo("Texto", texto);
    const fuente = document.createElement("select");
    for (const f of catalogo.fuentes) fuente.add(new Option(f.nombre, f.nombre));
    fuente.dataset.campo = `capa:${i}:fuente`;
    agregarCampo("Fuente", fuente);
  }
  const acciones = document.createElement("div");
  acciones.className = "acciones-capa";
  const borrar = document.createElement("button");
  borrar.className = "secundario";
  borrar.textContent = "Borrar";
  borrar.addEventListener("click", async () => {
    elegido = null;
    await operar("borrar_capa", i);
    estado(`Borré «${capa.nombre}».`);
  });
  acciones.append(borrar);
  panel.append(acciones);
  $$("[data-campo]", panel).forEach(escuchar);
}

function galeriaPictogramas() {
  const categorias = catalogo.pictogramas.map((g) => ({
    nombre: g.grupo,
    items: g.iconos.map((p) => ({ clave: p.clave, nombre: p.nombre, imagen: `miniaturas/pictogramas/${p.clave}.svg` })),
  }));
  abrirGaleria("Agregar un pictograma", categorias, null, (clave) => agregarGrafico("agregar_pictograma", clave));
}

function armarGraficos() {
  $("#btn-pictograma").addEventListener("click", galeriaPictogramas);
  $("#logo").addEventListener("change", async (e) => {
    const archivo = e.target.files[0];
    e.target.value = "";
    if (!archivo) return;
    if (archivo.size > 30_000_000) {
      estado("La imagen pesa más de 30 MB. Reducila antes de cargarla.", true);
      return;
    }
    estado("Cargando el logo…");
    const bytes = new Uint8Array(await archivo.arrayBuffer());
    await agregarGrafico("agregar_logo", archivo.name, bytes);
  });
  $("#lienzo").addEventListener("keydown", (e) => {
    if ((e.key === "Delete" || e.key === "Backspace") && elegido && esCapa(elegido)) {
      e.preventDefault();
      const i = indiceCapa(elegido);
      elegido = null;
      operar("borrar_capa", i);
    }
  });
}

// ---------------------------------------------------------------- Abrir, nuevo, guardar, exportar

async function cargar(op, valor, nombre) {
  await esperar();
  ocupado = true;
  let bien = true;
  try {
    recordar();
    datos = await pedir(op, valor);
    vista.z = 1;  // un diseño nuevo o abierto se ve entero
    vista.cx = vista.cy = null;
    nombreDiseno = nombre;
    modificado = op === "abrir_sfg" ? false : modificado;
    mostrarDatos();
    if (datos.capas_extra) {
      estado(`Este diseño tiene ${datos.capas_extra} gráfico(s) agregados: se conservan, pero todavía no se editan acá.`);
    }
    await generar();
    document.dispatchEvent(new CustomEvent("diseno-cargado"));
  } catch (error) {
    estado(error.message, true);
    bien = false;
  } finally {
    ocupado = false;
    alTerminar.splice(0).forEach((f) => f());
  }
  return bien;
}

function miniatura(lado = 320) {
  // Imagen chica del cartel para «Mis diseños»: la chapa clara sobre el fondo pizarra, como la vista.
  const svg = svgLienzo();
  if (!svg || !ultimo) return Promise.resolve("");
  const copia = svg.cloneNode(true);
  copia.querySelectorAll(".elementos, .manijas, .guias, .avisos").forEach((n) => n.remove());
  copia.setAttribute("viewBox", `0 0 ${ultimo.ancho} ${ultimo.alto}`);
  copia.querySelectorAll(".chapa, .puentes path").forEach((n) => n.setAttribute("fill", "#e7eff3"));
  const escala = lado / Math.max(ultimo.ancho, ultimo.alto);
  const [w, h] = [Math.max(1, Math.round(ultimo.ancho * escala)), Math.max(1, Math.round(ultimo.alto * escala))];
  copia.setAttribute("width", w);
  copia.setAttribute("height", h);
  const imagen = new Image();
  const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copia)], { type: "image/svg+xml" }));
  return new Promise((resolver) => {
    imagen.onload = () => {
      const lienzo = document.createElement("canvas");
      lienzo.width = w + 16;
      lienzo.height = h + 16;
      const g = lienzo.getContext("2d");
      g.fillStyle = "#273238";
      g.fillRect(0, 0, lienzo.width, lienzo.height);
      g.drawImage(imagen, 8, 8, w, h);
      URL.revokeObjectURL(url);
      resolver(lienzo.toDataURL("image/webp", .8));
    };
    imagen.onerror = () => { URL.revokeObjectURL(url); resolver(""); };
    imagen.src = url;
  });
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

// ---------------------------------------------------------------- Pestañas de la columna izquierda

// Cada ícono de abajo abre su hoja (un <details>) y cierra las demás.
function abrirHoja(clave) {
  for (const hoja of $$("#hojas details")) hoja.open = hoja.dataset.hoja === clave;
  for (const b of $$("#pestanas [data-pestana]")) b.setAttribute("aria-selected", String(b.dataset.pestana === clave));
  $("#hojas").scrollTop = 0;
}

function actualizarPestanas() {
  // La plantilla sin adorno apaga su pestaña; si estaba abierta, se vuelve a Texto.
  for (const b of $$("#pestanas [data-pestana]")) {
    const hoja = $(`#hojas details[data-hoja="${b.dataset.pestana}"]`);
    b.disabled = hoja.hidden;
    if (hoja.hidden && b.getAttribute("aria-selected") === "true") abrirHoja("texto");
  }
}

for (const b of $$("#pestanas [data-pestana]")) b.addEventListener("click", () => abrirHoja(b.dataset.pestana));
for (const s of $$("#hojas summary")) s.addEventListener("click", (e) => e.preventDefault());
abrirHoja("texto");

$("#btn-rendimiento").addEventListener("click", () => $("#dialogo-rendimiento").showModal());
$("#dialogo-rendimiento [data-cerrar]").addEventListener("click", () => $("#dialogo-rendimiento").close());

// ---------------------------------------------------------------- Reglas en mm

// Como en el escritorio: 0 en el borde izquierdo y en el borde de abajo del cartel; la vertical crece hacia arriba.
const PASOS_REGLA = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000];

function dibujarRegla(regla, horizontal, origen, escala) {
  // origen = píxel (dentro de la regla) donde cae el 0; escala = px por mm (negativa si crece al revés).
  const dpr = window.devicePixelRatio || 1;
  const ancho = regla.clientWidth, alto = regla.clientHeight;
  if (!ancho || !alto) return;
  regla.width = Math.round(ancho * dpr);
  regla.height = Math.round(alto * dpr);
  const g = regla.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, ancho, alto);
  if (!escala) return;
  const largo = horizontal ? ancho : alto;
  const grosor = horizontal ? alto : ancho;
  const paso = PASOS_REGLA.find((v) => v * Math.abs(escala) >= 55) ?? PASOS_REGLA.at(-1);
  const menor = paso / 5;
  const a = -origen / escala, b = (largo - origen) / escala;
  const desde = Math.floor(Math.min(a, b) / menor) * menor;
  const hasta = Math.max(a, b);
  g.font = "11px system-ui, 'Segoe UI', sans-serif";
  g.fillStyle = "#b9c6cf";
  g.strokeStyle = "#6b7c87";
  g.lineWidth = 1;
  g.beginPath();
  for (let i = 0; desde + i * menor <= hasta + 1e-9; i++) {
    const mm = Math.round((desde + i * menor) * 1000) / 1000;
    const pos = Math.round(origen + mm * escala) + .5;
    const mayor = Math.abs(mm / paso - Math.round(mm / paso)) < 1e-6;
    const marca = grosor * (mayor ? .55 : .25);
    if (horizontal) { g.moveTo(pos, alto); g.lineTo(pos, alto - marca); }
    else { g.moveTo(ancho, pos); g.lineTo(ancho - marca, pos); }
    if (mayor) {
      const texto = String(Math.round(mm));
      const w = g.measureText(texto).width;
      if (horizontal && pos + 3 + w <= ancho) g.fillText(texto, pos + 3, 11);
      else if (!horizontal && pos - 3 - w >= 0) {
        g.save(); g.translate(12, pos - 3); g.rotate(-Math.PI / 2); g.fillText(texto, 0, 0); g.restore();
      }
    }
  }
  g.stroke();
  return paso;
}

function dibujarReglas() {
  const svg = svgLienzo();
  const rx = $("#regla-x"), ry = $("#regla-y");
  if (!svg || !ultimo) {
    dibujarRegla(rx, true, 0, 0);
    dibujarRegla(ry, false, 0, 0);
    return;
  }
  const m = svg.getScreenCTM();
  const cx = rx.getBoundingClientRect(), cy = ry.getBoundingClientRect();
  const x0 = m.e - cx.left, y0 = m.f + ultimo.alto * m.d - cy.top;
  const paso = dibujarRegla(rx, true, x0, m.a);
  dibujarRegla(ry, false, y0, -m.d);
  // La grilla del fondo sigue a la regla: líneas fuertes en cada número y finas a la mitad.
  const mayor = paso * m.a, menor = mayor / 2;
  const lienzo = $("#lienzo");
  lienzo.style.backgroundSize = `${mayor}px ${mayor}px, ${mayor}px ${mayor}px, ${menor}px ${menor}px, ${menor}px ${menor}px`;
  const pos = `${x0 % mayor}px ${y0 % mayor}px`;
  lienzo.style.backgroundPosition = [pos, pos, pos, pos].join(", ");
  window.signweb.reglas = { x0, y0, escala: m.a, paso };
}
new ResizeObserver(() => dibujarReglas()).observe($("#lienzo"));

// ---------------------------------------------------------------- Zoom y desplazamiento de la vista

// `vista.z` = 1 es «Ajustar a la pantalla» (el cartel entero). El centro va en mm del dibujo (como el viewBox).
const ZOOM_MIN = .25, ZOOM_MAX = 16;
const vista = { z: 1, cx: null, cy: null };  // cx = null: centrada en el cartel (sigue al cartel si cambia de medida)

function aplicarZoom() {
  const svg = svgLienzo();
  if (!svg || !ultimo) return;
  const ancho = ultimo.ancho / vista.z, alto = ultimo.alto / vista.z;
  const cx = vista.cx ?? ultimo.ancho / 2, cy = vista.cy ?? ultimo.alto / 2;
  svg.setAttribute("viewBox", [cx - ancho / 2, cy - alto / 2, ancho, alto].map((v) => v.toFixed(3)).join(" "));
  $("#zoom-valor").textContent = `${Math.round(vista.z * 100)} %`;
  dibujarReglas();
}

function ajustarVista() {
  vista.z = 1;
  vista.cx = vista.cy = null;
  aplicarZoom();
}

function zoom(factor, punto = null) {
  // `punto` (mm del dibujo) queda quieto en la pantalla; sin punto, se acerca al centro.
  if (!ultimo) return;
  if (punto && vista.cx === null) { vista.cx = ultimo.ancho / 2; vista.cy = ultimo.alto / 2; }
  const z = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, vista.z * factor));
  const real = z / vista.z;
  if (punto) {
    vista.cx = punto.x - (punto.x - vista.cx) / real;
    vista.cy = punto.y - (punto.y - vista.cy) / real;
  }
  vista.z = z;
  aplicarZoom();
}

function armarZoom() {
  const lienzo = $("#lienzo");
  $("#zoom-mas").addEventListener("click", () => zoom(1.25));
  $("#zoom-menos").addEventListener("click", () => zoom(1 / 1.25));
  $("#zoom-ajustar").addEventListener("click", ajustarVista);
  lienzo.addEventListener("wheel", (e) => {
    if (!svgLienzo()) return;
    e.preventDefault();
    zoom(Math.exp(-e.deltaY * (e.deltaMode === 1 ? .05 : .0015)), puntoSvg(e));
  }, { passive: false });
  lienzo.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "+" || e.key === "=") zoom(1.25);
    else if (e.key === "-") zoom(1 / 1.25);
    else if (e.key === "0") ajustarVista();
    else return;
    e.preventDefault();
  });
  // Arrastrar el fondo (fuera de los textos y gráficos) mueve la vista. También con el botón del medio.
  let paneo = null;

  // Dos dedos: pellizcar acerca y aleja (al punto medio de los dedos) y correrlos mueve la vista. Se escucha en la
  // fase de captura para ganarle al arrastre de elementos y de puentes: el segundo dedo cancela lo que hacía el primero.
  const dedos = new Map();
  let pellizco = null;
  const medioDedos = () => {
    const [a, b] = [...dedos.values()];
    return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, d: Math.hypot(a.x - b.x, a.y - b.y) };
  };
  const cancelarArrastres = () => {
    if (arrastre) {
      arrastre.g.removeAttribute("transform");
      $("#lienzo .manijas")?.removeAttribute("transform");
      arrastre.g.classList.remove("arrastrando");
      arrastre = null;
      dibujarGuias([]);
    }
    if (trazo) { trazo = null; dibujarPuentesMano(); }
    paneo = null;
    lienzo.classList.remove("paneando");
  };
  lienzo.addEventListener("pointerdown", (e) => {
    if (e.pointerType !== "touch") return;
    if (e.isPrimary) { dedos.clear(); pellizco = null; }  // primer dedo de un toque nuevo: nada viejo colgado
    dedos.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (dedos.size === 2 && svgLienzo()) {
      cancelarArrastres();
      pellizco = medioDedos();
      for (const id of dedos.keys()) { try { lienzo.setPointerCapture(id); } catch { /* ya soltado */ } }
    }
    if (pellizco) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, { capture: true });
  lienzo.addEventListener("pointermove", (e) => {
    if (!dedos.has(e.pointerId)) return;
    dedos.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (!pellizco) return;
    e.stopImmediatePropagation();
    if (dedos.size < 2) return;
    const ahora = medioDedos();
    if (vista.cx === null) { vista.cx = ultimo.ancho / 2; vista.cy = ultimo.alto / 2; }
    const mm = 1 / pxPorMm();
    vista.cx -= (ahora.x - pellizco.x) * mm;
    vista.cy -= (ahora.y - pellizco.y) * mm;
    if (pellizco.d > 0 && ahora.d > 0) {
      const p = new DOMPoint(ahora.x, ahora.y).matrixTransform(svgLienzo().getScreenCTM().inverse());
      zoom(ahora.d / pellizco.d, { x: p.x, y: p.y });
    } else {
      aplicarZoom();
    }
    pellizco = ahora;
  }, { capture: true });
  const soltarDedo = (e) => {
    if (!dedos.delete(e.pointerId)) return;
    if (pellizco) {
      e.stopImmediatePropagation();
      if (!dedos.size) pellizco = null;  // hasta levantar todos los dedos no se empieza a arrastrar otra cosa
      else pellizco = { ...pellizco, d: 0 };
    }
  };
  // Que el navegador no agrande la página entera ni la desplace con los dedos sobre el dibujo (Safari no respeta
  // siempre `touch-action`): el pellizco lo maneja la página.
  for (const tipo of ["touchstart", "touchmove"]) {
    lienzo.addEventListener(tipo, (e) => { if (e.cancelable) e.preventDefault(); }, { passive: false });
  }
  lienzo.addEventListener("gesturestart", (e) => e.preventDefault());
  lienzo.addEventListener("pointerup", soltarDedo, { capture: true });
  lienzo.addEventListener("pointercancel", soltarDedo, { capture: true });
  lienzo.addEventListener("pointerdown", (e) => {
    if (!svgLienzo() || (modoPuentes || e.target.closest("[data-elemento], [data-manija]")) && e.button !== 1) return;
    if (e.button !== 0 && e.button !== 1) return;
    e.preventDefault();
    paneo = { x: e.clientX, y: e.clientY, cx: vista.cx ?? ultimo.ancho / 2, cy: vista.cy ?? ultimo.alto / 2,
              mm: 1 / pxPorMm(), id: e.pointerId, movido: false };
    lienzo.setPointerCapture(e.pointerId);
  });
  lienzo.addEventListener("pointermove", (e) => {
    if (!paneo || e.pointerId !== paneo.id) return;
    const dx = e.clientX - paneo.x, dy = e.clientY - paneo.y;
    if (!paneo.movido && Math.hypot(dx, dy) < 3) return;
    paneo.movido = true;
    lienzo.classList.add("paneando");
    vista.cx = paneo.cx - dx * paneo.mm;
    vista.cy = paneo.cy - dy * paneo.mm;
    aplicarZoom();
  });
  const soltar = (e) => {
    if (!paneo || e.pointerId !== paneo.id) return;
    paneo = null;
    lienzo.classList.remove("paneando");
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
}

// ---------------------------------------------------------------- Pantalla de carga

// Tramos de la barra por paso del worker: [desde %, hasta %, segundos que suele tardar, texto].
// Los segundos son los medidos en Chromium (Etapa 0); dentro de un paso la barra avanza sola y frena
// antes del final del tramo, y salta al final cuando el paso termina.
const PASOS_CARGA = {
  "Python (Pyodide)": [0, 38, 2.5, "Descargando Python"],
  "Librerías (numpy, shapely, Pillow, fontTools)": [38, 55, 1, "Cargando las librerías de geometría"],
  "ezdxf y uharfbuzz": [55, 66, 0.9, "Cargando DXF y tipografías"],
  "Motor de SignForge": [66, 90, 2.7, "Cargando el motor de SignForge"],
  "Primer diseño": [90, 100, 0.8, "Dibujando el primer cartel"],
};
const carga = { pct: 0, paso: null, t0: 0, reloj: 0 };

function mostrarAvance(pct) {
  carga.pct = Math.max(carga.pct, Math.min(100, pct));
  const redondo = Math.floor(carga.pct);
  $("#carga-barra").style.width = carga.pct + "%";
  $("#carga-pct").textContent = redondo + " %";
  $(".carga-pista").setAttribute("aria-valuenow", redondo);
}

function pasoDeCarga(nombre) {
  const paso = PASOS_CARGA[nombre];
  if (!paso || $("#carga").hidden) return;
  carga.paso = paso;
  carga.t0 = performance.now();
  $("#carga-paso").textContent = paso[3] + "…";
  mostrarAvance(paso[0]);
  if (!carga.reloj) {
    carga.reloj = setInterval(() => {
      const [desde, hasta, segundos] = carga.paso;
      const t = (performance.now() - carga.t0) / 1000;
      mostrarAvance(desde + (hasta - desde) * 0.92 * (1 - Math.exp(-t / segundos)));
    }, 100);
  }
}

function finDePaso(nombre) {
  const paso = PASOS_CARGA[nombre];
  if (paso) mostrarAvance(paso[1]);
}

function cerrarCarga() {
  clearInterval(carga.reloj);
  mostrarAvance(100);
  $("#carga").classList.add("saliendo");
  setTimeout(() => { $("#carga").hidden = true; }, 250);
}

function cargaFallida(mensaje) {
  clearInterval(carga.reloj);
  $("#carga").classList.add("fallo");
  $("#carga-paso").textContent = "No se pudo cargar el motor.";
  $("#carga-nota").textContent = mensaje;
  $("#carga-recargar").hidden = false;
}
$("#carga-recargar").addEventListener("click", () => location.reload());

// ---------------------------------------------------------------- Mensajes del worker

worker.onmessage = async ({ data }) => {
  if (data.tipo === "respuesta") {
    const { resolver, rechazar } = pendientes.get(data.id);
    pendientes.delete(data.id);
    if (data.error) rechazar(new Error(data.error));
    else resolver(data.resultado);
  } else if (data.tipo === "progreso") {
    estado(`Cargando: ${data.paso}…`);
    pasoDeCarga(data.paso);
  } else if (data.tipo === "medicion") {
    medir(data.paso, segundos(data.ms));
    finDePaso(data.paso);
  } else if (data.tipo === "descarga_extra") {
    medir(`Descarga extra: ${data.paso}`, megas(data.bytes));
    guardarParaLaProxima(data.recursos);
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
    pasoDeCarga("Primer diseño");
    guardarParaLaProxima(data.recursos);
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
  cargaFallida(mensaje);
}

async function iniciarPagina() {
  armarCamposNumericos();
  armarArrastre();
  armarPuentes();
  armarZoom();
  $$("[data-fuente]").forEach(armarSelectorFuente);
  $$("[data-campo]").forEach(escuchar);
  armarGraficos();
  for (const b of $$("[data-restablecer]")) {
    const k = b.dataset.restablecer;
    b.addEventListener("click", () => programar({ [`${k}_dx`]: 0, [`${k}_dy`]: 0 }, 0));
  }
  $("#btn-agujeros-lugar").addEventListener("click", () => programar({ agujeros: [] }, 0));
  $("#btn-modelo").addEventListener("click", galeriaModelos);
  $("#btn-marco").addEventListener("click", galeriaMarcos);
  $("#dialogo-galeria [data-cerrar]").addEventListener("click", () => $("#dialogo-galeria").close());
  $("#btn-deshacer").addEventListener("click", deshacer);
  $("#btn-copiar-cotizar").addEventListener("click", copiarCotizar);
  $("#btn-rehacer").addEventListener("click", rehacer);
  document.addEventListener("keydown", (e) => {
    // En un campo de texto, Ctrl + Z es el del navegador (deshace lo que se está escribiendo).
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.target.closest("input, textarea, select")) return;
    const tecla = e.key.toLowerCase();
    if (tecla === "z" && !e.shiftKey) { e.preventDefault(); deshacer(); }
    else if (tecla === "y" || (tecla === "z" && e.shiftKey)) { e.preventDefault(); rehacer(); }
  });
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
      recordar();
      const r = await pedir("corregir", $("#permitir-medidas").checked);
      datos = r.estado;
      modificado = true;
      mostrarDatos();
      mostrarResultado(r);
      estado(r.cambios.length ? r.cambios.join(" ") : "No encontré una corrección que mejore el diseño.", !r.cambios.length);
      await guardarEnNavegador();
    } catch (error) {
      estado(error.message, true);
    } finally {
      ocupado = false;
      alTerminar.splice(0).forEach((f) => f());
    }
  });

  $$(".acciones button, .acciones input, .eleccion").forEach((el) => { el.disabled = false; });
  mostrarHistorial();
  $("#btn-abrir").classList.remove("apagado");
  $("#btn-pictograma").disabled = $("#logo").disabled = false;
  $("#btn-logo").classList.remove("apagado");

  // Al volver a la página se recupera el último diseño (queda guardado en este navegador).
  const guardado = JSON.parse(localStorage.getItem(GUARDADO) || "null");
  if (guardado) {
    await cargar("abrir_sfg", guardado.sfg, guardado.nombre);
    if (window.signweb.generado) estado("Recuperé tu último diseño.");
  }
  if (!window.signweb.generado) await cargar("nueva_plantilla", "rectangular", "cartel");
  deshacerPila.length = 0;  // lo de antes de entrar a la página no se deshace
  mostrarHistorial();
  cerrarCarga();
  window.signweb.listo = true;
}

// ---------------------------------------------------------------- App instalable y caché (sw.js)

// El service worker guarda Pyodide, las librerías y el motor para la próxima visita (y para usarla sin conexión).
// Se registra apenas carga la página; en la primera visita todavía no atiende los pedidos del worker, así que al
// terminar de cargar se le pasa la lista de lo que se bajó (sale de la caché HTTP, no se vuelve a bajar).
const swListo = "serviceWorker" in navigator && location.protocol !== "file:"
  ? navigator.serviceWorker.register("sw.js", { updateViaCache: "none" }).catch((error) => {
    console.warn("No se pudo registrar el service worker:", error);
    return null;
  })
  : Promise.resolve(null);

async function guardarParaLaProxima(recursosWorker = []) {
  const registro = await swListo;
  if (!registro) return;
  await navigator.serviceWorker.ready;
  const activo = registro.active;
  if (!activo) return;
  const propios = performance.getEntriesByType("resource").map((r) => r.name);
  activo.postMessage({ tipo: "guardar", urls: [location.href.split("#")[0], ...propios, ...recursosWorker] });
}

let pedidoInstalar = null;
window.addEventListener("beforeinstallprompt", (evento) => {
  evento.preventDefault();  // el botón propio de la barra en lugar del aviso del navegador
  pedidoInstalar = evento;
  $("#btn-instalar").hidden = false;
});
window.addEventListener("appinstalled", () => {
  pedidoInstalar = null;
  $("#btn-instalar").hidden = true;
  estado("SignWEB quedó instalada como app.");
});
$("#btn-instalar").addEventListener("click", async () => {
  if (!pedidoInstalar) return;
  pedidoInstalar.prompt();
  await pedidoInstalar.userChoice;
  pedidoInstalar = null;
  $("#btn-instalar").hidden = true;
});

// Para las pruebas automáticas (pruebas/prueba_navegador.py).
window.signweb = {
  pedir, esperar, deshacer, rehacer, mediciones: [], tiempos: [], listo: false, generado: false,
  abrir: (texto, nombre) => cargar("abrir_sfg", texto, nombre),
  miniatura,
  confirmarReemplazo,
  nombre: () => nombreDiseno,
  nombrar: (nombre) => { nombreDiseno = nombre; },
  plantilla: (clave) => cargar("nueva_plantilla", clave, clave),
  get datos() { return datos; },
};
