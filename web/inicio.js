/* VIGÍA · lo que encuentra quien entra: la pestaña "Hoy", la ficha de cada sector, los ajustes y compartir.

   Se carga DESPUÉS del script de index.html y usa lo suyo (mapa, todos, fechaSim, reportes, seleccionar, abrirPanel,
   margen, cajaDe, colorRiesgo, colorNivel, textoRiesgo, resultadoReporte, botonOir, abrirChat, esc, ds, mm…) y lo
   de comun.js (t, VIGIA). Los textos en inglés están en textos-en.js.

   · Hoy: "¿Dónde vives?" (nombre del barrio o ubicación del celular), cómo está hoy el distrito (/api/resumen),
     cuánto acierta el modelo (/api/modelo/resumen) y cómo recibir avisos por Telegram (/api/config y su código QR).
   · Ficha: abrirFicha(id) junta /api/alerta y /api/punto_seguro del sector. El enlace de la página queda con
     ?sector=Nombre, así se puede compartir.
   · "Mi sector" y los ajustes se guardan solo en este navegador (localStorage). Al servidor no va nada de eso.
   · El texto de "Qué hacer" es el oficial de gob.pe y se muestra tal cual, en español, en cualquier idioma. */

const ICONO_TELEGRAM = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m20 5-17 6.5 5.5 2L10.5 19l3-3.5 4 3z"/><path d="m8.5 13.5 8-6"/></svg>`;
const ICONO_CHAT = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3h-3.5L8 20v-4a3 3 0 0 1-3-3z"/></svg>`;
const ICONO_CAMARA = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 8.5h3l1.6-2.5h6.8L17 8.5h3v10H4z"/><circle cx="12" cy="13.3" r="3.2"/></svg>`;
const ICONO_ENVIAR = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M13 6l6 6-6 6"/></svg>`;

const sinTildes = texto => texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const sectorDe = id => todos.find(f => f.properties.id === id);
// "620 m" o "1,4 km"
const distancia = m => m < 1000 ? `${Math.round(m)} m` : `${mm((m / 1000).toFixed(1))} km`;
// Las fechas que el servidor mete dentro de una frase ("… hasta 2023-03-14T23:59:59-05:00") se muestran legibles
const conFechas = frase => String(frase).replace(/\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:[+-]\d{2}:\d{2}|Z)?/g, f => fechaHora(f));
const pedirAlerta = id => fetch(`/api/alerta?ubicacion=${encodeURIComponent(id)}${fechaSim ? "&fecha=" + fechaSim : ""}`)
  .then(r => r.json()).catch(() => null);
// "Riesgo alto de huaico" (sin el índice, que va aparte en grande)
const nivelDeRiesgo = p => mayuscula(textoRiesgo(p).split(" · ")[0]);

// Aviso corto que se quita solo ("Enlace copiado")
function avisar(texto) {
  document.querySelector(".breve")?.remove();
  const caja = document.createElement("div");
  caja.className = "breve";
  caja.setAttribute("role", "status");
  caja.textContent = texto;
  document.body.appendChild(caja);
  setTimeout(() => caja.remove(), 3200);
}

// ----- Telegram: el nombre del bot lo dice el servidor (si no hay bot configurado, no se muestra nada de esto) -----
let telegram = {};
const pedirTelegram = fetch("/api/config").then(r => r.json()).then(c => { telegram = c; }).catch(() => {});

// ----- "Mi sector": el que la persona marcó con la estrella. Se guarda solo en este navegador -----
const miSector = () => VIGIA.leer("vigia_mi_sector");
function recordarSector(f) {            // f = el sector (o null para olvidarlo)
  VIGIA.guardar("vigia_mi_sector", f ? { id: f.properties.id, nombre: f.properties.nombre } : null);
  pintarMiSector();
  marcarFijado();
}

async function pintarMiSector() {
  const caja = document.getElementById("mi-sector"), mio = miSector(), dia = fechaSim;
  caja.hidden = !mio;
  if (!mio) return;
  const pintar = nivel => {
    caja.innerHTML = `<div class="mi-sector"><span class="rotulo">${t("Mi sector")}</span>
      <div><h3>${esc(mio.nombre)}</h3>
        ${nivel ? `<p class="estado" style="--c:${colorNivel(nivel)}">${dia ? t("Alerta el {fecha}:", { fecha: fechaCorta(dia) }) : t("Alerta hoy:")} ${esc(ds(nivel))}</p>` : ""}</div>
      <button type="button" class="boton secundario">${t("Ver la ficha")}</button></div>`;
    caja.querySelector("button").onclick = () => abrirFicha(mio.id);
  };
  pintar(null);
  const a = await pedirAlerta(mio.id);
  if (dia === fechaSim && a?.encontrado && miSector()?.id === mio.id) pintar(a.nivel_alerta);
}

