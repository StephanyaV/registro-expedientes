// Todo dato que viene del servidor se inserta con textContent, nunca innerHTML,
// como defensa en profundidad contra XSS aunque el backend ya restringe caracteres.

// ─── Constantes ──────────────────────────────────────────────────────────────

const MESES = [
  "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
  "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
];

// Estado global de la vista mensual (inicializado al mes/año actual)
const _hoyInit = new Date();
let mesVista = _hoyInit.getMonth() + 1;  // 1–12
let anioVista = _hoyInit.getFullYear();

// ─── Utilidades de red ────────────────────────────────────────────────────────

function leerCookie(nombre) {
  const match = document.cookie.match(new RegExp("(^|;\\s*)" + nombre + "=([^;]+)"));
  return match ? decodeURIComponent(match[2]) : null;
}

let _refreshPromise = null;

async function _refrescarSesion() {
  if (!_refreshPromise) {
    _refreshPromise = fetch("/api/auth/refresh", {
      method: "POST",
      credentials: "include",
    })
      .then((r) => r.ok)
      .catch(() => false)
      .finally(() => {
        _refreshPromise = null;
      });
  }
  return _refreshPromise;
}

async function apiFetch(url, opciones = {}, _reintentado = false) {
  const csrf = leerCookie("csrf_token");
  const headers = { "Content-Type": "application/json", ...(opciones.headers || {}) };
  if (csrf && opciones.method && opciones.method !== "GET") {
    headers["X-CSRF-Token"] = csrf;
  }
  const resp = await fetch(url, { credentials: "include", ...opciones, headers });
  if (resp.status === 401) {
    if (!_reintentado) {
      const ok = await _refrescarSesion();
      if (ok) return apiFetch(url, opciones, true);
    }
    window.location.href = "/index.html";
    throw new Error("Sesión expirada");
  }
  return resp;
}

function debounce(fn, delay = 300) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), delay);
  };
}

function formatearErrorApi(data, fallback) {
  if (!data || !data.detail) return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail
      .map((err) => {
        const msg = err.msg ? err.msg.replace(/^Value error,\s*/i, "") : "";
        return msg || fallback;
      })
      .join(" · ");
  }
  return fallback;
}

// ─── Utilidades de DOM ────────────────────────────────────────────────────────

function celda(texto) {
  const td = document.createElement("td");
  td.textContent = texto ?? "";
  return td;
}

function badgeEstatus(estatus) {
  const span = document.createElement("span");
  span.className = "badge badge-" + estatus;
  span.textContent = estatus.replace("_", " ");
  return span;
}

// ─── Navegación mensual ───────────────────────────────────────────────────────

function poblarSelectorMes() {
  const select = document.getElementById("f-mes");
  if (!select) return;
  select.innerHTML = "";
  const hoy = new Date();
  for (let i = 0; i < 24; i++) {
    const d = new Date(hoy.getFullYear(), hoy.getMonth() - i, 1);
    const m = d.getMonth() + 1;
    const a = d.getFullYear();
    const opt = document.createElement("option");
    opt.value = `${a}-${m}`;
    opt.textContent = `${MESES[m - 1]} ${a}`;
    select.appendChild(opt);
  }
}

function actualizarNavMes() {
  document.getElementById("label-mes-actual").textContent =
    `${MESES[mesVista - 1]} ${anioVista}`;

  const fMes = document.getElementById("f-mes");
  if (fMes) {
    const val = `${anioVista}-${mesVista}`;
    const existeOpcion = Array.from(fMes.options).some(o => o.value === val);
    if (existeOpcion) fMes.value = val;
  }

  const hoy = new Date();
  const esMesActual =
    mesVista === hoy.getMonth() + 1 && anioVista === hoy.getFullYear();
  document.getElementById("btn-mes-siguiente").disabled = esMesActual;
}

function irMesAnterior() {
  mesVista--;
  if (mesVista < 1) { mesVista = 12; anioVista--; }
  actualizarNavMes();
  cargarTabla();
  cargarResumen();
}

function irMesSiguiente() {
  const hoy = new Date();
  if (mesVista === hoy.getMonth() + 1 && anioVista === hoy.getFullYear()) return;
  mesVista++;
  if (mesVista > 12) { mesVista = 1; anioVista++; }
  actualizarNavMes();
  cargarTabla();
  cargarResumen();
}

// ─── Dashboard: resumen mensual ───────────────────────────────────────────────

async function cargarResumen() {
  const params = new URLSearchParams({ mes: mesVista, anio: anioVista });
  const resp = await apiFetch("/api/dashboard/resumen?" + params.toString());
  if (!resp.ok) return;
  const data = await resp.json();

  const cont = document.getElementById("tarjetas-resumen");
  cont.innerHTML = "";

  _agregarTarjeta(cont, data.total, `Total · ${data.nombre_mes} ${data.anio}`);
}

