// SignWEB · «Mis diseños»: guarda los diseños en la cuenta con Cloud Firestore (plan gratis Spark, sin servidor).
//
// Lugar de cada cosa (las reglas de firestore.rules dejan a cada persona leer y escribir solo lo suyo):
//   usuarios/{uid}/disenos/{id}        nombre, sfg (sin las imágenes de los logos), miniatura, logos [huellas], fechas
//   usuarios/{uid}/logos/{huella}      partes (cuántos pedazos tiene la imagen), largo
//   usuarios/{uid}/logos/{huella}/partes/{n}   datos (un pedazo del PNG en base64)
// Un documento de Firestore no puede pasar de 1 MiB: por eso los logos van aparte, partidos en pedazos de hasta
// 900 000 caracteres, y con la huella SHA-256 como nombre (el mismo logo en diez diseños se guarda una sola vez).

import { EMULADOR, app } from "./cuentas.js?v=__VERSION__";

const PEDAZO = 900_000;
const MAX_DISENO = 950_000;  // lo que queda del documento del diseño, con la miniatura incluida
const $ = (sel) => document.querySelector(sel);
let fs = null;     // funciones de firestore-lite (se cargan la primera vez que hacen falta)
let base = null;   // la base de datos
let abierto = null;  // { id, nombre } del diseño de la cuenta que está en pantalla

async function firestore() {
  if (!fs) {
    fs = await import("./firebase/13.5.0/firebase-firestore-lite.js");
    base = fs.getFirestore(app);
    if (EMULADOR) fs.connectFirestoreEmulator(base, "127.0.0.1", 8085);
  }
  return fs;
}

const ERRORES = {
  "permission-denied": "La cuenta no tiene permiso para esto. Revisá las reglas de Firestore (firestore.rules).",
  "unauthenticated": "Ingresá a tu cuenta para guardar y abrir diseños.",
  "not-found": "La base de datos de Firestore todavía no está creada en el proyecto de Firebase.",
  "failed-precondition": "La base de datos de Firestore todavía no está creada en el proyecto de Firebase.",
  "unavailable": "No hay conexión con la base de datos. Revisá internet y probá de nuevo.",
  "resource-exhausted": "Se llegó al límite gratis de Firestore por hoy. Probá mañana.",
  "invalid-argument": "El diseño es demasiado grande para guardarlo en la cuenta.",
};
const mensaje = (error) => ERRORES[error?.code] ?? error?.message ?? String(error);

function aviso(texto, error = false) {
  const p = $("#nube-aviso");
  p.textContent = texto;
  p.classList.toggle("error", error);
  p.hidden = !texto;
}

const usuario = () => window.cuentas?.usuario ?? null;
const ruta = (...partes) => [`usuarios/${usuario().uid}`, ...partes].join("/");