// ----- Hoy · ¿Dónde vives? -----
const donde = document.getElementById("donde"), opciones = document.getElementById("donde-opciones"),
      dondeNota = document.getElementById("donde-nota");

// Mientras se escribe salen hasta cinco sectores cuyo nombre contiene lo escrito
function pintarOpciones() {
  const buscado = sinTildes(donde.value.trim());
  const hallados = !buscado ? [] : todos.filter(f => sinTildes(f.properties.nombre).includes(buscado))
    .sort((a, b) => sinTildes(a.properties.nombre).indexOf(buscado) - sinTildes(b.properties.nombre).indexOf(buscado)
                    || a.properties.nombre.localeCompare(b.properties.nombre)).slice(0, 5);
  opciones.hidden = !hallados.length;
  opciones.innerHTML = "";
  for (const f of hallados) {
    const p = f.properties, li = document.createElement("li");
    li.innerHTML = `<button type="button" style="--c:${colorRiesgo(p.riesgo)}"><span>${esc(p.nombre)}</span><small>${esc(nivelDeRiesgo(p))}</small></button>`;
    li.firstElementChild.onclick = () => irASector(p.id);
    opciones.appendChild(li);
  }
  return hallados;
}
function irASector(id, nota = "") {
  donde.value = "";
  opciones.hidden = true;
  dondeNota.textContent = "";
  abrirFicha(id, { nota });
}
donde.oninput = () => { dondeNota.textContent = ""; pintarOpciones(); };
document.getElementById("donde-form").onsubmit = async e => {
  e.preventDefault();
  const texto = donde.value.trim();
  if (!texto) { donde.focus(); return; }
  const hallados = pintarOpciones();
  const sector = hallados.find(f => sinTildes(f.properties.nombre) === sinTildes(texto)) || (hallados.length === 1 ? hallados[0] : null);
  if (sector) return irASector(sector.properties.id);
  if (hallados.length) { dondeNota.textContent = t("Hay varios sectores con ese nombre: elige el tuyo de la lista."); return; }
  // No es el nombre de un sector: el servidor conoce además quebradas y lugares registrados (por ejemplo, "Quirio")
  dondeNota.textContent = t("Buscando…");
  const r = await fetch(`/api/riesgo?ubicacion=${encodeURIComponent(texto)}`).then(x => x.json()).catch(() => null);
  if (r?.encontrado && sectorDe(r.id)) return irASector(r.id, t("«{texto}» está en el sector {sector}.", { texto, sector: r.sector }));
  dondeNota.textContent = r ? ds(r.mensaje) || t("No encontramos ese lugar. Prueba con el nombre de tu barrio.")
                            : t("No se pudo buscar. Revisa la conexión y vuelve a intentarlo.");
};

// Punto celeste en el mapa donde está la persona (solo en su pantalla)
let marcaAqui = null;
function marcarAqui(lon, lat) {
  marcaAqui?.remove();
  const punto = document.createElement("div");
  punto.className = "aqui";
  punto.title = t("Tu ubicación");
  marcaAqui = new maplibregl.Marker({ element: punto }).setLngLat([lon, lat]).addTo(mapa);
}
document.getElementById("donde-gps").onclick = () => {
  if (!navigator.geolocation) { dondeNota.textContent = t("Este navegador no puede dar tu ubicación. Escribe el nombre de tu barrio."); return; }
  dondeNota.textContent = t("Buscando tu ubicación…");
  navigator.geolocation.getCurrentPosition(async lugar => {
    const lat = lugar.coords.latitude, lon = lugar.coords.longitude;
    const r = await fetch(`/api/riesgo?ubicacion=${lat.toFixed(5)},${lon.toFixed(5)}`).then(x => x.json()).catch(() => null);
    if (r?.encontrado && sectorDe(r.id)) {
      marcarAqui(lon, lat);
      irASector(r.id, t("Según tu ubicación estás en el sector {sector}. Tu ubicación se usó solo para encontrarlo: no se guarda.", { sector: r.sector }));
    } else dondeNota.textContent = r ? t("Tu ubicación está fuera de Lurigancho-Chosica. Escribe el nombre de un barrio del distrito para ver sus datos.")
                                     : t("No se pudo buscar. Revisa la conexión y vuelve a intentarlo.");
  }, error => {
    dondeNota.textContent = error.code === 1 ? t("No diste permiso para usar tu ubicación. Escribe el nombre de tu barrio.")
                                             : t("No se pudo obtener tu ubicación. Escribe el nombre de tu barrio.");
  }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 });
};

