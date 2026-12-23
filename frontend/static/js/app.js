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

  // Les messages de confirmation disparaissent après quelques secondes.
  setTimeout(function () {
    document.querySelectorAll(".flash-success").forEach(function (el) { el.remove(); });
  }, 5000);
})();


// Notifications en direct (WebSocket) : compteur et message en bas de l'écran.
(function () {
  var badge = document.getElementById("notif-badge");
  if (!badge || !window.WebSocket) return;  // seulement pour les agents connectés
  var box = document.createElement("div");
  box.className = "toasts";
  box.setAttribute("role", "status");
  document.body.appendChild(box);
  var delay = 1000;

  function show(data) {
    badge.textContent = data.unread;
    badge.hidden = data.unread === 0;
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

  function connect() {
    var scheme = location.protocol === "https:" ? "wss://" : "ws://";
    var socket = new WebSocket(scheme + location.host + "/ws/notifications/");
    socket.onopen = function () { delay = 1000; };
    socket.onmessage = function (e) { show(JSON.parse(e.data)); };
    // Connexion perdue : nouvel essai, de plus en plus espacé (30 s au maximum).
    socket.onclose = function () {
      setTimeout(connect, delay);
      delay = Math.min(delay * 2, 30000);
    };
  }
  connect();
})();