const state = {
  user: null,
  view: "login",
  authMode: "login",
  receipts: [],
  dashboard: { total: 0, receipt_count: 0, months: [], categories: [] },
  query: "",
  selected: null,
  imageTab: "restored",
  error: "",
  busy: false,
  urls: [],
  mediaToken: 0,
  media: {},
  filters: { from: "", to: "" },
  draftCategory: "Sin categoría",
};

const app = document.getElementById("app");
const categories = [
  "Sin categoría", "Alimentación", "Transporte", "Vivienda", "Salud",
  "Educación", "Servicios", "Entretenimiento", "Compras", "Otros",
];

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[char]));
}

function money(value) {
  if (value == null || value === "") return "—";
  const number = Number(value);
  const digits = Math.abs(number - Math.round(number)) < 0.001 ? 0 : 2;
  return new Intl.NumberFormat("es-CL", {
    style: "currency",
    currency: "CLP",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(number);
}

function percent(value) {
  if (value == null || Number.isNaN(Number(value))) return "—";
  return `${Math.round(Number(value) * 100)}%`;
}

function dateLabel(value) {
  if (!value) return "—";
  const [year, month, day] = String(value).slice(0, 10).split("-");
  if (!day) return esc(value);
  return `${day}-${month}-${year}`;
}

function detailMessage(data) {
  if (!data) return "";
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail) && data.detail[0]) return data.detail[0].msg || "Datos inválidos";
  return "";
}

async function api(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = localStorage.getItem("se_token");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body = options.body;
  if (body && !(body instanceof FormData) && typeof body !== "string") {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(body);
  }
  const response = await fetch(path, { method: options.method || "GET", headers, body });
  if (response.status === 204) return null;
  const text = await response.text();
  let data = null;
  if (text) {
    try { data = JSON.parse(text); } catch { data = { detail: text }; }
  }
  if (!response.ok) {
    if (response.status === 401 && !path.endsWith("/login") && !path.endsWith("/register")) {
      localStorage.removeItem("se_token");
      state.user = null;
      state.view = "login";
      render();
    }
    throw new Error(detailMessage(data) || "No se pudo completar la operación");
  }
  return data;
}

function revokeUrls() {
  for (const url of state.urls) URL.revokeObjectURL(url);
  state.urls = [];
  state.media = {};
}

function filteredReceipts() {
  const query = state.query.trim().toLowerCase();
  if (!query) return state.receipts;
  return state.receipts.filter((receipt) =>
    [receipt.merchant, receipt.rut, receipt.folio, receipt.category, receipt.original_filename, receipt.owner_email]
      .join(" ")
      .toLowerCase()
      .includes(query)
  );
}

function banner() {
  if (!state.error) return "";
  return `<div class="banner">${esc(state.error)}</div>`;
}

function loginView() {
  const register = state.authMode === "register";
  return `
    <section class="login">
      <div class="intro">
        <div>
          <div class="brand-mark"><div class="mark">S</div><div>SmartExpense<strong>Reconstrucción de boletas</strong></div></div>
          <h1>La boleta dañada vuelve a tener su formato y sus montos.</h1>
          <p>Suba la foto, recupere las zonas deterioradas y descargue un PDF con la misma disposición del original, más un Excel listo para auditoría.</p>
          <ol class="steps">
            <li><span>1</span><div>Se endereza la foto y se restauran manchas, pliegues y rayas.</div></li>
            <li><span>2</span><div>OCR y un modelo de dígitos leen RUT, fecha, ítems y totales.</div></li>
            <li><span>3</span><div>El PDF guarda la imagen restaurada y, en una segunda hoja, los datos y lo inferido.</div></li>
          </ol>
        </div>
        <p>Documento de apoyo contable. No reemplaza la boleta tributaria original.</p>
      </div>
      <div class="panel">
        <div class="card">
          ${banner()}
          <h2>${register ? "Crear cuenta" : "Entrar"}</h2>
          <p class="muted">${register ? "La cuenta queda asociada a sus boletas y reportes." : "Use su cuenta para cargar boletas y exportar la auditoría."}</p>
          <form id="auth-form">
            ${register ? `<label>Nombre<input name="name" required minlength="2" autocomplete="name"></label>` : ""}
            <label>Correo<input name="email" type="email" required autocomplete="username"></label>
            <label>Contraseña<input name="password" type="password" required minlength="8" autocomplete="${register ? "new-password" : "current-password"}"></label>
            <button class="primary" type="submit" ${state.busy ? "disabled" : ""}>${state.busy ? "Espere…" : register ? "Crear cuenta" : "Ingresar"}</button>
          </form>
          <p><button class="text-btn" type="button" data-action="auth-mode">${register ? "Ya tengo cuenta" : "Crear una cuenta"}</button></p>
          <div class="demo">Cuenta de demostración<br><strong>demo@smartexpense.local</strong><br>Demo1234!</div>
        </div>
      </div>
    </section>`;
}