// ----- Hoy · cómo está el distrito (o cómo estaba el día simulado) -----
async function pintarResumen() {
  const caja = document.getElementById("hoy-resumen"), dia = fechaSim;
  const r = await fetch(`/api/resumen${dia ? "?fecha=" + dia : ""}`).then(x => x.ok ? x.json() : null).catch(() => null);
  if (dia !== fechaSim) return;                    // cambió el día mientras cargaba
  const rotulo = `<span class="rotulo">${dia ? t("Simulación · {fecha}", { fecha: fechaCorta(dia) }) : t("Hoy en el distrito")}</span>`;
  if (!r || !r.hay_dato) {
    caja.innerHTML = `${rotulo}<p>${r ? esc(ds(r.mensaje) || "") : t("No se pudo consultar cómo está hoy el distrito. Revisa la conexión y vuelve a cargar la página.")}</p>`;
    return;
  }
  const faltan = r.datos_que_faltan.map(ds).join(", ");
  const estado = r.hay_detonante ? [t("Sube la alerta en el distrito"), "var(--aviso)"]
    : faltan ? [t("Faltan datos para saber si sube la alerta"), "var(--medio)"] : [t("Nada sube la alerta"), "var(--n0)"];
  const porQue = r.hay_detonante ? `<ul>${r.razones.map(x => `<li>${esc(mayuscula(ds(conFechas(x))))}</li>`).join("")}</ul>`
    : faltan ? `<p>${t("Falta: {datos}. Sin esos datos, «normal» no es seguro.", { datos: esc(faltan) })}</p>`
    : `<p>${t("No hay aviso de quebradas del SENAMHI que cuente y la lluvia pronosticada no llega al umbral (hasta {mm} mm en 48 h; el umbral es {umbral}).",
              { mm: mm(r.lluvia.mm_distrito_maximo), umbral: mm(r.lluvia.umbral_mm) })}</p>`;
  // Del nivel más alto al más bajo: una barra repartida por número de sectores y la cuenta de cada nivel
  const niveles = [...NIVELES_DE_ALERTA].reverse().map(nivel => ({ nivel, ...r.por_nivel_de_alerta[nivel] }));
  const cuenta = n => n.sectores === 1 ? t("1 sector · {personas} pers.", { personas: VIGIA.entero(n.personas) })
                                       : t("{n} sectores · {personas} pers.", { n: n.sectores, personas: VIGIA.entero(n.personas) });
  const pasado = !dia || !r.hubo_huaicos_en_el_distrito ? ""
    : `<p>${r.hay_detonante ? t("Ese día hubo huaicos en el distrito.") : t("Ese día hubo huaicos en el distrito: VIGÍA no lo habría anticipado.")}</p>`;
  const terreno = r.por_riesgo_del_terreno;
  caja.innerHTML = `${rotulo}
    <p class="estado" style="--c:${estado[1]}">${estado[0]}</p>
    ${porQue}${pasado}
    <div class="reparto" aria-hidden="true">${niveles.filter(n => n.sectores).map(n => `<i style="--n:${n.sectores}; --c:${colorNivel(n.nivel)}"></i>`).join("")}</div>
    <ul class="niveles">${niveles.map(n => `<li style="--c:${colorNivel(n.nivel)}"${n.sectores ? "" : ' class="cero"'}>
      <span>${esc(mayuscula(ds(n.nivel)))}</span><span class="dato">${n.sectores ? cuenta(n) : "—"}</span></li>`).join("")}</ul>
    <p class="nota">${esc(ds(r.nota))} ${t("Por el terreno hay {alto} sectores de riesgo alto, {medio} de riesgo medio y {bajo} de riesgo bajo.",
        { alto: terreno.alto.sectores, medio: terreno.medio.sectores, bajo: terreno.bajo.sectores })}</p>
    <div class="fila-botones">
      <button type="button" class="boton secundario" data-ir="panel-sectores">${t("Ver los sectores")}</button>
      <button type="button" class="enlace" data-ir="panel-avisos">${t("Reportes de vecinos en 48 h: {reportes} · avisos enviados: {avisos}", { reportes: r.reportes_48_h, avisos: r.avisos_48_h })}</button>
    </div>`;
  caja.querySelectorAll("[data-ir]").forEach(b => b.onclick = () => abrirPanel(b.dataset.ir));
}

