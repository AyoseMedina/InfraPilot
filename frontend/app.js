/* Panel de InfraPilot — JavaScript sin dependencias ni build.
 * InfraPilot dashboard — vanilla JS, no build step, no external dependencies.
 *
 * Los textos visibles viven en i18n.js. Los valores que la API entrega ya
 * formateados en inglés (`last_seen_human`, `uptime_human`, `message`) se
 * reconstruyen aquí a partir de los campos estructurados, de modo que el panel
 * queda completamente traducido sin que la API tenga que conocer el idioma.
 */
(() => {
  "use strict";

  const API = "/api/v1";
  const STORAGE_KEY = "infrapilot.session";
  const REFRESH_MS = 15000;

  const i18n = window.InfraPilotI18n;
  const t = (key, values) => i18n.t(key, values);

  const el = (id) => document.getElementById(id);
  const views = {
    login: el("login-view"),
    dashboard: el("dashboard-view"),
    session: el("session"),
  };

  let session = null;
  let timer = null;
  let lastOverview = null;

  // -- sesión -------------------------------------------------------------
  function loadSession() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    } catch {
      return null;
    }
  }

  function saveSession(value) {
    session = value;
    if (value) localStorage.setItem(STORAGE_KEY, JSON.stringify(value));
    else localStorage.removeItem(STORAGE_KEY);
  }

  async function api(path, options = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, options.headers);
    if (session?.access_token) headers.Authorization = `Bearer ${session.access_token}`;
    const response = await fetch(`${API}${path}`, Object.assign({}, options, { headers }));
    if (response.status === 401) {
      logout();
      throw new Error(t("error.sessionExpired"));
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || t("error.request", { status: response.status }));
    }
    return response.status === 204 ? null : response.json();
  }

  // -- presentación -------------------------------------------------------
  const COUNTERS = [
    { key: "servers_total", label: "counter.serversTotal", tone: "" },
    { key: "servers_online", label: "counter.serversOnline", tone: "ok" },
    { key: "servers_warning", label: "counter.serversWarning", tone: "warn" },
    { key: "servers_critical", label: "counter.serversCritical", tone: "crit" },
    { key: "servers_offline", label: "counter.serversOffline", tone: "crit" },
    { key: "alerts_active", label: "counter.alertsActive", tone: "warn" },
    { key: "alerts_critical", label: "counter.alertsCritical", tone: "crit" },
    { key: "services_down", label: "counter.servicesDown", tone: "crit" },
    { key: "executions_pending", label: "counter.executionsPending", tone: "" },
  ];

  function tone(percent) {
    if (percent >= 90) return "crit";
    if (percent >= 75) return "warn";
    return "";
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(
      /[&<>"']/g,
      (character) =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[character]
    );
  }

  /** Reconstruye el mensaje de la alerta en el idioma activo. */
  function alertMessage(alert) {
    const key = `alertMsg.${alert.alert_type}`;
    if (!(key in i18n.TRANSLATIONS[i18n.language])) return alert.message;
    return t(key, {
      value: alert.value === null || alert.value === undefined ? "?" : alert.value.toFixed(1),
      threshold:
        alert.threshold === null || alert.threshold === undefined
          ? "?"
          : alert.threshold.toFixed(0),
      subject: alert.subject ?? "",
      hostname: alert.hostname ?? "",
      lastSeen: i18n.relativeTime(alert.last_seen_at),
    });
  }

  function metricRow(label, value) {
    if (value === null || value === undefined) return "";
    return `
      <div class="metric">
        <div class="row"><span>${t(label)}</span><span>${Number(value).toFixed(1)}%</span></div>
        <div class="bar"><span class="${tone(value)}" style="width:${Math.min(value, 100)}%"></span></div>
      </div>`;
  }

  function renderCounters(counters) {
    el("counters").innerHTML = COUNTERS.map(
      (item) => `
        <div class="counter ${counters[item.key] > 0 ? item.tone : ""}">
          <div class="value">${counters[item.key] ?? 0}</div>
          <div class="label">${t(item.label)}</div>
        </div>`
    ).join("");
  }

  function renderServers(servers) {
    const container = el("servers");
    if (!servers.length) {
      container.innerHTML = `<p class="empty">${t("server.noServers")}</p>`;
      return;
    }
    container.innerHTML = servers
      .map((server) => {
        const alerts =
          server.active_alerts === 1
            ? t("server.alerts.one")
            : t("server.alerts.many", { count: server.active_alerts });
        return `
        <article class="server ${server.status}">
          <header>
            <h3>${escapeHtml(server.display_name || server.hostname)}</h3>
            <span class="badge ${server.status}">${t(`status.${server.status}`)}</span>
          </header>
          <p class="os">${escapeHtml(server.os || t("server.unknownOS"))}${
            server.ip_address ? ` · ${escapeHtml(server.ip_address)}` : ""
          }</p>
          ${metricRow("metric.cpu", server.cpu_percent)}
          ${metricRow("metric.memory", server.memory_percent)}
          ${metricRow("metric.disk", server.disk_percent)}
          <footer>
            <span>${t("server.services", {
              running: server.services_running,
              total: server.services_total,
            })}</span>
            <span>${alerts}</span>
            <span>${i18n.relativeTime(server.last_seen_at)}</span>
          </footer>
        </article>`;
      })
      .join("");
  }

  function renderAlerts(alerts) {
    const tbody = el("alerts");
    if (!alerts.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty">${t("table.noAlerts")}</td></tr>`;
      return;
    }
    tbody.innerHTML = alerts
      .map(
        (alert) => `
        <tr>
          <td class="severity-${alert.severity}">${t(`severity.${alert.severity}`)}</td>
          <td>${escapeHtml(alert.hostname)}</td>
          <td>${t(`alertType.${alert.alert_type}`)}</td>
          <td>${escapeHtml(alertMessage(alert))}</td>
          <td>${i18n.dateTime(alert.created_at)}</td>
        </tr>`
      )
      .join("");
  }

  function render(overview) {
    lastOverview = overview;
    renderCounters(overview.counters);
    renderServers(overview.servers);
    renderAlerts(overview.recent_alerts);
  }

  // -- flujo --------------------------------------------------------------
  async function refresh() {
    if (!session) return;
    try {
      const overview = await api("/dashboard/overview?recent_alerts=15");
      // El mensaje de "servidor sin conexión" necesita el last_seen del servidor.
      const lastSeen = new Map(overview.servers.map((s) => [s.hostname, s.last_seen_at]));
      overview.recent_alerts.forEach((alert) => {
        alert.last_seen_at = lastSeen.get(alert.hostname) ?? null;
      });
      render(overview);
      el("status-line").textContent = t("footer.updated", {
        time: i18n.timeOfDay(new Date()),
      });
    } catch (error) {
      el("status-line").textContent = error.message;
    }
  }

  function showDashboard() {
    views.login.hidden = true;
    views.dashboard.hidden = false;
    views.session.hidden = false;
    el("session-user").textContent = `${session.username} (${session.role})`;
    refresh();
    clearInterval(timer);
    timer = setInterval(refresh, REFRESH_MS);
  }

  function showLogin() {
    views.login.hidden = false;
    views.dashboard.hidden = true;
    views.session.hidden = true;
    clearInterval(timer);
  }

  function logout() {
    saveSession(null);
    showLogin();
  }

  function markActiveLanguage() {
    document.querySelectorAll("[data-language]").forEach((button) => {
      button.classList.toggle("active", button.dataset.language === i18n.language);
      button.setAttribute("aria-pressed", String(button.dataset.language === i18n.language));
    });
  }

  function switchLanguage(language) {
    i18n.set(language);
    i18n.applyToDocument();
    markActiveLanguage();
    document.title = `InfraPilot — ${t("section.infrastructure")}`;
    if (lastOverview) render(lastOverview);
    if (!session) {
      const error = el("login-error");
      if (!error.hidden) error.textContent = t("login.failed");
    }
  }

  el("login-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = el("login-error");
    error.hidden = true;
    try {
      const response = await fetch(`${API}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: el("username").value,
          password: el("password").value,
        }),
      });
      if (!response.ok) throw new Error(t("login.failed"));
      saveSession(await response.json());
      el("password").value = "";
      showDashboard();
    } catch (err) {
      error.textContent = err.message;
      error.hidden = false;
    }
  });

  el("logout-button").addEventListener("click", logout);
  el("refresh-button").addEventListener("click", refresh);
  document.querySelectorAll("[data-language]").forEach((button) => {
    button.addEventListener("click", () => switchLanguage(button.dataset.language));
  });

  i18n.load();
  switchLanguage(i18n.language);

  session = loadSession();
  if (session) showDashboard();
  else showLogin();
})();