function shell(content) {
  const user = state.user;
  const item = (view, label) =>
    `<button type="button" data-action="go" data-view="${view}" class="${state.view === view ? "active" : ""}">${label}</button>`;
  return `
    <div class="app">
      <aside>
        <div class="brand-mark"><div class="mark">S</div><div>SmartExpense<strong>AI</strong></div></div>
        <nav class="nav">
          ${item("home", "Panel de gastos")}
          ${item("upload", "Nueva boleta")}
          ${item("audit", "Auditoría Excel")}
        </nav>
        ${state.busy ? '<div class="busy" role="status">Trabajando en la boleta…</div>' : ""}
        <div class="userbox">
          <strong>${esc(user.name)}</strong>
          <span>${esc(user.email)}</span>
          ${user.role === "admin" ? "<small>Rol auditor</small>" : ""}
          <button type="button" data-action="logout">Cerrar sesión</button>
        </div>
      </aside>
      <main>${content}</main>
    </div>`;
}

function receiptRowsHtml(admin) {
  const rows = filteredReceipts();
  if (!rows.length) {
    return `<tr><td colspan="${admin ? 9 : 8}" class="empty">Todavía no hay boletas${state.query ? " con ese criterio" : ""}. Cargue una foto o PDF.</td></tr>`;
  }
  return rows.map((receipt) => `
        <tr>
          <td><strong>${esc(receipt.merchant || "Sin comercio")}</strong><br><span class="muted">${esc(receipt.original_filename)}</span></td>
          ${admin ? `<td>${esc(receipt.owner_email || "—")}</td>` : ""}
          <td>${dateLabel(receipt.issued_on)}</td>
          <td><span class="pill">${esc(receipt.category || "Sin categoría")}</span></td>
          <td>${esc(receipt.rut || "—")}</td>
          <td>${money(receipt.total)}</td>
          <td>${percent(receipt.confidence)}<span class="meter"><i style="width:${Math.round((receipt.confidence || 0) * 100)}%"></i></span></td>
          <td>${receipt.status === "error" ? '<span class="pill bad">Error</span>' : (receipt.inferred_fields || []).length ? '<span class="pill warn">Inferida</span>' : '<span class="pill">Leída</span>'}</td>
          <td class="row-actions">
            <button class="ghost" type="button" data-action="open" data-id="${receipt.id}">Abrir</button>
          </td>
        </tr>`).join("");
}

function monthlyChart() {
  const months = state.dashboard.months || [];
  const max = Math.max(1, ...months.map((item) => Number(item.total) || 0));
  if (!months.length) return '<p class="empty">Los gastos mensuales aparecerán al registrar boletas.</p>';
  return `<div class="bar-chart">${months.map((item) => {
    const height = Math.round(((Number(item.total) || 0) / max) * 100);
    const label = new Intl.DateTimeFormat("es-CL", { month: "short" })
      .format(new Date(`${item.month}-01T12:00:00`)).replace(".", "");
    return `<div class="bar-item" title="${esc(item.month)}: ${esc(money(item.total))}">
      <strong>${money(item.total)}</strong><span class="bar-track"><i style="height:${height}%"></i></span>
      <small>${esc(label)}</small></div>`;
  }).join("")}</div>`;
}