// ----- Hoy · cuánto acierta el modelo (los números salen de data/modelo_metricas.json, no se escriben a mano) -----
async function pintarModelo() {
  const caja = document.getElementById("hoy-modelo");
  const m = await fetch("/api/modelo/resumen").then(x => x.ok ? x.json() : null).catch(() => null);
  if (!m) { caja.hidden = true; return; }
  const g = m.donde_vive_gente;
  const cifra = (valor, texto) => `<div class="cifra"><b>${valor}</b><span>${texto}</span></div>`;
  const de100 = v => `${Math.round(v)}<small> ${t("de 100")}</small>`;
  caja.innerHTML = `<span class="rotulo">${t("El modelo de riesgo")}</span>
    <h3>${t("¿Cuánto acierta el modelo?")}</h3>
    <p>${t("Lo pusimos a prueba con lugares que no vio al aprender, separados por bloques de {km} km.", { km: m.bloque_km })}</p>
    <div class="cifras">
      ${cifra(de100(g.pct_huaicos_ingemmet_marcados), t("lugares con huaico registrado por el INGEMMET salen con índice de 50 o más"))}
      ${cifra(de100(g.pct_inundaciones_ingemmet_marcadas), t("lugares con inundación registrada por el INGEMMET salen con índice de 50 o más"))}
      ${cifra(de100(g.pct_lugares_sin_peligro_mapeado_marcados), t("lugares poblados sin peligro mapeado también salen con 50 o más"))}
      ${cifra(mm(m.en_el_mapa.auc.toFixed(2)), t("de AUC (0,5 es al azar y 1 es perfecto). Donde vive gente, que es lo difícil: {auc}", { auc: mm(g.auc.toFixed(2)) }))}
    </div>
    <p>${t("Dice dónde el terreno es más propenso, no cuándo va a ocurrir un huaico. El índice no es una probabilidad.")}</p>
    <a href="/como-funciona">${t("Cómo se hizo, con qué datos y cuáles son sus límites")}</a>`;
}

// ----- Hoy · Telegram: dónde está el bot y qué se puede hacer ahí -----
async function pintarTelegram() {
  await pedirTelegram;
  if (!telegram.telegram_enlace) return;
  const caja = document.getElementById("hoy-telegram");
  caja.hidden = false;
  caja.innerHTML = `<span class="rotulo">Telegram</span>
    <h3>${t("Recibe los avisos en tu Telegram")}</h3>
    <div class="telegram">
      <img class="qr" src="/api/telegram/qr.svg" width="108" height="108" loading="lazy" alt="${t("Código QR que abre el bot de VIGÍA en Telegram")}">
      <div><p>${t("Escanea el código con la cámara del celular o abre el bot:")} <a href="${esc(telegram.telegram_enlace)}" target="_blank" rel="noopener">@${esc(telegram.telegram_bot)}</a></p>
        <p class="nota">${t("Es gratis. De ti solo se guarda el número del chat: ni tu nombre ni tu teléfono.")}</p></div>
    </div>
    <p>${t("Lo que puedes hacer ahí:")}</p>
    <ul>
      <li>${t("Suscribirte a tu sector: te llega un mensaje si sube su nivel de alerta.")}</li>
      <li>${t("Enviar una foto y tu ubicación si ves un huaico o una inundación: VIGÍA avisa a los suscriptores que están aguas abajo.")}</li>
      <li>${t("Preguntar por tu barrio, igual que en el asistente de esta página.")}</li>
    </ul>
    <a class="boton" href="${esc(telegram.telegram_enlace)}" target="_blank" rel="noopener">${ICONO_TELEGRAM}${t("Abrir en Telegram")}</a>`;
}

// ----- Ficha del sector -----
let fichaId = null;                      // el sector que muestra la ficha (aunque el panel esté en otra pestaña)

// El enlace de la página con ?sector=Nombre (o sin él). No lleva el idioma: quien lo abra lo verá en el suyo.
function enlaceDe(nombre) {
  const enlace = new URL(location.origin + location.pathname);
  if (nombre) enlace.searchParams.set("sector", nombre);
  return enlace.href;
}

function marcarFijado() {
  const boton = document.getElementById("ficha-fijar"), mio = miSector(), fijado = !!(mio && mio.id === fichaId);
  const texto = fijado ? t("Dejar de recordar este sector") : t("Recordar como mi sector");
  boton.setAttribute("aria-pressed", fijado);
  boton.setAttribute("aria-label", texto);
  boton.title = texto;
  boton.firstElementChild.style.fill = fijado ? "currentColor" : "";
}

