"use strict";

const porId = (id) => document.getElementById(id);
const rutas = porId("panel").dataset;
// Go Live entrega la plantilla con las expresiones de Jinja sin resolver.
const vistaPrevia = !rutas.estadoUrl.startsWith("/");
const elementos = {
  conexion: porId("conexion"),
  tema: porId("tema"),
  modoCamara: porId("modo-camara"),
  reconectar: porId("reconectar"),
  stream: porId("stream"),
  visorMensaje: porId("visor-mensaje"),
  capturar: porId("capturar"),
  vivo: porId("vivo"),
  guardar: porId("guardar"),
  servos: porId("servos"),
  bucleServos: porId("bucle-servos"),
  avisoCamara: porId("aviso-camara"),
  avisoServos: porId("aviso-servos"),
  formularioArea: porId("formulario-area"),
  controlesArea: porId("controles-area"),
  camposArea: {
    x: porId("area-x"),
    y: porId("area-y"),
    ancho: porId("area-ancho"),
    alto: porId("area-alto"),
  },
  restablecerArea: porId("restablecer-area"),
  avisoArea: porId("aviso-area"),
  detectadas: porId("detectadas"),
  objetivo: porId("objetivo"),
  diferencia: porId("diferencia"),
  progreso: porId("progreso"),
  estadoConteo: porId("estado-conteo"),
  formulario: porId("formulario-objetivo"),
  nuevoObjetivo: porId("nuevo-objetivo"),
  menos: porId("menos"),
  mas: porId("mas"),
  fijar: porId("fijar"),
  valoresRapidos: Array.from(document.querySelectorAll("[data-objetivo]")),
  avisoObjetivo: porId("aviso-objetivo"),
  actualizarHistorial: porId("actualizar-historial"),
  tabla: porId("tabla-contenedor"),
  registros: porId("registros"),
  totalRegistros: porId("total-registros"),
  avisoHistorial: porId("aviso-historial"),
};

const etiquetasEstado = {
  COINCIDENTE: "Coincidente",
  INCOMPLETO: "Incompleto",
  EXCEDIDO: "Excedido",
};
const meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

let conectado = false;
let conexionInterrumpida = false;
let congelado = false;
let servosDisponibles = false;
let servosEnBucle = false;
let operacionBucleServos = false;
let revisionBucleServos = 0;
let operacionCamara = false;
let operacionObjetivo = false;
let objetivoActual = 30;
let consultandoEstado = false;
let consultaHistorial = 0;
let reintentoVideo;
let areaActual;
let resolucionCamara;
let editandoArea = false;

function cambiarTexto(elemento, texto) {
  if (elemento.textContent !== texto) elemento.textContent = texto;
}

function mostrarAviso(elemento, mensaje, tipo = "") {
  elemento.dataset.aviso = tipo;
  cambiarTexto(elemento, mensaje);
}

function aplicarTema(tema) {
  document.documentElement.dataset.theme = tema;
  elementos.tema.textContent = tema === "dark" ? "Modo claro" : "Modo oscuro";
}

try {
  aplicarTema(localStorage.getItem("smartpill-tema") === "dark" ? "dark" : "light");
} catch {
  aplicarTema("light");
}

elementos.tema.addEventListener("click", () => {
  const tema = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  aplicarTema(tema);
  try {
    localStorage.setItem("smartpill-tema", tema);
  } catch {
    // El tema sigue activo aunque el navegador bloquee el almacenamiento.
  }
});

function actualizarModo() {
  let modo = "espera";
  let texto = "En espera";
  if (conectado && !elementos.visorMensaje.textContent) {
    modo = congelado ? "captura" : "vivo";
    texto = congelado ? "Imagen congelada" : "En vivo";
  }
  elementos.modoCamara.dataset.modo = modo;
  cambiarTexto(elementos.modoCamara, texto);
}

function videoListo() {
  clearTimeout(reintentoVideo);
  cambiarTexto(elementos.visorMensaje, "");
  actualizarModo();
}

function cargarVideo() {
  clearTimeout(reintentoVideo);
  const urlStream = new URL(rutas.streamUrl, document.baseURI);
  urlStream.searchParams.set("t", Date.now());
  elementos.stream.src = urlStream;
}

function manejarErrorVideo() {
  cambiarTexto(elementos.visorMensaje, "Sin señal de video. Reconectando…");
  actualizarModo();
  clearTimeout(reintentoVideo);
  reintentoVideo = setTimeout(cargarVideo, 1500);
}

