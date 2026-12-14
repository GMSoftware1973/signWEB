// SignWEB · cuentas (Etapa 2): ingreso con Google o con correo y contraseña, con Firebase Authentication.
// La configuración de abajo no es secreta: identifica el proyecto de Firebase y va en cualquier página que lo use.
// Lo que protege las cuentas son los dominios autorizados y las reglas del servidor.

import { initializeApp } from "./firebase/13.5.0/firebase-app.js";
import {
  GoogleAuthProvider, connectAuthEmulator, createUserWithEmailAndPassword, getAuth, onAuthStateChanged,
  sendEmailVerification, sendPasswordResetEmail, signInWithEmailAndPassword, signInWithPopup, signOut,
} from "./firebase/13.5.0/firebase-auth.js";

const firebaseConfig = {
  apiKey: "AIzaSyBgiDNwNKix5CQlnwkWZ-7fxb6zsEzMhPA",
  authDomain: "signweb-46d46.firebaseapp.com",
  projectId: "signweb-46d46",
  storageBucket: "signweb-46d46.firebasestorage.app",
  messagingSenderId: "279731702686",
  appId: "1:279731702686:web:cdb5d0eed12993ab55a48f",
};

// Para las pruebas: con «?emulador» y la página en esta misma PC, se usan los emuladores locales de Firebase
// (pruebas/prueba_navegador.py). En la página publicada esto no hace nada.
export const EMULADOR = new URLSearchParams(location.search).has("emulador")
  && ["localhost", "127.0.0.1"].includes(location.hostname);

export const app = initializeApp(EMULADOR ? { ...firebaseConfig, projectId: "demo-signweb" } : firebaseConfig);
export const auth = getAuth(app);
auth.languageCode = "es";  // correos de verificación y de contraseña en español
if (EMULADOR) connectAuthEmulator(auth, "http://127.0.0.1:9099", { disableWarnings: true });

const $ = (sel) => document.querySelector(sel);
const dialogo = $("#dialogo-cuenta");

// Mensajes de Firebase → español rioplatense.
const ERRORES = {
  "auth/invalid-email": "Ese correo no es válido.",
  "auth/missing-email": "Escribí tu correo.",
  "auth/missing-password": "Escribí la contraseña.",
  "auth/weak-password": "La contraseña tiene que tener al menos 6 caracteres.",
  "auth/email-already-in-use": "Ya hay una cuenta con ese correo. Probá «Ingresar».",
  "auth/invalid-credential": "El correo o la contraseña no coinciden.",
  "auth/wrong-password": "El correo o la contraseña no coinciden.",
  "auth/user-not-found": "El correo o la contraseña no coinciden.",
  "auth/user-disabled": "Esta cuenta está desactivada.",
  "auth/too-many-requests": "Demasiados intentos. Esperá unos minutos y probá de nuevo.",
  "auth/network-request-failed": "No hay conexión con el servidor de cuentas. Revisá internet.",
  "auth/popup-closed-by-user": "Se cerró la ventana de Google antes de terminar.",
  "auth/cancelled-popup-request": "Se cerró la ventana de Google antes de terminar.",
  "auth/popup-blocked": "El navegador bloqueó la ventana de Google. Permití las ventanas emergentes para esta página.",
  "auth/unauthorized-domain": "Esta dirección no está autorizada para ingresar (falta agregarla en Firebase).",
  "auth/operation-not-allowed": "Este modo de ingreso no está activado en Firebase.",
};

function mensaje(error) {
  return ERRORES[error?.code] ?? `No se pudo completar (${error?.code || error?.message || error}).`;
}

function aviso(texto, error = false) {
  const p = $("#cuenta-aviso");
  p.textContent = texto;
  p.classList.toggle("error", error);
  p.hidden = !texto;
}

function ocupado(si) {
  for (const b of dialogo.querySelectorAll("button, input")) b.disabled = si;
}

async function intentar(accion) {
  aviso("");
  ocupado(true);
  try {
    await accion();
  } catch (error) {
    aviso(mensaje(error), true);
  } finally {
    ocupado(false);
  }
}

function datosFormulario() {
  return [$("#cuenta-correo").value.trim(), $("#cuenta-clave").value];
}

function mostrarUsuario(usuario) {
  const boton = $("#btn-cuenta");
  boton.disabled = false;
  if (usuario) {
    boton.textContent = usuario.displayName?.split(" ")[0] || usuario.email;
    boton.title = usuario.email + (usuario.emailVerified ? "" : " (correo sin verificar)");
    $("#cuenta-ingreso").hidden = true;
    $("#cuenta-dentro").hidden = false;
    $("#cuenta-quien").textContent = usuario.email;
    $("#cuenta-sin-verificar").hidden = usuario.emailVerified;
  } else {
    boton.textContent = "Ingresar";
    boton.title = "Ingresá con Google o con tu correo";
    $("#cuenta-ingreso").hidden = false;
    $("#cuenta-dentro").hidden = true;
  }
  window.cuentas.usuario = usuario;
  document.dispatchEvent(new CustomEvent("cuenta", { detail: usuario }));
}

$("#btn-cuenta").addEventListener("click", () => { aviso(""); dialogo.showModal(); });
dialogo.querySelector("[data-cerrar]").addEventListener("click", () => dialogo.close());

$("#cuenta-google").addEventListener("click", () => intentar(async () => {
  await signInWithPopup(auth, new GoogleAuthProvider());
  dialogo.close();
}));

$("#cuenta-form").addEventListener("submit", (e) => {
  e.preventDefault();
  intentar(async () => {
    const [correo, clave] = datosFormulario();
    await signInWithEmailAndPassword(auth, correo, clave);
    dialogo.close();
  });
});

$("#cuenta-crear").addEventListener("click", () => intentar(async () => {
  const [correo, clave] = datosFormulario();
  const { user } = await createUserWithEmailAndPassword(auth, correo, clave);
  await sendEmailVerification(user);
  aviso(`Cuenta creada. Te mandamos un correo a ${correo} para confirmarlo.`);
}));

$("#cuenta-olvide").addEventListener("click", () => intentar(async () => {
  const [correo] = datosFormulario();
  if (!correo) throw { code: "auth/missing-email" };
  await sendPasswordResetEmail(auth, correo);
  aviso(`Si hay una cuenta con ${correo}, te llega un correo para elegir otra contraseña.`);
}));

$("#cuenta-reenviar").addEventListener("click", () => intentar(async () => {
  await sendEmailVerification(auth.currentUser);
  aviso("Te mandamos otra vez el correo para confirmar la cuenta.");
}));

$("#cuenta-salir").addEventListener("click", () => intentar(async () => {
  await signOut(auth);
  dialogo.close();
}));

window.cuentas = {
  usuario: null,
  // Para las pruebas y para la Etapa 2 (cupo y Pro): token de la cuenta para el servidor.
  token: () => auth.currentUser?.getIdToken() ?? null,
  error: mensaje,
};
onAuthStateChanged(auth, mostrarUsuario);