async function abrirFicha(id, { volar = true, nota = "" } = {}) {
  const f = sectorDe(id);
  if (!f) return;
  const dia = fechaSim, cuerpo = document.getElementById("ficha-cuerpo");
  fichaId = id;
  VIGIA.callar();
  abrirPanel("panel-ficha");             // primero el panel: el encuadre del mapa cuenta con lo que tapa
  seleccionar(id, volar);
  if (volar) document.querySelectorAll(".maplibregl-popup").forEach(g => g.remove());
  document.getElementById("ficha-nombre").textContent = f.properties.nombre;
  marcarFijado();
  history.replaceState(null, "", enlaceDe(f.properties.nombre));
  cuerpo.innerHTML = `<div class="hueso"></div><div class="hueso"></div><div class="hueso"></div>`;
  cuerpo.scrollTop = 0;
  const [a, lugares] = await Promise.all([pedirAlerta(id),
    fetch(`/api/punto_seguro?ubicacion=${encodeURIComponent(id)}`).then(r => r.json()).catch(() => null)]);
  if (fichaId !== id || dia !== fechaSim) return;          // se abrió otra ficha o cambió el día mientras cargaba
  if (!a || !a.encontrado) {
    cuerpo.innerHTML = `<p>${a ? esc(ds(a.mensaje) || "") : t("No se pudo consultar este sector. Revisa la conexión y vuelve a intentarlo.")}</p>`;
    return;
  }
  pintarFicha(f, a, lugares, nota);
}
function cerrarFicha() {
  fichaId = null;
  VIGIA.callar();
  history.replaceState(null, "", enlaceDe(""));
}

// Lo que se lee en voz alta: lo principal de la ficha, en el idioma de la página
function textoDeFicha(p, a) {
  const cuando = fechaSim ? t("Alerta el {fecha}:", { fecha: fechaCorta(fechaSim) }) : t("Alerta hoy:");
  const partes = [`${p.nombre}.`, `${cuando} ${ds(a.nivel_alerta)}.`,
    a.razones.length ? a.razones.map(x => mayuscula(ds(conFechas(x)))).join(". ") + "." : t("Ni el aviso del SENAMHI ni la lluvia pronosticada suben la alerta."),
    `${nivelDeRiesgo(p)}, ${t("índice {n} de 100", { n: Math.round(p.riesgo * 100) })}.`,
    (p.factores || []).map(x => mayuscula(ds(x))).join(". "), ds(a.nota)];
  // Las recomendaciones oficiales están en español: solo se leen con la página en español
  if (VIGIA.idioma === "es" && a.que_hacer.hay_dato)
    partes.push(...a.que_hacer.recomendaciones.slice(0, 1).map(r => `${r.momento}: ${r.pasos.join(" ")}`));
  return partes.filter(Boolean).join(" ");
}

function bloqueLugares(lugares) {
  if (!lugares || !lugares.hay_dato) return "";
  const aptos = lugares.puntos || [], otros = lugares.menos_expuestos || [];
  const fila = (x, apto) => `<li style="--c:${apto ? PALETA.apto : PALETA.menosExpuesto}">
    <span>${esc(ds(x.nombre))}<small>${esc(ds(x.tipo))} · ${t("índice de riesgo alrededor: {n}/100", { n: x.indice_riesgo_alrededor })}</small></span>
    <span class="dato">${distancia(x.distancia_m)}</span></li>`;
  return `<section class="bloque">
    <span class="rotulo">${t("Espacios abiertos cercanos")}</span>
    ${aptos.length ? `<p>${t("Con riesgo bajo alrededor, según el modelo:")}</p><ul class="lugares">${aptos.map(x => fila(x, true)).join("")}</ul>`
                   : `<p>${esc(ds(lugares.mensaje) || "")}</p>`}
    ${otros.length ? `<p>${t("Los menos expuestos de la zona. No cumplen el criterio de riesgo bajo:")}</p><ul class="lugares">${otros.map(x => fila(x, false)).join("")}</ul>` : ""}
    ${aptos.length || otros.length ? `<p><button type="button" class="boton secundario" id="ficha-lugares">${t("Verlos en el mapa")}</button></p>` : ""}
    <p class="nota">${esc(ds(lugares.advertencia) || "")}</p>
  </section>`;
}