function iniciarVideo() {
  elementos.stream.addEventListener("load", videoListo);
  elementos.stream.addEventListener("error", manejarErrorVideo);
  elementos.reconectar.addEventListener("click", () => {
    cambiarTexto(elementos.visorMensaje, "Conectando con la cámara…");
    actualizarModo();
    cargarVideo();
  });
  elementos.stream.src = rutas.streamUrl;
  elementos.stream.hidden = false;
  elementos.reconectar.disabled = false;
}

async function pedir(url, mensajeError, opciones = {}) {
  try {
    const respuesta = await fetch(url, { cache: "no-store", ...opciones });
    const datos = await respuesta.json();
    if (respuesta.ok && datos?.ok !== false) return datos;
    mensajeError = datos?.mensaje || mensajeError;
  } catch {
    // Usa el mensaje de la acción si falla la red o no llega JSON.
  }
  throw new Error(mensajeError);
}

function enviar(url, error, datos = {}) {
  return pedir(url, error, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(datos),
  });
}

function actualizarControlesCamara() {
  const bloqueados = operacionCamara || !conectado;
  elementos.capturar.disabled = bloqueados || servosEnBucle || operacionBucleServos;
  elementos.vivo.disabled = bloqueados || !congelado;
  elementos.guardar.disabled = bloqueados;
  elementos.servos.disabled = bloqueados || !servosDisponibles || servosEnBucle || operacionBucleServos;
  elementos.bucleServos.disabled = !conectado || !servosDisponibles || operacionBucleServos
    || (operacionCamara && !servosEnBucle);
  elementos.bucleServos.dataset.activo = servosEnBucle;
  if (!operacionBucleServos) cambiarTexto(elementos.bucleServos, servosEnBucle ? "Detener bucle" : "Mover servos en bucle");
  elementos.controlesArea.disabled = bloqueados || !areaActual;
}

function conSigno(numero) {
  return numero > 0 ? "+" + numero : String(numero);
}

function mostrarObjetivo(objetivo) {
  objetivoActual = objetivo;
  cambiarTexto(elementos.objetivo, String(objetivo));
  elementos.nuevoObjetivo.placeholder = String(objetivo);
  for (const boton of elementos.valoresRapidos) {
    boton.setAttribute("aria-pressed", Number(boton.dataset.objetivo) === objetivo);
  }
}

function mostrarArea(area) {
  areaActual = area;
  if (editandoArea) return;
  for (const [nombre, campo] of Object.entries(elementos.camposArea)) {
    if (campo.valueAsNumber !== area[nombre]) campo.value = area[nombre];
  }
}

async function actualizarEstado() {
  if (consultandoEstado) return;
  consultandoEstado = true;
  const areaAntesDeConsultar = areaActual;
  const revisionBucleConsultada = revisionBucleServos;
  try {
    const estado = await pedir(rutas.estadoUrl, "Sin conexión");
    conectado = true;
    congelado = estado.congelado;
    if (conexionInterrumpida) {
      conexionInterrumpida = false;
      cargarVideo();
    }
    const disponibles = Boolean(estado.servos_disponibles);
    if (!disponibles || disponibles !== servosDisponibles) {
      mostrarAviso(elementos.avisoServos, disponibles ? "" : "No hay servos disponibles.");
    }
    servosDisponibles = disponibles;
    if (!operacionBucleServos && revisionBucleConsultada === revisionBucleServos) {
      const activo = Boolean(estado.servos_en_bucle);
      if (estado.error_bucle_servos && disponibles && !operacionCamara) {
        mostrarAviso(elementos.avisoServos, estado.error_bucle_servos, "error");
      } else if (activo !== servosEnBucle) {
        mostrarAviso(elementos.avisoServos, activo ? "Servos en movimiento continuo." : "Bucle de servos detenido.");
      }
      servosEnBucle = activo;
    }

    if (estado.roi && estado.resolucion && areaAntesDeConsultar === areaActual) {
      resolucionCamara = estado.resolucion;
      mostrarArea(estado.roi);
    }
    mostrarObjetivo(estado.objetivo);
    cambiarTexto(elementos.detectadas, String(estado.detectadas));
    cambiarTexto(elementos.diferencia, conSigno(estado.diferencia));
    elementos.diferencia.dataset.estado = estado.estado;
    elementos.estadoConteo.dataset.estado = estado.estado;
    cambiarTexto(elementos.estadoConteo, estado.mensaje);
    elementos.progreso.value = objetivoActual > 0 ? (estado.detectadas / objetivoActual) * 100 : 0;
  } catch {
    conexionInterrumpida = true;
    conectado = false;
  } finally {
    elementos.conexion.dataset.conexion = conectado ? "activa" : "caida";
    cambiarTexto(elementos.conexion, conectado ? "Conectado" : "Sin conexión");
    actualizarModo();
    actualizarControlesCamara();
    consultandoEstado = false;
  }
}

