/* Admin dashboard: one GET /admin/api/metrics per period, rendered as text, meters and
   one SVG chart. No chart library (the page keeps the strict CSP); every number is
   also present as text, so nothing depends on reading a chart. */

(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var SVG = "http://www.w3.org/2000/svg";

  function el(tag, cls, text, children) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text != null) { node.textContent = String(text); }
    (children || []).forEach(function (c) { if (c) { node.appendChild(c); } });
    return node;
  }

  function svg(tag, attrs) {
    var node = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach(function (k) { node.setAttribute(k, attrs[k]); });
    return node;
  }

  var n = new Intl.NumberFormat();
  function money(v) { v = v || 0; return "$" + v.toFixed(v >= 10 ? 0 : v > 0 && v < 0.1 ? 3 : 2); }
  function pct(a, b) { return b ? Math.round((a / b) * 100) + "%" : "0%"; }
  function secs(ms) { return ms == null ? "\u2013" : (ms / 1000).toFixed(ms < 10000 ? 1 : 0) + " s"; }

  var CATEGORY_NAMES = {
    "01-ux-heuristics": "UX heuristics",
    "02-information-architecture-navigation": "Information architecture and navigation",
    "03-interaction-cognitive-principles": "Interaction and cognitive principles",
    "04-common-ux-patterns": "Common UX patterns",
    "05-forms-multistep-flows": "Forms and multi-step flows",
    "06-accessibility": "Accessibility",
    "07-mobile-web-conventions": "Mobile and web conventions",
    "08-ux-antipatterns": "UX anti-patterns",
    "09-human-ai-interaction": "Human\u2013AI interaction",
    "10-complex-enterprise-systems": "Complex and enterprise systems",
    "11-dashboards-data-visualization": "Dashboards and data visualization"
  };

  function kpi(label, value, detail) {
    return el("div", "kpi", null, [el("p", "kpi__label", label), el("p", "kpi__value", value),
                                   detail ? el("p", "kpi__detail", detail) : null]);
  }

  function meter(label, used, cap, unit) {
    var share = cap ? Math.min(1, used / cap) : 0;
    var bar = el("div", "meter__bar");
    var fill = el("div", "meter__fill" + (share >= 0.8 ? " is-high" : ""));
    fill.style.width = (share * 100).toFixed(1) + "%";     /* CSSOM, allowed by the CSP */
    bar.appendChild(fill);
    bar.setAttribute("role", "img");
    bar.setAttribute("aria-label", label + ": " + (cap ? pct(used, cap) + " used" : "no cap"));
    return el("div", "meter", null, [
      el("div", "meter__top", null, [el("span", null, label),
        el("span", "meter__value", cap ? (unit ? unit(used) + " of " + unit(cap) : used + " of " + cap)
                                       : (unit ? unit(used) : used) + " (no cap)")]),
      bar
    ]);
  }

  /* Stacked bars per day: screenshot reviews (the primary use) in the accent colour,
     text reviews and follow-ups in two quieter tones. Legend first, totals on hover
     and in the table under the chart. */
  var SERIES = [["screenshot", "Screenshot reviews", "s-1"], ["text", "Text reviews", "s-2"],
                ["followup", "Follow-ups", "s-3"]];

  function dailyChart(rows) {
    var box = $("daily");
    box.textContent = "";
    if (!rows.length) { box.appendChild(el("p", "admin__hint", "No reviews in this period.")); return; }
    var legend = el("ul", "legend", null, SERIES.map(function (s) {
      return el("li", null, null, [el("span", "legend__key " + s[2]), document.createTextNode(s[1])]);
    }));
    box.appendChild(legend);
    var max = Math.max.apply(null, rows.map(function (r) { return r.text + r.screenshot + r.followup; })) || 1;
    var W = 720, H = 180, pad = 24, gap = 4;
    var bw = Math.max(4, Math.min(36, (W - pad) / rows.length - gap));
    var chart = svg("svg", { viewBox: "0 0 " + W + " " + (H + 22), class: "chart__svg",
                             role: "img", "aria-label": "Reviews per day, stacked by type" });
    chart.appendChild(svg("line", { x1: pad, x2: W, y1: H, y2: H, class: "chart__axis" }));
    chart.appendChild(Object.assign(svg("text", { x: 0, y: 10, class: "chart__tick" }), { textContent: String(max) }));
    rows.forEach(function (r, i) {
      var x = pad + i * (bw + gap);
      var y = H;
      SERIES.forEach(function (s) {
        var h = (r[s[0]] / max) * (H - 8);
        if (h <= 0) { return; }
        y -= h;
        var rect = svg("rect", { x: x, y: y, width: bw, height: h, class: "chart__bar " + s[2] });
        var title = svg("title");
        title.textContent = r.day + ": " + r[s[0]] + " " + s[1].toLowerCase();
        rect.appendChild(title);
        chart.appendChild(rect);
      });
      if (rows.length <= 14 || i % Math.ceil(rows.length / 10) === 0) {
        var t = svg("text", { x: x + bw / 2, y: H + 16, class: "chart__tick", "text-anchor": "middle" });
        t.textContent = r.day.slice(5);
        chart.appendChild(t);
      }
    });
    box.appendChild(chart);
    var table = el("table", "chart__table");
    table.appendChild(el("thead", null, null, [el("tr", null, null,
      ["Day", "Screenshot", "Text", "Follow-up", "Errors", "Cost"].map(function (h) { return el("th", null, h); }))]));
    table.appendChild(el("tbody", null, null, rows.slice().reverse().map(function (r) {
      return el("tr", null, null, [r.day, r.screenshot, r.text, r.followup, r.errors, money(r.cost_usd)]
        .map(function (v) { return el("td", null, v); }));
    })));
    box.appendChild(el("details", "chart__details", null, [el("summary", null, "Show as a table"), table]));
  }

  function hbars(rows, total) {
    if (!rows.length) { return el("p", "admin__hint", "No data in this period."); }
    var max = rows[0].n;
    return el("ul", "hbars", null, rows.map(function (r) {
      var fill = el("span", "hbars__fill");
      fill.style.width = ((r.n / max) * 100).toFixed(1) + "%";
      return el("li", null, null, [
        el("span", "hbars__label", CATEGORY_NAMES[r.category] || r.category || r.outcome),
        el("span", "hbars__track", null, [fill]),
        el("span", "hbars__value", r.n + (total ? " \u00b7 " + pct(r.n, total) : ""))
      ]);
    }));
  }

  function render(m) {
    var a = m.activity;
    var finished = a.finished || 0;

    var attention = $("attention");
    attention.textContent = "";
    (m.attention.length ? m.attention : [{ level: "ok", text: "All clear: nothing needs action." }])
      .forEach(function (item) { attention.appendChild(el("li", "attention__item is-" + item.level, item.text)); });

    var kpis = $("kpis");
    kpis.textContent = "";
    [kpi("Registered users", n.format(m.users.total), "+" + m.users.new + " in this period"),
     kpi("Active signed-in users", n.format(a.active_users), a.guest_visitor_days + (a.guest_visitor_days === 1 ? " guest visitor-day" : " guest visitor-days")),
     kpi("Reviews", n.format(a.reviews), a.screenshot_reviews + " screenshot \u00b7 " + a.text_reviews +
         " text \u00b7 " + a.followups + " follow-up"),
     kpi("Screenshot share", pct(a.screenshot_reviews, a.screenshot_reviews + a.text_reviews),
         "of first reviews"),
     kpi("New conversations", n.format(m.conversations.new), pct(a.guest_reviews, a.reviews) + " of reviews by guests"),
     kpi("Error rate", pct(a.errors, finished), a.errors + " of " + finished + " requests"),
     kpi("Median review time", secs(a.p50_ms), secs(a.p95_ms) + " or less for 95%"),
     kpi("Estimated AI cost", money(a.cost_usd), a.reviews ? money(a.cost_usd / Math.max(1, a.reviews + a.research)) + " per request" : "")
    ].forEach(function (node) { kpis.appendChild(node); });

    var meters = $("meters");
    meters.textContent = "";
    meters.appendChild(meter("AI spend this month (estimate)", m.month_cost_usd, m.monthly_budget_usd, money));
    meters.appendChild(meter("Reviews today", m.today.reviews, m.caps.reviews));
    meters.appendChild(meter("Screenshot reviews today", m.today.screenshots, m.caps.screenshots));
    meters.appendChild(meter("Visual researches today", m.today.research, m.caps.research));

    dailyChart(m.daily);

    var catTotal = m.categories.reduce(function (s, r) { return s + r.n; }, 0);
    $("categories").textContent = "";
    $("categories").appendChild(hbars(m.categories, catTotal));

    var OUTCOME = { completed: "Completed", needs_clarification: "Asked for clarification",
                    rejected: "Out of scope", error: "Failed", in_progress: "In progress" };
    $("outcomes").textContent = "";
    $("outcomes").appendChild(hbars(m.outcomes.map(function (r) {
      return { outcome: OUTCOME[r.outcome] || r.outcome, n: r.n };
    }), m.outcomes.reduce(function (s, r) { return s + r.n; }, 0)));

    var errors = $("errors");
    errors.textContent = "";
    errors.appendChild(m.errors.length ? el("table", null, null, [
      el("thead", null, null, [el("tr", null, null, ["Type", "Where", "Count", "Last seen"].map(function (h) { return el("th", null, h); }))]),
      el("tbody", null, null, m.errors.map(function (r) {
        return el("tr", null, null, [r.error_type, r.route, r.n, new Date(r.last_seen).toLocaleString()]
          .map(function (v) { return el("td", null, v); }));
      }))
    ]) : el("p", "admin__hint", "No errors in this period."));

    $("samples-hint").textContent = m.users.consenting + " of " + m.users.total +
      " users have opted in. Shown without identity; kept " + m.retention.question_sample_days + " days.";
    var samples = $("samples");
    samples.textContent = "";
    if (!m.question_samples.length) {
      samples.appendChild(el("li", "admin__hint", "No opted-in questions yet."));
    }
    m.question_samples.forEach(function (q) {
      samples.appendChild(el("li", "sample", null, [
        el("p", null, q.text),
        el("p", "sample__meta", [CATEGORY_NAMES[q.category] || "No category", q.mode,
                                 new Date(q.created_at).toLocaleDateString()].join(" \u00b7 "))
      ]));
    });

    $("settings").textContent = "Settings: guests " + m.quotas.guest[0] + " reviews/day (" + m.quotas.guest[1] +
      " with a screenshot), signed-in users " + m.quotas.user[0] + " (" + m.quotas.user[1] +
      "). Retention: conversations " + m.retention.conversation_days + " days after last activity, usage events " +
      m.retention.event_days + " days. Costs are estimates from token counts; OpenAI's usage page is authoritative.";
  }

  var buttons = Array.prototype.slice.call(document.querySelectorAll("#period button"));

  function load(days) {
    buttons.forEach(function (b) { b.setAttribute("aria-pressed", b.dataset.days === String(days) ? "true" : "false"); });
    $("status").textContent = "Loading\u2026";
    fetch("/admin/api/metrics?days=" + days, { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (m) {
        render(m);
        $("status").textContent = "Updated " + new Date().toLocaleTimeString() + ".";
      })
      .catch(function () { $("status").textContent = "Metrics could not be loaded. Try again in a moment."; });
  }

  buttons.forEach(function (b) {
    b.addEventListener("click", function () { load(parseInt(b.dataset.days, 10)); });
  });
  load(7);
})();