function pintarFicha(f, a, lugares, nota) {
  const p = f.properties, cuerpo = document.getElementById("ficha-cuerpo");
  const nivel = a.nivel_alerta, paso = NIVELES_DE_ALERTA.indexOf(nivel), indice = Math.round(p.riesgo * 100);
  const faltan = a.datos_que_faltan.map(ds).join(", "), lluvia = a.lluvia, q = a.que_hacer;
  const cerca = reportes.filter(r => r.sector === p.nombre);
  const pasado = !fechaSim || !a.hubo_huaicos_en_el_distrito ? ""
    : `<p>${a.hay_detonante ? t("Ese día hubo huaicos en el distrito.") : t("Ese día hubo huaicos en el distrito: VIGÍA no lo habría anticipado.")}</p>`;
  const enlace = enlaceDe(p.nombre);

  cuerpo.innerHTML = `${nota ? `<p class="nota">${esc(nota)}</p>` : ""}
  <section class="bloque" style="--c:${colorNivel(nivel)}">
    <span class="rotulo">${fechaSim ? t("Alerta el {fecha} · simulación", { fecha: fechaCorta(fechaSim) }) : t("Alerta hoy")}</span>
    <div class="nivel-nombre">${esc(ds(nivel))}</div>
    <div class="peldanos" aria-hidden="true">${NIVELES_DE_ALERTA.map((n, i) => `<i${i <= paso ? ' class="on"' : ""}></i>`).join("")}</div>
    <div class="peldanos-nombres" aria-hidden="true">${NIVELES_DE_ALERTA.map((n, i) => `<span${i === paso ? ' class="on"' : ""}>${esc(ds(n))}</span>`).join("")}</div>
    ${a.razones.length ? `<p>${t("Por qué:")}</p><ul>${a.razones.map(x => `<li>${esc(mayuscula(ds(conFechas(x))))}</li>`).join("")}</ul>`
      : `<p>${faltan ? t("Falta: {datos}. Sin esos datos, «normal» no es seguro.", { datos: esc(faltan) })
                     : t("Ni el aviso del SENAMHI ni la lluvia pronosticada suben la alerta.") + " " + t("«Normal» no significa sin riesgo: queda el riesgo del terreno.")}</p>`}
    ${pasado}
    <p class="nota">${esc(ds(a.nota))}</p>
  </section>
  <section class="bloque" style="--c:${colorRiesgo(p.riesgo)}">
    <span class="rotulo">${t("Riesgo del terreno")}</span>
    <div class="indice"><b>${indice}<small>/100</small></b><span>${esc(nivelDeRiesgo(p))}</span></div>
    <span class="rampa" aria-hidden="true"><i class="marca" style="--v:${indice}%"></i></span>
    ${(p.factores || []).length ? `<ul>${p.factores.map(x => `<li>${esc(mayuscula(ds(x)))}</li>`).join("")}</ul>` : ""}
    <p class="nota">${t("El índice compara los sectores del distrito entre sí. No es la probabilidad de que ocurra un huaico.")}
      <a href="/como-funciona">${t("Cómo se calcula")}</a></p>
  </section>
  <section class="bloque">
    <div class="pares">
      <div class="par"${lluvia.hay_dato && lluvia.supera_umbral ? ' data-estado="on"' : ""}><small>${t("Lluvia en 48 h, en este sector")}</small>
        <b class="dato">${lluvia.hay_dato ? mm(lluvia.mm_sector ?? lluvia.mm_distrito_maximo) + " mm" : t("Sin dato")}</b>
        <small>${!lluvia.hay_dato ? "" : lluvia.desactualizado ? t("pronóstico sin actualizar")
          : t("máximo del distrito: {mm} · umbral: {umbral}", { mm: mm(lluvia.mm_distrito_maximo), umbral: mm(lluvia.umbral_mm) })}</small></div>
      <div class="par"><small>${t("Viven aquí")}</small>
        <b class="dato">${p.poblacion ? VIGIA.entero(p.poblacion) : "—"}</b>
        <small>${(p.colegios === 1 ? t("1 colegio") : t("{n} colegios", { n: p.colegios }))} · ${t("{n} salud", { n: p.salud })}</small></div>
    </div>
  </section>
  ${q.hay_dato ? `<section class="bloque">
    <span class="rotulo">${t("Qué hacer · texto oficial")}</span>
    ${VIGIA.idioma === "es" ? "" : `<p class="nota">${t("Es el texto oficial de gob.pe, tal como se publicó (en español).")}</p>`}
    ${q.recomendaciones.map((r, i) => `<details lang="es"${i ? "" : " open"}><summary>${esc(r.momento)}</summary>
      <ul>${r.pasos.map(x => `<li>${esc(x)}</li>`).join("")}</ul></details>`).join("")}
    <p class="nota">${t("Fuente:")} <a href="${esc(q.url)}" target="_blank" rel="noopener" lang="es">${esc(q.fuente)}</a> · ${esc(ds(q.hora_dato))}.
      ${t("Texto copiado de la fuente oficial, sin consejos propios.")}</p>
  </section>` : ""}
  ${bloqueLugares(lugares)}
  <section class="bloque">
    <span class="rotulo">${t("Reportes de vecinos en 48 h · no verificados")}</span>
    ${cerca.length ? `<ul>${cerca.map(r => `<li><span class="dato">${fechaHora(r.hora)}</span> · ${t("{tipo}, gravedad {gravedad}", { tipo: esc(mayuscula(ds(r.tipo))), gravedad: esc(ds(r.gravedad)) })}. ${resultadoReporte(r)}</li>`).join("")}</ul>`
                   : `<p>${t("No hay reportes en este sector.")}</p>`}
  </section>
  <section class="bloque acciones">
    <button type="button" class="boton" id="ficha-preguntar">${ICONO_CHAT}${t("Preguntar al asistente por este sector")}</button>
    <button type="button" class="boton secundario" id="ficha-avisos" aria-expanded="false" aria-controls="ficha-telegram" hidden>${ICONO_TELEGRAM}${t("Recibir avisos de este sector en Telegram")}</button>
    <div id="ficha-telegram" hidden></div>
    <button type="button" class="boton secundario" id="ficha-reportar">${ICONO_CAMARA}${t("Reportar con una foto lo que está pasando")}</button>
    <a class="boton secundario" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(t("Riesgo de huaico e inundación en {sector}, según VIGÍA:", { sector: p.nombre }) + " " + enlace)}">${ICONO_ENVIAR}${t("Enviar este sector por WhatsApp")}</a>
  </section>`;

  if (VIGIA.hayVoz) cuerpo.prepend(botonOir(() => textoDeFicha(p, a)));
  cuerpo.querySelector("#ficha-preguntar").onclick = () => {
    abrirChat(true);
    const campo = document.getElementById("pregunta");
    campo.value = t("Vivo en {sector}. ¿Qué debo hacer hoy?", { sector: p.nombre });
    campo.focus();
  };
  cuerpo.querySelector("#ficha-reportar").onclick = () => document.getElementById("reportar-boton").click();
  const verLugares = cuerpo.querySelector("#ficha-lugares");
  if (verLugares) verLugares.onclick = () => {
    const puntos = [...(lugares.puntos || []).map(x => ({ ...x, apto: true })), ...(lugares.menos_expuestos || []).map(x => ({ ...x, apto: false }))];
    mapa.getSource("chat-puntos")?.setData({ type: "FeatureCollection", features: puntos.map(x => (
      { type: "Feature", properties: x, geometry: { type: "Point", coordinates: [x.lon, x.lat] } })) });
    if (esCelular()) abrirPanel(null);          // en celular la hoja taparía los puntos
    const caja = cajaDe(f.geometry);
    puntos.forEach(x => caja.extend([x.lon, x.lat]));
    mapa.fitBounds(caja, alVolar({ padding: margen(70), maxZoom: 15.5 }));
  };
  // Suscribirse a este sector: el enlace abre el bot con el sector ya elegido (bot/bot.py, /start s_<id>)
  pedirTelegram.then(() => {
    const boton = cuerpo.querySelector("#ficha-avisos"), caja = cuerpo.querySelector("#ficha-telegram");
    if (!boton || !telegram.telegram_enlace) return;
    const directo = `${telegram.telegram_enlace}?start=s_${encodeURIComponent(p.id)}`;
    boton.hidden = false;
    boton.onclick = () => {
      caja.hidden = !caja.hidden;
      boton.setAttribute("aria-expanded", !caja.hidden);
      if (caja.hidden || caja.innerHTML) return;
      caja.innerHTML = `<div class="telegram">
          <img class="qr" src="/api/telegram/qr.svg?sector=${encodeURIComponent(p.id)}" width="108" height="108" alt="${t("Código QR que abre el bot de VIGÍA en Telegram")}">
          <div><p>${t("Escanea el código con tu celular o abre el enlace. En Telegram toca «Iniciar» y quedas suscrito a {sector}.", { sector: esc(p.nombre) })}</p>
            <a class="boton" href="${esc(directo)}" target="_blank" rel="noopener">${t("Abrir en Telegram")}</a></div>
        </div>
        <p class="nota">${t("Te llega un mensaje si sube el nivel de alerta del sector o si un vecino reporta un huaico o una inundación aguas arriba. Para dejar de recibirlos, escribe /baja en el bot.")}</p>`;
    };
  });
}