function categoryChart() {
  const categoriesSummary = state.dashboard.categories || [];
  const max = Math.max(1, ...categoriesSummary.map((item) => Number(item.total) || 0));
  if (!categoriesSummary.length) return '<p class="empty">Aún no hay gastos categorizados.</p>';
  return `<div class="category-chart">${categoriesSummary.map((item) => {
    const width = Math.round(((Number(item.total) || 0) / max) * 100);
    return `<div class="category-row"><div><strong>${esc(item.category)}</strong><span>${money(item.total)}</span></div>
      <span class="category-track"><i style="width:${width}%"></i></span></div>`;
  }).join("")}</div>`;
}

function homeView() {
  const processed = state.receipts.filter((item) => item.status === "processed");
  const confidence = processed.length
    ? processed.reduce((sum, item) => sum + (Number(item.confidence) || 0), 0) / processed.length
    : null;
  const inferred = state.receipts.filter((item) => (item.inferred_fields || []).length).length;
  const admin = state.user.role === "admin";
  const body = receiptRowsHtml(admin);
  return shell(`
    <div class="page-head">
      <div>
        <h1>Resumen de gastos</h1>
        <p class="muted">Consulte la evolución mensual, distribución por categoría y el historial de boletas registradas.</p>
      </div>
      <button class="primary" type="button" data-action="go" data-view="upload">Nueva boleta</button>
    </div>
    ${banner()}
    <section class="stats">
      <article class="stat"><span class="muted">Gasto registrado</span><b>${money(state.dashboard.total)}</b></article>
      <article class="stat"><span class="muted">Boletas con monto</span><b>${state.dashboard.receipt_count}</b></article>
      <article class="stat"><span class="muted">Confianza media OCR</span><b>${percent(confidence)}</b></article>
      <article class="stat"><span class="muted">Con campos inferidos</span><b>${inferred}</b></article>
    </section>
    <section class="charts">
      <article class="sheet"><h2>Gastos por mes</h2><p class="muted">Últimos seis meses</p>${monthlyChart()}</article>
      <article class="sheet"><h2>Distribución por categoría</h2><p class="muted">Según las boletas registradas</p>${categoryChart()}</article>
    </section>
    <div class="toolbar">
      <input id="search" type="search" placeholder="Buscar comercio, RUT o folio" value="${esc(state.query)}">
    </div>
    <div class="table-wrap">
      <table id="receipts-table">
        <thead>
          <tr>
            <th>Comercio</th>
            ${admin ? "<th>Usuario</th>" : ""}
            <th>Fecha</th>
            <th>Categoría</th>
            <th>RUT</th>
            <th>Total</th>
            <th>Confianza</th>
            <th>Estado</th>
            <th></th>
          </tr>
        </thead>
        <tbody>${body}</tbody>
      </table>
    </div>`);
}

