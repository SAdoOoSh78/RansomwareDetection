// refreshes the events and warnings every 2 seconds without reloading the page
(function () {
  "use strict";

  var REFRESH_MS = 2000;
  var EMPTY_EVENTS = "No file activity yet. Changes appear here as soon as they happen.";
  var EMPTY_WARNINGS = "No warnings yet. The system is watching your folders.";

  var LEVELS = {
    Critical: { icon: "⛔", css: "level-critical" },
    Warning: { icon: "⚠", css: "level-warning" }
  };

  // always textContent, so file names are shown as text and never run as code
  function cell(row, text) {
    var td = document.createElement("td");
    td.textContent = text == null ? "" : String(text);
    row.appendChild(td);
    return td;
  }

  function emptyRow(body, columns, message) {
    var row = document.createElement("tr");
    var td = cell(row, message);
    td.colSpan = columns;
    td.className = "empty";
    body.appendChild(row);
  }

  function badge(td, text, icon, css) {
    td.textContent = "";
    var span = document.createElement("span");
    span.className = "badge " + css;
    span.textContent = icon + " " + text;
    td.appendChild(span);
  }

  function fillEvents(body, events) {
    body.replaceChildren();
    if (!events.length) return emptyRow(body, 4, EMPTY_EVENTS);
    events.forEach(function (e) {
      var row = document.createElement("tr");
      cell(row, e.occurred_at);
      cell(row, e.event_type);
      cell(row, e.file_name);
      cell(row, e.folder);
      body.appendChild(row);
    });
  }

  function fillWarnings(body, warnings) {
    body.replaceChildren();
    if (!warnings.length) return emptyRow(body, 5, EMPTY_WARNINGS);
    warnings.forEach(function (w) {
      var row = document.createElement("tr");
      cell(row, w.created_at);
      var level = LEVELS[w.level] || { icon: "ℹ", css: "level-other" };
      badge(cell(row, ""), w.level, level.icon, level.css);
      cell(row, w.reason);
      cell(row, w.change_count + " in " + w.window_seconds + "s");
      var open = w.status === "open";
      badge(cell(row, ""), open ? "Open" : "Acknowledged",
            open ? "●" : "✓", open ? "status-open" : "status-done");
      body.appendChild(row);
    });
  }

  function setStatus(text, isError) {
    var el = document.getElementById("live-status");
    if (!el) return;
    el.textContent = text;
    el.className = isError ? "live-status live-error" : "live-status";
  }

  function refresh() {
    if (document.hidden) return;
    fetch("/api/live", { cache: "no-store" })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.error) return setStatus(data.error, true);
        var events = document.getElementById("recent-events");
        var warnings = document.getElementById("recent-warnings");
        if (events) fillEvents(events, data.events);
        if (warnings) fillWarnings(warnings, data.warnings);
        var count = document.getElementById("open-warnings");
        if (count) count.textContent = String(data.open_warnings);
        setStatus("Live · updated " + new Date().toLocaleTimeString(), false);
      })
      .catch(function () {
        setStatus("Cannot reach the app. Trying again...", true);
      });
  }

  window.RewsLive = { fillEvents: fillEvents, fillWarnings: fillWarnings, refresh: refresh };
  if (typeof document !== "undefined" && document.addEventListener) {
    document.addEventListener("visibilitychange", refresh);
    setInterval(refresh, REFRESH_MS);
  }
})();