document.getElementById("ficha-volver").onclick = () => { cerrarFicha(); abrirPanel("panel-sectores"); };
document.getElementById("ficha-fijar").onclick = () => {
  const mio = miSector(), fijado = mio && mio.id === fichaId;
  recordarSector(fijado ? null : sectorDe(fichaId));
  avisar(fijado ? t("Ya no se recuerda este sector.") : t("Listo: este es tu sector. Lo verás al entrar, en «Hoy»."));
};
document.getElementById("ficha-compartir").onclick = async () => {
  const f = sectorDe(fichaId);
  if (!f) return;
  const datos = { title: "VIGÍA · " + f.properties.nombre, url: enlaceDe(f.properties.nombre),
                  text: t("Riesgo de huaico e inundación en {sector}, según VIGÍA:", { sector: f.properties.nombre }) };
  if (navigator.share) { navigator.share(datos).catch(() => {}); return; }       // el menú de compartir del celular
  try { await navigator.clipboard.writeText(datos.url); avisar(t("Enlace copiado.")); }
  catch (e) { avisar(datos.url); }
};

// ----- Ajustes: idioma, colores, tamaño de letra, contraste y animaciones -----
const ajustes = document.getElementById("ajustes");
function marcarAjustes() {
  ajustes.querySelectorAll("[data-ajuste]").forEach(grupo => {
    const elegido = grupo.dataset.ajuste === "idioma" ? VIGIA.idioma : VIGIA.ajustes[grupo.dataset.ajuste];
    grupo.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b.dataset.valor === elegido));
  });
  const mio = miSector();
  document.getElementById("ajustes-sector").textContent = mio ? mio.nombre : t("Ninguno. Se elige con la estrella, en la ficha de un sector.");
  document.getElementById("ajustes-olvidar").hidden = !mio;
}
ajustes.querySelectorAll("[data-ajuste] button").forEach(boton => boton.onclick = () => {
  const clave = boton.closest("[data-ajuste]").dataset.ajuste;
  if (clave === "idioma") VIGIA.cambiarIdioma(boton.dataset.valor);      // recarga la página en el otro idioma
  else VIGIA.cambiar(clave, boton.dataset.valor);
  marcarAjustes();
});
ajustes.querySelectorAll("[data-cerrar]").forEach(boton => boton.onclick = () => ajustes.close());
ajustes.addEventListener("click", e => { if (e.target === ajustes) ajustes.close(); });       // clic fuera del cuadro
document.getElementById("ajustes-boton").onclick = () => { marcarAjustes(); ajustes.showModal(); };
document.getElementById("ajustes-olvidar").onclick = () => { recordarSector(null); marcarAjustes(); };
document.getElementById("ajustes-voz").hidden = !VIGIA.hayVoz;
document.querySelectorAll(".idiomas button").forEach(boton => {
  boton.setAttribute("aria-pressed", boton.dataset.idioma === VIGIA.idioma);
  boton.onclick = () => VIGIA.cambiarIdioma(boton.dataset.idioma);
});