function uploadView() {
  return shell(`
    <div class="page-head">
      <div>
        <h1>Nueva boleta</h1>
        <p class="muted">JPG, PNG, WEBP o PDF, hasta 12 MB. Los PDF se procesan desde su primera página; el archivo original se conserva intacto.</p>
      </div>
    </div>
    ${banner()}
    <div class="split">
      <section class="sheet">
        <h2>Qué hace la plataforma</h2>
        <ol>
          <li>Endereza la imagen y mejora el contraste del papel.</li>
          <li>Detecta manchas, rasgaduras y pliegues, y reconstruye esos píxeles.</li>
          <li>Lee el texto y, en cifras dañadas, infiere el dígito o el verificador del RUT.</li>
          <li>Arma un PDF con la imagen restaurada y una nota de auditoría.</li>
          <li>Deja neto, IVA, total e ítems listos para el Excel de auditoría.</li>
        </ol>
      </section>
      <section>
        <div id="drop" class="drop">
          <div>
              <strong>${state.busy ? "Procesando la boleta…" : "Suelte la foto o PDF aquí"}</strong>
              <p class="muted">${state.busy ? "Leyendo el documento y preparando los datos." : "El OCR propone los datos; puede corregirlos después."}</p>
              <label class="upload-category">Categoría inicial<select id="upload-category">${categoryOptions(state.draftCategory)}</select></label>
            <div class="actions">
                <button class="primary" type="button" id="pick" ${state.busy ? "disabled" : ""}>Elegir archivo</button>
              <button class="ghost" type="button" id="sample" ${state.busy ? "disabled" : ""}>Usar boleta de ejemplo</button>
            </div>
              <input id="file" type="file" accept="image/png,image/jpeg,image/webp,application/pdf,.pdf" hidden>
          </div>
        </div>
      </section>
    </div>`);
}

function categoryOptions(selected) {
  const options = categories.includes(selected) ? categories : [selected, ...categories];
  return options.map((category) =>
    `<option value="${esc(category)}" ${category === selected ? "selected" : ""}>${esc(category)}</option>`
  ).join("");
}

function field(label, value, wide = false) {
  return `<div class="${wide ? "wide" : ""}"><dt>${label}</dt><dd>${value}</dd></div>`;
}

function detailView() {
  const receipt = state.selected;
  if (!receipt) return shell("<p>No hay una boleta seleccionada.</p>");
  const items = (receipt.items || []).length
    ? `<ul>${receipt.items.map((item) => `<li>${esc(item.description)} — ${money(item.amount)}</li>`).join("")}</ul>`
    : `<p class="muted">No se reconocieron ítems en columnas.</p>`;
  const lines = (receipt.lines || []).map((line) =>
    `<div class="${line.inferred ? "inferred" : ""}">${esc(line.text)}${line.inferred ? " *" : ""}</div>`
  ).join("") || `<span class="muted">Sin texto leído.</span>`;
  const inferred = (receipt.inferred_fields || []).length ? receipt.inferred_fields.map(esc).join(", ") : "ninguno";
  return shell(`
    <div class="page-head">
      <div>
        <h1>${esc(receipt.merchant || "Boleta reconstruida")}</h1>
        <p class="muted">${esc(receipt.original_filename)} · cargada ${dateLabel(receipt.created_at)}</p>
      </div>
      <div class="row-actions">
        <button class="ghost" type="button" data-action="go" data-view="home">Volver</button>
        <button class="ghost" type="button" data-action="download-original" data-id="${receipt.id}">Descargar original</button>
        <button class="primary" type="button" data-action="download-pdf" data-id="${receipt.id}" ${receipt.status === "error" ? "disabled" : ""}>Descargar PDF</button>
      </div>
    </div>
    ${banner()}
    ${receipt.error ? `<div class="banner">${esc(receipt.error)}</div>` : ""}
    <div class="detail">
      <section class="stack">
        <article class="sheet preview-box">
          <div class="tabs">
            <button type="button" data-action="image-tab" data-tab="restored" class="${state.imageTab === "restored" ? "active" : ""}">Restaurada</button>
            ${receipt.original_is_pdf ? "" : `<button type="button" data-action="image-tab" data-tab="original" class="${state.imageTab === "original" ? "active" : ""}">Original</button>`}
          </div>
          <div class="frame"><img id="receipt-photo" alt="Imagen de la boleta" hidden><p id="photo-empty" class="muted">Cargando imagen…</p></div>
        </article>
        <article class="sheet">
          <h2>PDF reconstruido</h2>
          <p class="muted">La primera hoja es la imagen restaurada. La segunda resume comercio, montos, ítems y lo que se infirió.</p>
          <iframe id="pdf-frame" title="Vista previa del PDF" hidden></iframe>
          <p id="pdf-empty" class="muted">Cargando el PDF…</p>
        </article>
      </section>
      <section class="stack">
        <article class="sheet">
          <h2>Seguimiento del gasto</h2>
          <p class="muted">Revise o corrija los campos detectados por OCR. El original descargable no se modifica.</p>
          <form id="receipt-edit" class="expense-form">
            <label>Comercio<input name="merchant" type="text" maxlength="255" value="${esc(receipt.merchant || "")}" required></label>
            <label>Fecha de compra<input name="issued_on" type="date" value="${esc(receipt.issued_on || "")}"></label>
            <label>Monto total (CLP)<input name="total" type="number" min="0" step="0.01" value="${esc(receipt.total ?? "")}"></label>
            <label>Categoría<select name="category">${categoryOptions(receipt.category || "Sin categoría")}</select></label>
            <button class="primary" type="submit">Guardar datos del gasto</button>
          </form>
        </article>
        <article class="sheet">
          <h2>Datos contables</h2>
          <dl class="fields">
            ${field("Comercio", esc(receipt.merchant || "—"), true)}
            ${field("RUT", esc(receipt.rut || "—"))}
            ${field("Folio", esc(receipt.folio || "—"))}
            ${field("Fecha", dateLabel(receipt.issued_on))}
            ${field("Neto", money(receipt.net))}
            ${field("IVA", money(receipt.tax))}
            ${field("Total", money(receipt.total))}
            ${field("Confianza", percent(receipt.confidence))}
            ${field("Daño estimado", percent(receipt.damage_ratio))}
            ${field("Campos inferidos", esc(inferred), true)}
          </dl>
        </article>
        <article class="sheet">
          <h2>Ítems</h2>
          ${items}
        </article>
      </section>
    </div>
    <article class="sheet transcript">
      <h2>Lectura línea a línea</h2>
      <pre>${lines}</pre>
    </article>`);
}

