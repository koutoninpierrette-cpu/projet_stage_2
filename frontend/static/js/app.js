// Mise à jour en direct des comptes à rebours SLA (sans recharger la page).
(function () {
  function format(ms) {
    var neg = ms < 0, s = Math.abs(Math.floor(ms / 1000));
    var d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
    var txt = d ? d + " j " + h + " h" : h ? h + " h " + String(m).padStart(2, "0") : m + " min";
    return neg ? "Dépassé de " + txt : "Reste " + txt;
  }
  function tick() {
    document.querySelectorAll("[data-due]").forEach(function (el) {
      el.textContent = format(new Date(el.dataset.due) - new Date());
    });
  }
  tick();
  setInterval(tick, 30000);
  document.addEventListener("live:refreshed", tick);

  // Les messages de confirmation disparaissent après quelques secondes.
  setTimeout(function () {
    document.querySelectorAll(".flash-success").forEach(function (el) { el.remove(); });
  }, 5000);
})();

// Site en direct (WebSocket) : notifications et actualisation des pages sans les recharger.
(function () {
  if (!document.body.hasAttribute("data-live-page") || !window.WebSocket) return;
  var badge = document.getElementById("notif-badge");  // agents et superviseurs seulement
  var box = document.createElement("div");
  box.className = "toasts";
  box.setAttribute("role", "status");
  document.body.appendChild(box);
  var delay = 1000, wasConnected = false, timer = null;

  // --- Notifications : compteur et message en bas de l'écran ---
  function notify(data) {
    if (badge) {
      badge.textContent = data.unread;
      badge.hidden = data.unread === 0;
    }
    var link = document.createElement("a");
    link.className = "toast";
    link.href = data.url;
    var strong = document.createElement("strong"), detail = document.createElement("span");
    strong.textContent = data.text;
    detail.textContent = data.title;
    link.append(strong, detail);
    box.appendChild(link);
    setTimeout(function () { link.remove(); }, 15000);
  }

  // --- Actualisation des zones marquées data-live="..." ---
  // Une zone où l'utilisateur est en train d'écrire n'est jamais remplacée.
  function isBusy(zone) {
    if (zone.contains(document.activeElement)) return true;
    return Array.from(zone.querySelectorAll("textarea, select, input")).some(function (f) {
      if (f.type === "hidden") return false;
      if (f.type === "checkbox" || f.type === "radio") return f.checked !== f.defaultChecked;
      if (f.tagName === "SELECT") {
        var initial = Array.from(f.options).findIndex(function (o) { return o.defaultSelected; });
        return f.selectedIndex !== Math.max(initial, 0);
      }
      return f.value !== f.defaultValue;
    });
  }

  function refreshPage() {
    fetch(location.href, { headers: { "X-Live-Refresh": "1" }, credentials: "same-origin" })
      .then(function (r) { return r.ok && !r.redirected ? r.text() : null; })
      .then(function (html) {
        if (!html) return;
        var fresh = new DOMParser().parseFromString(html, "text/html");
        document.querySelectorAll("[data-live]").forEach(function (zone) {
          var next = fresh.querySelector('[data-live="' + zone.dataset.live + '"]');
          if (next && !isBusy(zone)) zone.innerHTML = next.innerHTML;
        });
        document.dispatchEvent(new Event("live:refreshed"));
      })
      .catch(function () {});  // réseau coupé : la prochaine actualisation rattrapera
  }

  function scheduleRefresh(ticket) {
    if (!document.querySelector("[data-live]")) return;
    var page = document.querySelector("[data-ticket]");  // page d'un seul ticket
    if (page && ticket && page.dataset.ticket !== String(ticket)) return;
    clearTimeout(timer);  // plusieurs changements d'un coup : une seule actualisation
    timer = setTimeout(refreshPage, 300);
  }

  function connect() {
    var scheme = location.protocol === "https:" ? "wss://" : "ws://";
    var socket = new WebSocket(scheme + location.host + "/ws/notifications/");
    socket.onopen = function () {
      delay = 1000;
      if (wasConnected) scheduleRefresh();  // rattrape ce qui a changé pendant la coupure
      wasConnected = true;
    };
    socket.onmessage = function (e) {
      var data = JSON.parse(e.data);
      if (data.event === "notification") notify(data);
      if (data.event === "refresh") scheduleRefresh(data.ticket);
    };
    // Connexion perdue : nouvel essai, de plus en plus espacé (30 s au maximum).
    socket.onclose = function () {
      setTimeout(connect, delay);
      delay = Math.min(delay * 2, 30000);
    };
  }
  connect();
})();