function formatearFecha(fecha) {
  const partes = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}:\d{2}:\d{2})/.exec(fecha);
  if (!partes) return fecha;
  const [, anio, mes, dia, hora] = partes;
  return `${dia} ${meses[Number(mes) - 1] || mes} ${anio} · ${hora}`;
}

async function cargarRegistros() {
  const consulta = ++consultaHistorial;
  elementos.actualizarHistorial.disabled = true;
  try {
    const filas = await pedir(rutas.registrosUrl, "No se pudo cargar el historial.");
    if (consulta !== consultaHistorial) return;
    const contenido = document.createDocumentFragment();
    for (const [fecha, objetivo, detectadas, diferencia, estado] of filas) {
      const fila = document.createElement("tr");
      fila.insertCell().textContent = formatearFecha(fecha);
      for (const valor of [objetivo, detectadas, conSigno(diferencia)]) {
        const celda = fila.insertCell();
        celda.className = "numero";
        celda.textContent = valor;
      }
      const celdaEstado = fila.insertCell();
      celdaEstado.dataset.estado = estado;
      celdaEstado.textContent = etiquetasEstado[estado] || estado;
      contenido.append(fila);
    }
    elementos.registros.replaceChildren(contenido);
    elementos.tabla.hidden = filas.length === 0;
    const total = filas.length === 1 ? "1 registro" : `${filas.length} registros`;
    cambiarTexto(elementos.totalRegistros, filas.length ? total : "");
    mostrarAviso(elementos.avisoHistorial, filas.length ? "" : "Aún no hay registros guardados.");
  } catch (error) {
    if (consulta === consultaHistorial) mostrarAviso(elementos.avisoHistorial, error.message, "error");
  } finally {
    if (consulta === consultaHistorial) elementos.actualizarHistorial.disabled = false;
  }
}

function ajustarObjetivo(delta) {
  const base = elementos.nuevoObjetivo.valueAsNumber || objetivoActual;
  elementos.nuevoObjetivo.value = Math.max(1, Math.min(9999, base + delta));
}

async function fijarObjetivo(objetivo) {
  if (operacionObjetivo) return;
  if (!Number.isSafeInteger(objetivo) || objetivo < 1) {
    mostrarAviso(elementos.avisoObjetivo, "Ingresa un número entero mayor que cero.", "error");
    elementos.nuevoObjetivo.focus();
    return;
  }
  if (vistaPrevia) {
    mostrarObjetivo(objetivo);
    elementos.nuevoObjetivo.value = "";
    mostrarAviso(elementos.avisoObjetivo, `Objetivo de prueba actualizado a ${objetivo}.`);
    return;
  }
  const botones = [elementos.fijar, ...elementos.valoresRapidos];
  const entrada = elementos.nuevoObjetivo.value;
  operacionObjetivo = true;
  botones.forEach((boton) => { boton.disabled = true; });
  try {
    await enviar(rutas.objetivoUrl, "No se pudo cambiar el objetivo.", { objetivo });
    if (elementos.nuevoObjetivo.value === entrada) elementos.nuevoObjetivo.value = "";
    mostrarAviso(elementos.avisoObjetivo, `Objetivo actualizado a ${objetivo}.`);
    await actualizarEstado();
  } catch (error) {
    mostrarAviso(elementos.avisoObjetivo, error.message, "error");
  } finally {
    operacionObjetivo = false;
    botones.forEach((boton) => { boton.disabled = false; });
  }
}

elementos.formulario.addEventListener("submit", (evento) => {
  evento.preventDefault();
  fijarObjetivo(elementos.nuevoObjetivo.value === "" ? objetivoActual : elementos.nuevoObjetivo.valueAsNumber);
});

elementos.menos.addEventListener("click", () => ajustarObjetivo(-1));
elementos.mas.addEventListener("click", () => ajustarObjetivo(1));
for (const boton of elementos.valoresRapidos) {
  boton.addEventListener("click", () => fijarObjetivo(Number(boton.dataset.objetivo)));
}