function _agregarTarjeta(contenedor, valor, etiqueta, claseExtra = "") {
  const tarjeta = document.createElement("div");
  tarjeta.className = "tarjeta" + (claseExtra ? " " + claseExtra : "");
  const valEl = document.createElement("div");
  valEl.className = "valor";
  valEl.textContent = valor;
  const labEl = document.createElement("div");
  labEl.className = "etiqueta";
  labEl.textContent = etiqueta;
  tarjeta.append(valEl, labEl);
  contenedor.appendChild(tarjeta);
}

// ─── Tabla de expedientes ─────────────────────────────────────────────────────

async function cargarTabla() {
  const params = new URLSearchParams();
  params.set("mes", mesVista);
  params.set("anio", anioVista);

  const q = document.getElementById("f-buscar").value.trim();
  const carpeta = document.getElementById("f-carpeta").value.trim();
  const etapa = document.getElementById("f-etapa-procesal").value;

  if (q) params.set("q", q);
  if (carpeta) params.set("carpeta", carpeta);
  if (etapa) params.set("etapa_procesal", etapa);

  const resp = await apiFetch("/api/expedientes?" + params.toString());
  const tbody = document.getElementById("tabla-body");
  tbody.innerHTML = "";
  if (!resp.ok) return;
  const filas = await resp.json();

  if (filas.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 10;
    td.className = "empty-state";
    td.textContent = `Sin expedientes en ${MESES[mesVista - 1]} ${anioVista}.`;
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }

  const primerDiaMes = new Date(anioVista, mesVista - 1, 1);
  const fragment = document.createDocumentFragment();

  for (const f of filas) {
    const tr = document.createElement("tr");

    if (f.tipo_documento && f.tipo_documento !== "expediente") {
      tr.className = "tipo-" + f.tipo_documento;
    }

    const fechaExp = new Date(f.fecha + "T00:00:00");
    if (fechaExp < primerDiaMes) {
      tr.classList.add("arrastrado");
    }

    const tdEstatus = document.createElement("td");
    tdEstatus.appendChild(badgeEstatus(f.estatus));

    tr.append(
      celda(f.numero_expediente),
      celda(f.carpeta ? f.carpeta.charAt(0).toUpperCase() + f.carpeta.slice(1) : ""),
      celda(f.etapa_procesal || ""),
      celda(f.exh_oficio || ""),
      celda(f.asunto),
      tdEstatus,
      celda(f.notas),
      celda(f.folio),
      celda(f.fecha)
    );

    const tdAcciones = document.createElement("td");
    const btnEditar = document.createElement("button");
    btnEditar.className = "btn-secundario";
    btnEditar.textContent = "Editar";
    btnEditar.onclick = () => abrirModal(f);
    tdAcciones.appendChild(btnEditar);
    tr.appendChild(tdAcciones);

    fragment.appendChild(tr);
  }
  tbody.appendChild(fragment);
}

// ─── Modal de alta / edición ──────────────────────────────────────────────────

function abrirModal(registro) {
  const modalError = document.getElementById("modal-error");
  if (modalError) modalError.textContent = "";

  const modalTitulo = document.getElementById("modal-titulo");
  if (modalTitulo) {
    modalTitulo.textContent = registro ? "Editar expediente" : "Nuevo expediente";
  }

  const btnEliminar = document.getElementById("btn-eliminar");
  if (btnEliminar) {
    if (registro) {
      btnEliminar.classList.remove("oculto");
      btnEliminar.onclick = () => eliminarExpediente(registro.id, registro.numero_expediente);
    } else {
      btnEliminar.classList.add("oculto");
    }
  }

  const setVal = (id, val) => {
    const el = document.getElementById(id);
    if (el) el.value = val;
  };

  setVal("e-id", registro?.id || "");
  setVal("e-numero", registro?.numero_expediente || "");
  setVal("e-carpeta", registro?.carpeta || "");
  setVal("e-tipo", registro?.tipo_documento || "expediente");
  setVal("e-etapa", registro?.etapa_procesal || "");
  setVal("e-exh-oficio", registro?.exh_oficio || "");
  setVal("e-asunto", registro?.asunto || "");
  setVal("e-notas", registro?.notas || "");
  setVal("e-folio", registro?.folio || "");
  setVal("e-estatus", registro?.estatus || "pendiente");

  const eFecha = document.getElementById("e-fecha");
  if (eFecha) {
    if (registro?.fecha) {
      eFecha.value = registro.fecha;
    } else {
      const m = String(mesVista).padStart(2, "0");
      eFecha.value = `${anioVista}-${m}-01`;
    }
  }

  const modalFondo = document.getElementById("modal-fondo");
  if (modalFondo) modalFondo.classList.add("abierto");
}

function cerrarModal() {
  const modalFondo = document.getElementById("modal-fondo");
  if (modalFondo) modalFondo.classList.remove("abierto");
}