async function huella(texto) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texto));
  return [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// ---------------------------------------------------------------- Guardar

function logosDe(proyecto) {
  // Los gráficos con imagen (logos) guardan el PNG en «png»; el formato viejo, en «logo».
  return [...(proyecto.layers ?? []), proyecto.logo].filter((capa) => capa && typeof capa.png === "string");
}

async function subirLogo(png) {
  const { doc, getDoc, writeBatch } = await firestore();
  const clave = await huella(png);
  const ref = doc(base, ruta("logos", clave));
  if ((await getDoc(ref)).exists()) return clave;  // ya está en la cuenta (de este diseño o de otro)
  const partes = Math.ceil(png.length / PEDAZO);
  // Primero los pedazos y al final el índice: si se corta a la mitad, el logo no queda «a medias» como existente.
  for (let n = 0; n < partes; n++) {
    const lote = writeBatch(base);
    lote.set(doc(base, ruta("logos", clave, "partes", String(n))), { datos: png.slice(n * PEDAZO, (n + 1) * PEDAZO) });
    await lote.commit();
  }
  const { setDoc } = fs;
  await setDoc(ref, { partes, largo: png.length });
  return clave;
}

async function guardar(comoNuevo) {
  const { collection, doc, serverTimestamp, setDoc } = await firestore();
  const nombre = $("#nube-nombre").value.trim() || "Diseño sin nombre";
  const { bytes } = await window.signweb.pedir("guardar_sfg");
  const proyecto = JSON.parse(new TextDecoder().decode(bytes));
  const logos = [];
  for (const capa of logosDe(proyecto)) {
    const clave = await subirLogo(capa.png);
    capa.png = `@logo:${clave}`;
    if (!logos.includes(clave)) logos.push(clave);
  }
  const datos = {
    nombre, sfg: JSON.stringify(proyecto), miniatura: await window.signweb.miniatura(), logos,
    ancho: window.signweb.datos.width, alto: window.signweb.datos.height, actualizado: serverTimestamp(),
  };
  if (datos.sfg.length + datos.miniatura.length > MAX_DISENO) {
    throw new Error("El diseño es demasiado grande para guardarlo en la cuenta.");
  }
  const id = !comoNuevo && abierto ? abierto.id : doc(collection(base, ruta("disenos"))).id;
  if (id !== abierto?.id) datos.creado = serverTimestamp();
  await setDoc(doc(base, ruta("disenos", id)), datos, { merge: true });
  abierto = { id, nombre };
  window.signweb.nombrar?.(nombre);
  return nombre;
}

// ---------------------------------------------------------------- Abrir, listar, borrar

async function bajarLogo(clave) {
  const { doc, getDoc } = await firestore();
  const indice = await getDoc(doc(base, ruta("logos", clave)));
  if (!indice.exists()) throw new Error("Falta un logo de este diseño en la cuenta.");
  const partes = await Promise.all(Array.from({ length: indice.data().partes },
    (_, n) => getDoc(doc(base, ruta("logos", clave, "partes", String(n))))));
  return partes.map((p) => p.data().datos).join("");
}

async function abrir(id) {
  const { doc, getDoc } = await firestore();
  const disenio = await getDoc(doc(base, ruta("disenos", id)));
  if (!disenio.exists()) throw new Error("Ese diseño ya no está en la cuenta.");
  const datos = disenio.data();
  const proyecto = JSON.parse(datos.sfg);
  for (const capa of logosDe(proyecto)) {
    if (capa.png.startsWith("@logo:")) capa.png = await bajarLogo(capa.png.slice(6));
  }
  if (!await window.signweb.abrir(JSON.stringify(proyecto), datos.nombre)) {  // (avisa «diseno-cargado»)
    throw new Error("No se pudo abrir el diseño. Mirá el aviso de arriba.");
  }
  abierto = { id, nombre: datos.nombre };
  $("#nube-nombre").value = datos.nombre;
}

async function borrar(id) {
  const { collection, deleteDoc, doc, getDoc, getDocs, query, where, writeBatch } = await firestore();
  const ref = doc(base, ruta("disenos", id));
  const disenio = await getDoc(ref);
  const logos = disenio.exists() ? disenio.data().logos ?? [] : [];
  await deleteDoc(ref);
  // Los logos que ya no usa ningún otro diseño se borran también.
  for (const clave of logos) {
    const usan = await getDocs(query(collection(base, ruta("disenos")), where("logos", "array-contains", clave)));
    if (!usan.empty) continue;
    const indice = await getDoc(doc(base, ruta("logos", clave)));
    const lote = writeBatch(base);
    for (let n = 0; n < (indice.data()?.partes ?? 0); n++) lote.delete(doc(base, ruta("logos", clave, "partes", String(n))));
    lote.delete(doc(base, ruta("logos", clave)));
    await lote.commit();
  }
  if (abierto?.id === id) abierto = null;
}

async function listar() {
  const { collection, getDocs, orderBy, query } = await firestore();
  const lista = await getDocs(query(collection(base, ruta("disenos")), orderBy("actualizado", "desc")));
  return lista.docs.map((d) => ({ id: d.id, ...d.data() }));
}

// ---------------------------------------------------------------- Ventana «Mis diseños»

const fecha = new Intl.DateTimeFormat("es-AR", { dateStyle: "short", timeStyle: "short" });

async function mostrarLista() {
  const grilla = $("#nube-lista");
  grilla.replaceChildren();
  if (!usuario()) return;
  const vacio = document.createElement("p");
  vacio.className = "vacio";
  vacio.textContent = "Buscando tus diseños…";
  grilla.append(vacio);
  let disenos;
  try {
    disenos = await listar();
  } catch (error) {
    vacio.textContent = mensaje(error);
    return;
  }
  vacio.textContent = disenos.length ? "" : "Todavía no guardaste diseños en tu cuenta.";
  if (disenos.length) vacio.remove();
  for (const d of disenos) {
    const tarjeta = document.createElement("article");
    tarjeta.className = "tarjeta-nube";
    tarjeta.dataset.id = d.id;
    tarjeta.toggleAttribute("aria-current", d.id === abierto?.id);
    tarjeta.innerHTML = `<img alt=""><div><strong></strong><small></small></div>
      <span class="botones"><button class="principal" data-accion="abrir">Abrir</button>
      <button class="secundario" data-accion="borrar" aria-label="Borrar">Borrar</button></span>`;
    tarjeta.querySelector("img").src = d.miniatura || "";
    tarjeta.querySelector("strong").textContent = d.nombre;
    const cuando = d.actualizado?.toDate ? fecha.format(d.actualizado.toDate()) : "";
    tarjeta.querySelector("small").textContent =
      [d.ancho && d.alto ? `${d.ancho} × ${d.alto} mm` : "", cuando].filter(Boolean).join(" · ");
    grilla.append(tarjeta);
  }
}

async function accion(tarea, texto) {
  aviso(texto);
  const botones = [...$("#dialogo-nube").querySelectorAll("button:not([data-cerrar]), input")];
  botones.forEach((b) => { b.disabled = true; });
  try {
    const listo = await tarea();
    aviso(listo ?? "");
    return true;
  } catch (error) {
    aviso(mensaje(error), true);
    return false;
  } finally {
    botones.forEach((b) => { b.disabled = false; });
    mostrarEstado();
  }
}

function mostrarEstado() {
  const dentro = Boolean(usuario());
  $("#nube-fuera").hidden = dentro;
  $("#nube-dentro").hidden = !dentro;
  $("#nube-guardar-encima").hidden = !abierto;
  $("#nube-guardar").textContent = abierto ? "Guardar como nuevo" : "Guardar en mi cuenta";
  $("#nube-guardar").className = abierto ? "secundario" : "principal";
}

$("#btn-nube").addEventListener("click", () => {
  aviso("");
  if (!$("#nube-nombre").value) $("#nube-nombre").value = abierto?.nombre ?? window.signweb.nombre?.() ?? "";
  mostrarEstado();
  $("#dialogo-nube").showModal();
  mostrarLista();
});
$("#dialogo-nube [data-cerrar]").addEventListener("click", () => $("#dialogo-nube").close());
$("#nube-ingresar").addEventListener("click", () => {
  $("#dialogo-nube").close();
  $("#btn-cuenta").click();
});
// «Guardar cambios» pisa el diseño de la cuenta que está abierto; el otro botón siempre crea uno nuevo.
for (const [boton, nuevo] of [["#nube-guardar", true], ["#nube-guardar-encima", false]]) {
  $(boton).addEventListener("click", async () => {
    if (await accion(async () => `Guardado en tu cuenta: «${await guardar(nuevo)}».`, "Guardando…")) mostrarLista();
  });
}
// Un diseño nuevo o abierto desde un archivo ya no es el de la cuenta.
document.addEventListener("diseno-cargado", () => { abierto = null; $("#nube-nombre").value = ""; });
$("#nube-lista").addEventListener("click", async (e) => {
  const boton = e.target.closest("[data-accion]");
  if (!boton) return;
  const tarjeta = boton.closest("[data-id]");
  const nombre = tarjeta.querySelector("strong").textContent;
  if (boton.dataset.accion === "abrir") {
    if (!window.signweb.confirmarReemplazo()) return;
    if (await accion(() => abrir(tarjeta.dataset.id), "Abriendo…")) $("#dialogo-nube").close();
  } else if (confirm(`¿Borrar «${nombre}» de tu cuenta? No se puede deshacer.`)) {
    if (await accion(async () => { await borrar(tarjeta.dataset.id); return `Borré «${nombre}».`; }, "Borrando…")) {
      mostrarLista();
    }
  }
});
document.addEventListener("cuenta", () => {
  if (!usuario()) abierto = null;
  if ($("#dialogo-nube").open) { mostrarEstado(); mostrarLista(); }
});

// Para las pruebas (pruebas/prueba_navegador.py).
window.nube = { guardar, abrir, borrar, listar, get abierto() { return abierto; } };