function auditView() {
  return shell(`
    <div class="page-head">
      <div>
        <h1>Auditoría</h1>
        <p class="muted">El Excel trae resumen, ítems, trazabilidad de la lectura y una nota de qué fue inferido.</p>
      </div>
    </div>
    ${banner()}
    <section class="sheet">
      <form id="audit-form" class="filters">
        <label>Desde<input type="date" name="from" value="${esc(state.filters.from)}"></label>
        <label>Hasta<input type="date" name="to" value="${esc(state.filters.to)}"></label>
        <button class="primary" type="submit">Descargar Excel</button>
      </form>
      <p class="muted">Sin fechas se exportan todas las boletas de su cuenta. La cuenta de demostración, al ser auditora, exporta las de todos los usuarios.</p>
    </section>`);
}

function render() {
  if (!state.user) app.innerHTML = loginView();
  else if (state.view === "upload") app.innerHTML = uploadView();
  else if (state.view === "detail") app.innerHTML = detailView();
  else if (state.view === "audit") app.innerHTML = auditView();
  else app.innerHTML = homeView();
  if (state.view === "upload") bindUpload();
  if (state.view === "detail") loadDetailMedia();
  const search = document.getElementById("search");
  if (search) {
    search.addEventListener("input", () => {
      state.query = search.value;
      const tbody = document.querySelector("#receipts-table tbody");
      if (tbody && state.user) tbody.innerHTML = receiptRowsHtml(state.user.role === "admin");
    });
  }
}

async function loadReceipts() {
  const [receipts, dashboard] = await Promise.all([
    api("/api/receipts"),
    api("/api/receipts/summary"),
  ]);
  state.receipts = receipts;
  state.dashboard = dashboard;
}

async function boot() {
  const token = localStorage.getItem("se_token");
  if (!token) {
    render();
    return;
  }
  try {
    state.user = await api("/api/auth/me");
    state.view = "home";
    await loadReceipts();
  } catch (error) {
    state.user = null;
    state.view = "login";
    state.error = error.message;
  }
  render();
}