async function actualizarArea(roi) {
  if (elementos.controlesArea.disabled) return;
  if (roi && (roi.x + roi.ancho > resolucionCamara.ancho || roi.y + roi.alto > resolucionCamara.alto)) {
    const { ancho, alto } = resolucionCamara;
    mostrarAviso(elementos.avisoArea, `El rectángulo debe quedar dentro de la imagen de ${ancho} × ${alto} píxeles.`, "error");
    return;
  }
  operacionCamara = true;
  actualizarControlesCamara();
  mostrarAviso(elementos.avisoArea, "Aplicando área de detección…");
  try {
    const datos = await enviar(rutas.roiUrl, "No se pudo cambiar el área de detección.", { roi });
    editandoArea = false;
    congelado = datos.congelado;
    mostrarArea(datos.roi);
    actualizarModo();
    mostrarAviso(elementos.avisoArea, roi ? "Área de detección actualizada." : "Área de detección restablecida.");
    await actualizarEstado();
  } catch (error) {
    mostrarAviso(elementos.avisoArea, error.message, "error");
  } finally {
    operacionCamara = false;
    actualizarControlesCamara();
  }
}

elementos.formularioArea.addEventListener("input", () => {
  editandoArea = true;
  mostrarAviso(elementos.avisoArea, "");
});

elementos.formularioArea.addEventListener("submit", (evento) => {
  evento.preventDefault();
  const roi = Object.fromEntries(Object.entries(elementos.camposArea).map(([nombre, campo]) => [nombre, campo.valueAsNumber]));
  actualizarArea(roi);
});

elementos.restablecerArea.addEventListener("click", () => actualizarArea(null));

function conectarAccion(boton, textoEnCurso, aviso, accion) {
  boton.addEventListener("click", async () => {
    if (operacionCamara || boton.disabled) return;
    const textoOriginal = boton.textContent;
    operacionCamara = true;
    actualizarControlesCamara();
    cambiarTexto(boton, textoEnCurso);
    mostrarAviso(aviso, "");
    try {
      mostrarAviso(aviso, await accion());
      await actualizarEstado();
    } catch (error) {
      mostrarAviso(aviso, error.message, "error");
    } finally {
      operacionCamara = false;
      cambiarTexto(boton, textoOriginal);
      actualizarControlesCamara();
    }
  });
}

async function cambiarBucleServos() {
  if (elementos.bucleServos.disabled) return;
  const activo = !servosEnBucle;
  operacionBucleServos = true;
  actualizarControlesCamara();
  cambiarTexto(elementos.bucleServos, activo ? "Iniciando bucle…" : "Deteniendo bucle…");
  mostrarAviso(elementos.avisoServos, "");
  try {
    const datos = await enviar(rutas.bucleServosUrl, "No se pudo cambiar el bucle de los servos.", { activo });
    servosEnBucle = datos.activo;
    mostrarAviso(elementos.avisoServos, servosEnBucle ? "Servos en movimiento continuo." : "Bucle de servos detenido.");
  } catch (error) {
    mostrarAviso(elementos.avisoServos, error.message, "error");
  } finally {
    revisionBucleServos += 1;
    operacionBucleServos = false;
    actualizarControlesCamara();
    actualizarEstado();
  }
}

if (vistaPrevia) {
  cambiarTexto(elementos.conexion, "Vista previa");
  cambiarTexto(elementos.visorMensaje, "Abre SmartPill desde su servidor para usar la cámara y los servos.");
  cambiarTexto(elementos.estadoConteo, "Sin lectura de cámara.");
  cambiarTexto(elementos.avisoHistorial, "El historial se carga desde el servidor de SmartPill.");
  mostrarObjetivo(objetivoActual);
} else {
  iniciarVideo();

  conectarAccion(elementos.capturar, "Capturando…", elementos.avisoCamara, async () => {
    await enviar(rutas.capturarUrl, "No se pudo capturar el conteo.");
    return "Captura completada.";
  });

  conectarAccion(elementos.vivo, "Volviendo…", elementos.avisoCamara, async () => {
    await enviar(rutas.vivoUrl, "No se pudo volver al modo en vivo.");
    return "Modo en vivo reactivado.";
  });

  conectarAccion(elementos.guardar, "Guardando…", elementos.avisoCamara, async () => {
    await enviar(rutas.guardarUrl, "No se pudo guardar el registro.");
    await cargarRegistros();
    return "Registro guardado.";
  });

  conectarAccion(elementos.servos, "Moviendo…", elementos.avisoServos, async () => {
    await enviar(rutas.servosUrl, "No se pudieron mover los servos.");
    return congelado ? "Movimiento completado. La imagen sigue congelada." : "Movimiento completado.";
  });
  elementos.bucleServos.addEventListener("click", cambiarBucleServos);

  elementos.actualizarHistorial.addEventListener("click", cargarRegistros);
  actualizarEstado();
  cargarRegistros();
  setInterval(actualizarEstado, 500);
}
