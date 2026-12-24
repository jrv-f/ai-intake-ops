const PRESETS = {
  factura: {
    sender_name: "Frigorífico del Valle S.A.",
    sender_contact: "tesoreria@delvalle.com.ar",
    subject: "Factura A vencida - comprobante de pago",
    message:
      "Urgente: transferimos $1.250.000,00 por la factura A-0003-000912. CUIT 30-70987654-3. Por favor confirmar imputación hoy.",
  },
  soporte: {
    sender_name: "Estudio Ingeniería Litoral",
    sender_contact: "sistemas@ingenierialitoral.com.ar",
    subject: "Error 500 en webhook productivo",
    message:
      "Crítico: el servidor de producción está caído y devuelve error 500 en el webhook de pedidos. Sin servicio hace 20 minutos.",
  },
  reclamo: {
    sender_name: "Supermercado Barrio Norte",
    sender_contact: "reclamos@barrionorte.com.ar",
    subject: "Reclamo por mercadería dañada",
    message:
      "Reclamo: el envío #904 llegó con demora y 3 bultos rotos. Solicitamos reintegro de $145.800 urgente.",
  },
};

function fmtARS(val) {
  if (val === null || val === undefined) return "-";
  return new Intl.NumberFormat("es-AR", {
    style: "currency",
    currency: "ARS",
    maximumFractionDigits: 0,
  }).format(val);
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function prioClass(prio) {
  if (prio === "ALTA") return "tag-alta";
  if (prio === "MEDIA") return "tag-media";
  return "tag-baja";
}

async function fetchJSON(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    const err = await res.text();
    throw new Error(err || `HTTP ${res.status}`);
  }
  return res.json();
}

async function loadHealth() {
  try {
    const data = await fetchJSON("/health");
    const label =
      data.provider === "offline"
        ? "Modo determinista local (sin costo de API)"
        : `Proveedor activo: ${data.provider}`;
    document.getElementById("provider-badge").textContent = label;
  } catch (e) {
    console.error("Health error:", e);
  }
}

async function loadStats() {
  const stats = await fetchJSON("/api/stats");
  document.getElementById("kpi-total").textContent = String(stats.total);
  document.getElementById("kpi-alta").textContent = String(stats.alta_prioridad);
  document.getElementById("kpi-pendientes").textContent = String(stats.pendientes);
  document.getElementById("kpi-resueltos").textContent = `Resueltos: ${stats.resueltos}`;
  document.getElementById("kpi-monto").textContent = `Monto detectado: ${fmtARS(stats.monto_total_ars)}`;
  if (stats.eval_accuracy !== null && stats.eval_accuracy !== undefined) {
    document.getElementById("kpi-eval").textContent = `${stats.eval_accuracy.toFixed(1)}%`;
  } else {
    document.getElementById("kpi-eval").textContent = "-";
  }
}