async function submitAuth(form) {
  state.busy = true;
  state.error = "";
  render();
  const data = Object.fromEntries(new FormData(form));
  const path = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  try {
    const result = await api(path, { method: "POST", body: data });
    localStorage.setItem("se_token", result.access_token);
    state.user = result.user;
    state.view = "home";
    await loadReceipts();
  } catch (error) {
    state.error = error.message;
    if (!localStorage.getItem("se_token")) state.user = null;
  } finally {
    state.busy = false;
    render();
  }
}

function bindUpload() {
  const drop = document.getElementById("drop");
  const input = document.getElementById("file");
  const pick = document.getElementById("pick");
  const sample = document.getElementById("sample");
  const category = document.getElementById("upload-category");
  if (!drop || !input) return;
  category.addEventListener("change", () => { state.draftCategory = category.value; });
  pick.addEventListener("click", () => input.click());
  input.addEventListener("change", () => {
    if (input.files && input.files[0]) uploadFile(input.files[0]);
  });
  ["dragenter", "dragover"].forEach((eventName) => drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.add("hot");
  }));
  ["dragleave", "drop"].forEach((eventName) => drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.remove("hot");
  }));
  drop.addEventListener("drop", (event) => {
    const file = event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) uploadFile(file);
  });
  sample.addEventListener("click", useSample);
}

async function uploadFile(file) {
  const category = state.draftCategory;
  state.busy = true;
  state.error = "";
  render();
  const body = new FormData();
  body.append("file", file, file.name || "boleta.png");
  body.append("category", category);
  try {
    const receipt = await api("/api/receipts", { method: "POST", body });
    await loadReceipts();
    state.selected = state.receipts.find((item) => item.id === receipt.id) || receipt;
    state.view = "detail";
    state.imageTab = "restored";
  } catch (error) {
    state.error = error.message;
    if (state.user) state.view = "upload";
  } finally {
    state.busy = false;
    render();
  }
}

async function useSample() {
  state.busy = true;
  state.error = "";
  render();
  try {
    const response = await fetch("/api/receipts/sample", {
      headers: { Authorization: `Bearer ${localStorage.getItem("se_token")}` },
    });
    if (!response.ok) throw new Error("No se pudo generar la boleta de ejemplo");
    const blob = await response.blob();
    await uploadFile(new File([blob], "boleta-danada-ejemplo.png", { type: "image/png" }));
  } catch (error) {
    state.error = error.message;
    state.busy = false;
    if (state.user) state.view = "upload";
    render();
  }
}

async function fetchBlob(path) {
  const response = await fetch(path, {
    headers: { Authorization: `Bearer ${localStorage.getItem("se_token")}` },
  });
  if (!response.ok) return null;
  return response.blob();
}

async function loadDetailMedia() {
  const token = ++state.mediaToken;
  const receipt = state.selected;
  revokeUrls();
  if (!receipt) return;
  const [original, restored, pdf] = await Promise.all([
    receipt.original_is_pdf ? Promise.resolve(null) : fetchBlob(`/api/receipts/${receipt.id}/image?kind=original`),
    fetchBlob(`/api/receipts/${receipt.id}/image?kind=restored`),
    fetchBlob(`/api/receipts/${receipt.id}/pdf`),
  ]);
  if (token !== state.mediaToken) return;
  if (original) {
    state.media.original = URL.createObjectURL(original);
    state.urls.push(state.media.original);
  }
  if (restored) {
    state.media.restored = URL.createObjectURL(restored);
    state.urls.push(state.media.restored);
  }
  if (pdf) {
    state.media.pdf = URL.createObjectURL(pdf);
    state.urls.push(state.media.pdf);
  }
  paintMedia();
}

