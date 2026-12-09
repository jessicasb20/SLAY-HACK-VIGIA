/* VIGÍA · reportar con foto desde la web (con sesión de Google).

   Hace en el navegador lo que en Telegram es "manda una foto y luego tu ubicación": la persona inicia sesión
   con Google, toma la foto, marca el lugar y todo va a POST /api/reportar (app/reportes_web.py). Las reglas son
   las mismas que en Telegram: si la IA ve un huaico o una inundación junto a un cauce, se avisa a los
   suscriptores aguas abajo.

   Se carga DESPUÉS del script de index.html y usa lo suyo (mapa, fechaSim, esCelular, abrirPanel, abrirChat,
   margen, esc, cargarAvisos, verReporte) y lo de comun.js (t, VIGIA).
   · Se engancha al botón #reportar-boton y deja window.abrirReporte(punto) para abrirlo desde otro sitio
     (punto = { lat, lon } es opcional: el diálogo sale con el lugar ya marcado).
   · El botón de Google (Google Identity Services) se le pide a Google SOLO al abrir el diálogo.
   · La sesión es el "ID token" que entrega Google: vive en sessionStorage hasta que vence (una hora) o se cierra
     la pestaña. El nombre que se muestra se lee del token aquí mismo; el servidor no lo guarda.
   · La foto se reduce aquí a 1600 px antes de enviarla: pesa menos y pierde los datos de la cámara (el GPS).
   · Colores: celeste para todo lo que se toca; los cálidos solo para datos (nivel del aviso, simulación,
     advertencias y teléfonos de emergencia). */
VIGIA.traducciones("en", {
  "Reportar con foto": "Report with a photo",
  "Cerrar": "Close",
  "Cancelar": "Cancel",
  "Reintentar": "Try again",
  "Cargando…": "Loading…",
  "SIMULACIÓN · {fecha}: ejercicio": "SIMULATION · {fecha}: drill",
  "No está pasando ahora. El aviso solo llega a quienes siguen esta misma simulación.":
    "This is not happening now. The notice only reaches people following this same simulation.",
  "<b>Si estás en peligro, no te quedes a tomar fotos.</b> Aléjate del cauce hacia una zona alta y llama:":
    "<b>If you are in danger, do not stay to take photos.</b> Move away from the channel to higher ground and call:",
  "Defensa Civil": "Civil Defence",
  "Bomberos": "Fire brigade",
  "Policía": "Police",
  "Si ves un huaico o una inundación, tu foto avisa a los vecinos suscritos aguas abajo de la misma quebrada.":
    "If you see a debris flow or a flood, your photo warns the subscribed neighbours downstream along the same ravine.",
  "Tu cuenta": "Your account",
  "La foto": "The photo",
  "El lugar": "The place",
  "(listo)": "(done)",
  "(falta)": "(to do)",
  "Solo sirve para limitar cuántos reportes envía cada persona. VIGÍA no guarda tu nombre ni tu correo.":
    "It is only used to limit how many reports each person sends. VIGÍA does not store your name or your email.",
  "Tiene que ser tuya y de este momento: no una noticia ni una foto reenviada. No se guarda: la IA la revisa y se descarta.":
    "It must be yours and from right now: not a news image or a forwarded photo. It is not stored: the AI checks it and it is discarded.",
  "En el mapa público el punto se muestra aproximado (unos 100 m).":
    "On the public map the point is shown approximately (about 100 m).",
  "Tu reporte queda en el mapa como «no verificado». VIGÍA nunca ordena evacuar ni reemplaza las alertas oficiales.":
    "Your report stays on the map as “unverified”. VIGÍA never orders an evacuation and does not replace official alerts.",
  "Enviar reporte": "Send report",
  "Sesión iniciada como <b>{nombre}</b>": "Signed in as <b>{nombre}</b>",
  "Sesión iniciada con Google": "Signed in with Google",
  "Cerrar sesión": "Sign out",
  "Sesión iniciada.": "Signed in.",
  "Sesión cerrada.": "Signed out.",
  "Cargando el botón de Google…": "Loading the Google button…",
  "No se pudo cargar el inicio de sesión de Google. Revisa tu conexión o desactiva el bloqueador de anuncios en esta página.":
    "Google sign-in could not be loaded. Check your connection or turn off the ad blocker on this page.",
  "Tomar foto": "Take a photo",
  "Tomar otra": "Take another",
  "Elegir de la galería": "Choose from gallery",
  "Elegir una foto": "Choose a photo",
  "Elegir otra foto": "Choose another photo",
  "Vista previa de tu foto": "Preview of your photo",
  "Preparando la foto…": "Preparing the photo…",
  "Foto lista.": "Photo ready.",
  "No se pudo leer esa foto. Prueba con otra (JPG o PNG).": "That photo could not be read. Try another one (JPG or PNG).",
  "Usar mi ubicación": "Use my location",
  "Buscando tu ubicación…": "Finding your location…",
  "Marcar en el mapa": "Mark on the map",
  "Ajustar en el mapa": "Adjust on the map",
  "tu ubicación (precisión ± {m} m)": "your location (accuracy ± {m} m)",
  "marcado en el mapa": "marked on the map",
  "Lugar marcado.": "Place marked.",
  "La ubicación es poco precisa. Mejor ajústala en el mapa.": "The location is not very accurate. Better adjust it on the map.",
  "Este navegador no puede dar tu ubicación en esta página. Marca el lugar en el mapa.":
    "This browser cannot give your location on this page. Mark the place on the map.",
  "No diste permiso para usar tu ubicación. Actívalo en el navegador o marca el lugar en el mapa.":
    "You did not allow the use of your location. Turn it on in the browser or mark the place on the map.",
  "No se pudo saber dónde estás. Marca el lugar en el mapa.": "Your position could not be found. Mark the place on the map.",
  "La ubicación tardó demasiado. Inténtalo otra vez o marca el lugar en el mapa.":
    "The location took too long. Try again or mark the place on the map.",
  "Marcar el lugar del reporte": "Mark the place of the report",
  "Toca el mapa donde ocurre": "Tap the map where it is happening",
  "Arrastra el marcador para afinar": "Drag the marker to adjust",
  "Usar el centro del mapa": "Use the centre of the map",
  "Confirmar lugar": "Confirm place",
  "Marcador del lugar. Muévelo con las flechas del teclado.": "Place marker. Move it with the arrow keys.",
  "Falta iniciar sesión con Google.": "You still need to sign in with Google.",
  "Falta la foto.": "The photo is missing.",
  "Falta marcar el lugar.": "The place is missing.",
  "Tu sesión de Google venció. Inicia sesión otra vez y vuelve a enviar.":
    "Your Google session expired. Sign in again and resend.",
  "La IA está revisando la foto…": "The AI is checking the photo…",
  "Puede tardar unos 10 segundos. No cierres esta ventana.": "It can take about 10 seconds. Do not close this window.",
  "No hay conexión con VIGÍA: tu reporte no se envió. Revisa tu internet y vuelve a intentar.":
    "No connection to VIGÍA: your report was not sent. Check your internet and try again.",
  "La foto pesa demasiado. Toma otra o elige una más liviana.": "The photo is too large. Take another one or choose a smaller one.",
  "Ese archivo no es una foto que se pueda leer. Usa una en JPG, PNG o WebP.":
    "That file is not a photo that can be read. Use a JPG, PNG or WebP.",
  "Ya enviaste varios reportes hace poco. Espera un rato para enviar otro.":
    "You have sent several reports recently. Wait a while before sending another one.",
  "El reporte desde la web no está disponible en este momento. Inténtalo otra vez en un minuto.":
    "Reporting from the web is not available right now. Try again in a minute.",
  "El lugar o la fecha no son válidos. Vuelve a marcar el lugar.": "The place or the date is not valid. Mark the place again.",
  "No se pudo enviar el reporte. Inténtalo otra vez.": "The report could not be sent. Try again.",
  "Si hay peligro, llama:": "If there is danger, call:",
  "No se pudo conectar con VIGÍA. Revisa tu internet.": "Could not connect to VIGÍA. Check your internet.",
  "En esta instalación no está activado el inicio de sesión con Google, así que todavía no se puede reportar desde la web.":
    "Google sign-in is not turned on in this installation, so reporting from the web is not available yet.",
  "Puedes reportar por Telegram: envíale al bot una foto tomada por ti y después tu ubicación.":
    "You can report through Telegram: send the bot a photo you took yourself and then your location.",
  "Abrir Telegram": "Open Telegram",
  "Resultado": "Result",
  "No se pudo revisar la foto": "The photo could not be checked",
  "La IA no respondió en este momento, así que no se avisó a nadie. Inténtalo otra vez en unos minutos.":
    "The AI did not answer right now, so nobody was notified. Try again in a few minutes.",
  "Fuera de Lurigancho-Chosica": "Outside Lurigancho-Chosica",
  "Ese punto está fuera del distrito y VIGÍA solo cubre Lurigancho-Chosica. No se avisó a nadie.":
    "That point is outside the district and VIGÍA only covers Lurigancho-Chosica. Nobody was notified.",
  "No se pudo usar esa imagen": "That image could not be used",
  "Parece una captura de pantalla o la foto de un noticiero. Para reportar, toma tú la foto en el lugar. No se avisó a nadie.":
    "It looks like a screenshot or a photo of a news broadcast. To report, take the photo yourself on the spot. Nobody was notified.",
  "No se aceptó el reporte. No se avisó a nadie.": "The report was not accepted. Nobody was notified.",
  "Sin aviso a vecinos": "No notice to neighbours",      // "Sin aviso", a secas, es la lectura del SENAMHI en la barra
  "Aviso de vecino": "Neighbour notice",
  "Alerta comunitaria": "Community alert",
  "En la foto no se ve un huaico ni una inundación, así que no se avisó a nadie.":
    "The photo does not show a debris flow or a flood, so nobody was notified.",
  "No se avisó a otros vecinos.": "Other neighbours were not notified.",
  "No se repitió el aviso a los vecinos.": "The notice to the neighbours was not repeated.",
  "Todavía no hay suscriptores aguas abajo de ese punto, así que no se avisó a nadie.":
    "There are no subscribers downstream of that point yet, so nobody was notified.",
  "Se avisó a 1 suscriptor aguas abajo, en {sectores}.": "1 subscriber downstream was notified, in {sectores}.",
  "Se avisó a {n} suscriptores aguas abajo, en {sectores}.": "{n} subscribers downstream were notified, in {sectores}.",
  "El aviso era para {m} suscriptores aguas abajo ({sectores}), pero por Telegram solo se pudo entregar a {n}.":
    "The notice was for {m} subscribers downstream ({sectores}), but Telegram could only deliver it to {n}.",
  "Lo que vio la IA": "What the AI saw",
  "Dónde": "Where",
  "Por qué": "Why",
  "Huaico": "Debris flow",
  "Inundación": "Flood",
  "Ni huaico ni inundación": "No debris flow or flood",
  "gravedad baja": "low severity",
  "gravedad media": "medium severity",
  "gravedad alta": "high severity",
  "Tu reporte quedó en el mapa como «no verificado»: ninguna autoridad lo ha confirmado.":
    "Your report is on the map as “unverified”: no authority has confirmed it.",
  "Si estás cerca del cauce, aléjate hacia una zona alta.": "If you are near the channel, move to higher ground.",
  "Ver en el mapa": "See on the map",
  "Enviar otro": "Send another",
});