async function loadTickets() {
  const params = new URLSearchParams();
  const cat = document.getElementById("filter-categoria").value;
  const prio = document.getElementById("filter-prioridad").value;
  const est = document.getElementById("filter-estado").value;
  if (cat) params.set("categoria", cat);
  if (prio) params.set("prioridad", prio);
  if (est) params.set("estado", est);

  const tickets = await fetchJSON(`/api/tickets?${params.toString()}`);
  const tbody = document.getElementById("tickets-tbody");
  if (!tickets.length) {
    tbody.innerHTML = '<tr><td colspan="7" class="empty-cell">No hay tickets con esos filtros.</td></tr>';
    return;
  }

  tbody.innerHTML = tickets
    .map(
      (t) => `
      <tr>
        <td class="mono-cell"><strong>#${t.id}</strong></td>
        <td>
          <div class="client-name">${escapeHtml(t.cliente_detectado)}</div>
          <div class="ticket-summary" title="${escapeHtml(t.resumen)}">${escapeHtml(t.resumen)}</div>
        </td>
        <td><span class="tag tag-cat">${escapeHtml(t.categoria)}</span></td>
        <td><span class="tag ${prioClass(t.prioridad)}">${escapeHtml(t.prioridad)}</span></td>
        <td class="mono-cell">${escapeHtml(fmtARS(t.monto_ars))}</td>
        <td class="mono-cell">${Math.round(t.confianza * 100)}%</td>
        <td>
          <select class="status-select" data-ticket-id="${t.id}" aria-label="Estado del ticket #${t.id}">
            <option value="NUEVO" ${t.estado === "NUEVO" ? "selected" : ""}>Nuevo</option>
            <option value="EN_PROCESO" ${t.estado === "EN_PROCESO" ? "selected" : ""}>En proceso</option>
            <option value="RESUELTO" ${t.estado === "RESUELTO" ? "selected" : ""}>Resuelto</option>
          </select>
        </td>
      </tr>`
    )
    .join("");

  tbody.querySelectorAll(".status-select").forEach((sel) => {
    sel.addEventListener("change", async (ev) => {
      const id = ev.target.getAttribute("data-ticket-id");
      const estado = ev.target.value;
      await fetchJSON(`/api/tickets/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ estado }),
      });
      await loadStats();
    });
  });
}

function renderEval(evalRun) {
  const summaryEl = document.getElementById("eval-summary-badges");
  const grid = document.getElementById("eval-grid");
  if (!evalRun) {
    summaryEl.innerHTML = "";
    grid.innerHTML = '<div class="empty-cell">Sin corridas todavía. Hacé clic en "Correr evals".</div>';
    return;
  }

  document.getElementById("kpi-eval").textContent = `${evalRun.overall_accuracy.toFixed(1)}%`;
  document.getElementById("kpi-eval-sub").textContent =
    `${evalRun.passed_cases}/${evalRun.total_cases} casos aprobados`;

  summaryEl.innerHTML = `
    <span class="eval-summary-item eval-summary-ok">Total: <strong>${evalRun.overall_accuracy.toFixed(1)}%</strong></span>
    <span class="eval-summary-item">Categoría: <strong>${evalRun.categoria_accuracy.toFixed(1)}%</strong></span>
    <span class="eval-summary-item">Prioridad: <strong>${evalRun.prioridad_accuracy.toFixed(1)}%</strong></span>
    <span class="eval-summary-item">Monto ARS: <strong>${evalRun.monto_accuracy.toFixed(1)}%</strong></span>
  `;

  grid.innerHTML = (evalRun.details || [])
    .map(
      (d) => `
      <div class="eval-item">
        <div class="eval-item-top">
          <span class="eval-item-id">${escapeHtml(d.case_id)} (${escapeHtml(d.predicted_categoria)})</span>
          <span class="tag ${d.passed ? "tag-ok" : "tag-alta"}">${d.passed ? "PASS" : "FAIL"}</span>
        </div>
        <div class="eval-item-text" title="${escapeHtml(d.text)}">${escapeHtml(d.text)}</div>
      </div>`
    )
    .join("");
}

async function loadLatestEval() {
  const data = await fetchJSON("/api/evals/latest");
  renderEval(data);
}

async function runEvals() {
  const btn = document.getElementById("btn-run-evals");
  btn.disabled = true;
  btn.textContent = "Ejecutando...";
  try {
    const data = await fetchJSON("/api/evals/run", { method: "POST" });
    renderEval(data);
    await loadStats();
  } finally {
    btn.disabled = false;
    btn.textContent = "Correr evals";
  }
}

document.querySelectorAll("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = PRESETS[btn.getAttribute("data-preset")];
    document.getElementById("sender_name").value = p.sender_name;
    document.getElementById("sender_contact").value = p.sender_contact;
    document.getElementById("subject").value = p.subject;
    document.getElementById("message").value = p.message;
  });
});

document.getElementById("intake-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const resultEl = document.getElementById("intake-result");
  const payload = {
    source: "dashboard",
    sender_name: document.getElementById("sender_name").value.trim() || null,
    sender_contact: document.getElementById("sender_contact").value.trim() || null,
    subject: document.getElementById("subject").value.trim() || null,
    message: document.getElementById("message").value.trim(),
  };
  const data = await fetchJSON("/api/intake", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  resultEl.classList.remove("hidden");
  resultEl.textContent =
    `Ticket #${data.ticket.id} creado: ${data.extraction.categoria}, ` +
    `${data.extraction.prioridad}, confianza ${Math.round(data.extraction.confianza * 100)}%.`;
  await Promise.all([loadStats(), loadTickets()]);
});

["filter-categoria", "filter-prioridad", "filter-estado"].forEach((id) => {
  document.getElementById(id).addEventListener("change", () => loadTickets());
});

document.getElementById("btn-run-evals").addEventListener("click", runEvals);

(async () => {
  await Promise.all([loadHealth(), loadStats(), loadTickets(), loadLatestEval()]);
})();