async function eliminarExpediente(id, numero) {
  if (!confirm(`¿Estás seguro de que deseas eliminar el expediente ${numero}?`)) {
    return;
  }
  const errorEl = document.getElementById("modal-error");
  const btnEliminar = document.getElementById("btn-eliminar");
  errorEl.textContent = "";
  if (btnEliminar) {
    btnEliminar.disabled = true;
    btnEliminar.textContent = "Eliminando…";
  }

  try {
    const resp = await apiFetch(`/api/expedientes/${id}`, { method: "DELETE" });
    if (resp.ok) {
      cerrarModal();
      cargarTabla();
      cargarResumen();
    } else {
      const data = await resp.json().catch(() => ({}));
      errorEl.textContent = formatearErrorApi(data, "Error al eliminar el expediente.");
    }
  } catch (err) {
    if (err.message !== "Sesión expirada") {
      errorEl.textContent = "No se pudo conectar con el servidor.";
    }
  } finally {
    if (btnEliminar) {
      btnEliminar.disabled = false;
      btnEliminar.textContent = "Eliminar";
    }
  }
}

// ─── Eventos ──────────────────────────────────────────────────────────────────

document.getElementById("btn-nuevo").onclick = () => abrirModal(null);
document.getElementById("btn-cancelar").onclick = cerrarModal;
document.getElementById("btn-filtrar").onclick = cargarTabla;
document.getElementById("btn-mes-anterior").onclick = irMesAnterior;
document.getElementById("btn-mes-siguiente").onclick = irMesSiguiente;

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") cerrarModal();
});
document.getElementById("modal-fondo").addEventListener("click", (e) => {
  if (e.target.id === "modal-fondo") cerrarModal();
});

document.getElementById("f-mes").addEventListener("change", (e) => {
  if (!e.target.value) return;
  const [a, m] = e.target.value.split("-").map(Number);
  anioVista = a;
  mesVista = m;
  actualizarNavMes();
  cargarTabla();
  cargarResumen();
});

const cargarTablaDebounced = debounce(cargarTabla, 300);
document.getElementById("f-buscar").addEventListener("input", cargarTablaDebounced);
document.getElementById("f-carpeta").addEventListener("input", cargarTablaDebounced);
document.getElementById("f-etapa-procesal").addEventListener("change", cargarTabla);

document.getElementById("f-buscar").addEventListener("keydown", (e) => {
  if (e.key === "Enter") cargarTabla();
});
document.getElementById("f-carpeta").addEventListener("keydown", (e) => {
  if (e.key === "Enter") cargarTabla();
});

document.getElementById("e-etapa").addEventListener("change", (e) => {
  if (e.target.value === "Archivado") {
    document.getElementById("e-estatus").value = "finalizado";
  }
});

document.getElementById("form-expediente").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("modal-error");
  const btnGuardar = document.getElementById("btn-guardar");
  errorEl.textContent = "";

  const id = document.getElementById("e-id").value;
  const payload = {
    numero_expediente: document.getElementById("e-numero")?.value || "",
    carpeta: document.getElementById("e-carpeta")?.value || "",
    tipo_documento: document.getElementById("e-tipo")?.value || "expediente",
    etapa_procesal: document.getElementById("e-etapa")?.value || null,
    exh_oficio: document.getElementById("e-exh-oficio")?.value || null,
    asunto: document.getElementById("e-asunto")?.value || null,
    notas: document.getElementById("e-notas")?.value || null,
    folio: document.getElementById("e-folio")?.value || null,
    estatus: document.getElementById("e-estatus")?.value || "pendiente",
    estatus_detalle: null,
    fecha: document.getElementById("e-fecha")?.value || "",
  };

  const url = id ? `/api/expedientes/${id}` : "/api/expedientes";
  const method = id ? "PUT" : "POST";

  if (btnGuardar) {
    btnGuardar.disabled = true;
    btnGuardar.textContent = "Guardando…";
  }

  try {
    const resp = await apiFetch(url, { method, body: JSON.stringify(payload) });
    if (resp.ok) {
      cerrarModal();
      cargarTabla();
      cargarResumen();
    } else {
      const data = await resp.json().catch(() => ({}));
      errorEl.textContent = formatearErrorApi(data, "Error al guardar el expediente.");
    }
  } catch (err) {
    if (err.message !== "Sesión expirada") {
      errorEl.textContent = "No se pudo conectar con el servidor.";
    }
  } finally {
    if (btnGuardar) {
      btnGuardar.disabled = false;
      btnGuardar.textContent = "Guardar";
    }
  }
});

document.getElementById("btn-logout").onclick = async () => {
  await apiFetch("/api/auth/logout", { method: "POST" });
  window.location.href = "/index.html";
};

// ─── Inicialización ───────────────────────────────────────────────────────────

poblarSelectorMes();
actualizarNavMes();
cargarResumen();
cargarTabla();
