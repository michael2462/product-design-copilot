/* Product Design Copilot - conversation UI.

   One assistant turn per question: the review and the visual references are fetched back
   to back and rendered into the same message. Consumes the API exactly as it already
   exists (GET /health, POST /review, POST /visual-research). No build step, no framework.

   A question may carry one screenshot (attach, drag and drop, or paste). The browser
   downsizes and re-encodes it before upload, which keeps uploads small and strips
   EXIF/location metadata; the image lives only in this page and the one request.

   Nothing about the transport, the graph or the research workflow is surfaced to the
   reader - the user experiences a single assistant. */

(function () {
  "use strict";

  var REVIEW_TIMEOUT_MS = 300000;
  var VISUAL_TIMEOUT_MS = 200000;
  var HEALTH_POLL_MS = 30000;
  var SOURCE_URL_LIMIT = 6;   /* each URL is another page for the research to fetch */
  var MAX_EXAMPLES = 5;

  /* Screenshots. The model reads at most ~1.5 MP of detail, so larger images only cost
     upload time; the server accepts up to 3 MB after encoding. */
  var MAX_FILE_BYTES = 20 * 1024 * 1024;
  var MAX_UPLOAD_BYTES = 3 * 1024 * 1024;
  var MAX_SIDE = 2048;
  var MAX_PIXELS = 1536 * 32 * 32;
  /* Short variants on phones, where the attach button leaves less room. */
  var NARROW = window.matchMedia("(max-width: 520px)");
  function placeholderFor(hasImage) {
    if (hasImage) {
      return NARROW.matches ? "Add context (optional)..."
                            : "Add context (optional), or send to review the screenshot...";
    }
    return NARROW.matches ? "Ask about a UX problem..."
                          : "Ask about a UX flow, screen, interaction, or product problem...";
  }

  /* Point metadata, written as quiet sentence-case text rather than badges. */
  var BASIS_LABEL = {
    observed: "Seen in your screenshot",
    reported: "From your description",
    assumed: "Assumption \u2014 worth checking"
  };
  var PRIORITY_LABEL = { high: "High priority", medium: "Medium priority", low: "Low priority" };
  var VISUALS_TITLE = "How others handle it";
  var EXAMPLE_BASIS = {
    caption: "Chosen from the publisher\u2019s caption for this image.",
    description: "Chosen from the publisher\u2019s description of this image.",
    article_text: "Chosen from the article text around this image."
  };

  var $ = function (id) { return document.getElementById(id); };

  function reducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  /* ------------------------------------------------------------- DOM build */

  /* Everything from the API is inserted as text, never as markup. */
  function el(tag, opts, children) {
    var node = document.createElement(tag);
    opts = opts || {};
    if (opts.className) { node.className = opts.className; }
    if (opts.text != null) { node.textContent = String(opts.text); }
    Object.keys(opts.attrs || {}).forEach(function (name) {
      node.setAttribute(name, opts.attrs[name]);
    });
    (children || []).forEach(function (child) {
      if (child) { node.appendChild(child); }
    });
    return node;
  }

  /* Knowledge-base fields such as source and source_url are lists (one entry per cited
     document), while the research workflow sends plain strings. Normalise both. */
  function toLines(value) {
    var list = Array.isArray(value) ? value : [value];
    return list
      .filter(function (entry) { return typeof entry === "string" || typeof entry === "number"; })
      .map(function (entry) { return String(entry).trim(); })
      .filter(function (entry) { return entry !== ""; });
  }

  function first(value) { return toLines(value)[0] || ""; }

  function isHttpUrl(value) { return /^https?:\/\//i.test(value); }

  /* Only http(s) becomes a link, so a hostile value cannot smuggle in a scheme. */
  function link(url, label, className) {
    var href = first(url);
    if (!isHttpUrl(href)) { return null; }
    return el("a", {
      className: className || "link-mono",
      text: label,
      attrs: { href: href, target: "_blank", rel: "noopener noreferrer" }
    });
  }

  var URL_PATTERN = /https?:\/\/[^\s,;)\]}>"']+/g;

  function extractUrls(value) {
    return (toLines(value).join("\n").match(URL_PATTERN) || []).map(function (url) {
      return url.replace(/[.,:;]+$/, "");
    });
  }

  function hostOf(url) {
    try {
      return new URL(url).hostname.replace(/^www\./, "");
    } catch (err) {
      return url;
    }
  }

  /* The answer is plain text that uses "- " and "1." lines for lists. Render those as
     real lists - never as HTML - so long reviews stay readable. */
  function prose(value) {
    var box = el("div", { className: "prose" });
    var para = [];
    var items = [];
    var listType = null;

    function flushPara() {
      if (para.length) { box.appendChild(el("p", { text: para.join(" ") })); para = []; }
    }

    function flushList() {
      if (!items.length) { return; }
      box.appendChild(el(listType === "number" ? "ol" : "ul", { className: "prose-list" },
        items.map(function (item) { return el("li", { text: item }); })));
      items = [];
      listType = null;
    }

    function pushItem(type, text) {
      flushPara();
      if (listType && listType !== type) { flushList(); }
      listType = type;
      items.push(text);
    }

    String(value).split("\n").forEach(function (raw) {
      var line = raw.trim();
      if (!line) { flushPara(); flushList(); return; }
      var bullet = line.match(/^[-*•]\s+(.+)$/);
      if (bullet) { pushItem("bullet", bullet[1]); return; }
      var numbered = line.match(/^\d+[.)]\s+(.+)$/);
      if (numbered) { pushItem("number", numbered[1]); return; }
      flushList();
      para.push(line);
    });

    flushPara();
    flushList();
    if (!box.childNodes.length) { box.appendChild(el("p", { text: String(value) })); }
    return box;
  }

  function sectionLabel(text) {
    return el("h3", { className: "turn-heading", text: text });
  }

  function formatSize(bytes) {
    return bytes >= 1024 * 1024
      ? (bytes / (1024 * 1024)).toFixed(1) + " MB"
      : Math.max(1, Math.round(bytes / 1024)) + " KB";
  }

  function note(text, tone) {
    return el("p", { className: "note " + (tone || ""), text: text });
  }

  /* asLines: one value per line, for values that contain commas themselves. */
  function kvRow(label, value, asLines) {
    var lines = toLines(value);
    var text = lines.join(", ");
    var dd = asLines && lines.length > 1
      ? el("dd", {}, lines.map(function (line) { return el("div", { text: line }); }))
      : el("dd", { className: text ? "" : "muted", text: text || "not detected" });
    return el("div", {}, [el("dt", { text: label }), dd]);
  }

  function itemField(label, value) {
    var lines = toLines(value);
    if (!lines.length) { return null; }
    var body = lines.length > 1
      ? el("ul", { className: "line-list" }, lines.map(function (line) {
          return el("li", { text: line });
        }))
      : el("p", { text: lines[0] });
    return el("div", { className: "item__field" }, [
      el("span", { className: "label", text: label }),
      body
    ]);
  }

  function drawer(summaryText, body) {
    return el("details", { className: "drawer" }, [
      el("summary", {}, [el("span", { text: summaryText })]),
      body
    ]);
  }

  /* ----------------------------------------------------------- API client */

  function ApiError(kind, detail) {
    this.kind = kind;
    this.detail = detail || "";
  }

  function postJson(path, body, timeoutMs) {
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, timeoutMs);

    return fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: controller.signal
    }).catch(function (err) {
      throw new ApiError(err && err.name === "AbortError" ? "timeout" : "unreachable");
    }).then(function (response) {
      return response.text().then(function (raw) {
        var data;
        try {
          data = JSON.parse(raw);
        } catch (err) {
          throw new ApiError("malformed");
        }
        if (!data || typeof data !== "object" || Array.isArray(data)) {
          throw new ApiError("malformed");
        }
        if (!response.ok) { throw new ApiError("failed", first(data.error)); }
        return data;
      });
    }).then(
      function (data) { clearTimeout(timer); return data; },
      function (err) { clearTimeout(timer); throw err; }
    );
  }

  /* User-facing wording only: no framework, service or endpoint names. */
  function failureText(err) {
    if (!(err instanceof ApiError)) { return "Something went wrong in this page."; }
    if (err.kind === "unreachable") {
      return navigator.onLine
        ? "The copilot is not responding right now. Please try again in a moment."
        : "Your browser reports no network connection.";
    }
    if (err.kind === "timeout") {
      return "That took too long to come back. It may still be finishing - try again in a moment.";
    }
    if (err.kind === "malformed") { return "The copilot sent back a response I could not read."; }
    return err.detail || "The copilot could not complete that request.";
  }

  /* ---------------------------------------------------------- status chip */

  var healthChip = $("health");
  var healthText = $("health-text");

  function checkHealth() {
    healthChip.dataset.state = "checking";
    healthText.textContent = "Checking";
    fetch("/health", { headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); })
      .then(function (data) {
        var ok = data && data.status === "ok";
        healthChip.dataset.state = ok ? "ok" : "down";
        healthText.textContent = ok ? "Connected" : "Unavailable";
      })
      .catch(function () {
        healthChip.dataset.state = "down";
        healthText.textContent = "Offline";
      });
  }

  healthChip.addEventListener("click", checkHealth);
  checkHealth();
  setInterval(checkHealth, HEALTH_POLL_MS);

  /* ======================================================== conversation */

  var log = $("log");
  var welcome = $("welcome");
  var composer = $("composer");
  var promptInput = $("prompt");
  var sendButton = $("send");
  var composerError = $("composer-error");
  var attachButton = $("attach");
  var fileInput = $("file");
  var attachmentBox = $("attachment");
  var attachmentThumb = $("attachment-thumb");
  var attachmentName = $("attachment-name");
  var attachmentRemove = $("attachment-remove");
  var dropzone = $("dropzone");

  var busy = false;
  var turnCount = 0;
  var turnSeq = 0;
  var attachment = null;   /* { dataUrl, name, bytes } - in memory only */

  function autoGrow() {
    promptInput.style.height = "auto";
    promptInput.style.height = Math.min(promptInput.scrollHeight, 220) + "px";
  }

  function setBusy(state) {
    busy = state;
    sendButton.disabled = state;
    sendButton.classList.toggle("is-busy", state);
    promptInput.readOnly = state;
    attachButton.disabled = state;
    attachmentRemove.disabled = state;
  }

  function appendUserMessage(text, image) {
    var parts = [];
    if (image) {
      parts.push(el("img", { className: "bubble__image",
                             attrs: { src: image.dataUrl, alt: "Your screenshot: " + image.name } }));
    }
    parts.push(text ? el("p", { text: text })
                    : el("p", { className: "bubble__muted", text: "Review this screenshot" }));
    var message = el("article", { className: "msg msg--user" }, [
      el("div", { className: "bubble" + (image ? " bubble--image" : "") }, parts)
    ]);
    log.appendChild(message);
    return message;
  }

  /* --------------------------------------------------------- screenshots */

  function loadImage(file) {
    if (window.createImageBitmap) { return createImageBitmap(file); }
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () {
        var img = new Image();
        img.onload = function () { resolve(img); };
        img.onerror = reject;
        img.src = reader.result;
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  function dataUrlBytes(dataUrl) {
    return Math.floor((dataUrl.length - dataUrl.indexOf(",") - 1) * 3 / 4);
  }

  /* WebP where the browser can encode it (smaller, crisp text), JPEG elsewhere. */
  function encodeCanvas(canvas, quality) {
    var webp = canvas.toDataURL("image/webp", quality);
    return webp.indexOf("data:image/webp") === 0 ? webp : canvas.toDataURL("image/jpeg", quality);
  }

  /* Decode, downsize to what the model can use, flatten transparency and re-encode.
     Re-encoding drops EXIF and location metadata before anything leaves the browser. */
  function prepareImage(file) {
    if (!/^image\//.test(file.type) || /svg/.test(file.type)) {
      return Promise.reject(new Error("Attach an image: PNG, JPEG or WebP."));
    }
    if (file.size > MAX_FILE_BYTES) {
      return Promise.reject(new Error("That image is over 20 MB. Use a smaller screenshot."));
    }
    return loadImage(file).catch(function () {
      throw new Error("That image could not be read. Use PNG, JPEG or WebP.");
    }).then(function (source) {
      var w = source.width;
      var h = source.height;
      if (!w || !h) { throw new Error("That image could not be read."); }
      var scale = Math.min(1, MAX_SIDE / Math.max(w, h), Math.sqrt(MAX_PIXELS / (w * h)));
      var canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(w * scale));
      canvas.height = Math.max(1, Math.round(h * scale));
      var context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.imageSmoothingQuality = "high";
      context.drawImage(source, 0, 0, canvas.width, canvas.height);
      if (source.close) { source.close(); }
      var dataUrl = encodeCanvas(canvas, 0.9);
      if (dataUrlBytes(dataUrl) > MAX_UPLOAD_BYTES) { dataUrl = encodeCanvas(canvas, 0.72); }
      if (dataUrlBytes(dataUrl) > MAX_UPLOAD_BYTES) {
        throw new Error("That image is too large to upload. Crop it and try again.");
      }
      return { dataUrl: dataUrl, name: file.name || "Pasted screenshot",
               bytes: dataUrlBytes(dataUrl) };
    });
  }

  function setAttachment(next) {
    attachment = next;
    attachmentBox.hidden = !next;
    composer.classList.toggle("has-attachment", !!next);
    if (next) {
      attachmentThumb.src = next.dataUrl;
      attachmentName.textContent = next.name + " \u00b7 " + formatSize(next.bytes);
    } else {
      attachmentThumb.removeAttribute("src");
      attachmentName.textContent = "";
    }
    promptInput.placeholder = placeholderFor(!!next);
  }

  function attachFile(file, notice) {
    if (busy || !file) { return; }
    composerError.textContent = "";
    attachButton.classList.add("is-busy");
    prepareImage(file)
      .then(function (prepared) {
        setAttachment(prepared);
        if (notice) { composerError.textContent = notice; }
        promptInput.focus();
      })
      .catch(function (err) {
        composerError.textContent = (err && err.message) || "That image could not be attached.";
      })
      .then(function () { attachButton.classList.remove("is-busy"); });
  }

  function firstImage(files) {
    var list = Array.prototype.slice.call(files || []);
    var images = list.filter(function (f) { return /^image\//.test(f.type); });
    return { file: images[0] || list[0] || null, extra: list.length > 1 };
  }

  attachButton.addEventListener("click", function () { if (!busy) { fileInput.click(); } });

  fileInput.addEventListener("change", function () {
    if (fileInput.files && fileInput.files[0]) { attachFile(fileInput.files[0]); }
    fileInput.value = "";   /* choosing the same file again still fires change */
  });

  attachmentRemove.addEventListener("click", function () {
    setAttachment(null);
    promptInput.focus();
  });

  /* Paste a screenshot straight from the clipboard. */
  document.addEventListener("paste", function (event) {
    var target = event.target;
    if (target && target !== promptInput && /^(INPUT|TEXTAREA)$/.test(target.tagName)) { return; }
    var picked = firstImage(event.clipboardData && event.clipboardData.files);
    if (!picked.file || !/^image\//.test(picked.file.type)) { return; }
    event.preventDefault();
    attachFile(picked.file);
  });

  /* Drop anywhere on the page. */
  var dragDepth = 0;

  function carriesFiles(event) {
    var types = event.dataTransfer && event.dataTransfer.types;
    return !!types && Array.prototype.indexOf.call(types, "Files") !== -1;
  }

  document.addEventListener("dragenter", function (event) {
    if (!carriesFiles(event)) { return; }
    event.preventDefault();
    dragDepth += 1;
    if (!busy) { dropzone.hidden = false; }
  });

  document.addEventListener("dragover", function (event) {
    if (!carriesFiles(event)) { return; }
    event.preventDefault();
    event.dataTransfer.dropEffect = busy ? "none" : "copy";
  });

  document.addEventListener("dragleave", function (event) {
    if (!carriesFiles(event)) { return; }
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) { dropzone.hidden = true; }
  });

  document.addEventListener("drop", function (event) {
    if (!carriesFiles(event)) { return; }
    event.preventDefault();
    dragDepth = 0;
    dropzone.hidden = true;
    var picked = firstImage(event.dataTransfer.files);
    attachFile(picked.file, picked.extra ? "One screenshot per question: attached the first image." : "");
  });

  /* An assistant turn is built up in place: a status line while work is in flight, then
     the review, then the visual references, then the secondary actions. */
  function appendAssistantTurn() {
    var body = el("div", { className: "msg__body" });
    var message = el("article", { className: "msg msg--assistant" }, [
      el("div", { className: "msg__mark", attrs: { "aria-hidden": "true" } }),
      body
    ]);
    log.appendChild(message);

    var statusRow = null;

    return {
      add: function (node) {
        if (!node) { return; }
        body.appendChild(node);
        if (statusRow) { body.appendChild(statusRow); }   /* keep the status last */
      },
      status: function (text) {
        if (!statusRow) {
          statusRow = el("div", { className: "status" }, [
            el("span", { className: "status__dot", attrs: { "aria-hidden": "true" } }),
            el("span", { className: "status__text", text: text })
          ]);
        } else {
          statusRow.lastChild.textContent = text;
        }
        body.appendChild(statusRow);
      },
      endStatus: function () {
        if (statusRow) { statusRow.remove(); statusRow = null; }
      }
    };
  }

  /* ------------------------------------------------ review -> visual input */

  function sourceUrls(source) {
    var found = [];
    [source.source_url, source.source].forEach(function (value) {
      extractUrls(value).forEach(function (url) {
        if (found.indexOf(url) === -1) { found.push(url); }
      });
    });
    return found;
  }

  /* /review answers in prose, so the research inputs are derived from what the response
     does state reliably: the question asked, the top-ranked knowledge unit it is grounded
     in, and the URLs those units cite. Nothing is invented - if the principle or the URLs
     cannot be determined, the caller skips the research instead. */
  /* Sources the answer actually cites come first. Older API versions have no "cited"
     flag; then every retrieved source is treated as cited, as before. */
  function citedFirst(sources) {
    var anyFlag = sources.some(function (s) { return typeof s.cited === "boolean"; });
    if (!anyFlag) { return { cited: sources.slice(), all: sources.slice() }; }
    var cited = sources.filter(function (s) { return s.cited; });
    var rest = sources.filter(function (s) { return !s.cited; });
    return { cited: cited, all: cited.concat(rest) };
  }

  function deriveResearchInput(review, query) {
    var sources = citedFirst(Array.isArray(review.sources) ? review.sources : []).all;
    var urls = [];
    sources.forEach(function (source) {
      sourceUrls(source).forEach(function (url) {
        if (urls.indexOf(url) === -1) { urls.push(url); }
      });
    });

    var principle = "";
    for (var i = 0; i < sources.length && !principle; i += 1) {
      principle = first(sources[i].title);
    }
    if (!principle) { principle = first(review.metadata && review.metadata.detected_category); }

    /* A screenshot sent without a question is described by the review's summary. */
    var issue = query.trim() || first(review.review && review.review.summary);
    if (!issue || !principle || !urls.length) { return null; }

    return {
      issue: issue,
      principle: principle,
      source_urls: urls.slice(0, SOURCE_URL_LIMIT)
    };
  }

  /* ------------------------------------------------------------ rendering */

  /* Citations are footnote-style superscript numbers (K2 -> 2). Each links to its
     entry in the turn's source list, which scrolls into view and is highlighted; the
     source title is announced and shown on hover. */
  function citeNumber(label) { return String(label).replace(/^K/, ""); }

  function citeLinks(labels, ctx) {
    var list = (Array.isArray(labels) ? labels : []).filter(function (label) {
      return typeof label === "string" && label;
    });
    if (!list.length) { return null; }
    var sup = el("sup", { className: "cites" });
    list.forEach(function (label, i) {
      var source = ctx.byLabel[label];
      var title = source ? first(source.title) : "";
      var anchor = ctx.anchor(label);
      if (i) { sup.appendChild(document.createTextNode(",")); }
      var marker = el("a", {
        className: "cite",
        text: citeNumber(label),
        attrs: { href: "#" + anchor, title: title || label,
                 "aria-label": "Source " + citeNumber(label) + (title ? ": " + title : "") }
      });
      marker.addEventListener("click", function (event) {
        var target = document.getElementById(anchor);
        if (!target) { return; }
        event.preventDefault();
        target.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "center" });
        target.classList.remove("is-flash");
        void target.offsetWidth;   /* restart the animation */
        target.classList.add("is-flash");
        target.focus({ preventScroll: true });
      });
      sup.appendChild(marker);
    });
    return sup;
  }

  /* One point: a heading that carries the meaning, a quiet metadata line, one
     paragraph, and optional supporting detail behind a disclosure. The evidence basis
     is shown per point only when points differ (ctx.sharedBasis says otherwise). */
  function pointItem(point, ctx, headingTag) {
    var meta = [PRIORITY_LABEL[point.priority],
                ctx.sharedBasis ? "" : BASIS_LABEL[point.basis]].filter(Boolean);
    var more = first(point.more);
    return el("article", { className: "point" + (point.priority === "high" ? " point--high" : "") }, [
      el(headingTag, { className: "point__heading", text: first(point.heading) }),
      meta.length ? el("p", { className: "point__meta", text: meta.join(" \u00b7 ") }) : null,
      el("p", { className: "point__body" }, [
        document.createTextNode(first(point.body)),
        citeLinks(point.citations, ctx)
      ]),
      more ? el("details", { className: "point__more" }, [
        el("summary", { text: "More detail" }),
        el("p", { text: more })
      ]) : null
    ]);
  }

  /* The review reads like a short article: the summary as the lede, a quiet line on
     what it is based on, then points. A theme gets its own heading only when it holds
     two or more points; a single point stands on its own heading. */
  function renderStructured(turn, data, ctx) {
    var r = data.review;
    var box = el("div", { className: "review" });

    var bases = {};
    (Array.isArray(r.sections) ? r.sections : []).forEach(function (section) {
      (Array.isArray(section.points) ? section.points : []).forEach(function (p) {
        bases[p.basis] = true;
      });
    });
    var basisList = Object.keys(bases);
    ctx.sharedBasis = basisList.length === 1 && BASIS_LABEL[basisList[0]] ? basisList[0] : "";
    var SHARED_NOTE = {
      observed: "Every point below is seen in your screenshot.",
      reported: "Every point below comes from your description.",
      assumed: "Every point below is an assumption worth checking with your users or data."
    };

    if (r.summary) { box.appendChild(el("p", { className: "review__lede", text: r.summary })); }
    var basisLine = [first(r.based_on), SHARED_NOTE[ctx.sharedBasis] || ""].filter(Boolean).join(" ");
    if (basisLine) { box.appendChild(el("p", { className: "review__basis", text: basisLine })); }

    (Array.isArray(r.sections) ? r.sections : []).forEach(function (section) {
      var points = Array.isArray(section.points) ? section.points : [];
      if (!points.length) { return; }
      var title = first(section.title);
      if (points.length > 1 && title) {
        box.appendChild(el("section", { className: "topic" }, [
          el("h3", { className: "topic__title", text: title })
        ].concat(points.map(function (p) { return pointItem(p, ctx, "h4"); }))));
      } else {
        points.forEach(function (p) {
          box.appendChild(el("section", { className: "topic topic--single" },
                             [pointItem(p, ctx, "h3")]));
        });
      }
    });

    turn.add(box);
  }

  function renderReview(turn, review, turnId) {
    var status = review.status;

    if (status === "rejected") {
      turn.add(prose(first(review.message) ||
        "That is outside what I can review. Ask me about a product design or UX problem."));
      return;
    }

    if (status === "needs_clarification") {
      turn.add(prose(first(review.clarification_question) ||
        "I need a little more detail before I can review this."));
      turn.add(note("Answer that and I will review it.", "note--muted"));
      return;
    }

    var allSources = Array.isArray(review.sources) ? review.sources : [];
    var ctx = {
      byLabel: {},
      anchor: function (label) { return "src-" + turnId + "-" + label; }
    };
    allSources.forEach(function (source) {
      var label = first(source.label);
      if (label) { ctx.byLabel[label] = source; }
    });

    var structured = review.review && Array.isArray(review.review.sections) &&
                     review.review.sections.length;
    if (structured) {
      renderStructured(turn, review, ctx);
    } else if (review.answer) {
      turn.add(prose(review.answer));   /* older servers: plain-text answer */
    } else {
      turn.add(note("The review came back empty. Try asking again.", "note--muted"));
    }

    if (structured && review.metadata && review.metadata.validated === false) {
      turn.add(note("Parts of this review could not be fully checked against its sources. " +
                    "Treat it as a starting point.", "note--warn"));
    }

    /* Footnote-style source list: the documents the answer cites, numbered like the
       markers in the text. Every retrieved unit is still listed in the details drawer. */
    var split = citedFirst(allSources);
    var sources = (split.cited.length ? split.cited : split.all).slice().sort(function (a, b) {
      return (parseInt(citeNumber(first(a.label)), 10) || 0) -
             (parseInt(citeNumber(first(b.label)), 10) || 0);
    });
    if (sources.length) {
      turn.add(el("div", { className: "sources" }, [
        el("h3", { className: "sources__title", text: "Sources" }),
        el("ol", { className: "sources__list" }, sources.map(function (source, i) {
          var title = first(source.title) || "Knowledge unit " + (i + 1);
          var url = sourceUrls(source)[0];
          var label = first(source.label) || "K" + (i + 1);
          var body = url
            ? el("a", { className: "sources__link",
                        attrs: { href: url, target: "_blank", rel: "noopener noreferrer" } },
                 [el("span", { text: title }),
                  el("span", { className: "sources__host", text: " \u00b7 " + hostOf(url) })])
            : el("span", { text: title });
          return el("li", { className: "sources__item",
                            attrs: { id: ctx.anchor(label), tabindex: "-1" } }, [
            el("span", { className: "sources__num", text: citeNumber(label) }),
            body
          ]);
        }))
      ]));
    }
  }

  /* Same page first, then by first appearance: examples from one source sit together.
     Duplicate images are dropped. */
  function groupBySource(examples) {
    var order = [];
    var groups = {};
    var seen = {};
    examples.forEach(function (example) {
      var visual = first(example.visual_url);
      if (visual && seen[visual]) { return; }
      seen[visual] = true;
      var key = first(example.source_url) || "#" + order.length;
      if (!groups[key]) { groups[key] = []; order.push(key); }
      groups[key].push(example);
    });
    return order.reduce(function (all, key) { return all.concat(groups[key]); }, []);
  }

  function exampleCard(example, index) {
    var visual = first(example.visual_url);
    var title = first(example.title) || first(example.source_title) || "Reference " + (index + 1);
    var publisher = first(example.publisher) || hostOf(first(example.source_url));
    var page = first(example.source_title);

    var media = null;
    if (isHttpUrl(visual)) {
      var img = el("img", {
        attrs: { src: visual, alt: title, loading: "lazy", decoding: "async",
                 referrerpolicy: "no-referrer" }
      });
      media = el("a", {
        className: "example__media",
        attrs: { href: visual, target: "_blank", rel: "noopener noreferrer",
                 "aria-label": "Open full image: " + title }
      }, [img]);
      /* Many sites block hotlinking; fall back to the links rather than a broken frame. */
      img.addEventListener("error", function () {
        var placeholder = el("div", { className: "example__media is-broken" }, [
          el("span", { className: "empty", text: "Preview unavailable - open the source" })
        ]);
        if (media.parentNode) { media.parentNode.replaceChild(placeholder, media); }
      });
    }

    var why = first(example.why_relevant);
    var details = why ? el("details", { className: "example__why" }, [
      el("summary", { text: "Why this example" }),
      el("p", { text: why }),
      el("p", { className: "example__basis",
                text: (EXAMPLE_BASIS[example.basis] || "Chosen from the source\u2019s text.") +
                      " The image itself was not visually analyzed." })
    ]) : null;

    var links = [link(example.source_url, "Source \u2197", "example__link"),
                 link(example.visual_url, "Full image \u2197", "example__link")].filter(Boolean);

    return el("li", { className: "example" }, [
      media,
      el("div", { className: "example__body" }, [
        el("p", { className: "example__source", text: publisher,
                  attrs: page ? { title: page } : {} }),
        el("h4", { className: "example__title", text: title }),
        first(example.takeaway)
          ? el("p", { className: "example__takeaway", text: first(example.takeaway) })
          : null,
        details,
        links.length ? el("div", { className: "example__links" }, links) : null
      ])
    ]);
  }

  function renderVisual(turn, research) {
    var examples = groupBySource(Array.isArray(research.examples) ? research.examples : [])
      .slice(0, MAX_EXAMPLES);

    if (!examples.length) {
      turn.add(el("div", { className: "visuals" }, [
        sectionLabel(VISUALS_TITLE),
        note("No strong visual references found for this recommendation.", "note--muted")
      ]));
      return;
    }

    turn.add(el("div", { className: "visuals" }, [
      sectionLabel(VISUALS_TITLE),
      el("p", { className: "visuals__intro",
                text: "Real interfaces from the sources this review cites." }),
      el("ul", { className: "examples" + (examples.length === 1 ? " examples--single" : "") },
         examples.map(exampleCard))
    ]));
  }

  /* ------------------------------------------------------ secondary bits */

  function retrievalDetails(review, research) {
    var meta = review.metadata || {};
    var sources = Array.isArray(review.sources) ? review.sources : [];

    var parts = [el("dl", { className: "kv" }, [
      kvRow("Review status", review.status),
      kvRow("Generation attempts",
            review.generation_attempts == null ? "0" : String(review.generation_attempts)),
      kvRow("Detected platform", meta.detected_platform),
      kvRow("Detected category", meta.detected_category),
      kvRow("Answer validated", meta.validated == null ? "" : (meta.validated ? "yes" : "no")),
      kvRow("Screenshot reviewed", meta.screenshot ? "yes" : "no"),
      kvRow("Searched for", meta.retrieval_queries, true)
    ])];

    if (research) {
      parts.push(el("dl", { className: "kv" }, [
        kvRow("Research status", research.status),
        kvRow("Research topic", research.topic),
        kvRow("Principle used", research.principle),
        kvRow("References returned",
              String((Array.isArray(research.examples) ? research.examples : []).length))
      ]));
    }

    if (sources.length) {
      parts.push(el("ul", { className: "list" }, sources.map(function (source, i) {
        var meta2 = [];
        if (typeof source.cited === "boolean") {
          meta2.push(el("span", { text: source.cited ? "cited in the answer" : "retrieved, not cited" }));
        }
        ["category", "evidence_level"].forEach(function (key) {
          var text = toLines(source[key]).join(", ");
          if (text) { meta2.push(el("span", { text: key + ": " + text })); }
        });
        var urls = sourceUrls(source);
        return el("li", { className: "item" }, [
          el("div", { className: "item__top" }, [
            el("span", { className: "tag", text: first(source.label) || "K" + (i + 1) }),
            el("h4", { className: "item__title",
                       text: first(source.title) || "Untitled knowledge unit" })
          ]),
          meta2.length ? el("div", { className: "item__meta" }, meta2) : null,
          itemField("Provenance", source.source),
          urls.length
            ? el("div", { className: "links" }, urls.map(function (url) {
                return link(url, hostOf(url));
              }))
            : null
        ]);
      })));
    }

    return drawer("View retrieval details", el("div", { className: "drawer__panel" }, parts));
  }

  /* Email is sent by the n8n workflow, outside this app. Ask the server whether it is
     up before offering the button; one shared answer is reused for 30 seconds. */
  var emailCheck = null;
  var emailCheckedAt = 0;

  function emailAvailable() {
    if (!emailCheck || Date.now() - emailCheckedAt > 30000) {
      emailCheckedAt = Date.now();
      emailCheck = fetch("/email-status", { headers: { Accept: "application/json" } })
        .then(function (response) { return response.ok ? response.json() : null; })
        .then(function (data) {
          if (data && data.available === true) { return "available"; }
          return data && data.reason === "disabled" ? "disabled" : "down";
        })
        .catch(function () { return "down"; });
    }
    return emailCheck;
  }

  /* Email is a secondary action on a finished answer, revealed only when asked for. */
  function turnActions(turn, payload, review, research) {
    turnCount += 1;
    var inputId = "email-" + turnCount;

    var row = el("div", { className: "turn-actions" });
    var result = el("div", { className: "turn-result" });

    var box = el("div", { className: "email-inline" }, [
      el("div", { className: "email-inline__row" }, [
        el("label", { className: "sr-only", text: "Email address",
                      attrs: { "for": inputId } }),
        el("input", { attrs: { type: "email", id: inputId,
                               placeholder: "you@example.com" } })
      ])
    ]);
    box.hidden = true;
    var input = box.querySelector("input");
    var error = el("p", { className: "field-error", attrs: { role: "alert" } });
    box.appendChild(error);

    var sendIt = el("button", { className: "btn btn--primary btn--small", text: "Send",
                                attrs: { type: "button" } });
    var cancel = el("button", { className: "btn btn--ghost btn--small", text: "Cancel",
                                attrs: { type: "button" } });
    box.appendChild(el("div", { className: "actions" }, [sendIt, cancel]));

    var toggle = el("button", { className: "btn btn--ghost btn--small",
                                text: "Email this research", attrs: { type: "button" } });

    toggle.addEventListener("click", function () {
      box.hidden = !box.hidden;
      if (!box.hidden) { input.focus(); }
    });

    cancel.addEventListener("click", function () {
      box.hidden = true;
      toggle.focus();
    });

    function send() {
      var address = input.value.trim();
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(address)) {
        error.textContent = "Enter a valid email address.";
        input.focus();
        return;
      }
      error.textContent = "";
      sendIt.disabled = true;
      cancel.disabled = true;
      result.textContent = "";
      result.appendChild(el("div", { className: "status" }, [
        el("span", { className: "status__dot", attrs: { "aria-hidden": "true" } }),
        el("span", { className: "status__text", text: "Sending the research..." })
      ]));

      /* The research is emailed as part of a run, so the stored inputs go back out with
         the address attached. Same contract, one extra field. */
      postJson("/visual-research", Object.assign({}, payload, { email: address }),
               VISUAL_TIMEOUT_MS)
        .then(function (data) {
          result.textContent = "";
          if (data.email_sent) {
            result.appendChild(note("Sent to " + address + ".", "note--ok"));
            box.hidden = true;
          } else {
            result.appendChild(note(first(data.email_reason) ||
              "The email could not be sent.", "note--warn"));
          }
        })
        .catch(function (err) {
          result.textContent = "";
          result.appendChild(note(failureText(err), "note--warn"));
        })
        .then(function () {
          sendIt.disabled = false;
          cancel.disabled = false;
        });
    }

    sendIt.addEventListener("click", send);
    input.addEventListener("keydown", function (event) {
      if (event.key === "Enter") { event.preventDefault(); send(); }
    });
    input.addEventListener("input", function () { error.textContent = ""; });

    /* No research inputs means nothing to email. */
    if (payload) {
      row.appendChild(toggle);
      emailAvailable().then(function (state) {
        if (state === "available") { return; }
        toggle.disabled = true;
        if (state === "disabled") {
          toggle.textContent = "Email off in public demo";
          toggle.title = "Emailing research is turned off on the public demo to prevent misuse. " +
                         "It works in a local installation.";
        } else {
          toggle.textContent = "Email unavailable";
          toggle.title = "The email service is not running right now. The research above is unaffected.";
        }
      });
    }
    row.appendChild(retrievalDetails(review, research));

    turn.add(row);
    turn.add(box);
    turn.add(result);
  }

  /* ---------------------------------------------------------- the exchange */

  function ask(query, image) {
    setBusy(true);
    welcome.hidden = true;
    turnSeq += 1;
    var turnId = turnSeq;

    var userMessage = appendUserMessage(query, image);
    userMessage.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth",
                                 block: "start" });

    var turn = appendAssistantTurn();
    turn.status(image ? "Reviewing the screenshot…" : "Reviewing the UX…");

    var body = { query: query };
    if (image) { body.image = image.dataUrl; }

    postJson("/review", body, REVIEW_TIMEOUT_MS)
      .then(function (review) {
        turn.endStatus();
        renderReview(turn, review, turnId);

        /* Clarification and rejection end the turn: there is no recommendation to
           research yet, so no research call is made. */
        if (review.status !== "completed") { return null; }

        var payload = deriveResearchInput(review, query);
        if (!payload) {
          turn.add(el("div", { className: "visuals" }, [
            sectionLabel(VISUALS_TITLE),
            note("No strong visual references found for this recommendation.", "note--muted")
          ]));
          turnActions(turn, null, review, null);
          return null;
        }

        turn.status("Finding relevant visual examples…");
        return postJson("/visual-research", payload, VISUAL_TIMEOUT_MS)
          .then(function (research) {
            turn.endStatus();
            renderVisual(turn, research);
            turnActions(turn, payload, review, research);
          })
          .catch(function (err) {
            /* The review still stands on its own; the visuals are additive. */
            turn.endStatus();
            turn.add(el("div", { className: "visuals" }, [
              sectionLabel(VISUALS_TITLE),
              note(failureText(err), "note--warn")
            ]));
            turnActions(turn, payload, review, null);
          });
      })
      .catch(function (err) {
        turn.endStatus();
        turn.add(note(failureText(err), "note--warn"));
      })
      .then(function () {
        setBusy(false);
        if (!reducedMotion()) { promptInput.focus({ preventScroll: true }); }
      });
  }

  composer.addEventListener("submit", function (event) {
    event.preventDefault();
    if (busy) { return; }
    var query = promptInput.value.trim();
    if (!query && !attachment) {
      composerError.textContent = "Type a question or attach a screenshot first.";
      promptInput.focus();
      return;
    }
    composerError.textContent = "";
    promptInput.value = "";
    autoGrow();
    var image = attachment;
    setAttachment(null);
    ask(query, image);
  });

  promptInput.addEventListener("input", function () {
    autoGrow();
    if (composerError.textContent) { composerError.textContent = ""; }
  });

  promptInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      composer.requestSubmit ? composer.requestSubmit() : sendButton.click();
    }
  });

  /* Example prompts on the empty state: fill the composer, let the user send it. */
  Array.prototype.forEach.call($("examples").querySelectorAll(".chip"), function (chip) {
    chip.addEventListener("click", function () {
      promptInput.value = chip.textContent.trim().replace(/\s+/g, " ");
      autoGrow();
      promptInput.focus();
    });
  });

  promptInput.placeholder = placeholderFor(false);
  if (NARROW.addEventListener) {
    NARROW.addEventListener("change", function () {
      promptInput.placeholder = placeholderFor(!!attachment);
    });
  }
  autoGrow();
})();
