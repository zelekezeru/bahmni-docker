/* Shone guide: the ? help button, first-login tour, staff profile prompt,
 * patient details shortcut and medical record download.
 * Loaded on every Bahmni page by the proxy. Plain ES5, no libraries.
 * It only reads the page address and calls Bahmni/OpenMRS and the Shone
 * portal with the user's own session; it never changes Bahmni's screens. */
(function () {
  "use strict";
  if (window.__shoneGuide) { return; }
  window.__shoneGuide = true;

  var BASE = "/bahmni_config/openmrs";
  var PORTAL = "/openmrs/shone-portal/api";
  var lang = "en", words = {}, content = null, me = null, current = null;

  function store(k, v) { try { if (v === undefined) { return window.localStorage.getItem(k); } window.localStorage.setItem(k, v); } catch (e) { return null; } }
  function sess(k, v) { try { if (v === undefined) { return window.sessionStorage.getItem(k); } window.sessionStorage.setItem(k, v); } catch (e) { return null; } }
  var facility = { name: "", name_am: "" };
  function facilityName() { return ((lang === "am" || lang === "ti") && facility.name_am) || facility.name || "your hospital"; }
  function t(key) { return String(words[key] || key).replace(/\{facility\}/g, facilityName()); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) { e.className = cls; } if (html != null) { e.innerHTML = html; } return e; }

  function getJSON(url) {
    return new Promise(function (resolve) {
      var x = new XMLHttpRequest();
      x.open("GET", url, true);
      x.withCredentials = true;
      x.onload = function () { try { resolve(x.status < 400 ? JSON.parse(x.responseText) : null); } catch (e) { resolve(null); } };
      x.onerror = function () { resolve(null); };
      x.send();
    });
  }
  function postJSON(url, body) {
    return new Promise(function (resolve) {
      var x = new XMLHttpRequest();
      x.open("POST", url, true);
      x.setRequestHeader("Content-Type", "application/json");
      x.onload = function () { var b = null; try { b = JSON.parse(x.responseText); } catch (e) { } resolve({ ok: x.status < 400, body: b }); };
      x.onerror = function () { resolve({ ok: false, body: { error: "network" } }); };
      x.send(JSON.stringify(body));
    });
  }

  /* ---------- Ethiopian calendar ---------- */
  var ET_MONTHS = ["መስከረም", "ጥቅምት", "ኅዳር", "ታኅሣሥ", "ጥር", "የካቲት", "መጋቢት", "ሚያዝያ", "ግንቦት", "ሰኔ", "ሐምሌ", "ነሐሴ", "ጳጉሜ"];
  var ET_MONTHS_LATIN = ["Meskerem", "Tikimt", "Hidar", "Tahsas", "Tir", "Yekatit", "Megabit", "Miyazya", "Ginbot", "Sene", "Hamle", "Nehase", "Pagume"];
  function toEthiopian(d) {
    var a = Math.floor((14 - (d.getMonth() + 1)) / 12), y = d.getFullYear() + 4800 - a, m = d.getMonth() + 1 + 12 * a - 3;
    var jdn = d.getDate() + Math.floor((153 * m + 2) / 5) + 365 * y + Math.floor(y / 4) - Math.floor(y / 100) + Math.floor(y / 400) - 32045;
    var r = (jdn - 1723856) % 1461, n = (r % 365) + 365 * Math.floor(r / 1460);
    return { year: 4 * Math.floor((jdn - 1723856) / 1461) + Math.floor(r / 365) - Math.floor(r / 1460), month: Math.floor(n / 30) + 1, day: (n % 30) + 1 };
  }
  function etDateText(d) {
    var e = toEthiopian(d);
    var names = (lang === "am" || lang === "ti") ? ET_MONTHS : ET_MONTHS_LATIN;
    return names[e.month - 1] + " " + e.day + ", " + e.year;
  }
  function fromEthiopian(y, m, d) {
    var jdn = (1723856 + 365) + 365 * (y - 1) + Math.floor(y / 4) + 30 * m + d - 31;
    var a = jdn + 32044, b = Math.floor((4 * a + 3) / 146097), c = a - Math.floor(146097 * b / 4),
      dd = Math.floor((4 * c + 3) / 1461), e = c - Math.floor(1461 * dd / 4), mm = Math.floor((5 * e + 2) / 153);
    return new Date(100 * b + dd - 4800 + Math.floor(mm / 10), mm + 3 - 12 * Math.floor(mm / 10) - 1, e - Math.floor((153 * mm + 2) / 5) + 1);
  }
  window.ShoneEthiopianDate = toEthiopian;
  window.ShoneGregorianDate = fromEthiopian;

  /* ---------- light and dark mode ---------- */
  function mode() { return store("shoneMode") || "default"; }
  function applyMode() {
    var m = mode();
    if (m === "default") { document.documentElement.removeAttribute("data-shg-mode"); }
    else if (m === "auto") { document.documentElement.setAttribute("data-shg-mode", window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"); }
    else { document.documentElement.setAttribute("data-shg-mode", m); }
  }
  function loadThemeVars() {
    if (!document.querySelector("link[href*='facility/theme-vars.css']")) {
      var l = document.createElement("link");
      l.rel = "stylesheet"; l.href = BASE + "/apps/facility/theme-vars.css?v=" + Math.floor(Date.now() / 600000);
      document.head.appendChild(l);
    }
    applyMode();
    if (window.matchMedia) { matchMedia("(prefers-color-scheme: dark)").addEventListener("change", applyMode); }
  }
  function modeHtml() {
    var m = mode();
    var opts = [["light", "UI_MODE_LIGHT"], ["dark", "UI_MODE_DARK"], ["auto", "UI_MODE_AUTO"]];
    return "<h3>" + esc(t("UI_MODE")) + "</h3><div class='shg-row shg-seg'>" + opts.map(function (o) {
      var on = m === o[0] || (m === "default" && o[0] === "light");
      return "<button type='button' class='shg-btn " + (on ? "" : "ghost") + "' data-mode='" + o[0] + "'>" + esc(t(o[1])) + "</button>"; }).join("") + "</div>";
  }

  /* ---------- calendar switch: show the Ethiopian date beside every date on the screen ---------- */
  var MON = { jan: 0, feb: 1, mar: 2, apr: 3, may: 4, jun: 5, jul: 6, aug: 7, sep: 8, oct: 9, nov: 10, dec: 11 };
  var DATE_RE = /\b(\d{1,2})[ \-](Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[ \-,]+(\d{4}|\d{2})\b|\b(\d{4})-(\d{2})-(\d{2})\b|\b(\d{1,2})\/(\d{1,2})\/(\d{4})\b/g;
  function calendar() { return store("shoneCalendar") || facility.calendar || "et"; }
  function parseDate(m) {
    if (m[2]) { var y = +m[3]; if (y < 100) { y += 2000; } return new Date(y, MON[m[2].toLowerCase().slice(0, 3)], +m[1]); }
    if (m[4]) { return new Date(+m[4], +m[5] - 1, +m[6]); }
    return new Date(+m[9], +m[8] - 1, +m[7]);  // Bahmni shows dd/mm/yyyy
  }
  function etShort(d) {
    var e = toEthiopian(d);
    return e.day + " " + ((lang === "am" || lang === "ti") ? ET_MONTHS : ET_MONTHS_LATIN)[e.month - 1] + " " + e.year;
  }
  var annotating = false;
  function annotate(root) {
    if (annotating || calendar() !== "et") { return; }
    annotating = true;
    try {
      var walker = document.createTreeWalker(root || document.body, NodeFilter.SHOW_TEXT, {
        acceptNode: function (n) {
          var p = n.parentNode;
          if (!p || !n.nodeValue || n.nodeValue.length > 400 || !/\d/.test(n.nodeValue)) { return NodeFilter.FILTER_REJECT; }
          if (/^(SCRIPT|STYLE|TEXTAREA|INPUT|SELECT|OPTION)$/.test(p.nodeName) || p.isContentEditable) { return NodeFilter.FILTER_REJECT; }
          if (p.closest && p.closest(".shg-panel,.shg-modal,.shg-et,[contenteditable]")) { return NodeFilter.FILTER_REJECT; }
          var next = n.nextSibling;  // already has its Ethiopian date
          if (next && next.nodeType === 1 && next.classList.contains("shg-et")) { return NodeFilter.FILTER_REJECT; }
          return NodeFilter.FILTER_ACCEPT;
        }
      });
      var nodes = [];
      while (walker.nextNode()) { nodes.push(walker.currentNode); }
      nodes.forEach(function (n) {
        DATE_RE.lastIndex = 0;
        var text = n.nodeValue, m, last = 0, parts = [], found = false;
        while ((m = DATE_RE.exec(text))) {
          var d = parseDate(m);
          if (isNaN(d.getTime()) || d.getFullYear() < 1900 || d.getFullYear() > 2100) { continue; }
          found = true;
          parts.push(document.createTextNode(text.slice(last, m.index + m[0].length)));
          var tag = document.createElement("span");
          tag.className = "shg-et";
          tag.textContent = " (" + etShort(d) + ")";
          parts.push(tag);
          last = m.index + m[0].length;
        }
        if (!found) { return; }
        parts.push(document.createTextNode(text.slice(last)));
        var p = n.parentNode;
        parts.forEach(function (x) { p.insertBefore(x, n); });
        p.removeChild(n);
      });
    } finally { annotating = false; }
  }
  function clearAnnotations() {
    Array.prototype.forEach.call(document.querySelectorAll(".shg-et"), function (e) { e.parentNode && e.parentNode.removeChild(e); });
  }
  var annotateTimer;
  function watchDates() {
    annotate(document.body);
    new MutationObserver(function () { clearTimeout(annotateTimer); annotateTimer = setTimeout(function () { annotate(document.body); }, 400); })
      .observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  function setCalendar(c) {
    store("shoneCalendar", c);
    clearAnnotations();
    if (c === "et") { annotate(document.body); }
    if (calChip) { calChip.textContent = c === "et" ? "ዓ.ም" : "G.C."; calChip.title = t("UI_CAL_TITLE") + ": " + t(c === "et" ? "UI_CAL_ET" : "UI_CAL_GC"); }
  }
  var calChip;
  function buildCalendarChip() {
    calChip = el("button", "shg-cal");
    calChip.type = "button";
    calChip.onclick = function () { setCalendar(calendar() === "et" ? "gc" : "et"); if (panel && panel.classList.contains("open")) { render(); } };
    document.body.appendChild(calChip);
    setCalendar(calendar());
    placeCalendarChip();
  }
  function calendarHtml() {
    var c = calendar();
    var months = ((lang === "am" || lang === "ti") ? ET_MONTHS : ET_MONTHS_LATIN).map(function (n, i) { return "<option value='" + (i + 1) + "'>" + esc(n) + "</option>"; }).join("");
    var e = toEthiopian(new Date());
    return "<h3>" + esc(t("UI_CAL_TITLE")) + "</h3><div class='shg-row shg-seg'>" +
      "<button type='button' class='shg-btn " + (c === "et" ? "" : "ghost") + "' data-cal='et'>" + esc(t("UI_CAL_ET")) + "</button>" +
      "<button type='button' class='shg-btn " + (c === "gc" ? "" : "ghost") + "' data-cal='gc'>" + esc(t("UI_CAL_GC")) + "</button></div>" +
      "<p class='shg-muted'>" + esc(t("UI_CAL_HELP")) + "</p>" +
      "<details class='shg-conv'><summary>" + esc(t("UI_CAL_CONVERT")) + "</summary><p class='shg-muted'>" + esc(t("UI_CAL_ET_TO_GC")) + "</p>" +
      "<div class='shg-row'><input type='number' min='1' max='30' value='" + e.day + "' data-et='d' aria-label='" + esc(t("UI_CAL_DAY")) + "' style='width:70px'>" +
      "<select data-et='m' aria-label='" + esc(t("UI_CAL_MONTH")) + "'>" + months + "</select>" +
      "<input type='number' min='1900' max='2100' value='" + e.year + "' data-et='y' aria-label='" + esc(t("UI_CAL_YEAR")) + "' style='width:90px'></div>" +
      "<div class='shg-next'><b>" + esc(t("UI_CAL_GC")) + "</b><span data-et='out'></span></div></details>";
  }
  function wireCalendar(root) {
    Array.prototype.forEach.call(root.querySelectorAll("[data-cal]"), function (b) {
      b.onclick = function () { setCalendar(b.getAttribute("data-cal")); render(); };
    });
    var d = root.querySelector("[data-et=d]"), m = root.querySelector("[data-et=m]"), y = root.querySelector("[data-et=y]"), out = root.querySelector("[data-et=out]");
    if (!d) { return; }
    m.value = String(toEthiopian(new Date()).month);
    function show() {
      var g = fromEthiopian(+y.value, +m.value, +d.value);
      var pad = function (n) { return (n < 10 ? "0" : "") + n; };
      out.textContent = isNaN(g.getTime()) ? "—" : pad(g.getDate()) + "/" + pad(g.getMonth() + 1) + "/" + g.getFullYear() + "  ·  " + g.toDateString();
    }
    d.oninput = m.onchange = y.oninput = show;
    show();
  }

  // type a date the Ethiopian way: a button beside each date box fills it in
  function dateHelpers() {
    Array.prototype.forEach.call(document.querySelectorAll("input[type=date]:not([data-shg-et])"), function (input) {
      if (input.closest(".shg-etpick, .shg-panel")) { return; }
      input.setAttribute("data-shg-et", "1");
      var open = el("button", "shg-etbtn"), box = null;
      open.type = "button"; open.textContent = "ዓ.ም"; open.title = t("UI_CAL_ET_TO_GC");
      input.parentNode.insertBefore(open, input.nextSibling);
      open.onclick = function (ev) {
        ev.preventDefault();
        if (box) { box.remove(); box = null; return; }
        var names = (lang === "am" || lang === "ti") ? ET_MONTHS : ET_MONTHS_LATIN;
        var now = input.value ? new Date(input.value + "T12:00:00") : new Date(), e = toEthiopian(now);
        box = el("span", "shg-etpick");
        box.innerHTML = "<input type='number' min='1' max='30' aria-label='" + esc(t("UI_CAL_DAY")) + "' value='" + e.day + "'><select aria-label='" + esc(t("UI_CAL_MONTH")) + "'>" +
          names.map(function (n, i) { return "<option value='" + (i + 1) + "'" + (i + 1 === e.month ? " selected" : "") + ">" + esc(n) + "</option>"; }).join("") +
          "</select><input type='number' min='1900' max='2100' aria-label='" + esc(t("UI_CAL_YEAR")) + "' value='" + e.year + "'><button type='button'>✓</button>";
        open.parentNode.insertBefore(box, open.nextSibling);
        box.querySelector("button").onclick = function () {
          var n = box.querySelectorAll("input"), month = +box.querySelector("select").value, day = +n[0].value, year = +n[1].value;
          var g = fromEthiopian(year, month, day), back = toEthiopian(g);
          if (back.day !== day || back.month !== month) { n[0].setCustomValidity("?"); n[0].reportValidity(); return; }
          var pad = function (x) { return (x < 10 ? "0" : "") + x; };
          input.value = g.getFullYear() + "-" + pad(g.getMonth() + 1) + "-" + pad(g.getDate());
          ["input", "change", "blur"].forEach(function (type) { input.dispatchEvent(new Event(type, { bubbles: true })); });
          box.remove(); box = null;
        };
      };
    });
  }
  function watchDateBoxes() {
    var wait;
    function run() { if (calendar() === "et") { dateHelpers(); } }
    run();
    new MutationObserver(function () { clearTimeout(wait); wait = setTimeout(run, 500); }).observe(document.body, { childList: true, subtree: true });
  }

  /* ---------- which screen ---------- */
  function findScreen() {
    if (!content) { return null; }
    var url = location.pathname + location.hash, found = null;
    for (var i = 0; i < content.screens.length; i++) {
      try { if (new RegExp(content.screens[i].pattern).test(url)) { found = content.screens[i]; } } catch (e) { }
    }
    return found;
  }
  function patientUuid() {
    var m = (location.hash + location.search).match(/patient(?:Uuid=|\/)([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/i);
    return m ? m[1] : null;
  }
  function myRoles() { return me ? me.roles : []; }
  function hasPriv(p) { return me && me.privileges.indexOf(p) >= 0; }

  /* ---------- the ? button and panel ---------- */
  var btn, panel, body;
  function build() {
    btn = el("button", "shg-fab", "?");
    btn.type = "button";
    btn.setAttribute("aria-label", t("UI_HELP"));
    btn.title = t("UI_HELP_TITLE");
    btn.onclick = function (e) { if (btn._moved) { btn._moved = false; return; } panel.classList.contains("open") ? close() : open(); };
    makeDraggable(btn);
    panel = el("aside", "shg-panel");
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", t("UI_HELP"));
    document.body.appendChild(btn);
    document.body.appendChild(panel);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { close(); }
      if (e.key === "F1" || (e.key === "?" && e.shiftKey && !/input|textarea|select/i.test((e.target || {}).tagName || ""))) { e.preventDefault(); open(); }
    });
  }
  function placeCalendarChip() {
    if (!calChip || !btn) { return; }
    var r = btn.getBoundingClientRect();
    calChip.style.left = Math.max(6, r.left - calChip.offsetWidth - 10) + "px";
    calChip.style.top = (r.top + r.height / 2 - 14) + "px";
    calChip.style.right = "auto"; calChip.style.bottom = "auto";
  }
  function makeDraggable(el) {
    var saved = null;
    try { saved = JSON.parse(store("shoneFabPos") || "null"); } catch (e) { }
    function apply(x, y) {
      x = Math.min(Math.max(8, x), window.innerWidth - el.offsetWidth - 8);
      y = Math.min(Math.max(8, y), window.innerHeight - el.offsetHeight - 8);
      el.style.left = x + "px"; el.style.top = y + "px"; el.style.right = "auto"; el.style.bottom = "auto";
      placeCalendarChip();
    }
    if (saved) { setTimeout(function () { apply(saved.x * window.innerWidth, saved.y * window.innerHeight); }, 0); }
    var start = null;
    el.addEventListener("pointerdown", function (e) {
      var r = el.getBoundingClientRect();
      start = { x: e.clientX, y: e.clientY, left: r.left, top: r.top };
      el.setPointerCapture(e.pointerId);
    });
    el.addEventListener("pointermove", function (e) {
      if (!start) { return; }
      var dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (!el._moved && Math.abs(dx) + Math.abs(dy) < 6) { return; }
      el._moved = true; el.classList.add("dragging");
      apply(start.left + dx, start.top + dy);
    });
    el.addEventListener("pointerup", function () {
      if (start && el._moved) {
        var r = el.getBoundingClientRect();
        store("shoneFabPos", JSON.stringify({ x: r.left / window.innerWidth, y: r.top / window.innerHeight }));
      }
      start = null; el.classList.remove("dragging");
    });
    window.addEventListener("resize", function () { var r = el.getBoundingClientRect(); apply(r.left, r.top); });
  }
  function close() { panel.classList.remove("open"); btn.classList.remove("open"); }
  function open() { render(); panel.classList.add("open"); btn.classList.add("open"); var q = panel.querySelector(".shg-ask input"); if (q) { q.focus(); } }

  function stepsHtml(s) {
    var next = s.next;
    var roles = myRoles();
    for (var r in s.role_next) { if (roles.indexOf(r) >= 0) { next = s.role_next[r]; } }
    return "<h3>" + esc(t("UI_WHAT_HERE")) + "</h3><ol class='shg-steps'>" +
      s.steps.map(function (k) { return "<li>" + esc(t(k)) + "</li>"; }).join("") + "</ol>" +
      "<div class='shg-next'><b>" + esc(t("UI_NEXT_STEP")) + "</b><span>" + esc(t(next)) + "</span></div>";
  }

  function render() {
    current = findScreen();
    var now = new Date();
    var html = "<header><div><small>" + esc(t("UI_TODAY")) + ": " + now.toISOString().slice(0, 10) +
      " · " + esc(etDateText(now)) + " <span class='shg-muted'>(" + esc(t("UI_ET_CAL")) + ")</span></small>" +
      "<h2>" + esc(current ? t(current.title) : t("UI_HELP_TITLE")) + "</h2></div>" +
      (me ? "<div class='shg-avatar sm'>" + (me.has_photo ? "<img src='" + PORTAL + "/staff/" + me.uuid + "/photo' alt=''>" : esc((me.username || "?").charAt(0).toUpperCase())) + "</div>" : "") +
      "<button type='button' class='shg-x' aria-label='" + esc(t("UI_CLOSE")) + "'>×</button></header>";
    html += "<div class='shg-body'>";
    html += current ? stepsHtml(current) : "<p>" + esc(t("UI_TOUR_HELP")) + "</p>";
    html += "<div class='shg-patient'></div><div class='shg-stock'></div>";
    html += calendarHtml();
    html += modeHtml();
    html += "<div class='shg-ask'><input type='search' placeholder='" + esc(t("UI_ASK")) + "'><div class='shg-answers'></div></div>";
    html += "<div class='shg-links'>" +
      "<a class='shg-btn' href='" + BASE + "/apps/shone-guide/hub.html'>" + esc(t("UI_TRAINING_HUB")) + "</a>" +
      "<button type='button' class='shg-btn ghost' data-act='tour'>" + esc(t("UI_TOUR_AGAIN")) + "</button>" +
      "<button type='button' class='shg-btn ghost' data-act='profile'>" + esc(t("UI_MY_PROFILE")) + "</button>" +
      (me && (me.is_admin || hasPriv("Shone Staff Reports") || hasPriv("Shone Finance Reports")) ? "<a class='shg-btn ghost' href='/openmrs/shone-portal/'>" + esc(t("UI_PORTAL")) + "</a>" : "") +
      (me && me.privileges.some(function (p) { return p.indexOf("app:") === 0; }) ? "<a class='shg-btn ghost' href='/openmrs/shone-portal/desk'>" + (lang === "am" ? "መቀበያ፦ ካርድ እና ወረፋ" : "Front desk: cards and queue") + "</a>" : "") +
      (me && me.availability && me.availability.check ? "<a class='shg-btn ghost' href='/openmrs/shone-portal/#availability'>" + (lang === "am" ? "የመድኃኒትና ምርመራ አቅርቦት" : "Medicine and test availability") + "</a>" : "") +
      (usesOdoo() ? "<a class='shg-btn ghost' target='_blank' rel='noopener' href='" + odooUrl() + "'>" + esc(t("UI_OPEN_BILLING")) + "</a>" : "") +
      "</div>";
    if (me && me.roles.length) {
      html += "<p class='shg-muted'>" + esc(t("UI_YOUR_ROLES")) + ": " + me.roles.filter(function (r) { return r.indexOf("Shone ") === 0; })
        .map(function (r) { var c = roleCfg(r); return esc(c ? t(c.label) : r); }).join(" · ") + "</p>";
    }
    html += "</div>";
    panel.innerHTML = html;
    panel.querySelector(".shg-x").onclick = close;
    panel.querySelector("[data-act=tour]").onclick = function () { close(); tour(true); };
    panel.querySelector("[data-act=profile]").onclick = function () { close(); profileForm(true); };
    var input = panel.querySelector(".shg-ask input");
    input.oninput = function () { answer(input.value, panel.querySelector(".shg-answers")); };
    renderPatient(panel.querySelector(".shg-patient"));
    renderStock(panel.querySelector(".shg-stock"));
    wireCalendar(panel);
    Array.prototype.forEach.call(panel.querySelectorAll("[data-mode]"), function (b) {
      b.onclick = function () { store("shoneMode", b.getAttribute("data-mode")); applyMode(); render(); };
    });
  }

  /* ---------- billing link and low stock ---------- */
  var ODOO_ROLES = ["Shone Cashier", "Shone Pharmacist", "Shone Store Keeper", "Shone Auditor", "Shone Management", "Shone Super Admin"];
  var STOCK_ROLES = ["Shone Pharmacist", "Shone Store Keeper", "Shone Management", "Shone Auditor", "Shone Super Admin"];
  function anyRole(list) { return myRoles().some(function (r) { return list.indexOf(r) >= 0; }); }
  function usesOdoo() { return me && (me.is_admin || anyRole(ODOO_ROLES)); }
  function odooUrl() { return window.SHONE_ODOO_URL || ("http://" + location.hostname + ":8069/web"); }
  function renderStock(box) {
    if (!me || !(me.is_admin || anyRole(STOCK_ROLES))) { return; }
    getJSON(PORTAL + "/stock/low").then(function (d) {
      if (!d || !d.items) { return; }
      if (!d.items.length) { box.innerHTML = "<p class='shg-muted'>" + esc(t("UI_LOW_STOCK_NONE")) + "</p>"; return; }
      box.innerHTML = "<div class='shg-warn'><b>" + esc(t("UI_LOW_STOCK")) + " (" + d.items.length + ")</b>" +
        d.items.slice(0, 12).map(function (i) {
          return "<span>" + esc(i.item) + " — " + esc(t("UI_ON_HAND")) + " " + i.on_hand + ", " + esc(t("UI_MINIMUM")) + " " + i.minimum + "</span>";
        }).join("") + "</div>";
    });
  }

  function roleCfg(name) {
    if (!content) { return null; }
    for (var i = 0; i < content.roles.length; i++) { if (content.roles[i].name === name) { return content.roles[i]; } }
    return null;
  }

  /* Search every screen's words in the user's language and English. */
  function norm(s) { return String(s || "").toLowerCase().replace(/[?.,!:;]/g, " "); }
  function answer(q, box) {
    q = norm(q).trim();
    if (q.length < 2) { box.innerHTML = ""; return; }
    var terms = q.split(/\s+/).filter(function (w) { return w.length > 1; });
    var scored = content.screens.map(function (s) {
      var text = norm([t(s.title)].concat(s.steps.map(t), [t(s.next)]).join(" ") + " " + s.id.replace("-", " "));
      var score = 0;
      terms.forEach(function (w) { if (text.indexOf(w) >= 0) { score += 1; } });
      if (current && s.id === current.id) { score += 0.5; }
      if (s.roles.some(function (r) { return myRoles().indexOf(r) >= 0; })) { score += 0.25; }
      return { s: s, score: score };
    }).filter(function (x) { return x.score >= 1; }).sort(function (a, b) { return b.score - a.score; }).slice(0, 4);
    if (!scored.length) { box.innerHTML = "<p class='shg-muted'>" + esc(t("UI_NO_MATCH")) + "</p>"; return; }
    box.innerHTML = scored.map(function (x) {
      return "<details><summary>" + esc(t(x.s.title)) + "</summary>" + stepsHtml(x.s) + "</details>";
    }).join("");
  }

  /* ---------- patient: missing details + record download ---------- */
  function renderPatient(box) {
    var uuid = patientUuid();
    if (!uuid || !me) { return; }
    var canRecord = me.is_admin || hasPriv("app:clinical") || hasPriv("app:registration") || hasPriv("app:adt");
    var html = "";
    if (canRecord) {
      html += "<a class='shg-btn green' href='" + PORTAL + "/patient/" + uuid + "/record.pdf'>" + esc(t("UI_DOWNLOAD_RECORD")) + "</a>" +
        "<p class='shg-muted'>" + esc(t("UI_RECORD_NOTE")) + "</p>";
    }
    box.innerHTML = html;
    if (!me.can_edit_patient_details) { return; }
    getJSON(PORTAL + "/patient/" + uuid + "/details").then(function (d) {
      if (!d || !d.missing || !d.missing.length) { return; }
      var miss = d.missing.map(function (m) { return t(m === "phone" ? "UI_MISSING_PHONE" : "UI_MISSING_NATIONAL_ID"); }).join(", ");
      var card = el("div", "shg-warn", "<b>" + esc(t("UI_PATIENT_MISSING")) + "</b><span>" + esc(miss) + "</span>");
      var b = el("button", "shg-btn", esc(t("UI_ADD_MISSING")));
      b.type = "button";
      b.onclick = function () { patientForm(uuid, d.values || {}); };
      card.appendChild(b);
      box.insertBefore(card, box.firstChild);
    });
  }

  var PHONE = /^\+?[0-9 ]{9,15}$/, NID = /^[0-9A-Za-z \-]{6,20}$/;
  function field(name, label, value, rx) {
    return "<label class='shg-field'><span>" + esc(t(label)) + "</span><input name='" + name + "' value='" + esc(value || "") +
      "' inputmode='" + (name === "national_id" ? "text" : "tel") + "' data-rx='" + (rx === PHONE ? "p" : "n") + "'><em>" + esc(t("UI_INVALID")) + "</em></label>";
  }
  function modal(title, sub, inner, onSave, laterLabel) {
    var wrap = el("div", "shg-modal");
    wrap.innerHTML = "<form class='shg-card' novalidate><h2>" + esc(title) + "</h2>" + (sub ? "<p class='shg-muted'>" + esc(sub) + "</p>" : "") + inner +
      "<div class='shg-msg'></div><div class='shg-row'><button type='submit' class='shg-btn green'>" + esc(t("UI_SAVE")) + "</button>" +
      "<button type='button' class='shg-btn ghost' data-act='later'>" + esc(t(laterLabel || "UI_CLOSE")) + "</button></div></form>";
    document.body.appendChild(wrap);
    var form = wrap.querySelector("form");
    var first = form.querySelector("input:not([type=file])"); if (first) { first.focus(); }
    wrap.querySelector("[data-act=later]").onclick = function () { wrap.parentNode.removeChild(wrap); };
    form.onsubmit = function (e) {
      e.preventDefault();
      var data = {}, ok = true;
      Array.prototype.forEach.call(form.querySelectorAll("input:not([type=file])"), function (i) {
        var v = i.value.trim(), rx = i.getAttribute("data-rx") === "p" ? PHONE : NID;
        if (i.type === "file") { return; }
      var bad = v && !rx.test(v);
        i.parentNode.classList.toggle("bad", !!bad);
        if (bad) { ok = false; }
        data[i.name] = v;
      });
      if (!ok) { return; }
      onSave(data).then(function (r) {
        if (r.ok) { form.querySelector(".shg-msg").textContent = t("UI_SAVED"); setTimeout(function () { if (wrap.parentNode) { wrap.parentNode.removeChild(wrap); } }, 900); }
        else { form.querySelector(".shg-msg").textContent = (r.body && (typeof r.body.error === "string" ? r.body.error : JSON.stringify(r.body.error))) || "Error"; }
      });
    };
  }
  function patientForm(uuid, values) {
    modal(t("UI_ADD_MISSING"), "", field("phone", "UI_PHONE", values.phone, PHONE) + field("alt_phone", "UI_ALT_PHONE", values.alt_phone, PHONE) +
      field("national_id", "UI_NATIONAL_ID", values.national_id, NID), function (data) {
        return postJSON(PORTAL + "/patient/" + uuid + "/details", data).then(function (r) { if (r.ok) { setTimeout(render, 1000); } return r; });
      });
  }
  function photoBlock() {
    var src = me && me.has_photo ? PORTAL + "/staff/" + me.uuid + "/photo?t=" + Date.now() : "";
    return "<div class='shg-photo'><div class='shg-avatar'>" + (src ? "<img src='" + src + "' alt=''>" : esc((me.username || "?").charAt(0).toUpperCase())) +
      "</div><label class='shg-btn ghost'>" + esc(t("UI_MY_PHOTO")) + "<input type='file' accept='image/png,image/jpeg,image/webp' hidden></label></div>";
  }
  function wirePhoto(root) {
    var input = root.querySelector(".shg-photo input");
    if (!input) { return; }
    input.onchange = function () {
      var f = input.files[0]; if (!f) { return; }
      var fd = new FormData(); fd.append("file", f);
      var x = new XMLHttpRequest();
      x.open("POST", PORTAL + "/me/photo", true);
      x.onload = function () {
        if (x.status < 400) { me.has_photo = true; root.querySelector(".shg-avatar").innerHTML = "<img src='" + PORTAL + "/staff/" + me.uuid + "/photo?t=" + Date.now() + "' alt=''>"; }
        else { try { alert(JSON.parse(x.responseText).error); } catch (e) { } }
      };
      x.send(fd);
    };
  }
  function profileForm(force) {
    if (!me) { return; }
    if (!force && (!me.missing || !me.missing.length || sess("shoneProfileLater"))) { return; }
    modal(t("UI_PROFILE_ASK"), t("UI_PROFILE_WHY"), photoBlock() + field("phone", "UI_PHONE", me.profile.phone, PHONE) +
      field("national_id", "UI_NATIONAL_ID", me.profile.national_id, NID), function (data) {
        return postJSON(PORTAL + "/me/profile", data).then(function (r) { if (r.ok) { me.missing = []; } return r; });
      }, "UI_LATER");
    var modals = document.querySelectorAll(".shg-modal");
    wirePhoto(modals[modals.length - 1] || document.body);
    sess("shoneProfileLater", "1");
  }

  /* ---------- first-login tour, by role ---------- */
  function tour(force) {
    if (!me || !content) { return; }
    var key = "shoneTourSeen:" + me.username + ":" + content.version;
    if (!force && store(key)) { profileForm(false); return; }
    var mine = myRoles().map(roleCfg).filter(Boolean);
    var pages = [{ title: t("UI_WELCOME"), text: t("UI_WELCOME_SUB") }];
    mine.forEach(function (r) {
      var lessons = r.lessons.map(function (l) { return "<li>" + esc(t(content.lessons[l])) + "</li>"; }).join("");
      pages.push({ title: t(r.label), text: t(r.does), extra: lessons ? "<ul class='shg-steps'>" + lessons + "</ul>" : "" });
    });
    pages.push({ title: t("UI_HELP"), text: t("UI_TOUR_MENU") + " " + t("UI_TOUR_HELP") });
    var i = 0, wrap = el("div", "shg-modal");
    document.body.appendChild(wrap);
    function show() {
      var p = pages[i];
      wrap.innerHTML = "<div class='shg-card shg-tour'><div class='shg-dots'>" + pages.map(function (_, j) { return "<i" + (j === i ? " class='on'" : "") + "></i>"; }).join("") +
        "</div><h2>" + esc(p.title) + "</h2><p>" + esc(p.text) + "</p>" + (p.extra || "") +
        "<div class='shg-row'>" + (i > 0 ? "<button type='button' class='shg-btn ghost' data-a='b'>" + esc(t("UI_BACK")) + "</button>" : "") +
        "<button type='button' class='shg-btn " + (i === pages.length - 1 ? "green" : "") + "' data-a='n'>" + esc(t(i === pages.length - 1 ? "UI_DONE" : "UI_NEXT")) + "</button>" +
        "<a class='shg-btn ghost' href='" + BASE + "/apps/shone-guide/hub.html'>" + esc(t("UI_TRAINING_HUB")) + "</a></div></div>";
      var b = wrap.querySelector("[data-a=b]"); if (b) { b.onclick = function () { i--; show(); }; }
      wrap.querySelector("[data-a=n]").onclick = function () {
        if (i < pages.length - 1) { i++; show(); return; }
        store(key, "1"); wrap.parentNode.removeChild(wrap); profileForm(false);
      };
    }
    show();
  }

  /* ---------- the hospital's own name in place of the software's ---------- */
  // Set in the portal: Settings > System name. Only text people read is changed: never web
  // addresses, form values or anything being typed.
  var OLD_NAME = /(?:\bbahmni(?:\s+emr)?\b|ባህምኒ|ባሕምኒ)/gi;
  function systemName() { return facility.system_name || facilityName(); }
  function renamed(text) { OLD_NAME.lastIndex = 0; return OLD_NAME.test(text) ? text.replace(OLD_NAME, systemName()) : text; }
  function renameIn(node) {
    if (node.nodeType === 3) {
      var p = node.parentNode;
      if (p && !/^(SCRIPT|STYLE|TEXTAREA)$/.test(p.nodeName) && !p.isContentEditable) {
        var v = renamed(node.nodeValue);
        if (v !== node.nodeValue) { node.nodeValue = v; }
      }
      return;
    }
    if (node.nodeType !== 1 || /^(SCRIPT|STYLE|TEXTAREA)$/.test(node.nodeName)) { return; }
    if (node.nodeName === "IMG") { swapLogo(node); }
    ["title", "alt", "placeholder", "aria-label"].forEach(function (a) {
      var old = node.getAttribute(a);
      if (old) { var v = renamed(old); if (v !== old) { node.setAttribute(a, v); } }
    });
    for (var c = node.firstChild; c; c = c.nextSibling) { renameIn(c); }
  }
  // the maker's logo becomes the hospital's, or goes if no logo has been uploaded yet
  function swapLogo(img) {
    var src = img.getAttribute("src") || "";
    if (!/bahmni[^\/]*logo|logo[^\/]*bahmni|bahmni(full)?\.(png|svg)|apps\/home\/logo\.png/i.test(src)) { return; }
    if (facility.logo) { img.src = facility.logo; } else { img.style.setProperty("display", "none", "important"); }
  }
  function renameSoftware() {
    function title() { var v = renamed(document.title); if (v !== document.title) { document.title = v; } }
    renameIn(document.body);
    title();
    new MutationObserver(function (changes) {
      changes.forEach(function (m) {
        if (m.type === "characterData") { renameIn(m.target); }
        else if (m.type === "attributes") { if (m.attributeName === "src") { swapLogo(m.target); } else { renameIn(m.target); } }
        else { Array.prototype.forEach.call(m.addedNodes, renameIn); }
      });
      title();
    }).observe(document.documentElement, { childList: true, subtree: true, characterData: true,
      attributes: true, attributeFilter: ["src", "title", "alt", "placeholder", "aria-label"] });
    if (facility.logo) {
      var icon = document.querySelector("link[rel*='icon']") || document.head.appendChild(el("link"));
      icon.rel = "icon"; icon.href = facility.logo;
    }
  }

  /* ---------- start ---------- */
  function loadWords() {
    lang = store("NG_TRANSLATE_LANG_KEY") || "en";
    return Promise.all([getJSON(BASE + "/i18n/shone-guide/locale_en.json"),
      lang === "en" ? Promise.resolve({}) : getJSON(BASE + "/i18n/shone-guide/locale_" + lang + ".json")])
      .then(function (r) { words = {}; [r[0] || {}, r[1] || {}].forEach(function (o) { for (var k in o) { if (o[k]) { words[k] = o[k]; } } }); });
  }
  function start() {
    if (!document.body) { return setTimeout(start, 100); }
    var css = document.createElement("link");
    css.rel = "stylesheet"; css.href = BASE + "/apps/shone-guide/guide.css?v=7";
    document.head.appendChild(css);
    loadThemeVars();
    Promise.all([loadWords(), getJSON(BASE + "/apps/shone-guide/content.json"), getJSON(BASE + "/apps/facility/facility.json")]).then(function (r) {
      content = r[1];
      if (r[2]) { facility = r[2]; }
      renameSoftware();
      if (!content) { return; }
      build();
      buildCalendarChip();
      watchDates();
      watchDateBoxes();
      watchAvailability();
      var signedIn = !/#\/login/.test(location.hash);
      if (!signedIn) { return; }
      getJSON(PORTAL + "/me").then(function (m) {
        me = m;
        if (me) { setTimeout(function () { tour(false); }, 800); }
      });
    });
    window.addEventListener("hashchange", function () {
      if (store("NG_TRANSLATE_LANG_KEY") !== lang) { loadWords().then(function () { if (panel && panel.classList.contains("open")) { render(); } }); }
      if (panel && panel.classList.contains("open")) { render(); }
      if (!me && !/#\/login/.test(location.hash)) { getJSON(PORTAL + "/me").then(function (m) { me = m; if (me) { tour(false); } }); }
    });
  }
  // Cross out, on the ordering screens, what pharmacy or lab has marked unavailable.
  // The server refuses the order in any case; this shows the doctor before they try.
  function watchAvailability() {
    var items = [], fetched = 0, timer;
    function ordering() { return /(treatment|orders|consultation|investigation)/i.test(location.hash); }
    function reasonFor(text) {
      for (var i = 0; i < items.length; i++) {
        var names = [items[i].name, items[i].short];
        for (var j = 0; j < names.length; j++) {
          var n = names[j] && names[j].toLowerCase();
          if (n && (text === n || (items[i].kind === "drug" && text.indexOf(n + " (") === 0))) { return items[i].reason; }
        }
      }
      return null;
    }
    function mark() {
      if (!ordering()) { return; }
      if (Date.now() - fetched > 60000) {
        fetched = Date.now();
        getJSON(PORTAL + "/availability").then(function (d) { if (d && d.items) { items = d.items; mark(); } });
      }
      Array.prototype.forEach.call(document.querySelectorAll("a, button, li, li span"), function (e) {
        if (e.children.length > 1 || e.closest(".shg-panel")) { return; }
        var why = items.length ? reasonFor((e.textContent || "").trim().toLowerCase()) : null;
        if (why) {
          e.classList.add("shg-unavailable");
          e.title = (lang === "am" ? "የለም፦ " : "Not available: ") + why;
        } else if (e.classList.contains("shg-unavailable")) {
          e.classList.remove("shg-unavailable");
          e.removeAttribute("title");
        }
      });
    }
    document.addEventListener("click", function (ev) {
      var hit = ev.target.closest && ev.target.closest(".shg-unavailable");
      // an order already ticked can still be clicked, to take it off
      if (!hit || !ordering() || hit.closest(".active, .selected")) { return; }
      ev.preventDefault();
      ev.stopImmediatePropagation();
      window.alert(hit.title);
    }, true);
    new MutationObserver(function () { clearTimeout(timer); timer = setTimeout(mark, 300); })
      .observe(document.body, { childList: true, subtree: true });
    window.addEventListener("hashchange", function () { fetched = 0; mark(); });
    mark();
  }
  // Ask before anything is deleted on a Bahmni screen; the reason goes to the recycle bin.
  function askBeforeDelete() {
    var X = window.XMLHttpRequest.prototype, open = X.open, send = X.send;
    X.open = function (method, url) { this.shgMethod = String(method).toUpperCase(); this.shgUrl = String(url); return open.apply(this, arguments); };
    X.send = function (body) {
      var mine = this.shgUrl.indexOf("shone-portal") >= 0, api = this.shgUrl.indexOf("/openmrs/") >= 0;
      var deleting = api && !mine && (this.shgMethod === "DELETE" ||
        (this.shgMethod === "POST" && typeof body === "string" && /"voided"\s*:\s*true/.test(body)));
      if (deleting && !/\/session(\?|$)/.test(this.shgUrl)) {
        var am = store("NG_TRANSLATE_LANG_KEY") === "am";
        var why = window.prompt(am ? "ሊሰርዙ ነው። የሚሰርዙበትን ምክንያት ይጻፉ፦" : "You are deleting a record. Write why:");
        if (why === null || why.trim().length < 3) {
          var xhr = this;
          setTimeout(function () { xhr.abort(); xhr.dispatchEvent(new ProgressEvent("abort")); xhr.dispatchEvent(new ProgressEvent("loadend")); }, 0);
          return;
        }
        // headers carry plain characters only, so the reason is encoded
        this.setRequestHeader("X-Shone-Reason", encodeURIComponent(why.trim().slice(0, 200)));
      }
      return send.apply(this, arguments);
    };
  }
  askBeforeDelete();
  if (document.readyState === "loading") { document.addEventListener("DOMContentLoaded", start); } else { start(); }
})();