(() => {
  const CLAVE_SESION = "vigia_sesion_google";
  const LADO_MAXIMO_PX = 1600, CALIDAD_JPG = 0.85;
  const SEGUNDOS_DE_ESPERA = 75;       // el servidor puede tardar: Gemini reintenta y cambia de modelo antes de rendirse
  const PRECISION_POBRE_M = 300;       // el servidor solo asigna un reporte a un cauce si está a menos de 300 m
  const GOOGLE = "https://accounts.google.com/gsi/client";
  const TELEFONOS = [["115", "Defensa Civil"], ["116", "Bomberos"], ["105", "Policía"]];

  const icono = trazo => `<svg viewBox="0 0 24 24" aria-hidden="true">${trazo}</svg>`;
  const EQUIS = `<path d="M6 6l12 12M18 6 6 18"/>`;
  const VISTO = `<path d="m5.5 12.5 4.2 4.2L18.5 8"/>`;
  const CAMARA = `<path d="M4 8h3l1.5-2h7L17 8h3v11H4z"/><circle cx="12" cy="13.2" r="3.4"/>`;
  const IMAGEN = `<rect x="4" y="5" width="16" height="14" rx="2"/><path d="m4 16 4.5-4.5 4 4 2.5-2.5 5 5"/><circle cx="15" cy="9.5" r="1.3"/>`;
  const MIRA = `<circle cx="12" cy="12" r="3.2"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3"/>`;
  const PIN = `<path d="M12 21s-6.5-6.1-6.5-11a6.5 6.5 0 0 1 13 0c0 4.9-6.5 11-6.5 11z"/><circle cx="12" cy="10" r="2.3"/>`;
  const AVION = `<path d="M20.5 4.5 3.5 11l5.5 2 2 5.5 3-4 4.5 3z"/>`;

  const ESTILOS = `
  #reportar .dialogo-cuerpo > div { display:flex; flex-direction:column; gap:14px; }
  #reportar .dialogo-cuerpo p, #reportar .aviso-caja, #reportar h3 { margin:0; }
  #reportar h2:focus, #reportar h3:focus { outline:none; }
  #reportar .rep-intro { color:var(--suave); }
  .rep-sr { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
  /* Simulación: el mismo amarillo rayado del cartel del mapa */
  #reportar .rep-sim { padding:8px 12px 11px; border-radius:9px; color:var(--sobre-simulacion); font-size:12.5px; line-height:1.4;
    background:repeating-linear-gradient(-45deg, var(--sobre-simulacion) 0 6px, transparent 6px 12px) bottom / 100% 3px no-repeat, var(--simulacion); }
  #reportar .rep-sim b { display:block; font-size:13px; }
  /* Teléfonos de emergencia, como en la barra de arriba */
  #reportar .rep-tel { display:flex; gap:6px; margin-top:8px; }
  #reportar .rep-tel a { flex:1; display:flex; flex-direction:column; align-items:center; justify-content:center; min-height:44px; padding:4px 6px;
    border-radius:9px; background:rgba(229,72,77,.13); box-shadow:inset 0 0 0 1px rgba(229,72,77,.45); color:var(--suave);
    font-size:11.5px; font-stretch:88%; line-height:1.25; text-decoration:none; transition:background .15s, color .15s; }
  #reportar .rep-tel a b { font-family:var(--mono); font-stretch:80%; font-size:14px; font-weight:700; color:var(--emergencia-texto); }
  #reportar .rep-tel a:hover { background:var(--emergencia-fuerte); color:#fff; }
  #reportar .rep-tel a:hover b { color:#fff; }
  /* Los tres pasos: el número se llena de celeste cuando el paso está listo */
  #reportar .rep-paso { display:grid; grid-template-columns:26px minmax(0, 1fr); gap:8px 12px; padding-top:14px; border-top:1px solid var(--linea); }
  #reportar .rep-paso > * { grid-column:2; }
  #reportar .rep-num { grid-column:1; grid-row:1 / span 4; display:grid; place-items:center; width:26px; height:26px; border-radius:50%;
    box-shadow:inset 0 0 0 1.5px var(--linea-2); color:var(--suave); font-family:var(--mono); font-stretch:80%; font-size:12px; font-weight:600;
    transition:background .2s, color .2s; }
  #reportar .rep-num svg { width:15px; height:15px; stroke-width:2.4; }
  #reportar .rep-paso[data-listo="si"] .rep-num { background:var(--agua); box-shadow:none; color:var(--sobre-agua); }
  #reportar .rep-paso h3 { font-size:14.5px; font-weight:700; line-height:26px; }
  #reportar .rep-caja { display:flex; flex-direction:column; align-items:flex-start; gap:8px; }
  #reportar .rep-caja > .aviso-caja, #reportar .rep-caja > .rep-botones, #reportar .rep-caja > .rep-vista { align-self:stretch; }
  #reportar .rep-botones { display:flex; flex-wrap:wrap; gap:8px; }
  #reportar .rep-botones .boton { flex:1 1 180px; padding:8px 12px; white-space:normal; line-height:1.25; }   /* en celular, uno por fila */
  #reportar .boton[aria-disabled="true"] { opacity:.6; cursor:progress; }
  #reportar .rep-hecho .dato { font-size:12.5px; }
  #reportar .rep-vista { display:block; width:100%; max-height:190px; object-fit:cover; border-radius:10px; background:var(--tinta-2); box-shadow:var(--aro); }
  /* El marco del botón de Google es de página clara: sin esto sale con un rectángulo blanco sobre la página oscura */
  #reportar .rep-google { min-height:44px; color-scheme:light; }
  #reportar .rep-google:empty { display:none; }
  /* Mientras la IA revisa la foto: una línea celeste la recorre de arriba abajo */
  #reportar .rep-espera { align-items:center; padding:10px 0 16px; text-align:center; }
  #reportar .rep-espera strong { font-size:15.5px; }
  #reportar .rep-espera p { color:var(--suave); }
  #reportar .rep-revisando { position:relative; width:min(240px, 100%); overflow:hidden; border-radius:12px; box-shadow:var(--aro); }
  #reportar .rep-revisando img { display:block; width:100%; max-height:200px; object-fit:cover; opacity:.75; }
  #reportar .rep-revisando::after { content:""; position:absolute; inset:0 0 auto; height:36%; opacity:0;
    background:linear-gradient(to bottom, transparent, var(--agua-fondo) 70%, var(--agua)); animation:rep-barrer 2.2s ease-in-out infinite; }
  @keyframes rep-barrer { 0% { transform:translateY(-100%); opacity:1; } 85% { transform:translateY(280%); opacity:1; } 100% { transform:translateY(280%); opacity:0; } }
  /* Resultado: el nivel va escrito y con su color de dato */
  #reportar .rep-nivel { display:flex; flex-direction:column; gap:4px; }
  #reportar .rep-nivel h3 { font-size:21px; font-weight:700; line-height:1.2; color:var(--c, var(--texto)); }
  #reportar .rep-nivel p { margin-top:4px; font-size:14px; }
  #reportar .rep-datos { display:grid; grid-template-columns:auto minmax(0, 1fr); gap:9px 14px; margin:0; padding-top:14px; border-top:1px solid var(--linea); }
  #reportar .rep-datos dt { padding-top:2px; white-space:nowrap; }
  #reportar .rep-datos dd { margin:0; }
  #reportar .rep-datos q { display:block; color:var(--suave); }
  /* Al marcar el lugar en el mapa: barra flotante y marcador */
  #rep-elegir { position:absolute; z-index:var(--z-chat); top:12px; left:calc(var(--izq) / var(--escala, 1) + 12px); right:60px; margin:0 auto;
    width:fit-content; max-width:580px; display:flex; flex-wrap:wrap; align-items:center; gap:8px 16px; padding:10px 10px 10px 16px; border-radius:14px;
    background:var(--tinta-1); box-shadow:var(--aro), var(--sombra); zoom:var(--escala, 1); animation:entrar .25s var(--salida); }
  #rep-elegir:focus { outline:none; }
  #rep-elegir .rep-donde { flex:1 1 auto; min-width:0; }
  #rep-elegir .rep-donde b { display:block; font-size:14.5px; }
  #rep-elegir .rep-donde span { font-size:12.5px; color:var(--suave); }
  #rep-elegir .rep-acciones { display:flex; flex-wrap:wrap; align-items:center; gap:8px; margin-left:auto; }
  #rep-elegir button.enlace { min-height:40px; font-size:13px; }
  .rep-eligiendo .maplibregl-canvas { cursor:crosshair !important; }
  .rep-marcador { width:34px; height:44px; cursor:grab; filter:drop-shadow(0 5px 5px rgba(1,6,10,.55)); }
  .rep-marcador:active { cursor:grabbing; }
  .rep-marcador:focus-visible { outline:2px solid var(--agua); outline-offset:3px; border-radius:8px; }
  .rep-marcador svg { display:block; width:100%; height:100%; }
  @media (max-width:760px) {
    #reportar .boton, #rep-elegir .boton { min-height:46px; }
    #reportar .dialogo-cerrar { width:44px; height:44px; }
    #reportar button.enlace, #rep-elegir button.enlace { min-height:44px; }
    #reportar .dialogo-pie .boton { flex:1; }
    #rep-elegir { top:8px; left:8px; right:44px; width:auto; max-width:none; padding:10px 10px 10px 14px; }   /* a la derecha queda el botón "i" de los créditos */
    #rep-elegir .rep-acciones { width:100%; }
    #rep-elegir .rep-acciones .boton { flex:1; }
  }`;

  const $ = id => document.getElementById(id);
  const boton = $("reportar-boton");
  let dialogo = null, barra = null;      // se crean la primera vez que se abre
  const e = {
    config: undefined,                   // lo que dice /api/config (null = no se pudo preguntar)
    tokenEnMemoria: null,                // la sesión, si el navegador no deja usar sessionStorage
    google: null, googleIniciado: false, // el script de Google: se pide una sola vez
    foto: null, vista: "",               // la foto ya reducida (Blob) y su dirección para mostrarla
    punto: null,                         // { lat, lon, origen: "gps" | "mapa", precision }
    ocupado: false,                      // se está enviando
    enviado: null, resultado: null,      // el punto que se envió y lo que respondió el servidor
    buscando: false,                     // se le está pidiendo la ubicación al navegador
    eligiendo: false, antes: null, marcador: null, bajo: null,   // mientras se marca el lugar en el mapa
  };
  const fechaDeSimulacion = () => typeof fechaSim === "string" ? fechaSim : "";
  const telefonos = () => `<div class="rep-tel">${TELEFONOS.map(([numero, quien]) =>
    `<a href="tel:${numero}"><b>${numero}</b><span>${t(quien)}</span></a>`).join("")}</div>`;
  const decir = texto => { const p = $("rep-estado"); if (p) p.textContent = texto; };   // lo lee el lector de pantalla

  // ----- Sesión de Google -----
  // La parte del medio del token, sin comprobar nada: solo para mostrar el nombre y saber cuándo vence.
  // Quien comprueba que el token es de verdad es el servidor, con Google.
  function leerToken(token) {
    try {
      const base = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
      return JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(base), c => c.charCodeAt(0))));
    } catch (error) { return null; }
  }
  function sesion() {                    // { token, nombre } o null si no hay o ya venció
    let token = e.tokenEnMemoria;
    try { token = sessionStorage.getItem(CLAVE_SESION) || token; } catch (error) { /* modo privado */ }
    const datos = token && leerToken(token);
    if (!datos || !datos.exp || datos.exp * 1000 < Date.now() + 30000) { if (token) cerrarSesion(false); return null; }
    return { token, nombre: datos.given_name || String(datos.name || "").split(" ")[0] };
  }
  function guardarSesion(token) {
    e.tokenEnMemoria = token;
    try { sessionStorage.setItem(CLAVE_SESION, token); } catch (error) { /* queda en memoria */ }
  }
  function cerrarSesion(aProposito = true) {
    e.tokenEnMemoria = null;
    try { sessionStorage.removeItem(CLAVE_SESION); } catch (error) { /* nada que borrar */ }
    if (aProposito) window.google?.accounts?.id?.disableAutoSelect();   // que Google no vuelva a entrar solo
  }
  function cargarGoogle() {
    if (window.google?.accounts?.id) return Promise.resolve();
    e.google ||= new Promise((listo, fallo) => {
      const script = document.createElement("script");
      script.src = GOOGLE;
      script.async = true;
      const noCargo = () => { script.remove(); e.google = null; fallo(new Error("Google no cargó")); };   // "Reintentar" lo pide de nuevo
      script.onload = () => window.google?.accounts?.id ? listo() : noCargo();
      script.onerror = noCargo;
      document.head.appendChild(script);
    });
    return e.google;
  }
  function alIniciarSesion(respuesta) {
    if (!respuesta?.credential) return;
    guardarSesion(respuesta.credential);
    pintarSesion();
    quitarError();
    decir(t("Sesión iniciada."));
    $("rep-foto").querySelector("button")?.focus();
  }
  function pintarSesion(mensaje = "") {
    const caja = $("rep-sesion"), s = sesion();
    marcar("sesion", !!s);
    if (s) {
      caja.innerHTML = `<p class="rep-hecho">${s.nombre ? t("Sesión iniciada como <b>{nombre}</b>", { nombre: esc(s.nombre) })
                                                         : t("Sesión iniciada con Google")}</p>
        <button type="button" class="enlace" data-accion="salir">${t("Cerrar sesión")}</button>`;
      return;
    }
    caja.innerHTML = `${mensaje ? `<p class="aviso-caja" role="alert">${esc(mensaje)}</p>` : ""}
      <div class="rep-google" id="rep-google"></div><p class="nota" id="rep-google-estado">${t("Cargando el botón de Google…")}</p>`;
    cargarGoogle().then(() => {
      const sitio = $("rep-google");
      if (!sitio || sesion()) return;                     // mientras cargaba se cerró o ya se inició sesión
      if (!e.googleIniciado) {
        google.accounts.id.initialize({ client_id: e.config.google_client_id, callback: alIniciarSesion, auto_select: false });
        e.googleIniciado = true;
      }
      google.accounts.id.renderButton(sitio, { type: "standard", theme: "filled_black", size: "large", shape: "pill",
        text: "signin_with", logo_alignment: "left", locale: VIGIA.idioma,
        width: Math.max(200, Math.min(320, Math.round(caja.clientWidth))) });
      $("rep-google-estado")?.remove();
    }).catch(() => {
      const estado = $("rep-google-estado");
      if (estado) estado.outerHTML = `<p class="aviso-caja" role="alert">${t("No se pudo cargar el inicio de sesión de Google. Revisa tu conexión o desactiva el bloqueador de anuncios en esta página.")}</p>
        <button type="button" class="boton secundario" data-accion="google">${t("Reintentar")}</button>`;
    });
  }

  // ----- La foto -----
  // La reduce a 1600 px y la vuelve a guardar como JPG: así pesa poco y no lleva los datos de la cámara
  async function reducir(archivo) {
    const direccion = URL.createObjectURL(archivo);
    try {
      const imagen = new Image();
      imagen.src = direccion;
      await imagen.decode();
      const escala = Math.min(1, LADO_MAXIMO_PX / Math.max(imagen.naturalWidth, imagen.naturalHeight));
      const lienzo = document.createElement("canvas");
      lienzo.width = Math.max(1, Math.round(imagen.naturalWidth * escala));
      lienzo.height = Math.max(1, Math.round(imagen.naturalHeight * escala));
      lienzo.getContext("2d").drawImage(imagen, 0, 0, lienzo.width, lienzo.height);
      const foto = await new Promise(lista => lienzo.toBlob(lista, "image/jpeg", CALIDAD_JPG));
      if (!foto) throw new Error("no se pudo guardar la imagen");
      return foto;
    } finally { URL.revokeObjectURL(direccion); }
  }
  function ponerFoto(foto) {
    if (e.vista) URL.revokeObjectURL(e.vista);
    e.foto = foto;
    e.vista = foto ? URL.createObjectURL(foto) : "";
  }
  async function alElegirFoto(archivo) {
    if (!archivo) return;
    decir(t("Preparando la foto…"));
    let mensaje = "";
    try {
      ponerFoto(await reducir(archivo));
      quitarError();
      decir(t("Foto lista."));
    } catch (error) {
      mensaje = t("No se pudo leer esa foto. Prueba con otra (JPG o PNG).");
      decir("");
    }
    pintarFoto(mensaje);
    $("rep-foto").querySelector("button")?.focus();
  }
  function pedirFoto(conCamara) {
    const archivo = $("rep-archivo");
    if (conCamara) archivo.setAttribute("capture", "environment"); else archivo.removeAttribute("capture");
    archivo.click();
  }
  function pintarFoto(mensaje = "") {
    marcar("foto", !!e.foto);
    // En celular: la cámara de frente o la galería (quien ya se alejó del cauce manda la foto que tomó hace un momento)
    const botones = matchMedia("(pointer: coarse)").matches
      ? `<button type="button" class="boton secundario" data-accion="camara">${icono(CAMARA)}${e.foto ? t("Tomar otra") : t("Tomar foto")}</button>
         <button type="button" class="boton secundario" data-accion="galeria">${icono(IMAGEN)}${t("Elegir de la galería")}</button>`
      : `<button type="button" class="boton secundario" data-accion="galeria">${icono(IMAGEN)}${e.foto ? t("Elegir otra foto") : t("Elegir una foto")}</button>`;
    $("rep-foto").innerHTML = `${e.foto ? `<img class="rep-vista" src="${e.vista}" alt="${t("Vista previa de tu foto")}">` : ""}
      <div class="rep-botones">${botones}</div>
      ${mensaje ? `<p class="aviso-caja" role="alert">${esc(mensaje)}</p>` : ""}`;
  }

  // ----- El lugar -----
  function pintarLugar(mensaje = "") {
    const p = e.punto, buscando = e.buscando;
    marcar("lugar", !!p);
    let donde = "";
    if (p) {
      const origen = p.origen === "gps" ? t("tu ubicación (precisión ± {m} m)", { m: Math.round(p.precision) }) : t("marcado en el mapa");
      donde = `<p class="rep-hecho"><span class="dato">${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}</span> · ${origen}</p>`;
      if (p.origen === "gps" && p.precision > PRECISION_POBRE_M)
        donde += `<p class="aviso-caja">${t("La ubicación es poco precisa. Mejor ajústala en el mapa.")}</p>`;
    }
    $("rep-lugar").innerHTML = `${donde}<div class="rep-botones">
        <button type="button" class="boton secundario" data-accion="gps"${buscando ? ` aria-disabled="true"` : ""}>${icono(MIRA)}${buscando ? t("Buscando tu ubicación…") : t("Usar mi ubicación")}</button>
        <button type="button" class="boton secundario" data-accion="mapa">${icono(PIN)}${p ? t("Ajustar en el mapa") : t("Marcar en el mapa")}</button>
      </div>${mensaje ? `<p class="aviso-caja" role="alert">${esc(mensaje)}</p>` : ""}`;
  }
  function usarUbicacion() {
    if (e.buscando) return;
    if (!navigator.geolocation || !isSecureContext) {
      pintarLugar(t("Este navegador no puede dar tu ubicación en esta página. Marca el lugar en el mapa."));
      return $("rep-lugar").querySelector("[data-accion=mapa]").focus();
    }
    e.buscando = true;
    pintarLugar();
    $("rep-lugar").querySelector("[data-accion=gps]").focus();   // el botón se volvió a dibujar: que no se pierda el foco
    decir(t("Buscando tu ubicación…"));
    // el foco solo se mueve si la persona sigue en este paso (pudo irse a elegir la foto mientras tanto)
    const sigueAqui = () => $("rep-lugar").contains(document.activeElement);
    navigator.geolocation.getCurrentPosition(lugar => {
      const aqui = sigueAqui();
      e.buscando = false;
      e.punto = { lat: lugar.coords.latitude, lon: lugar.coords.longitude, origen: "gps", precision: lugar.coords.accuracy };
      pintarLugar();
      quitarError();
      decir(t("Lugar marcado."));
      if (aqui) $("rep-lugar").querySelector("button").focus();
    }, error => {
      const aqui = sigueAqui();
      e.buscando = false;
      decir("");
      pintarLugar({ 1: t("No diste permiso para usar tu ubicación. Actívalo en el navegador o marca el lugar en el mapa."),
                    3: t("La ubicación tardó demasiado. Inténtalo otra vez o marca el lugar en el mapa.") }[error.code]
                  || t("No se pudo saber dónde estás. Marca el lugar en el mapa."));
      if (aqui) $("rep-lugar").querySelector("[data-accion=mapa]").focus();
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 30000 });
  }

  // ----- Marcar el lugar en el mapa -----
  // El diálogo se cierra un momento (un diálogo abierto no deja tocar lo de atrás) y sale una barra sobre el mapa.
  // Mientras tanto los toques en el mapa solo mueven el marcador: no abren globos ni seleccionan sectores.
  function elegirEnMapa() {
    e.eligiendo = true;
    e.antes = e.punto;
    dialogo.close();
    if (esCelular()) { abrirPanel(null); abrirChat(false); }
    document.querySelectorAll(".maplibregl-popup").forEach(globo => globo.remove());
    const cartel = $("cartel");                           // en simulación, la barra va debajo del cartel amarillo
    barra.style.top = cartel && !cartel.hidden ? `${cartel.offsetTop + cartel.offsetHeight + 8}px` : "";
    barra.hidden = false;
    mapa.getContainer().classList.add("rep-eligiendo");
    mapa.getCanvasContainer().addEventListener("pointerdown", alBajar, true);
    mapa.getCanvasContainer().addEventListener("click", alTocarMapa, true);
    document.addEventListener("keydown", alTeclear, true);
    if (e.punto) {
      ponerMarcador({ lng: e.punto.lon, lat: e.punto.lat });
      mapa.easeTo({ center: [e.punto.lon, e.punto.lat], zoom: Math.max(mapa.getZoom(), 15), padding: margen(),
                    duration: VIGIA.pocoMovimiento() ? 0 : 700 });
    }
    pintarBarra();
    barra.focus();
  }
  function terminarDeElegir(confirmado) {
    mapa.getContainer().classList.remove("rep-eligiendo");
    mapa.getCanvasContainer().removeEventListener("pointerdown", alBajar, true);
    mapa.getCanvasContainer().removeEventListener("click", alTocarMapa, true);
    document.removeEventListener("keydown", alTeclear, true);
    if (confirmado && e.marcador) {
      const p = e.marcador.getLngLat();
      e.punto = { lat: p.lat, lon: p.lng, origen: "mapa" };
    } else e.punto = e.antes;
    e.marcador?.remove();
    e.marcador = null;
    e.eligiendo = false;
    barra.hidden = true;
    dialogo.showModal();
    pintarLugar();
    if (confirmado) { quitarError(); decir(t("Lugar marcado.")); }
    $("rep-lugar").querySelector("[data-accion=mapa]")?.focus();
  }
  function ponerMarcador(lugar) {
    if (!e.marcador) {
      const pin = document.createElement("div");
      pin.className = "rep-marcador";
      pin.tabIndex = 0;
      pin.setAttribute("role", "application");
      pin.setAttribute("aria-label", t("Marcador del lugar. Muévelo con las flechas del teclado."));
      pin.innerHTML = `<svg viewBox="0 0 34 44" aria-hidden="true">
        <path style="fill:var(--agua);stroke:var(--sobre-agua);stroke-width:2" d="M17 42S3 27.5 3 16.5a14 14 0 0 1 28 0C31 27.5 17 42 17 42z"/>
        <circle style="fill:var(--sobre-agua);stroke:none" cx="17" cy="16.5" r="5"/></svg>`;
      pin.addEventListener("keydown", tecla => {           // con teclado: flechas (con Mayúsculas, pasos largos)
        const paso = tecla.shiftKey ? 40 : 8;
        const mover = { ArrowUp: [0, -paso], ArrowDown: [0, paso], ArrowLeft: [-paso, 0], ArrowRight: [paso, 0] }[tecla.key];
        if (!mover) return;
        tecla.preventDefault();
        tecla.stopPropagation();                           // que las flechas no muevan además el mapa
        const donde = mapa.project(e.marcador.getLngLat());
        ponerMarcador(mapa.unproject([donde.x + mover[0], donde.y + mover[1]]));
      });
      e.marcador = new maplibregl.Marker({ element: pin, draggable: true, anchor: "bottom" }).setLngLat(lugar).addTo(mapa);
      e.marcador.on("dragend", pintarBarra);
    } else e.marcador.setLngLat(lugar);
    pintarBarra();
  }
  function alBajar(toque) { e.bajo = [toque.clientX, toque.clientY]; }
  function alTocarMapa(toque) {
    if (toque.target !== mapa.getCanvas()) return;         // el marcador y los botones del mapa siguen funcionando
    toque.stopPropagation();                               // la página no se entera: ni globos ni sectores seleccionados
    if (e.bajo && Math.hypot(toque.clientX - e.bajo[0], toque.clientY - e.bajo[1]) > 6) return;   // fue arrastrar el mapa
    const caja = mapa.getCanvas().getBoundingClientRect();
    // con la letra agrandada el mapa no cambia de tamaño, pero por si acaso se convierte a la medida del mapa
    const ancho = mapa.getCanvas().clientWidth || caja.width, alto = mapa.getCanvas().clientHeight || caja.height;
    ponerMarcador(mapa.unproject([(toque.clientX - caja.left) * ancho / caja.width, (toque.clientY - caja.top) * alto / caja.height]));
  }
  function alTeclear(tecla) {
    if (tecla.key !== "Escape" || !e.eligiendo) return;
    tecla.preventDefault();
    tecla.stopPropagation();
    // un instante después: si el diálogo se abre con esta misma pulsación, el navegador lo cierra con ella
    setTimeout(() => e.eligiendo && terminarDeElegir(false), 0);
  }
  function pintarBarra() {
    const p = e.marcador?.getLngLat();
    $("rep-elegir-donde").innerHTML = p
      ? `<b class="dato">${p.lat.toFixed(5)}, ${p.lng.toFixed(5)}</b><span>${t("Arrastra el marcador para afinar")}</span>`
      : `<b>${t("Toca el mapa donde ocurre")}</b>`;
    $("rep-elegir-listo").disabled = !p;
    $("rep-elegir-centro").hidden = !!p;
  }

  // ----- Enviar -----
  function mostrarError(mensaje) {
    const caja = $("rep-error");
    caja.innerHTML = `${esc(mensaje)}<br>${t("Si hay peligro, llama:")}${telefonos()}`;
    caja.hidden = false;
    $("rep-cuerpo").scrollTop = $("rep-cuerpo").scrollHeight;   // es lo último del formulario: que se vea entero
  }
  function quitarError() { $("rep-error").hidden = true; }
  async function enviar() {
    const s = sesion();
    const falta = !s ? ["sesion", t("Falta iniciar sesión con Google.")] : !e.foto ? ["foto", t("Falta la foto.")]
                : !e.punto ? ["lugar", t("Falta marcar el lugar.")] : null;
    if (falta) {                                           // se dice en el paso que falta y se lleva ahí
      quitarError();
      ({ sesion: pintarSesion, foto: pintarFoto, lugar: pintarLugar })[falta[0]](falta[1]);
      const paso = $("rep-paso-" + falta[0]);
      paso.scrollIntoView({ block: "nearest" });
      (paso.querySelector("button") || paso.querySelector("h3")).focus();
      return;
    }
    quitarError();
    e.ocupado = true;
    e.enviado = e.punto;
    ver("espera");
    decir(t("La IA está revisando la foto…"));
    const corte = new AbortController(), plazo = setTimeout(() => corte.abort(), SEGUNDOS_DE_ESPERA * 1000);
    let respuesta = null, datos = null;
    try {
      respuesta = await fetch(`/api/reportar?lat=${e.punto.lat.toFixed(6)}&lon=${e.punto.lon.toFixed(6)}&fecha=${encodeURIComponent(fechaDeSimulacion())}`,
        { method: "POST", headers: { "Content-Type": "image/jpeg", Authorization: "Bearer " + s.token }, body: e.foto, signal: corte.signal });
      datos = await respuesta.json().catch(() => null);
    } catch (error) { respuesta = null; }
    clearTimeout(plazo);
    e.ocupado = false;
    decir("");
    if (respuesta?.ok && datos) {
      e.resultado = datos;
      pintarResultado(datos);
      ver("resultado");
      $("rep-resultado-titulo").focus();
      if (typeof cargarAvisos === "function") cargarAvisos();   // la pestaña Avisos y los puntos del mapa
      return;
    }
    ver("form");
    if (respuesta?.status === 401) {
      cerrarSesion(false);
      pintarSesion();
      mostrarError(t("Tu sesión de Google venció. Inicia sesión otra vez y vuelve a enviar."));
    } else mostrarError(
      !respuesta ? t("No hay conexión con VIGÍA: tu reporte no se envió. Revisa tu internet y vuelve a intentar.")
      : respuesta.status === 413 ? t("La foto pesa demasiado. Toma otra o elige una más liviana.")
      : respuesta.status === 415 ? t("Ese archivo no es una foto que se pueda leer. Usa una en JPG, PNG o WebP.")
      : respuesta.status === 429 ? t("Ya enviaste varios reportes hace poco. Espera un rato para enviar otro.")
      : respuesta.status === 503 ? t("El reporte desde la web no está disponible en este momento. Inténtalo otra vez en un minuto.")
      : respuesta.status === 400 || respuesta.status === 422 ? t("El lugar o la fecha no son válidos. Vuelve a marcar el lugar.")
      : t("No se pudo enviar el reporte. Inténtalo otra vez."));
    $("rep-enviar")?.focus();
  }

  // ----- Resultado -----
  const mayuscula = texto => texto ? texto[0].toUpperCase() + texto.slice(1) : "";
  function pintarResultado(d) {
    const paleta = VIGIA.paleta(), foto = d.foto, sectores = esc((d.sectores || []).join(", "));
    let titulo, color = "", que;
    if (d.estado === "error") {
      titulo = t("No se pudo revisar la foto");
      que = t("La IA no respondió en este momento, así que no se avisó a nadie. Inténtalo otra vez en unos minutos.");
    } else if (d.motivo === "fuera del distrito") {
      titulo = t("Fuera de Lurigancho-Chosica");
      que = t("Ese punto está fuera del distrito y VIGÍA solo cubre Lurigancho-Chosica. No se avisó a nadie.");
    } else if (d.estado !== "aceptado") {
      titulo = t("No se pudo usar esa imagen");
      que = /captura/.test(d.motivo || "")
        ? t("Parece una captura de pantalla o la foto de un noticiero. Para reportar, toma tú la foto en el lugar. No se avisó a nadie.")
        : t("No se aceptó el reporte. No se avisó a nadie.");
    } else {
      titulo = { "aviso de vecino": t("Aviso de vecino"), "alerta comunitaria": t("Alerta comunitaria") }[d.nivel] || t("Sin aviso a vecinos");
      color = { "aviso de vecino": paleta.avisoVecino, "alerta comunitaria": paleta.alertaComunitaria }[d.nivel] || "";
      const eran = Number(d.destinatarios) || 0, llegaron = Number(d.avisados) || 0;
      if (d.hubo_aviso && !eran) que = t("Todavía no hay suscriptores aguas abajo de ese punto, así que no se avisó a nadie.");
      else if (d.hubo_aviso && llegaron < eran)
        que = t("El aviso era para {m} suscriptores aguas abajo ({sectores}), pero por Telegram solo se pudo entregar a {n}.",
                { m: eran, n: llegaron, sectores });
      else if (d.hubo_aviso) que = llegaron === 1 ? t("Se avisó a 1 suscriptor aguas abajo, en {sectores}.", { sectores })
                                                  : t("Se avisó a {n} suscriptores aguas abajo, en {sectores}.", { n: llegaron, sectores });
      else if (color) que = t("No se repitió el aviso a los vecinos.");
      else que = foto?.tipo === "nada" ? t("En la foto no se ve un huaico ni una inundación, así que no se avisó a nadie.")
                                       : t("No se avisó a otros vecinos.");
    }
    const TIPO = { huaico: t("Huaico"), "inundación": t("Inundación"), nada: t("Ni huaico ni inundación") };
    const GRAVEDAD = { baja: t("gravedad baja"), media: t("gravedad media"), alta: t("gravedad alta") };
    const filas = [];
    if (foto) filas.push([t("Lo que vio la IA"), esc([TIPO[foto.tipo] || foto.tipo, GRAVEDAD[foto.gravedad]].filter(Boolean).join(", "))
                          + (foto.descripcion ? `<q lang="es">${esc(foto.descripcion)}</q>` : "")]);
    if (d.quebrada) filas.push([t("Dónde"), esc(d.quebrada)]);
    const porQue = d.estado === "aceptado" && d.motivo && foto?.tipo !== "nada" ? VIGIA.deServidor(d.motivo) : "";
    if (porQue) filas.push([t("Por qué"), esc(mayuscula(porQue))]);
    const enElMapa = d.estado === "aceptado" && foto && foto.tipo !== "nada";
    $("rep-resultado").innerHTML = `
      ${d.repeticion ? cartelDeSimulacion(d.fecha_simulada) : ""}
      <div class="rep-nivel"${color ? ` style="--c:${color}"` : ""}>
        <span class="rotulo">${t("Resultado")}</span>
        <h3 id="rep-resultado-titulo" tabindex="-1">${titulo}</h3>
        <p>${que}</p>
      </div>
      ${filas.length ? `<dl class="rep-datos">${filas.map(([nombre, valor]) => `<dt class="rotulo">${nombre}</dt><dd>${valor}</dd>`).join("")}</dl>` : ""}
      ${enElMapa ? `<p class="nota">${t("Tu reporte quedó en el mapa como «no verificado»: ninguna autoridad lo ha confirmado.")}</p>` : ""}
      <div class="aviso-caja">${t("Si estás cerca del cauce, aléjate hacia una zona alta.")}${telefonos()}</div>
      <p class="nota">${esc(VIGIA.deServidor(d.aviso_legal || ""))}</p>`;
    $("rep-pie").innerHTML = `<button type="button" class="boton secundario" data-accion="otro">${t("Enviar otro")}</button>
      ${enElMapa ? `<button type="button" class="boton" data-accion="ver-mapa">${t("Ver en el mapa")}</button>`
                 : `<button type="button" class="boton" data-accion="cerrar">${t("Cerrar")}</button>`}`;
  }
  async function verEnMapa() {
    const d = e.resultado, p = e.enviado;
    dialogo.close();                                       // al cerrarse se limpia el formulario
    if (esCelular()) abrirPanel(null);
    if (typeof cargarAvisos === "function") await cargarAvisos().catch(() => null);
    mapa.easeTo({ center: [p.lon, p.lat], zoom: Math.max(mapa.getZoom(), 14.5), padding: margen(),
                  duration: VIGIA.pocoMovimiento() ? 0 : 800 });
    if (typeof verReporte === "function") verReporte(d.reporte_id);   // dibuja el recorrido aguas abajo
  }

  // ----- El diálogo -----
  const cartelDeSimulacion = fecha => `<p class="rep-sim"><b>${t("SIMULACIÓN · {fecha}: ejercicio", { fecha: esc(VIGIA.fechaCorta(String(fecha))) })}</b>
    ${t("No está pasando ahora. El aviso solo llega a quienes siguen esta misma simulación.")}</p>`;
  function marcar(paso, listo) {
    const seccion = $("rep-paso-" + paso);
    seccion.dataset.listo = listo ? "si" : "no";
    seccion.querySelector(".rep-num").innerHTML = listo ? icono(VISTO) : seccion.dataset.numero;
    seccion.querySelector(".rep-sr").textContent = listo ? t("(listo)") : t("(falta)");
  }
  function ver(vista) {                  // "cargando" | "problema" | "form" | "espera" | "resultado"
    for (const v of ["cargando", "problema", "form", "espera", "resultado"]) $("rep-" + v).hidden = v !== vista;
    $("rep-cerrar").hidden = vista === "espera";
    const pie = $("rep-pie");
    pie.hidden = vista === "espera";
    if (vista === "form") pie.innerHTML = `<button type="button" class="boton secundario" data-accion="cerrar">${t("Cancelar")}</button>
      <button type="button" class="boton" id="rep-enviar" data-accion="enviar">${t("Enviar reporte")}</button>`;
    else if (vista === "cargando" || vista === "problema")
      pie.innerHTML = `<button type="button" class="boton secundario" data-accion="cerrar">${t("Cerrar")}</button>`;
    if (vista === "espera") $("rep-espera").innerHTML = `
      <div class="rep-revisando"><img src="${e.vista}" alt=""></div>
      <strong>${t("La IA está revisando la foto…")}</strong>
      <p>${t("Puede tardar unos 10 segundos. No cierres esta ventana.")}</p>`;
    $("rep-cuerpo").scrollTop = 0;
  }
  function limpiar() {                   // deja el formulario como nuevo (la sesión se conserva)
    ponerFoto(null);
    e.punto = e.enviado = e.resultado = null;
  }
  function pintarFormulario() {
    const dia = fechaDeSimulacion(), sim = $("rep-sim");
    sim.hidden = !dia;
    sim.innerHTML = dia ? cartelDeSimulacion(dia) : "";
    pintarSesion();
    pintarFoto();
    pintarLugar();
    quitarError();
    decir("");
    ver("form");
  }
  async function preparar() {            // pregunta al servidor si se puede reportar desde la web y pinta lo que toque
    if (e.config === undefined || e.config === null) {
      ver("cargando");
      e.config = await fetch("/api/config").then(r => r.ok ? r.json() : null).catch(() => null);
    }
    if (e.config?.google_client_id) return pintarFormulario();
    const enlace = e.config?.telegram_enlace;
    $("rep-problema").innerHTML = !e.config
      ? `<p>${t("No se pudo conectar con VIGÍA. Revisa tu internet.")}</p>
         <div><button type="button" class="boton secundario" data-accion="config">${t("Reintentar")}</button></div>
         <div class="aviso-caja">${t("Si hay peligro, llama:")}${telefonos()}</div>`
      : `<p>${t("En esta instalación no está activado el inicio de sesión con Google, así que todavía no se puede reportar desde la web.")}</p>
         ${enlace ? `<p>${t("Puedes reportar por Telegram: envíale al bot una foto tomada por ti y después tu ubicación.")}</p>
                     <div><a class="boton" href="${esc(enlace)}" target="_blank" rel="noopener">${icono(AVION)}${t("Abrir Telegram")}</a></div>` : ""}
         <div class="aviso-caja">${t("<b>Si estás en peligro, no te quedes a tomar fotos.</b> Aléjate del cauce hacia una zona alta y llama:")}${telefonos()}</div>`;
    ver("problema");
  }
  const ACCIONES = {
    cerrar: () => dialogo.close(),
    config: () => { e.config = undefined; preparar(); },
    // en estos dos el botón que se tocó desaparece: el foco pasa al título del paso
    google: () => { pintarSesion(); $("rep-paso-sesion").querySelector("h3").focus(); },
    salir: () => { cerrarSesion(); pintarSesion(); decir(t("Sesión cerrada.")); $("rep-paso-sesion").querySelector("h3").focus(); },
    camara: () => pedirFoto(true),
    galeria: () => pedirFoto(false),
    gps: usarUbicacion,
    mapa: elegirEnMapa,
    enviar,
    otro: () => { limpiar(); pintarFormulario(); $("rep-titulo").focus(); },
    "ver-mapa": verEnMapa,
  };
  function crear() {
    if (dialogo) return;
    const estilo = document.createElement("style");
    estilo.textContent = ESTILOS;
    document.head.appendChild(estilo);

    dialogo = document.createElement("dialog");
    dialogo.id = "reportar";
    dialogo.className = "dialogo";
    dialogo.setAttribute("aria-labelledby", "rep-titulo");
    const paso = (numero, id, titulo, nota) => `
      <section class="rep-paso" id="rep-paso-${id}" data-numero="${numero}" data-listo="no">
        <span class="rep-num" aria-hidden="true">${numero}</span>
        <h3 tabindex="-1">${titulo} <span class="rep-sr"></span></h3>
        <div class="rep-caja" id="rep-${id}"></div>
        <p class="nota">${nota}</p>
      </section>`;
    dialogo.innerHTML = `
      <div class="dialogo-cabeza">
        <h2 id="rep-titulo" tabindex="-1">${t("Reportar con foto")}</h2>
        <button type="button" class="dialogo-cerrar" id="rep-cerrar" data-accion="cerrar" aria-label="${t("Cerrar")}">${icono(EQUIS)}</button>
      </div>
      <div class="dialogo-cuerpo" id="rep-cuerpo">
        <div id="rep-cargando" hidden><p class="nota">${t("Cargando…")}</p></div>
        <div id="rep-problema" hidden></div>
        <div id="rep-form" hidden>
          <div id="rep-sim" hidden></div>
          <div class="aviso-caja">${t("<b>Si estás en peligro, no te quedes a tomar fotos.</b> Aléjate del cauce hacia una zona alta y llama:")}${telefonos()}</div>
          <p class="rep-intro">${t("Si ves un huaico o una inundación, tu foto avisa a los vecinos suscritos aguas abajo de la misma quebrada.")}</p>
          ${paso(1, "sesion", t("Tu cuenta"), t("Solo sirve para limitar cuántos reportes envía cada persona. VIGÍA no guarda tu nombre ni tu correo."))}
          ${paso(2, "foto", t("La foto"), t("Tiene que ser tuya y de este momento: no una noticia ni una foto reenviada. No se guarda: la IA la revisa y se descarta."))}
          ${paso(3, "lugar", t("El lugar"), t("En el mapa público el punto se muestra aproximado (unos 100 m)."))}
          <p class="nota">${t("Tu reporte queda en el mapa como «no verificado». VIGÍA nunca ordena evacuar ni reemplaza las alertas oficiales.")}</p>
          <div class="aviso-caja" id="rep-error" role="alert" hidden></div>
        </div>
        <div id="rep-espera" class="rep-espera" hidden></div>
        <div id="rep-resultado" hidden></div>
        <p class="rep-sr" id="rep-estado" role="status"></p>
        <input type="file" id="rep-archivo" accept="image/*" hidden>
      </div>
      <div class="dialogo-pie" id="rep-pie"></div>`;
    document.body.appendChild(dialogo);

    dialogo.addEventListener("click", clic => {
      const accion = clic.target.closest("[data-accion]")?.dataset.accion;
      if (accion && !e.ocupado) ACCIONES[accion]?.();
    });
    dialogo.addEventListener("cancel", tecla => { if (e.ocupado) tecla.preventDefault(); });   // Esc no corta un envío
    // Esc cierra solo este diálogo: que la página no cierre además el chat o la ficha que quedaron detrás
    document.addEventListener("keydown", tecla => { if (tecla.key === "Escape" && dialogo.open) tecla.stopPropagation(); }, true);
    dialogo.addEventListener("close", () => { if (!e.eligiendo && e.resultado) limpiar(); });
    $("rep-archivo").addEventListener("change", cambio => {
      alElegirFoto(cambio.target.files[0]);
      cambio.target.value = "";                            // para poder elegir otra vez la misma foto
    });

    barra = document.createElement("div");
    barra.id = "rep-elegir";
    barra.hidden = true;
    barra.tabIndex = -1;
    barra.setAttribute("role", "region");
    barra.setAttribute("aria-label", t("Marcar el lugar del reporte"));
    barra.innerHTML = `<div class="rep-donde" id="rep-elegir-donde" aria-live="polite"></div>
      <div class="rep-acciones">
        <button type="button" class="enlace" id="rep-elegir-centro">${t("Usar el centro del mapa")}</button>
        <button type="button" class="boton secundario" id="rep-elegir-cancelar">${t("Cancelar")}</button>
        <button type="button" class="boton" id="rep-elegir-listo" disabled>${t("Confirmar lugar")}</button>
      </div>`;
    ($("escena") || document.body).appendChild(barra);
    $("rep-elegir-centro").onclick = () => { ponerMarcador(mapa.getCenter()); e.marcador.getElement().focus(); };
    $("rep-elegir-cancelar").onclick = () => terminarDeElegir(false);
    $("rep-elegir-listo").onclick = () => terminarDeElegir(true);
  }

  // punto = { lat, lon } (opcional): abre con ese lugar ya marcado, por ejemplo desde un globo del mapa
  window.abrirReporte = punto => {
    crear();
    if (e.ocupado) return;
    if (e.eligiendo) return terminarDeElegir(false);       // estaba marcando el lugar: vuelve al diálogo
    if (!dialogo.open && e.resultado) limpiar();           // quedó el resultado anterior (el aviso de "close" llega tarde)
    if (punto && Number.isFinite(+punto.lat) && Number.isFinite(+punto.lon)) e.punto = { lat: +punto.lat, lon: +punto.lon, origen: "mapa" };
    if (!dialogo.open) dialogo.showModal();
    $("rep-titulo").focus();
    preparar();
  };
  if (boton) boton.addEventListener("click", () => window.abrirReporte());
})();