// ----- Arranque -----
pintarResumen();
pintarModelo();
pintarTelegram();
pintarMiSector();
// Al elegir otro día (modo Repetición) o al llegar datos nuevos, "Hoy" y la ficha abierta se vuelven a pintar
document.addEventListener("vigia:dia", () => {
  pintarResumen();
  pintarMiSector();
  if (fichaId && ultimoPanel === "panel-ficha") abrirFicha(fichaId, { volar: false });
});
document.addEventListener("vigia:avisos", pintarResumen);   // llegó un reporte o un aviso nuevo: cambia la cuenta de "Hoy"
setInterval(() => { pintarResumen(); pintarMiSector(); }, 5 * 60 * 1000);
// Un enlace con ?sector=Pedregal Alto abre de frente la ficha de ese sector (hay que esperar a que carguen)
function abrirSectorDelEnlace() {
  const pedido = new URLSearchParams(location.search).get("sector");
  if (!pedido) return;
  const f = todos.find(f => f.properties.nombre === pedido || f.properties.id === pedido)
         || todos.find(f => sinTildes(f.properties.nombre) === sinTildes(pedido));
  if (f) abrirFicha(f.properties.id);
}
if (todos.length) abrirSectorDelEnlace(); else document.addEventListener("vigia:sectores", abrirSectorDelEnlace, { once: true });