function paintMedia() {
  const photo = document.getElementById("receipt-photo");
  const photoEmpty = document.getElementById("photo-empty");
  const frame = document.getElementById("pdf-frame");
  const pdfEmpty = document.getElementById("pdf-empty");
  const src = state.media[state.imageTab] || state.media.original || "";
  if (photo) {
    photo.src = src;
    photo.hidden = !src;
  }
  if (photoEmpty) photoEmpty.hidden = Boolean(src);
  if (frame) {
    if (state.media.pdf) frame.src = state.media.pdf;
    frame.hidden = !state.media.pdf;
  }
  if (pdfEmpty) {
    pdfEmpty.hidden = Boolean(state.media.pdf);
    if (!state.media.pdf) pdfEmpty.textContent = "El PDF no está disponible.";
  }
}

async function downloadPdf(id) {
  const blob = await fetchBlob(`/api/receipts/${id}/pdf`);
  if (!blob) {
    state.error = "El PDF no está disponible";
    render();
    return;
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `boleta_${id}.pdf`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function downloadOriginal(id) {
  const receipt = state.receipts.find((item) => item.id === Number(id)) || state.selected;
  const blob = await fetchBlob(`/api/receipts/${id}/original`);
  if (!blob) {
    state.error = "El archivo original no está disponible";
    render();
    return;
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = receipt?.original_filename || `boleta_${id}`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function saveReceipt(form) {
  const values = Object.fromEntries(new FormData(form));
  const payload = {
    merchant: values.merchant,
    issued_on: values.issued_on || null,
    total: values.total === "" ? null : Number(values.total),
    category: values.category,
  };
  try {
    state.selected = await api(`/api/receipts/${state.selected.id}`, { method: "PATCH", body: payload });
    await loadReceipts();
    state.selected = state.receipts.find((item) => item.id === state.selected.id) || state.selected;
    state.error = "";
  } catch (error) {
    state.error = error.message;
  }
  render();
}

async function downloadExcel(form) {
  const data = Object.fromEntries(new FormData(form));
  state.filters = { from: data.from || "", to: data.to || "" };
  const params = new URLSearchParams();
  if (data.from) params.set("date_from", data.from);
  if (data.to) params.set("date_to", data.to);
  const blob = await fetchBlob(`/api/reports/excel?${params.toString()}`);
  if (!blob) {
    state.error = "No se pudo generar el Excel";
    render();
    return;
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "auditoria_smartexpense.xlsx";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

document.body.addEventListener("click", async (event) => {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const action = target.dataset.action;
  if (action === "auth-mode") {
    state.authMode = state.authMode === "login" ? "register" : "login";
    state.error = "";
    render();
  } else if (action === "go") {
    state.view = target.dataset.view;
    state.error = "";
    if (state.view === "home" && state.user) {
      try { await loadReceipts(); } catch (error) { state.error = error.message; }
    }
    render();
  } else if (action === "logout") {
    localStorage.removeItem("se_token");
    revokeUrls();
    state.user = null;
    state.view = "login";
    state.receipts = [];
    state.error = "";
    render();
  } else if (action === "open") {
    state.selected = state.receipts.find((item) => item.id === Number(target.dataset.id)) || null;
    state.view = "detail";
    state.imageTab = "restored";
    state.error = "";
    render();
  } else if (action === "image-tab") {
    state.imageTab = target.dataset.tab;
    document.querySelectorAll(".tabs button").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === state.imageTab);
    });
    paintMedia();
  } else if (action === "download-pdf") {
    try { await downloadPdf(target.dataset.id); } catch (error) { state.error = error.message; render(); }
  } else if (action === "download-original") {
    try { await downloadOriginal(target.dataset.id); } catch (error) { state.error = error.message; render(); }
  }
});

document.body.addEventListener("submit", async (event) => {
  if (event.target.id === "auth-form") {
    event.preventDefault();
    await submitAuth(event.target);
  } else if (event.target.id === "audit-form") {
    event.preventDefault();
    try { await downloadExcel(event.target); } catch (error) { state.error = error.message; render(); }
  } else if (event.target.id === "receipt-edit") {
    event.preventDefault();
    await saveReceipt(event.target);
  }
});

boot();
