/* InfraPilot — traducciones del panel / dashboard translations.
 *
 * Español es el idioma principal; el inglés queda disponible con el selector.
 * Spanish is the primary language; English is available through the switcher.
 *
 * Las claves siguen en inglés a propósito: son identificadores de código, no
 * texto visible. (Keys stay in English on purpose: they are code identifiers.)
 */
(() => {
  "use strict";

  const TRANSLATIONS = {
    es: {
      "app.tagline": "Monitoriza, entiende y automatiza tu infraestructura desde un solo sitio.",
      "app.language": "Idioma",
      "action.refresh": "Actualizar",
      "action.signOut": "Cerrar sesión",
      "action.signIn": "Iniciar sesión",

      "login.title": "Iniciar sesión",
      "login.username": "Usuario",
      "login.password": "Contraseña",
      "login.failed": "Usuario o contraseña incorrectos",

      "section.infrastructure": "Estado de la infraestructura",
      "section.alerts": "Alertas activas",

      "counter.serversTotal": "Servidores",
      "counter.serversOnline": "En línea",
      "counter.serversWarning": "Aviso",
      "counter.serversCritical": "Críticos",
      "counter.serversOffline": "Sin conexión",
      "counter.alertsActive": "Alertas activas",
      "counter.alertsCritical": "Alertas críticas",
      "counter.servicesDown": "Servicios caídos",
      "counter.executionsPending": "Trabajos en cola",

      "server.unknownOS": "Sistema operativo desconocido",
      "server.services": "{running}/{total} servicios activos",
      "server.alerts.one": "1 alerta",
      "server.alerts.many": "{count} alertas",
      "server.noServers": "Todavía no hay servidores registrados.",

      "metric.cpu": "CPU",
      "metric.memory": "RAM",
      "metric.disk": "Disco",

      "table.severity": "Gravedad",
      "table.server": "Servidor",
      "table.type": "Tipo",
      "table.message": "Mensaje",
      "table.since": "Desde",
      "table.noAlerts": "No hay alertas activas. Todo parece correcto.",

      "status.online": "en línea",
      "status.warning": "aviso",
      "status.critical": "crítico",
      "status.offline": "sin conexión",
      "status.unknown": "desconocido",

      "severity.info": "información",
      "severity.warning": "aviso",
      "severity.critical": "crítica",

      "alertType.cpu_high": "CPU alta",
      "alertType.memory_high": "Memoria alta",
      "alertType.disk_high": "Disco lleno",
      "alertType.server_offline": "Servidor sin conexión",
      "alertType.service_down": "Servicio caído",
      "alertType.http_down": "HTTP caído",
      "alertType.tcp_down": "TCP caído",

      "alertMsg.cpu_high": "CPU por encima del {threshold}% de forma sostenida (actual {value}%)",
      "alertMsg.memory_high": "Uso de memoria al {value}% (umbral {threshold}%)",
      "alertMsg.disk_high": "Uso de disco al {value}% (umbral {threshold}%)",
      "alertMsg.server_offline": "El servidor '{hostname}' no responde (última señal: {lastSeen})",
      "alertMsg.service_down": "El servicio crítico '{subject}' no está en ejecución",
      "alertMsg.http_down": "La comprobación HTTP '{subject}' está caída",
      "alertMsg.tcp_down": "La comprobación TCP '{subject}' está caída",

      "time.never": "nunca",
      "time.now": "hace unos segundos",
      "time.seconds": "hace {n} segundos",
      "time.minutes.one": "hace 1 minuto",
      "time.minutes": "hace {n} minutos",
      "time.hours.one": "hace 1 hora",
      "time.hours": "hace {n} horas",
      "time.days.one": "hace 1 día",
      "time.days": "hace {n} días",
      "time.unknown": "desconocido",

      "footer.ready": "Listo.",
      "footer.updated": "Actualizado a las {time}",
      "footer.apiDocs": "Documentación de la API",

      "error.sessionExpired": "La sesión ha caducado, vuelve a iniciar sesión.",
      "error.request": "La petición ha fallado ({status})",
    },

    en: {
      "app.tagline": "Monitor, understand and automate infrastructure from one place.",
      "app.language": "Language",
      "action.refresh": "Refresh",
      "action.signOut": "Sign out",
      "action.signIn": "Sign in",

      "login.title": "Sign in",
      "login.username": "Username",
      "login.password": "Password",
      "login.failed": "Incorrect username or password",

      "section.infrastructure": "Infrastructure status",
      "section.alerts": "Active alerts",

      "counter.serversTotal": "Servers",
      "counter.serversOnline": "Online",
      "counter.serversWarning": "Warning",
      "counter.serversCritical": "Critical",
      "counter.serversOffline": "Offline",
      "counter.alertsActive": "Active alerts",
      "counter.alertsCritical": "Critical alerts",
      "counter.servicesDown": "Services down",
      "counter.executionsPending": "Jobs queued",

      "server.unknownOS": "Unknown operating system",
      "server.services": "{running}/{total} services up",
      "server.alerts.one": "1 alert",
      "server.alerts.many": "{count} alerts",
      "server.noServers": "No servers registered yet.",

      "metric.cpu": "CPU",
      "metric.memory": "RAM",
      "metric.disk": "Disk",

      "table.severity": "Severity",
      "table.server": "Server",
      "table.type": "Type",
      "table.message": "Message",
      "table.since": "Since",
      "table.noAlerts": "No active alerts. Everything looks healthy.",

      "status.online": "online",
      "status.warning": "warning",
      "status.critical": "critical",
      "status.offline": "offline",
      "status.unknown": "unknown",

      "severity.info": "info",
      "severity.warning": "warning",
      "severity.critical": "critical",

      "alertType.cpu_high": "High CPU",
      "alertType.memory_high": "High memory",
      "alertType.disk_high": "Disk filling up",
      "alertType.server_offline": "Server offline",
      "alertType.service_down": "Service down",
      "alertType.http_down": "HTTP down",
      "alertType.tcp_down": "TCP down",

      "alertMsg.cpu_high": "CPU sustained above {threshold}% (currently {value}%)",
      "alertMsg.memory_high": "Memory usage at {value}% (threshold {threshold}%)",
      "alertMsg.disk_high": "Disk usage at {value}% (threshold {threshold}%)",
      "alertMsg.server_offline": "Server '{hostname}' is offline (last seen: {lastSeen})",
      "alertMsg.service_down": "Critical service '{subject}' is not running",
      "alertMsg.http_down": "HTTP check '{subject}' is down",
      "alertMsg.tcp_down": "TCP check '{subject}' is down",

      "time.never": "never",
      "time.now": "a few seconds ago",
      "time.seconds": "{n} seconds ago",
      "time.minutes.one": "1 minute ago",
      "time.minutes": "{n} minutes ago",
      "time.hours.one": "1 hour ago",
      "time.hours": "{n} hours ago",
      "time.days.one": "1 day ago",
      "time.days": "{n} days ago",
      "time.unknown": "unknown",

      "footer.ready": "Ready.",
      "footer.updated": "Updated at {time}",
      "footer.apiDocs": "API documentation",

      "error.sessionExpired": "Session expired, please sign in again.",
      "error.request": "Request failed ({status})",
    },
  };

  const DEFAULT_LANGUAGE = "es";
  const STORAGE_KEY = "infrapilot.language";

  let current = DEFAULT_LANGUAGE;

  function available() {
    return Object.keys(TRANSLATIONS);
  }

  function load() {
    const stored = localStorage.getItem(STORAGE_KEY);
    current = available().includes(stored) ? stored : DEFAULT_LANGUAGE;
    return current;
  }

  function set(language) {
    current = available().includes(language) ? language : DEFAULT_LANGUAGE;
    localStorage.setItem(STORAGE_KEY, current);
    document.documentElement.lang = current;
    return current;
  }

  /** Traduce una clave, sustituyendo {marcadores} por los valores dados. */
  function t(key, values = {}) {
    const table = TRANSLATIONS[current] || TRANSLATIONS[DEFAULT_LANGUAGE];
    const template = table[key] ?? TRANSLATIONS[DEFAULT_LANGUAGE][key] ?? key;
    return template.replace(/\{(\w+)\}/g, (match, name) =>
      Object.prototype.hasOwnProperty.call(values, name) ? String(values[name]) : match
    );
  }

  /** "hace 5 minutos" / "5 minutes ago" a partir de una fecha ISO. */
  function relativeTime(isoString) {
    if (!isoString) return t("time.never");
    const elapsed = (Date.now() - new Date(isoString).getTime()) / 1000;
    const seconds = Math.max(0, Math.floor(elapsed));
    if (seconds < 10) return t("time.now");
    if (seconds < 60) return t("time.seconds", { n: seconds });

    const minutes = Math.floor(seconds / 60);
    if (minutes < 60) return minutes === 1 ? t("time.minutes.one") : t("time.minutes", { n: minutes });

    const hours = Math.floor(minutes / 60);
    if (hours < 24) return hours === 1 ? t("time.hours.one") : t("time.hours", { n: hours });

    const days = Math.floor(hours / 24);
    return days === 1 ? t("time.days.one") : t("time.days", { n: days });
  }

  /** "9d 18h 25m" a partir de segundos de uptime. */
  function uptime(seconds) {
    if (seconds === null || seconds === undefined) return t("time.unknown");
    const total = Math.max(0, Math.floor(seconds));
    const days = Math.floor(total / 86400);
    const hours = Math.floor((total % 86400) / 3600);
    const minutes = Math.floor((total % 3600) / 60);
    if (days) return `${days}d ${hours}h ${minutes}m`;
    if (hours) return `${hours}h ${minutes}m`;
    return `${minutes}m`;
  }

  function dateTime(isoString) {
    return new Date(isoString).toLocaleString(current === "es" ? "es-ES" : "en-GB");
  }

  function timeOfDay(date) {
    return date.toLocaleTimeString(current === "es" ? "es-ES" : "en-GB");
  }

  /** Aplica las traducciones a todos los nodos con data-i18n del documento. */
  function applyToDocument() {
    document.documentElement.lang = current;
    document.querySelectorAll("[data-i18n]").forEach((node) => {
      node.textContent = t(node.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((node) => {
      node.placeholder = t(node.dataset.i18nPlaceholder);
    });
    document.querySelectorAll("[data-i18n-title]").forEach((node) => {
      node.title = t(node.dataset.i18nTitle);
    });
  }

  window.InfraPilotI18n = {
    get language() {
      return current;
    },
    available,
    load,
    set,
    t,
    relativeTime,
    uptime,
    dateTime,
    timeOfDay,
    applyToDocument,
    TRANSLATIONS,
  };
})();
