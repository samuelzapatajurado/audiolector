/* Audiolector WebView2 Frontend Controller — Editorial & Biblioteca
   Zero external dependencies · 100 % offline · 60 FPS native WebView2 UI */

(function () {
  "use strict";

  // ============================================================ Iconos SVG inline
  const ICONS = {
    onda: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><line x1="4.5" y1="7.2" x2="4.5" y2="10.8"/><line x1="7.5" y1="4.2" x2="7.5" y2="13.8"/><line x1="10.5" y1="5.6" x2="10.5" y2="12.4"/><line x1="13.5" y1="7.6" x2="13.5" y2="10.4"/></svg>',
    navLeer: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="M4 2.5h7l3.5 3.5V15.5H4V2.5z"/><path d="M11 2.5V6h3.5"/><line x1="7" y1="10" x2="7" y2="12"/><line x1="9" y1="8.6" x2="9" y2="13.4"/><line x1="11" y1="9.5" x2="11" y2="12.5"/></svg>',
    navBiblio: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3.5h4.5c1.1 0 1.5.6 1.5 1.5v10c0-.9-.6-1.5-1.5-1.5H3V3.5z"/><path d="M15 3.5h-4.5c-1.1 0-1.5.6-1.5 1.5v10c0-.9.6-1.5 1.5-1.5H15V3.5z"/></svg>',
    navAjustes: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="9" cy="9" r="2.6"/><path d="M9 2.2v1.6M9 14.2v1.6M2.2 9h1.6M14.2 9h1.6M4.2 4.2l1.1 1.1M12.7 12.7l1.1 1.1M13.8 4.2l-1.1 1.1M5.3 12.7l-1.1 1.1"/></svg>',
    panel: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="3" width="13" height="12" rx="2"/><line x1="7" y1="3" x2="7" y2="15"/></svg>',
    doc: '<svg viewBox="0 0 40 40" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M10 4h14l8 8v24H10V4z"/><path d="M24 4v8h8"/><line x1="16" y1="22" x2="16" y2="26" stroke="var(--acento)" stroke-width="2.1"/><line x1="19.5" y1="19" x2="19.5" y2="29" stroke="var(--acento)" stroke-width="2.1"/><line x1="23" y1="21" x2="23" y2="27" stroke="var(--acento)" stroke-width="2.1"/><line x1="26.5" y1="22.5" x2="26.5" y2="25.5" stroke="var(--acento)" stroke-width="2.1"/></svg>',
    hoja: '<svg viewBox="0 0 30 30" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M5 2h13l7 7v19H5V2z" fill="var(--sup)"/><path d="M18 2v7h7"/><line x1="10" y1="17" x2="10" y2="20" stroke-width="1.8"/><line x1="13" y1="14.5" x2="13" y2="22.5" stroke-width="1.8"/><line x1="16" y1="16" x2="16" y2="21" stroke-width="1.8"/><line x1="19" y1="17.2" x2="19" y2="19.8" stroke-width="1.8"/></svg>',
    comillas: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="5.4" cy="10.7" r="2.2" fill="currentColor" stroke="none"/><path d="M3.6 10L5.6 5"/><circle cx="12" cy="10.7" r="2.2" fill="currentColor" stroke="none"/><path d="M10.2 10l2-5"/></svg>',
    nota: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M3 3.6L4.6 2.6v6"/><line x1="2" y1="12.5" x2="16" y2="12.5"/><line x1="2" y1="15.5" x2="11" y2="15.5"/></svg>',
    encabezado: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2.5" y="2.5" width="13" height="13" rx="1.8"/><line x1="2.5" y1="6" x2="15.5" y2="6"/><line x1="2.5" y1="12" x2="15.5" y2="12"/></svg>',
    tabla: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2.5" y="3.5" width="13" height="11" rx="1.8"/><line x1="2.5" y1="7.5" x2="15.5" y2="7.5"/><line x1="7" y1="7.5" x2="7" y2="14.5"/></svg>',
    persona: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="9" cy="6" r="3"/><path d="M3.2 15.5c.8-2.8 3-4.2 5.8-4.2s5 1.4 5.8 4.2"/></svg>',
    lista: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="3" cy="4.5" r="1.1" fill="currentColor" stroke="none"/><line x1="6.5" y1="4.5" x2="15.5" y2="4.5"/><circle cx="3" cy="9" r="1.1" fill="currentColor" stroke="none"/><line x1="6.5" y1="9" x2="15.5" y2="9"/><circle cx="3" cy="13.5" r="1.1" fill="currentColor" stroke="none"/><line x1="6.5" y1="13.5" x2="15.5" y2="13.5"/></svg>',
    reloj: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="9" r="7"/><path d="M9 5v4.2l2.8 1.6"/></svg>',
    altavoz: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><polygon points="2.5,7 5.5,7 9,4 9,14 5.5,11 2.5,11"/><path d="M11.6 6.4a3.8 3.8 0 0 1 0 5.2"/><path d="M13.6 4.4a6.4 6.4 0 0 1 0 9.2"/></svg>',
    visor: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><rect x="2" y="3" width="14" height="12" rx="2"/><line x1="2" y1="6.5" x2="16" y2="6.5"/><line x1="5" y1="9.5" x2="10.5" y2="9.5"/><line x1="5" y1="12" x2="13" y2="12"/></svg>',
    musica: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M6.6 13V4.2L15 2.4v8.8"/><circle cx="4.7" cy="13" r="1.9"/><circle cx="13.1" cy="11.2" r="1.9"/></svg>',
    visto: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3.5,9.4 7.2,13.1 14.8,5.4"/></svg>',
    ok: '<svg viewBox="0 0 18 18" fill="none"><circle cx="9" cy="9" r="8" fill="var(--verde)"/><polyline points="5,9.3 7.6,11.9 13,6.6" stroke="#FFFFFF" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    aviso: '<svg viewBox="0 0 18 18" fill="none"><polygon points="9,1.8 16.8,15.4 1.2,15.4" fill="var(--ambar)"/><line x1="9" y1="6.8" x2="9" y2="10.6" stroke="var(--sup)" stroke-width="1.8" stroke-linecap="round"/><circle cx="9" cy="13" r="1.1" fill="var(--sup)"/></svg>',
    espera: '<svg viewBox="0 0 18 18" fill="none" stroke="var(--gris)" stroke-width="1.5" stroke-linecap="round" stroke-dasharray="3 3.2"><circle cx="9" cy="9" r="6.8"/></svg>',
    papelera: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><line x1="2.5" y1="4.6" x2="15.5" y2="4.6"/><path d="M7 4.6V2.6h4v2"/><path d="M4.2 4.6l1 10.8h7.6l1-10.8"/><line x1="7.6" y1="7.6" x2="7.8" y2="12.4"/><line x1="10.4" y1="7.6" x2="10.2" y2="12.4"/></svg>',
    etiqueta: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2.6 2.6h6.8l6.2 6.2-6.8 6.8-6.2-6.2V2.6z"/><circle cx="6.2" cy="6.2" r="1.2" fill="currentColor" stroke="none"/></svg>',
    lupa: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="7.5" cy="7.5" r="5"/><line x1="11.2" y1="11.2" x2="15.5" y2="15.5"/></svg>',
    celular: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><rect x="4.6" y="1.6" width="8.8" height="14.8" rx="2.1"/><line x1="7.7" y1="13.6" x2="10.3" y2="13.6"/></svg>',
    lapiz: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M3 15l.5-3.2L12 3.2 14.8 6 6.2 14.6 3 15z"/><line x1="10.2" y1="5" x2="13" y2="7.8"/></svg>',
    play: '<svg viewBox="0 0 18 18" fill="currentColor"><polygon points="5,3 5,15 15.2,9"/></svg>',
    carpeta: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M2 5.2V14h14V6.4H9.6L7.9 4.2H2v1z"/></svg>',
    copiar: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="6.2" y="6.2" width="9.4" height="9.4" rx="1.8"/><path d="M11.8 2.6H4.2A1.6 1.6 0 0 0 2.6 4.2v7.6"/></svg>',
    equis: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><line x1="4.8" y1="4.8" x2="13.2" y2="13.2"/><line x1="13.2" y1="4.8" x2="4.8" y2="13.2"/></svg>',
    mas: '<svg viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="9" y1="3.5" x2="9" y2="14.5"/><line x1="3.5" y1="9" x2="14.5" y2="9"/></svg>',
  };

  // Paleta editorial sobria para estanterías y lomos (contraste WCAG AA >= 5.4:1 con texto blanco)
  const PALETA_ESTANTES = [
    "#2D6F5B", // bosque
    "#35627E", // pizarra azul
    "#605088", // ciruela sobria
    "#8A651E", // ocre editorial
    "#75533E", // nogal
    "#913A46", // burdeos
    "#4D6B4A", // oliva
    "#2A6B78", // azul petróleo
    "#8E4A2F", // terracota tostada
    "#6E4860", // malva vino
  ];

  // ============================================================ Estado
  const state = {
    pestana: "leer",
    sidebarPlegada: false,
    cfg: {},
    temaEfectivo: "claro",
    voces: { es: [], en: [] },
    acentos: [],
    cuanto: [],
    temas: [],
    motoresPdf: [],
    idiomasOcr: [],
    filtros: [],
    queSeSalta: [],
    largoEtiqueta: 30,
    largoNombre: 140,
    leer: null,
    lecturasData: {
      cargadas: false,
      lecturas: [],
      todas_etiquetas: [],
      total: 0,
      peso_total_texto: "0,0 MB",
      ruta_salidas: "",
      paquete_titulo: null,
    },
    ajustes: null,
    registro: [],
    busqueda: "",
    filtro: "todas",
    etiqueta: null,
    lecturasVersion: 0,
    ultimoRenderLecClave: "",
    accesoEstado: null, // {ok, mensaje} o {cargando: true}
    // Modales
    modalEtqCarpeta: null,
    modalRenCarpeta: null,
    guardandoNombre: false,
    confirmarCb: null,
    confirmarPeligro: false,
    lecturaPendienteCelular: null,
  };

  let api = null;
  let dragDepth = 0;
  let staticWired = false;

  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function plano(texto) {
    return String(texto ?? "")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[+_\-.]+/g, " ");
  }

  function colorEstante(etiqueta) {
    const clave = plano(etiqueta).trim();
    if (!clave) return PALETA_ESTANTES[0];
    let h = 2166136261;
    for (let i = 0; i < clave.length; i++) {
      h ^= clave.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return PALETA_ESTANTES[(h >>> 0) % PALETA_ESTANTES.length];
  }

  function limpiarEtiqueta(texto) {
    return String(texto ?? "")
      .trim()
      .replace(/\s+/g, " ")
      .slice(0, state.largoEtiqueta)
      .trim();
  }

  function mismaEtiqueta(a, b) {
    return plano(a).trim() === plano(b).trim();
  }

  function tieneEtiqueta(d, etq) {
    return (d.etiquetas || []).some((e) => mismaEtiqueta(e, etq));
  }

  function idiomaDeLectura(d) {
    if (d.idioma === "ES" || d.idioma === "EN") return d.idioma;
    const v = String(d.voz || "");
    if (v.startsWith("ef_") || v.startsWith("em_") || v.startsWith("es_")) return "ES";
    if (v.startsWith("af_") || v.startsWith("am_") || v.startsWith("bf_") || v.startsWith("bm_") || v.startsWith("en_")) return "EN";
    return "";
  }

  function progresoDeLectura(d) {
    if (typeof d.progreso === "number") return Math.max(0, Math.min(100, d.progreso));
    const av = d.avance || {};
    if (av.terminada) return 100;
    const t = Number(av.t || 0);
    const dur = Number(av.duracion || d.duracion || 0);
    if (t > 5 && dur > 0) return Math.max(1, Math.min(99, Math.round((t / dur) * 100)));
    return 0;
  }

  function coincide(d, consulta) {
    const palabras = plano(consulta).trim().split(/\s+/).filter(Boolean);
    if (!palabras.length) return true;
    const pajar = plano(
      [d.titulo, d.documento, d.voz_nombre, ...(d.etiquetas || [])].join(" ")
    );
    return palabras.every((p) => pajar.includes(p));
  }

  function lecturasVisibles() {
    let lista = state.lecturasData.lecturas || [];
    if (state.busqueda) {
      lista = lista.filter((d) => coincide(d, state.busqueda));
    }
    if (state.filtro === "pruebas") {
      lista = lista.filter((d) => d.prueba);
    } else if (state.filtro === "completas") {
      lista = lista.filter((d) => !d.prueba);
    }
    if (state.etiqueta) {
      lista = lista.filter((d) => tieneEtiqueta(d, state.etiqueta));
    }
    return lista;
  }

  function toast(mensaje) {
    const host = $("toast-host");
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = mensaje;
    host.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 180ms ease";
      setTimeout(() => el.remove(), 200);
    }, 2200);
  }

  async function copiar(texto, feedback) {
    let ok = false;
    if (api && api.copiar_texto) {
      try {
        const r = await api.copiar_texto(texto);
        ok = !!(r && r.ok);
      } catch (_) {}
    }
    if (!ok && navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(texto);
        ok = true;
      } catch (_) {}
    }
    if (feedback) toast(feedback);
    return ok;
  }

  // ============================================================ Tema y barra lateral
  function aplicarTema(temaCfg, temaEff) {
    let efectivo = temaEff;
    if (temaCfg === "oscuro") efectivo = "oscuro";
    else if (temaCfg === "claro") efectivo = "claro";
    else if (!efectivo) {
      efectivo = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "oscuro"
        : "claro";
    }
    state.temaEfectivo = efectivo;
    document.documentElement.dataset.theme = efectivo === "oscuro" ? "dark" : "light";
  }

  function aplicarEstadoSidebar() {
    const aside = $("sidebar");
    const btn = $("btn-sidebar-toggle");
    if (!aside) return;
    aside.classList.toggle("is-collapsed", state.sidebarPlegada);
    if (btn) {
      const txt = state.sidebarPlegada ? "Desplegar la barra lateral" : "Plegar la barra lateral";
      btn.title = txt;
      btn.setAttribute("aria-label", txt);
      btn.setAttribute("aria-expanded", state.sidebarPlegada ? "false" : "true");
    }
  }

  function renderSidebar() {
    const d = state.lecturasData;
    const total = d.total || 0;
    const badge = $("nav-badge-lecturas");
    if (badge) {
      if (total > 0) {
        badge.textContent = String(total);
        badge.classList.remove("oculto");
      } else {
        badge.classList.add("oculto");
      }
    }

    const foot = $("sidebar-foot");
    if (foot) {
      if (d.cargadas && total > 0) {
        foot.textContent = `${total} lectura${total === 1 ? "" : "s"} · ${d.peso_total_texto}`;
      } else {
        foot.textContent = "100 % local";
      }
    }

    const wrap = $("sidebar-shelves");
    const list = $("sidebar-shelves-list");
    if (!wrap || !list) return;
    const todas = d.todas_etiquetas || [];
    if (!todas.length) {
      wrap.classList.add("oculto");
      list.innerHTML = "";
      return;
    }

    const lecturas = d.lecturas || [];
    const cuentas = {};
    for (const e of todas) {
      cuentas[plano(e).trim()] = lecturas.filter((l) => tieneEtiqueta(l, e)).length;
    }

    wrap.classList.remove("oculto");
    list.innerHTML = todas
      .map((e) => {
        const activa = !!(state.etiqueta && mismaEtiqueta(e, state.etiqueta));
        const n = cuentas[plano(e).trim()] || 0;
        const tip = activa ? `Quitar filtro: ${e}` : `Estantería ${e} (${n})`;
        return `
          <button class="shelf-btn${activa ? " active" : ""}" data-shelf-etq="${esc(e)}" title="${esc(tip)}">
            <span class="al-dot" style="background:${colorEstante(e)};"></span>
            <span class="sidebar-lbl shelf-btn-name">${esc(e)}</span>
            <span class="sidebar-lbl shelf-btn-count al-num">${n}</span>
          </button>`;
      })
      .join("");
  }

  // ============================================================ Navegación
  function irA(clave) {
    if (!["leer", "lecturas", "ajustes"].includes(clave)) return;
    state.pestana = clave;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const act = b.dataset.tab === clave;
      b.classList.toggle("active", act);
      b.setAttribute("aria-selected", act ? "true" : "false");
    });
    document.querySelectorAll(".vista").forEach((v) => {
      v.classList.toggle("activa", v.id === `vista-${clave}`);
    });
    if (clave === "lecturas") {
      // Pintado instantáneo con caché en memoria + comprobación en segundo plano
      renderLecturas(true);
      if (api) {
        api.obtener_lecturas(false).then((datos) => {
          if (datos && datos.cargadas && !state.lecturasData.cargadas) {
            actualizarLecturasData(datos, true);
          }
        }).catch(() => {});
      }
    } else if (clave === "ajustes") {
      renderAjustes();
    } else {
      renderLeer();
    }
    renderPie();
  }

  // ============================================================ Pie contextual
  function ponerPie({ icono = "", titulo = "", detalle = "", sub = "", avance = null, botones = [] }) {
    const icEl = $("pie-icono");
    const titEl = $("pie-titulo");
    const detEl = $("pie-detalle");
    const subEl = $("pie-sub");
    const barWrap = $("pie-barra-wrap");
    const barEl = $("pie-barra");
    const botsEl = $("pie-botones");

    if (icono) {
      icEl.innerHTML = ICONS[icono] || "";
      icEl.classList.remove("oculto");
    } else {
      icEl.classList.add("oculto");
    }
    if (titulo) {
      titEl.textContent = titulo;
      titEl.classList.remove("oculto");
    } else {
      titEl.classList.add("oculto");
    }
    if (detalle) {
      detEl.textContent = detalle;
      detEl.classList.remove("oculto");
    } else {
      detEl.classList.add("oculto");
    }
    if (sub) {
      subEl.textContent = sub;
      subEl.classList.remove("oculto");
    } else {
      subEl.classList.add("oculto");
    }
    if (avance !== null && avance !== undefined) {
      barWrap.classList.remove("oculto");
      barEl.style.width = `${Math.max(0, Math.min(100, avance * 100)).toFixed(1)}%`;
    } else {
      barWrap.classList.add("oculto");
    }

    botsEl.innerHTML = "";
    for (const b of botones) {
      const btn = document.createElement("button");
      const grande = b.estilo === "primario" || b.estilo === "secundario";
      btn.className = `btn btn-${b.estilo || "secundario"}${grande ? " btn-lg" : ""}`;
      btn.disabled = b.activo === false;
      btn.innerHTML = `${b.icono ? ICONS[b.icono] || "" : ""}<span>${esc(b.texto)}</span>`;
      btn.addEventListener("click", b.comando);
      botsEl.appendChild(btn);
    }
  }

  function renderPie() {
    if (state.pestana === "leer") {
      renderPieLeer();
    } else if (state.pestana === "lecturas") {
      renderPieLecturas();
    } else if (state.pestana === "ajustes") {
      const ver = (state.ajustes && state.ajustes.version) || "1.0.1";
      ponerPie({
        detalle: `Audiolector v${ver} · todo se procesa en este equipo.`,
        botones: [{ texto: "Ver registro", estilo: "fantasma", comando: abrirModalRegistro }],
      });
    }
  }

  function renderPieLeer() {
    const l = state.leer;
    if (!l) return;
    const e = l.estado;
    if (e === "vacio") {
      ponerPie({
        detalle: "Elige un documento para empezar.",
        botones: [{ texto: "Leer en voz alta", estilo: "primario", icono: "play", activo: false, comando: () => {} }],
      });
    } else if (e === "elegido") {
      ponerPie({
        detalle: l.nota_pie || l.estimacion,
        botones: [{ texto: "Leer en voz alta", estilo: "primario", icono: "play", comando: empezarLectura }],
      });
    } else if (e === "trabajando") {
      ponerPie({
        titulo: l.pie_trabajando_titulo,
        detalle: `Paso ${l.paso_numero} de 3`,
        avance: l.avance_total,
        botones: [
          { texto: "Ver registro", estilo: "fantasma", comando: abrirModalRegistro },
          { texto: "Cancelar", estilo: "secundario", activo: !l.cancelado, comando: cancelarLectura },
        ],
      });
    } else if (e === "listo" && l.datos) {
      const sub = l.paquete_activo
        ? "Preparando el paquete para el iPhone..."
        : `En ${l.datos.salida_carpeta_bonita}. También está en Mis lecturas.`;
      ponerPie({
        icono: "ok",
        titulo: "Guardado",
        sub,
        botones: [
          { texto: "Leer otro documento", estilo: "secundario", comando: otroDocumento },
          { texto: "Escuchar", estilo: "primario", icono: "play", comando: () => abrirLectura(l.datos.visor) },
        ],
      });
    } else if (e === "problema") {
      ponerPie({
        detalle: "No se pudo leer este documento.",
        botones: [
          { texto: "Ver registro", estilo: "fantasma", comando: abrirModalRegistro },
          { texto: "Elegir otro documento", estilo: "primario", comando: elegirDocumento },
        ],
      });
    }
  }

  function renderPieLecturas() {
    const d = state.lecturasData;
    const n = d.total || 0;
    const vis = lecturasVisibles().length;
    let cuenta = n
      ? `${n} lectura${n === 1 ? "" : "s"} · ${d.peso_total_texto}`
      : (d.cargadas ? "Ninguna lectura todavía" : "Cargando lecturas...");
    if (n && vis !== n) {
      cuenta = `${vis} de ${n} lecturas`;
    }
    let detalle = `${cuenta} · guardadas en ${d.ruta_salidas}`;
    if (d.paquete_titulo) {
      detalle = `Preparando para el iPhone: ${d.paquete_titulo}...`;
    }
    ponerPie({
      detalle,
      botones: [
        {
          texto: "Abrir la carpeta",
          estilo: "secundario",
          icono: "carpeta",
          comando: () => api && api.abrir_salidas(),
        },
      ],
    });
  }

  // ============================================================ Pestaña Leer
  function htmlCabeceraLeer() {
    return `
      <div class="leer-cab">
        <h1 class="h-titulo">Convertir a audio</h1>
        <p class="h-sub">Entiende columnas, tablas y escaneos, y te lo lee en voz alta sin salir de tu equipo.</p>
      </div>`;
  }

  function htmlTarjetaVoz(l) {
    const opciones = (idioma) =>
      (state.voces[idioma] || [])
        .map(
          (v) =>
            `<option value="${esc(v.clave)}"${state.cfg["voz_" + idioma] === v.clave ? " selected" : ""}>${esc(v.texto)}</option>`
        )
        .join("");

    const botonOir = (idioma) => {
      const prep = l.voz_preparando === idioma;
      const son = l.voz_sonando === idioma;
      if (prep) {
        return `<button class="btn btn-secundario btn-sm" disabled>${ICONS.espera}<span>Preparando...</span></button>`;
      }
      if (son) {
        return `<button class="btn btn-secundario btn-sm" data-oir="${idioma}">${ICONS.equis}<span>Detener</span></button>`;
      }
      return `<button class="btn btn-secundario btn-sm" data-oir="${idioma}">${ICONS.play}<span>Oír</span></button>`;
    };

    const seg = (clave, items) =>
      `<div class="segmentado">${items
        .map(
          (it) =>
            `<button class="seg-btn${state.cfg[clave] === it.clave ? " activo" : ""}" data-opt-clave="${clave}" data-opt-valor="${esc(it.clave)}">${esc(it.texto)}</button>`
        )
        .join("")}</div>`;

    return `
      <div class="tarjeta">
        <div class="tarjeta-cab"><h2 class="tarjeta-titulo">Configuración de voz</h2></div>
        <div class="voz-rejilla">
          <div class="voz-rotulo">En español</div>
          <div class="voz-control">
            <select class="select-campo" data-select-clave="voz_es">${opciones("es")}</select>
            ${botonOir("es")}
          </div>
          <div class="voz-rotulo">En inglés</div>
          <div class="voz-control">
            <select class="select-campo" data-select-clave="voz_en">${opciones("en")}</select>
            ${botonOir("en")}
          </div>
          <div class="voz-rotulo">Acento</div>
          <div class="voz-control">${seg("acento", state.acentos)}</div>
          <div class="voz-rotulo">Cuánto leer</div>
          <div class="voz-control">${seg("cuanto", state.cuanto)}</div>
        </div>
        <div class="voz-nota">El idioma del documento se detecta solo y se usa la voz correspondiente.</div>
      </div>`;
  }

  function htmlFilaDocumento(entrada) {
    return `
      <div class="doc-fila">
        <div class="doc-badge">${ICONS.hoja}</div>
        <div class="doc-info">
          <div class="doc-nombre" title="${esc(entrada.nombre)}">${esc(entrada.nombre)}</div>
          <div class="doc-det">${esc(entrada.detalle)}</div>
        </div>
      </div>`;
  }

  function renderLadoInfo() {
    return `
      <h3 class="lado-titulo">Lo que no se lee</h3>
      <p class="lado-sub">Se omite del audio y queda tachado en el visor para auditarlo.</p>
      ${state.queSeSalta
        .map(
          (q) => `
        <div class="lado-item">
          <span class="lado-item-ic">${ICONS[q.icono] || ""}</span>
          <div>
            <div class="lado-item-titulo">${esc(q.titulo)}</div>
            <div class="lado-item-det">${esc(q.detalle)}</div>
          </div>
        </div>`
        )
        .join("")}`;
  }

  function renderLadoCuentas(titulo, sub, saltos, informe) {
    const numeros = [
      ["Citas", saltos.citas || 0],
      ["Notas al pie", saltos.notas || 0],
      ["Encabezados y folios", saltos.encabezados || 0],
      ["Tablas y figuras", saltos.tablas || 0],
    ];
    const sies = [
      ["Autores y filiaciones", saltos.portada || 0],
      ["Referencias finales", (saltos.referencias || 0) + (saltos.agradecimientos || 0)],
    ];
    const filasNum = numeros
      .map(
        ([t, n]) =>
          `<div class="lado-cuenta"><span>${esc(t)}</span><span class="lado-cuenta-val">${n}</span></div>`
      )
      .join("");
    const filasSi = sies
      .map(
        ([t, n]) =>
          `<div class="lado-cuenta"><span>${esc(t)}</span>${
            n
              ? `<span class="lado-cuenta-ok" title="Omitido del audio">${ICONS.visto}</span>`
              : `<span class="lado-cuenta-no">no había</span>`
          }</div>`
      )
      .join("");
    const linkInforme = informe
      ? `<button class="btn btn-enlace" id="btn-ver-informe" style="margin-top:8px;">Ver el informe completo</button>`
      : "";
    return `<h3 class="lado-titulo">${esc(titulo)}</h3><p class="lado-sub">${esc(sub)}</p>${filasNum}${filasSi}${linkInforme}`;
  }

  function htmlBannerModelos() {
    const m = state.ajustes && state.ajustes.modelos;
    if (!m || (!m.disponible_voz && !m.disponible_pdf) || m.listo) return "";
    if (m.descargando) {
      const pct = Math.max(0, Math.min(100, Math.round((m.descarga_progreso || 0) * 100)));
      return `
        <div class="tarjeta" style="padding:14px 18px;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;">
            <div>
              <div class="al-num" style="font-size:13.5px;font-weight:600;color:var(--tinta);">Descargando modelos locales de IA (${pct} %)</div>
              <div class="aj-texto-gris" style="margin-top:2px;">${esc(m.descarga_archivo || "Preparando...")} · Solo se descargan una vez.</div>
            </div>
            <button class="btn btn-secundario btn-sm" id="btn-cancelar-modelos">Cancelar</button>
          </div>
          <div class="barra-pista" style="margin-top:10px;"><div class="barra-lleno" style="width:${pct}%"></div></div>
        </div>`;
    }
    const err = m.descarga_error
      ? `<div class="aj-estado-err" style="margin-top:6px;">${esc(m.descarga_error)}</div>`
      : "";
    return `
      <div class="tarjeta" style="padding:14px 18px;">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;">
          <div>
            <div class="al-num" style="font-size:13.5px;font-weight:600;color:var(--tinta);">Faltan los modelos locales de IA (~${esc(m.mb_faltan)} MB)</div>
            <div class="aj-texto-gris" style="margin-top:2px;">Se descargan una sola vez desde fuentes abiertas y después todo funciona 100 % sin internet.</div>
            ${err}
          </div>
          <button class="btn btn-primario btn-sm" id="btn-descargar-modelos-leer">Descargar ahora</button>
        </div>
      </div>`;
  }

  function wireBannerModelos(scopeEl) {
    const btnDesc = scopeEl.querySelector("#btn-descargar-modelos-leer");
    if (btnDesc) {
      btnDesc.addEventListener("click", () => api && api.descargar_modelos());
    }
    const btnCanc = scopeEl.querySelector("#btn-cancelar-modelos");
    if (btnCanc) {
      btnCanc.addEventListener("click", () => api && api.cancelar_descarga_modelos());
    }
  }

  function renderLeer() {
    const l = state.leer;
    if (!l) return;
    const mesa = $("leer-mesa");
    const lado = $("leer-lado");

    if (l.estado === "vacio") {
      mesa.innerHTML = `
        ${htmlCabeceraLeer()}
        ${htmlBannerModelos()}
        <div class="tarjeta tarjeta-dropzone">
          <div class="zona-soltar" id="zona-soltar">
            <div class="zona-ic">${ICONS.doc}</div>
            <div class="zona-titulo">Arrastra tu PDF, Word o imagen aquí</div>
            <div class="zona-sub">Detecta columnas, tablas, citas y notas al pie automáticamente, también en páginas escaneadas.</div>
            <div class="zona-acciones">
              <button class="btn btn-primario btn-lg" id="btn-elegir-doc">Elegir documento...</button>
              <button class="btn btn-secundario btn-lg" id="btn-elegir-carpeta">Carpeta ya convertida</button>
            </div>
          </div>
        </div>
        ${htmlTarjetaVoz(l)}`;
      wireBannerModelos(mesa);
      lado.innerHTML = renderLadoInfo();
    } else if (l.estado === "elegido" && l.entrada) {
      const usaMineru =
        state.cfg.motor_pdf === "mineru" &&
        state.ajustes &&
        state.ajustes.modelos &&
        state.ajustes.modelos.mineru_disponible;
      const nota = l.entrada.convertido
        ? `<div class="nota-caja"><span class="nota-ic">${ICONS.ok}</span><span>Ya está analizado: empieza a generar la voz de una vez.</span></div>`
        : usaMineru
          ? `<div class="nota-caja"><span class="nota-ic ic-gris">${ICONS.reloj}</span><span>Primero lo convierto con MinerU: de 1 a 3 minutos con la tarjeta gráfica. La próxima vez ya no hará falta.</span></div>`
          : `<div class="nota-caja"><span class="nota-ic ic-gris">${ICONS.reloj}</span><span>Primero lo analizo en tu equipo: unos segundos en el procesador. La próxima vez ya no hará falta.</span></div>`;
      mesa.innerHTML = `
        ${htmlCabeceraLeer()}
        ${htmlBannerModelos()}
        <div class="tarjeta">
          <div class="tarjeta-cab">
            <h2 class="tarjeta-titulo">Documento</h2>
            <button class="btn btn-enlace" id="btn-cambiar-doc">Cambiar</button>
          </div>
          ${htmlFilaDocumento(l.entrada)}
          ${nota}
        </div>
        ${htmlTarjetaVoz(l)}`;
      wireBannerModelos(mesa);
      lado.innerHTML = renderLadoInfo();
    } else if (l.estado === "trabajando") {
      // Actualización in-place si ya estamos en la vista trabajando: evita reiniciar la animación del spinner
      const existente = $("leer-trabajando-root");
      const nombreEntrada = l.entrada ? l.entrada.nombre : "";
      if (existente && existente.dataset.entrada === nombreEntrada) {
        for (const p of l.pasos || []) {
          const fila = existente.querySelector(`.paso-fila[data-paso="${p.clave}"]`);
          if (!fila) continue;
          const icEl = fila.querySelector(".paso-ic");
          const titEl = fila.querySelector(".paso-titulo");
          const detEl = fila.querySelector(".paso-det");
          if (icEl && icEl.dataset.estado !== p.estado) {
            icEl.dataset.estado = p.estado;
            if (p.estado === "listo" || p.estado === "omitido") icEl.innerHTML = ICONS.ok;
            else if (p.estado === "empieza") icEl.innerHTML = '<span class="spinner"></span>';
            else icEl.innerHTML = ICONS.espera;
          }
          if (titEl) {
            titEl.className = "paso-titulo" + (p.estado === "empieza" ? " activo" : (p.estado === "listo" || p.estado === "omitido" ? " listo" : ""));
          }
          if (detEl) {
            detEl.className = "paso-det" + (p.estado === "empieza" ? " activo" : "");
            detEl.textContent = p.detalle;
          }
          if (p.clave === "voz") {
            const barWrap = fila.querySelector(".paso-barra");
            const barFill = fila.querySelector(".paso-barra .barra-lleno");
            if (barWrap) barWrap.classList.toggle("oculto", !p.activo);
            if (barFill) barFill.style.width = `${Math.max(0, Math.min(100, l.avance * 100)).toFixed(1)}%`;
          }
        }
        const planEl = $("leer-plan-texto");
        if (planEl) planEl.textContent = l.plan_texto;
        const saltosClave = l.plan_saltos ? JSON.stringify(l.plan_saltos) : "";
        if (lado.dataset.saltosClave !== saltosClave) {
          lado.dataset.saltosClave = saltosClave;
          lado.innerHTML = l.plan_saltos
            ? renderLadoCuentas("Filtrado en este documento", "Se omite del audio y queda tachado en el visor.", l.plan_saltos, null)
            : renderLadoInfo();
        }
        return;
      }

      const pasosHtml = (l.pasos || [])
        .map((p) => {
          let ic = ICONS.espera;
          let clsT = "";
          let clsD = "";
          if (p.estado === "listo" || p.estado === "omitido") {
            ic = ICONS.ok;
            clsT = " listo";
          } else if (p.estado === "empieza") {
            ic = '<span class="spinner"></span>';
            clsT = " activo";
            clsD = " activo";
          }
          const barra =
            p.clave === "voz"
              ? `<div class="barra-pista paso-barra${p.activo ? "" : " oculto"}"><div class="barra-lleno" style="width:${Math.max(0, Math.min(100, l.avance * 100)).toFixed(1)}%"></div></div>`
              : "";
          return `
            <div class="paso-fila" data-paso="${esc(p.clave)}">
              <span class="paso-ic" data-estado="${esc(p.estado)}">${ic}</span>
              <div class="paso-col">
                <div class="paso-titulo${clsT}">${esc(p.titulo)}</div>
                ${barra}
                <div class="paso-det${clsD}">${esc(p.detalle)}</div>
              </div>
            </div>`;
        })
        .join("");

      mesa.innerHTML = `
        ${htmlCabeceraLeer()}
        <div id="leer-trabajando-root" data-entrada="${esc(nombreEntrada)}" style="display:flex;flex-direction:column;gap:16px;">
          <div class="tarjeta">
            <div class="tarjeta-cab" style="padding-bottom:2px;">
              <h2 class="tarjeta-titulo">Preparando tu lectura</h2>
            </div>
            <div style="padding:0 20px 12px;font-size:13.5px;color:var(--gris);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
              ${esc(nombreEntrada)}
            </div>
            <div class="pasos-lista">${pasosHtml}</div>
          </div>
          <div class="tarjeta">
            <div class="plan-fila">
              ${ICONS.altavoz}
              <span id="leer-plan-texto">${esc(l.plan_texto)}</span>
            </div>
          </div>
        </div>`;

      lado.dataset.saltosClave = l.plan_saltos ? JSON.stringify(l.plan_saltos) : "";
      lado.innerHTML = l.plan_saltos
        ? renderLadoCuentas("Filtrado en este documento", "Se omite del audio y queda tachado en el visor.", l.plan_saltos, null)
        : renderLadoInfo();
    } else if (l.estado === "listo" && l.datos) {
      const d = l.datos;
      mesa.innerHTML = `
        ${htmlCabeceraLeer()}
        <div class="tarjeta">
          <div class="listo-cab">
            <span style="display:inline-flex;width:21px;height:21px;">${ICONS.ok}</span>
            <h2 class="tarjeta-titulo">Listo para oír</h2>
          </div>
          <h3 class="listo-titulo">${esc(d.titulo)}</h3>
          <div class="listo-meta">${esc(d.meta)}</div>
          <div class="archivos-caja">
            <div class="archivo-fila">
              <span class="archivo-ic">${ICONS.visor}</span>
              <div class="archivo-info">
                <div class="archivo-titulo">Visor sincronizado</div>
                <div class="archivo-det">La página del PDF y el texto, con la frase que suena resaltada</div>
              </div>
              <button class="btn btn-enlace" id="btn-listo-visor">Abrir</button>
            </div>
            <div class="archivo-fila">
              <span class="archivo-ic">${ICONS.musica}</span>
              <div class="archivo-info">
                <div class="archivo-titulo" title="${esc(d.mp3_nombre)}">${esc(d.mp3_nombre)}</div>
                <div class="archivo-det">Solo el audio${d.mp3_peso ? ` · ${esc(d.mp3_peso)}` : ""}</div>
              </div>
              <button class="btn btn-enlace" id="btn-listo-mp3">Mostrar en la carpeta</button>
            </div>
            <div class="archivo-fila">
              <span class="archivo-ic">${ICONS.celular}</span>
              <div class="archivo-info">
                <div class="archivo-titulo">En el iPhone</div>
                <div class="archivo-det">El audio, las páginas y el texto en un solo archivo, en tu ${esc(l.nube)}</div>
              </div>
              <button class="btn btn-enlace" id="btn-listo-celular">Guardar para el iPhone</button>
            </div>
          </div>
        </div>`;
      lado.innerHTML = renderLadoCuentas(
        "Lo que se saltó",
        "En el visor queda tachado.",
        d.saltos || {},
        d.informe
      );
      const btnInf = $("btn-ver-informe");
      if (btnInf && d.informe) {
        btnInf.addEventListener("click", () => api && api.abrir_archivo(d.informe));
      }
      const btnV = $("btn-listo-visor");
      if (btnV) btnV.addEventListener("click", () => abrirLectura(d.visor));
      const btnM = $("btn-listo-mp3");
      if (btnM && d.mp3) btnM.addEventListener("click", () => api && api.mostrar_en_carpeta(d.mp3));
      const btnC = $("btn-listo-celular");
      if (btnC && d.salida) btnC.addEventListener("click", () => llevarAlCelular(d.salida, d.titulo));
    } else if (l.estado === "problema") {
      const p = l.problema || { titulo: "Algo falló", resto: "" };
      mesa.innerHTML = `
        ${htmlCabeceraLeer()}
        <div class="tarjeta">
          <div class="tarjeta-cab">
            <h2 class="tarjeta-titulo">Documento</h2>
            <button class="btn btn-enlace" id="btn-cambiar-doc">Cambiar</button>
          </div>
          ${l.entrada ? htmlFilaDocumento(l.entrada) : ""}
          <div style="height:10px;"></div>
        </div>
        <div class="aviso-tarjeta">
          ${ICONS.aviso}
          <div>
            <div class="aviso-titulo">${esc(p.titulo)}</div>
            ${p.resto ? `<div class="aviso-resto">${esc(p.resto)}</div>` : ""}
            <div class="aviso-nota">El detalle quedó en el registro, por si hay que revisarlo.</div>
          </div>
        </div>`;
      lado.innerHTML = renderLadoInfo();
    }

    // Conectar eventos de Leer
    const btnDoc = $("btn-elegir-doc") || $("btn-cambiar-doc");
    if (btnDoc) btnDoc.addEventListener("click", elegirDocumento);
    const btnCarp = $("btn-elegir-carpeta");
    if (btnCarp) btnCarp.addEventListener("click", elegirCarpeta);

    mesa.querySelectorAll("select[data-select-clave]").forEach((sel) => {
      sel.addEventListener("change", () => guardarOpcion(sel.dataset.selectClave, sel.value));
    });
    mesa.querySelectorAll("button[data-opt-clave]").forEach((btn) => {
      btn.addEventListener("click", () => guardarOpcion(btn.dataset.optClave, btn.dataset.optValor));
    });
    mesa.querySelectorAll("button[data-oir]").forEach((btn) => {
      btn.addEventListener("click", () => oirVoz(btn.dataset.oir));
    });
  }

  async function guardarOpcion(clave, valor) {
    if (!api) return;
    const res = await api.guardar_opcion(clave, valor);
    if (!res || !res.ok) return;
    state.cfg = res.cfg;
    state.leer = res.leer;
    if (res.ajustes) state.ajustes = res.ajustes;
    if (clave === "tema") {
      aplicarTema(valor, res.tema_efectivo);
      renderAjustes();
    } else {
      renderLeer();
    }
    renderPie();
  }

  async function elegirDocumento() {
    if (!api) return;
    const res = await api.elegir_documento();
    if (res && !res.ok && res.error) {
      mostrarAviso(res.titulo || "Audiolector", res.error);
    }
  }

  async function elegirCarpeta() {
    if (!api) return;
    const res = await api.elegir_carpeta();
    if (res && !res.ok && res.error) {
      mostrarAviso(res.titulo || "Audiolector", res.error);
    }
  }

  async function oirVoz(idioma) {
    if (!api) return;
    const res = await api.oir_voz(idioma);
    if (res && res.leer) {
      state.leer = res.leer;
      renderLeer();
    }
  }

  async function empezarLectura() {
    if (!api) return;
    const res = await api.empezar();
    if (res && res.leer) {
      state.leer = res.leer;
      renderLeer();
      renderPie();
    }
  }

  async function cancelarLectura() {
    if (!api) return;
    const res = await api.cancelar();
    if (res && res.leer) {
      state.leer = res.leer;
      renderLeer();
      renderPie();
    }
  }

  async function otroDocumento() {
    if (!api) return;
    const res = await api.otro_documento();
    if (res && res.leer) {
      state.leer = res.leer;
      renderLeer();
      renderPie();
    }
  }

  // ============================================================ Pestaña Mis lecturas
  function actualizarLecturasData(datos, preservarScroll = true) {
    state.lecturasData = datos;
    state.lecturasVersion += 1;
    // Si la etiqueta activa desapareció porque se la quitaron a la última lectura, limpiar filtro
    if (
      state.etiqueta &&
      !(datos.todas_etiquetas || []).some((e) => mismaEtiqueta(e, state.etiqueta))
    ) {
      state.etiqueta = null;
    }
    renderSidebar();
    if (state.pestana === "lecturas") {
      renderLecturas(preservarScroll);
      renderPie();
    }
    if (state.modalEtqCarpeta) {
      renderListaEtiquetasModal();
    }
  }

  function renderFiltrosLecturas() {
    const cont = $("lec-filtro");
    cont.innerHTML = (state.filtros || [])
      .map(
        (f) =>
          `<button class="seg-btn${state.filtro === f.clave ? " activo" : ""}" data-filtro="${esc(f.clave)}">${esc(f.texto)}</button>`
      )
      .join("");
  }

  function renderBarraEstanteActivo() {
    const wrap = $("lec-estante-bar");
    if (!wrap) return;
    if (!state.etiqueta) {
      wrap.classList.add("oculto");
      wrap.innerHTML = "";
      return;
    }
    wrap.classList.remove("oculto");
    wrap.innerHTML = `
      <span>Estantería:</span>
      <span class="estante-activo-pill">
        <span class="al-dot" style="background:${colorEstante(state.etiqueta)};"></span>
        <span>${esc(state.etiqueta)}</span>
      </span>
      <button class="estante-quitar-btn" data-quitar-estante="1">Ver todas</button>`;
  }

  function htmlLomoLectura(d) {
    const idioma = idiomaDeLectura(d);
    const idiomaTxt = idioma === "EN" ? "documento en inglés" : idioma === "ES" ? "documento en español" : "";
    const etiquetas = d.etiquetas || [];
    const primera = etiquetas.length ? etiquetas[0] : null;
    const tip = `${primera ? "Estantería " + primera : "Sin estantería"}${idiomaTxt ? " · " + idiomaTxt : ""}`;

    if (d.portada) {
      const borde = primera ? ` style="--portada-acento:${colorEstante(primera)};"` : "";
      const insig = idioma ? `<span class="fila-portada-idioma">${esc(idioma)}</span>` : "";
      return `
        <div class="fila-portada${primera ? " con-estante" : ""}"${borde} title="${esc(tip)}" aria-hidden="true">
          <img src="${d.portada}" alt="" loading="lazy" decoding="async" />
          ${insig}
        </div>`;
    }

    const contenido = idioma
      ? `<span class="fila-lomo-idioma">${esc(idioma)}</span>`
      : ICONS.onda;

    if (primera) {
      return `
        <div class="fila-lomo" style="background:${colorEstante(primera)};" title="${esc(tip)}" aria-hidden="true">
          <span class="fila-lomo-raya"></span>
          ${contenido}
        </div>`;
    }
    return `
      <div class="fila-lomo neutro" title="${esc(tip)}" aria-hidden="true">
        <span class="fila-lomo-raya"></span>
        ${contenido}
      </div>`;
  }

  function htmlMetaLectura(d) {
    const partes = [];
    if (d.duracion_corta) {
      partes.push(`<span class="fila-meta-dur">${esc(d.duracion_corta)}</span>`);
    }
    if (d.voz_nombre) {
      partes.push(`<span>${esc(d.voz_nombre)}</span>`);
    }
    if (d.va) {
      partes.push(`<span>${esc(d.va)}</span>`);
    }
    if (d.notas_texto) {
      partes.push(`<span>${esc(d.notas_texto)}</span>`);
    }
    if (d.cuando) {
      partes.push(`<span>${esc(d.cuando)}</span>`);
    }
    return partes.join('<span class="fila-meta-sep"> · </span>');
  }

  function renderLecturas(preservarScroll = true) {
    const claveRender = [
      state.lecturasVersion,
      state.lecturasData.cargadas ? 1 : 0,
      state.busqueda,
      state.filtro,
      state.etiqueta || "",
    ].join("|");
    if (preservarScroll && claveRender === state.ultimoRenderLecClave) {
      return;
    }
    state.ultimoRenderLecClave = claveRender;

    const scrollEl = $("lec-scroll");
    const prevTop = preservarScroll ? scrollEl.scrollTop : 0;

    const data = state.lecturasData;
    const total = data.total || (data.lecturas || []).length;
    const hayLecturas = total > 0;

    const subEl = $("lec-sub");
    if (subEl) {
      subEl.textContent = hayLecturas
        ? `${total} lectura${total === 1 ? "" : "s"} guardada${total === 1 ? "" : "s"} en este equipo.`
        : "Todo lo que conviertas en audio queda guardado aquí, sin salir de tu equipo.";
    }

    $("lec-barra").classList.toggle("oculto", !hayLecturas);
    $("lec-filtro").classList.toggle("oculto", !hayLecturas);
    $("lec-buscar-limpiar").classList.toggle("oculto", !state.busqueda);
    const kbd = $("lec-kbd-hint");
    if (kbd) kbd.classList.toggle("oculto", !!state.busqueda);

    renderFiltrosLecturas();
    renderBarraEstanteActivo();

    const listaEl = $("lec-lista");

    if (!data.cargadas && !hayLecturas) {
      listaEl.innerHTML = `
        <div class="estado-vacio">
          <div class="spinner" style="width:26px;height:26px;margin-bottom:12px;"></div>
          <div class="estado-vacio-sub">Cargando tus lecturas...</div>
        </div>`;
      return;
    }

    if (!hayLecturas) {
      listaEl.innerHTML = `
        <div class="estado-vacio">
          <div class="estado-vacio-ic">${ICONS.onda}</div>
          <div class="estado-vacio-titulo">Todavía no has convertido nada en audio</div>
          <div class="estado-vacio-sub">Lo que conviertas en Nueva lectura queda aquí, para volver a oírlo cuando quieras.</div>
          <button class="btn btn-primario btn-lg" id="btn-ir-leer">Leer un documento</button>
        </div>`;
      const b = $("btn-ir-leer");
      if (b) b.addEventListener("click", () => irA("leer"));
      return;
    }

    const visibles = lecturasVisibles();
    if (!visibles.length) {
      const partes = [];
      if (state.busqueda) partes.push(`con «${state.busqueda}»`);
      if (state.etiqueta) partes.push(`en la estantería «${state.etiqueta}»`);
      if (state.filtro !== "todas") {
        const item = state.filtros.find((f) => f.clave === state.filtro);
        if (item) partes.push("entre las " + item.texto.toLowerCase());
      }
      const que = partes.join(" ") || "aquí";
      listaEl.innerHTML = `
        <div class="estado-vacio">
          <div class="estado-vacio-ic">${ICONS.lupa}</div>
          <div class="estado-vacio-titulo">No hay lecturas ${esc(que)}</div>
          <div class="estado-vacio-sub">Busca otra palabra o quita los filtros.</div>
          <button class="btn btn-secundario" id="btn-ver-todas">Ver todas</button>
        </div>`;
      const b = $("btn-ver-todas");
      if (b) b.addEventListener("click", verTodas);
      return;
    }

    // Agrupar preservando orden (más nuevo arriba)
    const grupos = new Map();
    for (const d of visibles) {
      const g = d.grupo || "Sin fecha";
      if (!grupos.has(g)) grupos.set(g, []);
      grupos.get(g).push(d);
    }

    const htmlGrupos = [];
    for (const [rotulo, items] of grupos.entries()) {
      const filas = items
        .map((d) => {
          const prog = progresoDeLectura(d);
          const etiquetas = d.etiquetas || [];
          const textoEscuchar = prog > 0 && prog < 100 ? "Continuar" : "Escuchar";

          const progHtml =
            prog > 0
              ? `<div class="fila-prog" title="${prog === 100 ? "Lectura terminada" : `${prog} % escuchado`}" aria-hidden="true"><div class="fila-prog-lleno${prog === 100 ? " completa" : ""}" style="width:${prog}%;"></div></div>`
              : "";

          const tagsHtml = etiquetas
            .map((e) => {
              const act = !!(state.etiqueta && mismaEtiqueta(e, state.etiqueta));
              return `<button class="tag-estante${act ? " activa" : ""}" data-chip-etq="${esc(e)}" title="Ver la estantería ${esc(e)}"><span class="al-dot" style="background:${colorEstante(e)};"></span><span>${esc(e)}</span></button>`;
            })
            .join("");

          const pieFilaHtml =
            progHtml || tagsHtml ? `<div class="fila-pie">${progHtml}${tagsHtml}</div>` : "";

          return `
            <div class="fila-lectura" data-carpeta="${esc(d.carpeta)}">
              ${htmlLomoLectura(d)}
              <div class="fila-info">
                <div class="fila-arriba">
                  <span class="fila-titulo" data-accion="titulo" title="${esc(d.titulo)}">${esc(d.titulo)}</span>
                  ${d.prueba ? '<span class="badge-prueba">Prueba</span>' : ""}
                  <button class="btn-lapiz" data-accion="renombrar" title="Cambiar el nombre" aria-label="Cambiar el nombre">${ICONS.lapiz}</button>
                </div>
                <div class="fila-meta" title="${esc(d.meta)}">${htmlMetaLectura(d)}</div>
                ${pieFilaHtml}
              </div>
              <div class="fila-acciones">
                <button class="btn btn-suave btn-escuchar" data-accion="escuchar">${ICONS.play}<span>${textoEscuchar}</span></button>
                <button class="btn-icono acento" data-accion="celular" title="Llevar al iPhone" aria-label="Llevar al iPhone">${ICONS.celular}</button>
                <button class="btn-icono acento" data-accion="etiquetas" title="Etiquetas" aria-label="Etiquetas">${ICONS.etiqueta}</button>
                <button class="btn-icono" data-accion="carpeta" title="Mostrar en la carpeta" aria-label="Mostrar en la carpeta">${ICONS.carpeta}</button>
                <button class="btn-icono peligro" data-accion="borrar" title="Borrar lectura" aria-label="Borrar lectura">${ICONS.papelera}</button>
              </div>
            </div>`;
        })
        .join("");

      htmlGrupos.push(`
        <div class="grupo-lecturas">
          <div class="grupo-rotulo">${esc(rotulo)}</div>
          <div class="grupo-tarjeta">${filas}</div>
        </div>`);
    }

    listaEl.innerHTML = htmlGrupos.join("");
    scrollEl.scrollTop = preservarScroll ? prevTop : 0;
  }

  function alternarEtiquetaFiltro(etq, irALecturas = false) {
    if (irALecturas && state.pestana !== "lecturas") {
      state.etiqueta = etq;
      renderSidebar();
      irA("lecturas");
      return;
    }
    state.etiqueta = state.etiqueta && mismaEtiqueta(state.etiqueta, etq) ? null : etq;
    renderSidebar();
    renderLecturas(false);
    renderPie();
  }

  function verTodas() {
    state.filtro = "todas";
    state.etiqueta = null;
    state.busqueda = "";
    $("lec-buscar").value = "";
    renderSidebar();
    renderLecturas(false);
    renderPie();
  }

  async function abrirLectura(ruta) {
    if (!api || !ruta) return;
    const res = await api.abrir_lectura(ruta);
    if (res && !res.ok && res.error) {
      mostrarAviso("Audiolector", res.error);
    }
  }

  function buscarLecturaPorCarpeta(carpeta) {
    return (state.lecturasData.lecturas || []).find((d) => d.carpeta === carpeta) || null;
  }

  // ============================================================ Modales: Etiquetas
  function abrirModalEtiquetas(carpeta) {
    const d = buscarLecturaPorCarpeta(carpeta);
    if (!d) return;
    state.modalEtqCarpeta = carpeta;
    $("etq-modal-lectura").textContent = d.titulo || d.documento || "";
    const inp = $("etq-input");
    inp.value = "";
    $("etq-input-limpiar").classList.add("oculto");
    renderListaEtiquetasModal();
    $("modal-etiquetas").classList.remove("oculto");
    setTimeout(() => inp.focus(), 20);
  }

  function cerrarModalEtiquetas() {
    state.modalEtqCarpeta = null;
    $("modal-etiquetas").classList.add("oculto");
  }

  function renderListaEtiquetasModal() {
    const d = buscarLecturaPorCarpeta(state.modalEtqCarpeta);
    if (!d) return;
    const texto = $("etq-input").value;
    $("etq-input-limpiar").classList.toggle("oculto", !texto);
    const buscado = plano(texto).trim();
    const todas = state.lecturasData.todas_etiquetas || [];
    const lecturas = state.lecturasData.lecturas || [];
    const cuentas = {};
    for (const e of todas) {
      cuentas[plano(e).trim()] = lecturas.filter((o) => tieneEtiqueta(o, e)).length;
    }
    const opciones = todas.filter((e) => plano(e).includes(buscado));
    const nueva = limpiarEtiqueta(texto);
    const lista = $("etq-lista");
    const MAX_FILAS = 12;
    const partes = [];

    if (nueva && !todas.some((e) => mismaEtiqueta(e, nueva))) {
      partes.push(`
        <button class="etq-fila" data-etq-crear="${esc(nueva)}">
          <span class="etq-fila-izq">
            <span class="ic-acento" style="display:inline-flex;width:18px;justify-content:center;">${ICONS.mas}</span>
            <span class="al-dot" style="background:${colorEstante(nueva)};"></span>
            <span class="etq-crear">Crear «${esc(nueva)}»</span>
          </span>
        </button>`);
    }

    if (!todas.length && !nueva) {
      partes.push(
        '<p class="etq-ayuda">Todavía no tienes etiquetas. Cada etiqueta aparece como una estantería con su propio color (por ejemplo: Tesis, Epistemología, ACT o Por escuchar).</p>'
      );
    }

    for (const e of opciones.slice(0, MAX_FILAS)) {
      const marcada = tieneEtiqueta(d, e);
      const n = cuentas[plano(e).trim()] || 0;
      partes.push(`
        <button class="etq-fila" data-etq-toggle="${esc(e)}">
          <span class="etq-fila-izq">
            <span class="etq-check${marcada ? " marcada" : ""}">${marcada ? ICONS.visto : ""}</span>
            <span class="al-dot" style="background:${colorEstante(e)};"></span>
            <span class="etq-nombre${marcada ? " marcada" : ""}">${esc(e)}</span>
          </span>
          <span class="etq-cuenta">${n} lectura${n === 1 ? "" : "s"}</span>
        </button>`);
    }

    if (opciones.length > MAX_FILAS) {
      partes.push(
        `<p class="etq-ayuda">Y ${opciones.length - MAX_FILAS} más: escribe para encontrarlas.</p>`
      );
    }
    lista.innerHTML = partes.join("");
  }

  async function alternarEtiquetaEnLectura(etq) {
    const d = buscarLecturaPorCarpeta(state.modalEtqCarpeta);
    if (!d || !api) return;
    let actuales = [...(d.etiquetas || [])];
    if (tieneEtiqueta(d, etq)) {
      actuales = actuales.filter((x) => !mismaEtiqueta(x, etq));
    } else {
      actuales.push(etq);
    }
    const res = await api.guardar_etiquetas_lectura(d.carpeta, actuales);
    if (res && res.ok && res.lecturas) {
      actualizarLecturasData(res.lecturas, true);
    } else if (res && res.error) {
      mostrarAviso("Audiolector", res.error);
    }
  }

  async function agregarEtiquetaDesdeInput() {
    const d = buscarLecturaPorCarpeta(state.modalEtqCarpeta);
    if (!d || !api) return;
    const nueva = limpiarEtiqueta($("etq-input").value);
    if (!nueva) return;
    const todas = state.lecturasData.todas_etiquetas || [];
    const nombre = todas.find((x) => mismaEtiqueta(x, nueva)) || nueva;
    const actuales = [...(d.etiquetas || [])];
    if (!tieneEtiqueta(d, nombre)) {
      actuales.push(nombre);
      const res = await api.guardar_etiquetas_lectura(d.carpeta, actuales);
      if (res && res.ok && res.lecturas) {
        actualizarLecturasData(res.lecturas, true);
      } else if (res && res.error) {
        mostrarAviso("Audiolector", res.error);
      }
    }
    $("etq-input").value = "";
    renderListaEtiquetasModal();
  }

  // ============================================================ Modal: Renombrar
  function abrirModalRenombrar(carpeta) {
    const d = buscarLecturaPorCarpeta(carpeta);
    if (!d) return;
    state.modalRenCarpeta = carpeta;
    const actual = d.titulo || d.documento || "";
    const inp = $("ren-input");
    inp.maxLength = state.largoNombre || 140;
    inp.value = actual;
    $("ren-input-limpiar").classList.toggle("oculto", !actual);

    const sugs = [];
    if (d.archivo_sugerido && d.archivo_sugerido !== actual) {
      sugs.push({ rotulo: "Usar el del archivo:", texto: d.archivo_sugerido });
    }
    if (d.titulo_original && d.titulo_original !== actual) {
      sugs.push({ rotulo: "Volver al original:", texto: d.titulo_original });
    }
    $("ren-sugerencias").innerHTML = sugs
      .map(
        (s) => `
        <button class="ren-sug" data-sug="${esc(s.texto)}">
          <span class="ren-sug-rotulo">${esc(s.rotulo)}</span>
          <span class="ren-sug-valor">${esc(s.texto)}</span>
        </button>`
      )
      .join("");

    $("modal-renombrar").classList.remove("oculto");
    setTimeout(() => {
      inp.focus();
      inp.select();
    }, 20);
  }

  function cerrarModalRenombrar() {
    state.modalRenCarpeta = null;
    $("modal-renombrar").classList.add("oculto");
  }

  async function guardarRenombrar() {
    if (!state.modalRenCarpeta || !api || state.guardandoNombre) return;
    state.guardandoNombre = true;
    const btn = $("ren-guardar");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "Guardando...";
    }
    const carpeta = state.modalRenCarpeta;
    const texto = $("ren-input").value;
    try {
      const res = await api.renombrar_lectura(carpeta, texto);
      if (res && res.ok) {
        cerrarModalRenombrar();
        if (res.lecturas) actualizarLecturasData(res.lecturas, true);
      } else {
        mostrarAviso("Audiolector", (res && res.error) || "No pude cambiar el nombre.");
      }
    } catch (err) {
      mostrarAviso("Audiolector", "No pude cambiar el nombre: " + String(err));
    } finally {
      state.guardandoNombre = false;
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Guardar";
      }
    }
  }

  // ============================================================ Modal: Confirmar / Borrar / Aviso
  function abrirConfirmar({
    titulo,
    nombre = "",
    aviso = "",
    lineas = [],
    mensaje = "",
    icono = "",
    iconoClase = "",
    accion = "Aceptar",
    otro = "Cancelar",
    peligro = false,
    soloAceptar = false,
    alConfirmar = null,
    extraAccion = "",
    alExtra = null,
  }) {
    const icEl = $("conf-icono");
    if (icono) {
      icEl.className = `modal-cab-ic ${iconoClase}`;
      icEl.innerHTML = ICONS[icono] || "";
      icEl.classList.remove("oculto");
    } else {
      icEl.classList.add("oculto");
    }
    $("conf-titulo").textContent = titulo;

    const nomEl = $("conf-nombre");
    nomEl.textContent = nombre;
    nomEl.classList.toggle("oculto", !nombre);

    const avEl = $("conf-aviso");
    avEl.textContent = aviso;
    avEl.classList.toggle("oculto", !aviso);

    const linEl = $("conf-lineas");
    if (lineas && lineas.length) {
      linEl.innerHTML = lineas.map((l) => `<li>${esc(l)}</li>`).join("");
      linEl.classList.remove("oculto");
    } else {
      linEl.classList.add("oculto");
    }

    const msgEl = $("conf-mensaje");
    msgEl.textContent = mensaje;
    msgEl.classList.toggle("oculto", !mensaje);

    const bots = $("conf-botones");
    bots.innerHTML = "";
    state.confirmarCb = alConfirmar;
    state.confirmarPeligro = !!peligro;

    if (!soloAceptar && otro) {
      const bCancelar = document.createElement("button");
      bCancelar.className = "btn btn-secundario";
      bCancelar.textContent = otro;
      bCancelar.id = "conf-btn-cancelar";
      bCancelar.addEventListener("click", cerrarConfirmar);
      bots.appendChild(bCancelar);
    }

    const bOk = document.createElement("button");
    bOk.className = `btn ${peligro ? "btn-peligro" : (soloAceptar ? "btn-primario" : "btn-secundario")}`;
    bOk.textContent = accion;
    bOk.addEventListener("click", () => {
      const cb = state.confirmarCb;
      cerrarConfirmar();
      if (cb) cb();
    });
    bots.appendChild(bOk);

    if (extraAccion && alExtra) {
      const bEx = document.createElement("button");
      bEx.className = "btn btn-primario";
      bEx.textContent = extraAccion;
      bEx.addEventListener("click", () => {
        cerrarConfirmar();
        alExtra();
      });
      bots.appendChild(bEx);
    }

    $("modal-confirmar").classList.remove("oculto");
    setTimeout(() => {
      const foco = $("conf-btn-cancelar") || bOk;
      foco.focus();
    }, 20);
  }

  function cerrarConfirmar() {
    state.confirmarCb = null;
    state.confirmarPeligro = false;
    $("modal-confirmar").classList.add("oculto");
  }

  function mostrarAviso(titulo, mensaje) {
    abrirConfirmar({
      titulo: titulo || "Audiolector",
      mensaje,
      icono: "aviso",
      accion: "Entendido",
      soloAceptar: true,
    });
  }

  async function iniciarBorrado(carpeta) {
    if (!api) return;
    const plan = await api.plan_borrar_lectura(carpeta);
    if (!plan || !plan.ok) {
      mostrarAviso("Audiolector", (plan && plan.error) || "No se pudo preparar el borrado.");
      return;
    }
    abrirConfirmar({
      titulo: "¿Borrar esta lectura?",
      nombre: plan.titulo,
      aviso: plan.aviso,
      lineas: plan.lineas,
      icono: "papelera",
      iconoClase: "ic-rojo",
      accion: "Borrar para siempre",
      otro: "Cancelar",
      peligro: true,
      alConfirmar: async () => {
        const res = await api.confirmar_borrar_lectura(carpeta);
        if (res && res.lecturas) actualizarLecturasData(res.lecturas, true);
        if (res && res.leer) {
          state.leer = res.leer;
          if (state.pestana === "leer") {
            renderLeer();
            renderPie();
          }
        }
        if (res && !res.ok && res.error) {
          mostrarAviso("Audiolector", res.error);
        }
      },
    });
  }

  // ============================================================ Paquete celular (Wi-Fi local + Nube)
  let celularCtx = null;

  function abrirModalCelular(carpeta, titulo = "") {
    celularCtx = { carpeta, titulo };
    const nube = (state.ajustes && state.ajustes.nube) || "Google Drive";
    const rutaCorta = (state.ajustes && state.ajustes.carpeta_celular_corta) || "";
    $("cel-modal-lectura").textContent = titulo || "";
    $("cel-op-nube-tit").textContent = rutaCorta ? `Guardar en ${nube}` : "Guardar en la nube (Drive / OneDrive)";
    $("cel-op-nube-desc").textContent = rutaCorta
      ? `Guarda el paquete .zip en ${rutaCorta} y sincroniza tus notas automáticamente con el PC.`
      : "Guarda el paquete .zip en tu carpeta sincronizada (Google Drive u OneDrive) y sincroniza tus notas automáticamente.";
    $("cel-elegir").classList.remove("oculto");
    $("cel-wifi").classList.add("oculto");
    $("cel-volver").classList.add("oculto");
    $("modal-celular").classList.remove("oculto");
  }

  async function iniciarWifiModal(carpeta, titulo = "", rutaZip = "") {
    if (!api) return;
    celularCtx = { carpeta, titulo, rutaZip };
    $("cel-modal-lectura").textContent = titulo || "";
    $("cel-elegir").classList.add("oculto");
    $("cel-wifi").classList.remove("oculto");
    $("cel-volver").classList.remove("oculto");
    $("cel-wifi-cargando").classList.remove("oculto");
    $("cel-wifi-cargando-txt").textContent = "Preparando paquete para Wi-Fi local…";
    $("cel-wifi-listo").classList.add("oculto");
    $("cel-wifi-error").classList.add("oculto");
    $("cel-wifi-prog").classList.add("oculto");
    $("modal-celular").classList.remove("oculto");
    const res = await api.iniciar_wifi_local(carpeta || "", titulo || "", rutaZip || "");
    if (res && !res.ok && res.error) {
      $("cel-wifi-cargando").classList.add("oculto");
      $("cel-wifi-error").textContent = res.error;
      $("cel-wifi-error").classList.remove("oculto");
    }
  }

  function cerrarModalCelular() {
    $("modal-celular").classList.add("oculto");
    if (api && typeof api.detener_wifi_local === "function") {
      api.detener_wifi_local();
    }
  }

  async function llevarAlCelularNube(carpeta, titulo = "") {
    if (!api) return;
    const res = await api.llevar_al_celular(carpeta, titulo);
    if (!res) return;
    if (res.necesita_carpeta) {
      state.lecturaPendienteCelular = { carpeta, titulo };
      await elegirCarpetaCelular(true);
      return;
    }
    if (!res.ok && res.error) {
      mostrarAviso("Audiolector", res.error);
    }
  }

  async function llevarAlCelular(carpeta, titulo = "") {
    abrirModalCelular(carpeta, titulo);
  }

  async function elegirCarpetaCelular(continuarPaquete = false) {
    if (!api) return;
    const res = await api.elegir_carpeta_celular();
    if (!res || res.cancelado) {
      state.lecturaPendienteCelular = null;
      return;
    }
    if (res.requiere_confirmacion_nube) {
      abrirConfirmar({
        titulo: "Audiolector",
        mensaje:
          "Esa carpeta no está en Google Drive ni en OneDrive, así que el iPhone no la va a ver.\n\n¿Usarla de todos modos?",
        accion: "Usarla de todos modos",
        otro: "Cancelar",
        alConfirmar: async () => {
          const g = await api.guardar_carpeta_celular(res.ruta);
          if (g && g.ok) {
            if (g.ajustes) state.ajustes = g.ajustes;
            if (g.leer) state.leer = g.leer;
            if (state.pestana === "ajustes") renderAjustes();
            if (state.pestana === "leer") renderLeer();
            if (continuarPaquete && state.lecturaPendienteCelular) {
              const p = state.lecturaPendienteCelular;
              state.lecturaPendienteCelular = null;
              llevarAlCelularNube(p.carpeta, p.titulo);
            }
          }
        },
      });
      return;
    }
    if (res.ok) {
      if (res.ajustes) state.ajustes = res.ajustes;
      if (res.leer) state.leer = res.leer;
      if (state.pestana === "ajustes") renderAjustes();
      if (state.pestana === "leer") renderLeer();
      if (continuarPaquete && state.lecturaPendienteCelular) {
        const p = state.lecturaPendienteCelular;
        state.lecturaPendienteCelular = null;
        llevarAlCelularNube(p.carpeta, p.titulo);
      }
    }
  }

  // ============================================================ Modal: Registro / Licencias
  async function abrirModalRegistro() {
    $("reg-titulo").textContent = "Registro de Audiolector";
    if (api) {
      const r = await api.obtener_registro();
      if (r) {
        $("reg-texto").textContent = r.texto || "";
        $("reg-ruta").textContent = `También queda en ${r.ruta}`;
      }
    }
    $("modal-registro").classList.remove("oculto");
    const pre = $("reg-texto");
    pre.scrollTop = pre.scrollHeight;
  }

  async function abrirModalLicencias() {
    $("reg-titulo").textContent = "Licencias y avisos de terceros";
    if (api) {
      const r = await api.obtener_licencias();
      if (r) {
        $("reg-texto").textContent = r.texto || "";
        $("reg-ruta").textContent = `Audiolector v${(state.ajustes && state.ajustes.version) || "1.0.1"} · ${r.licencia || "GNU AGPL-3.0"}`;
      }
    }
    $("modal-registro").classList.remove("oculto");
    $("reg-texto").scrollTop = 0;
  }

  function cerrarModalRegistro() {
    $("modal-registro").classList.add("oculto");
  }

  // ============================================================ Pestaña Ajustes
  function renderAjustes() {
    const a = state.ajustes;
    if (!a) return;
    const cont = $("aj-cont");

    const temaBtns = (state.temas || [])
      .map(
        (t) =>
          `<button class="seg-btn${a.tema === t.clave ? " activo" : ""}" data-aj-tema="${esc(t.clave)}">${esc(t.texto)}</button>`
      )
      .join("");

    const m = a.modelos || {};
    const motorBtns = (state.motoresPdf || [])
      .map((mp) => {
        const deshab = mp.clave === "mineru" && !m.mineru_disponible;
        return `<button class="seg-btn${a.motor_pdf === mp.clave ? " activo" : ""}" data-aj-motor="${esc(mp.clave)}"${deshab ? " disabled title='MinerU no está instalado en este equipo'" : ""}>${esc(mp.texto)}</button>`;
      })
      .join("");

    const ocrOpts = (state.idiomasOcr || [])
      .map(
        (it) =>
          `<option value="${esc(it.clave)}"${a.idioma_ocr === it.clave ? " selected" : ""}>${esc(it.texto)}</option>`
      )
      .join("");

    let modelosHtml = "";
    if (m.descargando) {
      const pct = Math.max(0, Math.min(100, Math.round((m.descarga_progreso || 0) * 100)));
      modelosHtml = `
        <div class="aj-fila">
          <span class="aj-texto al-num">Descargando ${esc(m.descarga_archivo || "modelos")} (${pct} %)...</span>
          <button class="btn btn-secundario btn-sm" id="aj-cancelar-modelos">Cancelar</button>
        </div>
        <div class="barra-pista" style="margin-top:8px;"><div class="barra-lleno" style="width:${pct}%"></div></div>`;
    } else if (m.listo) {
      modelosHtml = `
        <p class="aj-estado-ok al-num">Modelos locales listos (~${esc(m.mb_total)} MB) · funciona 100 % sin internet.</p>
        <p class="aj-texto-gris" style="margin-top:4px;">Voz: Kokoro-82M · Diseño: PP-DocLayoutV3 · Guardados en ${esc(m.carpeta || "")}</p>`;
    } else if (m.disponible_voz || m.disponible_pdf) {
      const err = m.descarga_error ? `<p class="aj-estado-err" style="margin-top:6px;">${esc(m.descarga_error)}</p>` : "";
      modelosHtml = `
        <div class="aj-fila">
          <button class="btn btn-primario" id="aj-descargar-modelos">Descargar modelos ahora (~${esc(m.mb_faltan)} MB)</button>
        </div>
        <p class="aj-texto-gris" style="margin-top:8px;">Se descargan una sola vez (voz Kokoro-82M + diseño PP-DocLayoutV3 + OCR latino). También se bajan automáticamente en tu primera lectura.</p>
        ${err}`;
    } else {
      modelosHtml = `<p class="aj-texto-gris">Este entorno usa el motor clásico en Python.</p>`;
    }

    let accHtml = "";
    if (state.accesoEstado) {
      if (state.accesoEstado.cargando) {
        accHtml = '<span class="aj-texto-gris">Creando...</span>';
      } else {
        accHtml = `<span class="${state.accesoEstado.ok ? "aj-estado-ok" : "aj-estado-err"}">${esc(state.accesoEstado.mensaje)}</span>`;
      }
    }

    const celTexto = a.carpeta_celular_corta
      ? `Se guardan en ${a.carpeta_celular_corta}.`
      : "Todavía no hay carpeta: se pide la primera vez que lleves una lectura al iPhone.";
    const celBtnTexto = a.carpeta_celular ? "Cambiar carpeta..." : "Elegir carpeta...";

    const pasosIphone = a.direccion_celular
      ? `<p class="aj-pasos">1. En el iPhone, abre Safari y entra a ${esc(a.direccion_celular)}\n2. Toca Compartir y luego «Agregar a pantalla de inicio».\n3. Abre Audiolector desde ese icono, toca «Agregar lectura» y elige el paquete en Archivos › ${esc(a.nube)}.</p>
         <button class="btn btn-secundario" id="aj-copiar-dir">${ICONS.copiar}<span>Copiar la dirección</span></button>`
      : `<p class="aj-texto-gris" style="margin-top:6px;">La app todavía no está publicada en internet. Cuando lo esté, aquí saldrán su dirección y los pasos para instalarla.</p>`;

    cont.innerHTML = `
      <div class="aj-cab">
        <h1 class="h-titulo">Ajustes</h1>
        <p class="h-sub">Apariencia, motores de IA locales y cómo citar Audiolector.</p>
      </div>

      <h2 class="aj-titulo" style="margin-top:0;">Apariencia</h2>
      <div class="tarjeta">
        <div class="aj-sec">
          <div class="aj-rotulo">Tema</div>
          <div class="segmentado">${temaBtns}</div>
          <p class="aj-texto-gris" style="margin-top:10px;">Predeterminado sigue el tema que tenga puesto Windows.</p>
        </div>
      </div>

      <h2 class="aj-titulo">Motores de IA (100 % local)</h2>
      <div class="tarjeta">
        <div class="aj-sec">
          <div class="aj-rotulo">Análisis de documentos</div>
          <div class="segmentado">${motorBtns}</div>
          <p class="aj-texto-gris" style="margin-top:8px;">${
            m.mineru_disponible
              ? "El motor integrado (ONNX) funciona en cualquier computador sin tarjeta gráfica (~98–99,5 % de paridad). MinerU está detectado en este equipo como opción avanzada."
              : "PP-DocLayoutV3 + RapidOCR en ONNX analiza columnas, citas, tablas, notas al pie y escaneos directamente en el procesador."
          }</p>
        </div>
        <div class="aj-sec">
          <div class="aj-rotulo">Idioma de OCR (para páginas escaneadas)</div>
          <select class="select-campo" id="aj-idioma-ocr" style="max-width:min(440px,100%);">${ocrOpts}</select>
          <p class="aj-texto-gris" style="margin-top:6px;">Latino cubre español, inglés, francés, portugués, italiano y alemán. Otros alfabetos se descargan aparte (~15–25 MB) solo si los eliges.</p>
        </div>
        <div class="aj-sec">
          <div class="aj-rotulo">Modelos locales ONNX</div>
          ${modelosHtml}
        </div>
      </div>

      <h2 class="aj-titulo">Icono para la barra de tareas</h2>
      <div class="tarjeta">
        <div class="aj-sec">
          <p class="aj-texto">Pone el icono de Audiolector en el escritorio y en el menú Inicio. Para tenerlo en la barra de tareas: ábrelo desde ese icono, haz clic derecho sobre él en la barra y elige «Anclar a la barra de tareas».</p>
          <div class="aj-fila">
            <button class="btn btn-secundario" id="aj-crear-icono">Crear el icono</button>
            <span id="aj-acceso-estado">${accHtml}</span>
          </div>
        </div>
      </div>

      <h2 class="aj-titulo">En el iPhone</h2>
      <div class="tarjeta">
        <div class="aj-sec">
          <p class="aj-texto">Cada lectura puede ir al iPhone en un solo archivo, con el audio, las páginas y el texto. Se guarda en una carpeta de tu ${esc(a.nube)} y en el iPhone lo abre la app Audiolector, que lo guarda en el teléfono y lo lee sin internet, con la frase que suena resaltada. Se prepara con el botón del celular de cada lectura, en Mis lecturas.</p>
          <div class="aj-fila">
            <button class="btn btn-secundario" id="aj-carpeta-cel">${ICONS.carpeta}<span>${esc(celBtnTexto)}</span></button>
          </div>
          <p class="aj-texto-gris" style="margin-top:8px;">${esc(celTexto)}</p>
        </div>
        <div class="aj-sec">
          <div class="aj-subtitulo">Instalar la app en el iPhone</div>
          ${pasosIphone}
        </div>
      </div>

      <h2 class="aj-titulo">Autor, cita y licencias</h2>
      <div class="tarjeta">
        <div class="aj-sec">
          <div class="aj-autor-nombre">${esc(a.autor)} <span class="aj-texto-gris al-num" style="font-family:var(--fuente-ui);font-weight:400;font-size:12.5px;">· v${esc(a.version)} · ${esc(a.licencia || "GNU AGPL-3.0")}</span></div>
          <p class="aj-texto-gris" style="white-space:pre-line;margin-top:4px;">${esc(a.autor_filiacion)}</p>
        </div>
        <div class="aj-sec">
          <p class="aj-texto-gris">Si usas esta aplicación en un trabajo académico, puedes citarla así:</p>
          <p class="aj-cita selectable">${esc(a.cita_apa)}</p>
          <div class="aj-fila">
            <button class="btn btn-secundario" id="aj-copiar-cita">${ICONS.copiar}<span>Copiar cita APA</span></button>
            <button class="btn btn-secundario" id="aj-ver-licencias">Ver licencias de terceros</button>
          </div>
        </div>
        <div class="aj-sec">
          <p class="aj-texto-gris">${esc(a.credito)}</p>
        </div>
      </div>`;

    cont.querySelectorAll("button[data-aj-tema]").forEach((btn) => {
      btn.addEventListener("click", () => guardarOpcion("tema", btn.dataset.ajTema));
    });
    cont.querySelectorAll("button[data-aj-motor]").forEach((btn) => {
      btn.addEventListener("click", () => guardarOpcion("motor_pdf", btn.dataset.ajMotor));
    });
    const selOcr = $("aj-idioma-ocr");
    if (selOcr) {
      selOcr.addEventListener("change", () => guardarOpcion("idioma_ocr", selOcr.value));
    }
    const btnDescMod = $("aj-descargar-modelos");
    if (btnDescMod) {
      btnDescMod.addEventListener("click", () => api && api.descargar_modelos());
    }
    const btnCancMod = $("aj-cancelar-modelos");
    if (btnCancMod) {
      btnCancMod.addEventListener("click", () => api && api.cancelar_descarga_modelos());
    }
    const btnLic = $("aj-ver-licencias");
    if (btnLic) {
      btnLic.addEventListener("click", abrirModalLicencias);
    }

    const btnIcono = $("aj-crear-icono");
    if (btnIcono) {
      btnIcono.addEventListener("click", () => {
        state.accesoEstado = { cargando: true };
        renderAjustes();
        if (api) api.crear_acceso_directo();
      });
    }

    const btnCel = $("aj-carpeta-cel");
    if (btnCel) btnCel.addEventListener("click", () => elegirCarpetaCelular(false));

    const btnDir = $("aj-copiar-dir");
    if (btnDir) {
      btnDir.addEventListener("click", async () => {
        await copiar(a.direccion_celular, "Dirección copiada");
        const sp = btnDir.querySelector("span");
        if (sp) {
          sp.textContent = "Dirección copiada";
          setTimeout(() => { if (sp.isConnected) sp.textContent = "Copiar la dirección"; }, 2000);
        }
      });
    }

    const btnCita = $("aj-copiar-cita");
    if (btnCita) {
      btnCita.addEventListener("click", async () => {
        await copiar(a.cita_apa, "Cita copiada");
        const sp = btnCita.querySelector("span");
        if (sp) {
          sp.textContent = "Cita copiada";
          setTimeout(() => { if (sp.isConnected) sp.textContent = "Copiar cita APA"; }, 2000);
        }
      });
    }
  }

  // ============================================================ Eventos push desde Python
  window.__audiolectorEvent = function (msg) {
    if (!msg || !msg.tipo) return;
    const { tipo, datos } = msg;
    if (tipo === "leer") {
      state.leer = datos;
      if (state.pestana === "leer") {
        renderLeer();
        renderPie();
      }
    } else if (tipo === "lecturas") {
      actualizarLecturasData(datos, true);
    } else if (tipo === "ajustes") {
      state.ajustes = datos;
      if (state.pestana === "ajustes") renderAjustes();
      if (state.pestana === "leer" && state.leer && (state.leer.estado === "vacio" || state.leer.estado === "elegido")) {
        renderLeer();
      }
    } else if (tipo === "cambiar_pestana") {
      if (datos && datos.pestana) irA(datos.pestana);
    } else if (tipo === "registro_linea") {
      const linea = datos && datos.linea;
      if (linea) {
        state.registro.push(linea);
        const modal = $("modal-registro");
        if (!modal.classList.contains("oculto")) {
          const pre = $("reg-texto");
          pre.textContent += linea + "\n";
          pre.scrollTop = pre.scrollHeight;
        }
      }
    } else if (tipo === "aviso") {
      mostrarAviso(datos.titulo || "Audiolector", datos.mensaje || "");
    } else if (tipo === "acceso") {
      state.accesoEstado = { ok: !!datos.ok, mensaje: datos.mensaje || "" };
      if (state.pestana === "ajustes") renderAjustes();
    } else if (tipo === "paquete") {
      if (!datos.ok) {
        mostrarAviso(
          "Audiolector",
          "No pude preparar la lectura para el celular.\n\n" + (datos.error || "")
        );
      } else {
        abrirConfirmar({
          titulo: "Listo para el celular",
          nombre: datos.titulo || "",
          lineas: datos.lineas || [],
          icono: "celular",
          iconoClase: "ic-acento",
          accion: "Mostrar en la carpeta",
          otro: "Listo",
          alConfirmar: () => api && api.mostrar_en_carpeta(datos.ruta),
          extraAccion: "Pasar ahora por Wi-Fi (QR)",
          alExtra: () => iniciarWifiModal(datos.carpeta || "", datos.titulo || "", datos.ruta || ""),
        });
      }
    } else if (tipo === "wifi") {
      if ($("modal-celular").classList.contains("oculto")) return;
      const st = datos.estado || "";
      if (st === "preparando") {
        $("cel-wifi-cargando").classList.remove("oculto");
        $("cel-wifi-cargando-txt").textContent = datos.detalle || "Empaquetando lectura…";
        $("cel-wifi-listo").classList.add("oculto");
        $("cel-wifi-error").classList.add("oculto");
      } else if (st === "listo") {
        $("cel-wifi-cargando").classList.add("oculto");
        $("cel-wifi-error").classList.add("oculto");
        $("cel-qr-box").innerHTML = datos.svg_qr || "";
        $("cel-wifi-url").textContent = datos.url || "";
        $("cel-wifi-meta").textContent = `${datos.nombre || ""} · ${datos.peso || ""}` +
          (datos.reutilizado ? " (paquete ya listo)" : "");
        $("cel-wifi-listo").classList.remove("oculto");
      } else if (st === "descargando") {
        const pct = Math.round((datos.progreso || 0) * 100);
        $("cel-wifi-prog").classList.remove("oculto");
        $("cel-wifi-barra").style.width = `${pct}%`;
        $("cel-wifi-estado").textContent = `Descargando en el celular: ${pct} % (${datos.enviados || ""} / ${datos.total || ""})`;
      } else if (st === "completado") {
        $("cel-wifi-prog").classList.remove("oculto");
        $("cel-wifi-barra").style.width = "100%";
        $("cel-wifi-estado").textContent = "Ya bajó a tu celular ✓ · Abre Audiolector allá › + Agregar lectura › Recientes (o Descargas).";
      } else if (st === "error") {
        $("cel-wifi-cargando").classList.add("oculto");
        $("cel-wifi-listo").classList.add("oculto");
        $("cel-wifi-error").textContent = datos.error || "No se pudo abrir la transferencia Wi-Fi.";
        $("cel-wifi-error").classList.remove("oculto");
      }
    }
  };

  // ============================================================ Listeners globales
  function wireStaticEvents() {
    if (staticWired) return;
    staticWired = true;

    $("sidebar-brand-mark").innerHTML = ICONS.onda;
    $("btn-sidebar-toggle").innerHTML = ICONS.panel;
    $("nav-ic-leer").innerHTML = ICONS.navLeer;
    $("nav-ic-lecturas").innerHTML = ICONS.navBiblio;
    $("nav-ic-ajustes").innerHTML = ICONS.navAjustes;

    $("lec-lupa-ic").innerHTML = ICONS.lupa;
    $("lec-buscar-limpiar").innerHTML = ICONS.equis;
    $("etq-ic").innerHTML = ICONS.etiqueta;
    $("etq-input-limpiar").innerHTML = ICONS.equis;
    $("ren-ic").innerHTML = ICONS.lapiz;
    $("ren-input-limpiar").innerHTML = ICONS.equis;
    $("reg-cerrar-x").innerHTML = ICONS.equis;
    $("cel-cerrar-x").innerHTML = ICONS.equis;
    $("drop-overlay-ic").innerHTML = ICONS.doc;

    // Restaurar estado plegado de la barra lateral sin parpadeo inicial
    try {
      state.sidebarPlegada = localStorage.getItem("audiolector_sidebar_plegada") === "1";
    } catch (_) {}
    aplicarEstadoSidebar();
    document.documentElement.classList.remove("sb-collapsed-init");

    $("btn-sidebar-toggle").addEventListener("click", () => {
      state.sidebarPlegada = !state.sidebarPlegada;
      aplicarEstadoSidebar();
      try {
        localStorage.setItem("audiolector_sidebar_plegada", state.sidebarPlegada ? "1" : "0");
      } catch (_) {}
    });

    // Pestañas en la barra lateral
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => irA(btn.dataset.tab));
    });

    // Estanterías en la barra lateral (clic desde cualquier pestaña lleva a Mis lecturas filtrada)
    $("sidebar-shelves-list").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-shelf-etq]");
      if (btn) alternarEtiquetaFiltro(btn.dataset.shelfEtq, true);
    });

    // Buscador de Mis lecturas (filtrado instantáneo en memoria)
    const bus = $("lec-buscar");
    bus.addEventListener("input", () => {
      state.busqueda = bus.value.trim();
      renderLecturas(false);
      renderPie();
    });
    bus.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && bus.value) {
        e.stopPropagation();
        bus.value = "";
        state.busqueda = "";
        renderLecturas(false);
        renderPie();
      }
    });
    $("lec-buscar-limpiar").addEventListener("click", () => {
      bus.value = "";
      state.busqueda = "";
      renderLecturas(false);
      renderPie();
      bus.focus();
    });

    // Segmentado de filtros
    $("lec-filtro").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-filtro]");
      if (!btn || btn.dataset.filtro === state.filtro) return;
      state.filtro = btn.dataset.filtro;
      renderLecturas(false);
      renderPie();
    });

    // Barra de estantería activa ("Ver todas")
    $("lec-estante-bar").addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-quitar-estante]");
      if (btn) {
        state.etiqueta = null;
        renderSidebar();
        renderLecturas(false);
        renderPie();
      }
    });

    // Delegación única para TODAS las acciones de filas en Mis lecturas
    $("lec-lista").addEventListener("click", (e) => {
      const chip = e.target.closest("button[data-chip-etq]");
      if (chip) {
        alternarEtiquetaFiltro(chip.dataset.chipEtq, false);
        return;
      }
      const btn = e.target.closest("button[data-accion]");
      if (!btn) return;
      const fila = btn.closest(".fila-lectura");
      if (!fila) return;
      const carpeta = fila.dataset.carpeta;
      const d = buscarLecturaPorCarpeta(carpeta);
      if (!d) return;
      const acc = btn.dataset.accion;
      if (acc === "escuchar") abrirLectura(d.visor);
      else if (acc === "celular") llevarAlCelular(d.carpeta, d.titulo);
      else if (acc === "etiquetas") abrirModalEtiquetas(d.carpeta);
      else if (acc === "carpeta") api && api.mostrar_en_carpeta(d.mp3 || d.visor);
      else if (acc === "borrar") iniciarBorrado(d.carpeta);
      else if (acc === "renombrar") abrirModalRenombrar(d.carpeta);
    });

    $("lec-lista").addEventListener("dblclick", (e) => {
      const tit = e.target.closest("[data-accion='titulo']");
      if (!tit) return;
      const fila = tit.closest(".fila-lectura");
      if (fila) abrirModalRenombrar(fila.dataset.carpeta);
    });

    // Modal Etiquetas
    $("etq-input").addEventListener("input", renderListaEtiquetasModal);
    $("etq-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        agregarEtiquetaDesdeInput();
      } else if (e.key === "Escape") {
        e.preventDefault();
        cerrarModalEtiquetas();
      }
    });
    $("etq-input-limpiar").addEventListener("click", () => {
      $("etq-input").value = "";
      renderListaEtiquetasModal();
      $("etq-input").focus();
    });
    $("etq-lista").addEventListener("click", (e) => {
      const crear = e.target.closest("[data-etq-crear]");
      if (crear) {
        agregarEtiquetaDesdeInput();
        return;
      }
      const tog = e.target.closest("[data-etq-toggle]");
      if (tog) {
        alternarEtiquetaEnLectura(tog.dataset.etqToggle);
      }
    });
    $("etq-cerrar").addEventListener("click", cerrarModalEtiquetas);

    // Modal Renombrar
    $("ren-input").addEventListener("input", () => {
      $("ren-input-limpiar").classList.toggle("oculto", !$("ren-input").value);
    });
    $("ren-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        guardarRenombrar();
      } else if (e.key === "Escape") {
        e.preventDefault();
        cerrarModalRenombrar();
      }
    });
    $("ren-input-limpiar").addEventListener("click", () => {
      $("ren-input").value = "";
      $("ren-input-limpiar").classList.add("oculto");
      $("ren-input").focus();
    });
    $("ren-sugerencias").addEventListener("click", (e) => {
      const b = e.target.closest("[data-sug]");
      if (!b) return;
      const inp = $("ren-input");
      inp.value = b.dataset.sug;
      $("ren-input-limpiar").classList.remove("oculto");
      inp.focus();
      inp.select();
    });
    $("ren-cancelar").addEventListener("click", cerrarModalRenombrar);
    $("ren-guardar").addEventListener("click", guardarRenombrar);

    // Modal Registro
    $("reg-cerrar").addEventListener("click", cerrarModalRegistro);
    $("reg-cerrar-x").addEventListener("click", cerrarModalRegistro);
    $("reg-copiar").addEventListener("click", () => {
      copiar($("reg-texto").textContent, "Registro copiado");
    });

    // Modal Llevar al celular (Wi-Fi local + Nube)
    $("cel-cerrar").addEventListener("click", cerrarModalCelular);
    $("cel-cerrar-x").addEventListener("click", cerrarModalCelular);
    $("cel-volver").addEventListener("click", () => {
      if (api && typeof api.detener_wifi_local === "function") api.detener_wifi_local();
      $("cel-wifi").classList.add("oculto");
      $("cel-volver").classList.add("oculto");
      $("cel-elegir").classList.remove("oculto");
    });
    $("cel-op-wifi").addEventListener("click", () => {
      if (!celularCtx) return;
      iniciarWifiModal(celularCtx.carpeta, celularCtx.titulo);
    });
    $("cel-op-nube").addEventListener("click", () => {
      if (!celularCtx) return;
      const { carpeta, titulo } = celularCtx;
      cerrarModalCelular();
      llevarAlCelularNube(carpeta, titulo);
    });
    $("cel-wifi-copiar").addEventListener("click", () => {
      const u = $("cel-wifi-url").textContent.trim();
      if (u) copiar(u, "Dirección Wi-Fi copiada");
    });

    // Cerrar modales al hacer clic fuera
    for (const [id, fn] of [
      ["modal-etiquetas", cerrarModalEtiquetas],
      ["modal-renombrar", cerrarModalRenombrar],
      ["modal-celular", cerrarModalCelular],
      ["modal-confirmar", cerrarConfirmar],
      ["modal-registro", cerrarModalRegistro],
    ]) {
      $(id).addEventListener("click", (e) => {
        if (e.target.id === id) fn();
      });
    }

    // Atajos globales de teclado
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "f") {
        e.preventDefault();
        irA("lecturas");
        if ((state.lecturasData.lecturas || []).length) {
          const inp = $("lec-buscar");
          inp.focus();
          inp.select();
        }
        return;
      }
      if (e.key === "Escape") {
        if (!$("modal-confirmar").classList.contains("oculto")) cerrarConfirmar();
        else if (!$("modal-celular").classList.contains("oculto")) cerrarModalCelular();
        else if (!$("modal-etiquetas").classList.contains("oculto")) cerrarModalEtiquetas();
        else if (!$("modal-renombrar").classList.contains("oculto")) cerrarModalRenombrar();
        else if (!$("modal-registro").classList.contains("oculto")) cerrarModalRegistro();
      } else if (e.key === "Enter") {
        // Por seguridad, igual que en ventana.py: en confirmaciones peligrosas Enter cancela
        if (!$("modal-confirmar").classList.contains("oculto") && state.confirmarPeligro) {
          e.preventDefault();
          cerrarConfirmar();
        }
      }
    });

    // Indicador visual al arrastrar archivos sobre la ventana
    window.addEventListener("dragenter", (e) => {
      e.preventDefault();
      if (state.leer && state.leer.estado === "trabajando") return;
      dragDepth++;
      $("drop-overlay").classList.remove("oculto");
    });
    window.addEventListener("dragover", (e) => {
      e.preventDefault();
    });
    window.addEventListener("dragleave", (e) => {
      e.preventDefault();
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) $("drop-overlay").classList.add("oculto");
    });
    window.addEventListener("drop", (e) => {
      e.preventDefault();
      dragDepth = 0;
      $("drop-overlay").classList.add("oculto");
    });

    // Al volver del navegador a Audiolector: actualizar avances y notas sin bloquear
    window.addEventListener("focus", () => {
      if (api && state.pestana === "lecturas") {
        api.al_volver_foco().catch(() => {});
      }
    });

    // Si el tema está en "sistema", seguir cambios de Windows en vivo
    if (window.matchMedia) {
      const mq = window.matchMedia("(prefers-color-scheme: dark)");
      mq.addEventListener("change", () => {
        if (state.cfg.tema === "sistema") {
          aplicarTema("sistema", mq.matches ? "oscuro" : "claro");
        }
      });
    }
  }

  // ============================================================ Arranque
  async function boot() {
    wireStaticEvents();
    api = window.pywebview && window.pywebview.api;
    if (!api) return;
    try {
      const init = await api.get_initial_state();
      state.cfg = init.cfg || {};
      state.voces = init.voces || { es: [], en: [] };
      state.acentos = init.acentos || [];
      state.cuanto = init.cuanto || [];
      state.temas = init.temas || [];
      state.motoresPdf = init.motores_pdf || [];
      state.idiomasOcr = init.idiomas_ocr || [];
      state.filtros = init.filtros || [];
      state.queSeSalta = init.que_se_salta || [];
      state.largoEtiqueta = init.largo_etiqueta || 30;
      state.largoNombre = init.largo_nombre || 140;
      state.leer = init.leer;
      state.lecturasData = init.lecturas || state.lecturasData;
      state.lecturasVersion += 1;
      state.ajustes = init.ajustes;
      state.registro = init.registro || [];

      aplicarTema(state.cfg.tema, init.tema_efectivo);
      renderSidebar();
      renderLeer();
      renderPie();
    } catch (err) {
      mostrarAviso("Audiolector", "Error inicializando la interfaz: " + String(err));
    }
  }

  // Pintar iconos y estado base de la barra lateral en el primer fotograma (antes de pywebviewready)
  wireStaticEvents();

  if (window.pywebview && window.pywebview.api) {
    boot();
  } else {
    window.addEventListener("pywebviewready", boot, { once: true });
  }
})();
