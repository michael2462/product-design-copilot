/* Product Design Copilot - conversation UI.

   Screenshot first: the empty state is an upload surface (drop, paste or choose a file,
   plus an optional "what do you want to improve"); a text question is the secondary path.

   Guests: every question is an independent review (POST /review, then
   POST /visual-research), nothing is stored, and the daily allowance is small.
   Signed in (Google): reviews are saved conversations with follow-up questions
   (POST /conversations, POST /conversations/<id>/messages); the server keeps the
   history and runs the visual research for stored answers. No build step, no framework.

   A question may carry one screenshot (attach, drag and drop, or paste). The browser
   downsizes and re-encodes it before upload, which keeps uploads small and strips
   EXIF/location metadata; the image lives only in this page and the one request. It is
   never saved: a saved conversation shows a placeholder where the image was, and
   follow-ups rely on the written review and a short description of the screen.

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
  /* Reads the page state at call time (conversationId is set further down). */
  function placeholderFor(hasImage) {
    if (hasImage) {
      return NARROW.matches ? "Add context (optional)..."
                            : "Add context (optional), or send to review the screenshot...";
    }
    if (conversationId) {
      return NARROW.matches ? "Ask a follow-up..."
                            : "Ask a follow-up about this review...";
    }
    return NARROW.matches ? "Ask about a UX problem..."
                          : "Ask about a UX flow, screen, interaction, or product problem...";
  }

  /* Point metadata, written as quiet sentence-case text rather than badges. */
  var BASIS_LABEL = {
    observed: "Seen in your screenshot",
    reported: "From your description",
    context: "From the earlier review",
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

  function requestJson(method, path, body, timeoutMs) {
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, timeoutMs || 30000);
    var options = { method: method, headers: { Accept: "application/json" },
                    credentials: "same-origin", signal: controller.signal };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }

    return fetch(path, options).catch(function (err) {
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
        if (!response.ok) {
          var failure = new ApiError(response.status === 401 ? "signed_out" : "failed",
                                     first(data.error));
          failure.status = response.status;
          failure.limit = data.limit || "";
          throw failure;
        }
        return data;
      });
    }).then(
      function (data) { clearTimeout(timer); return data; },
      function (err) { clearTimeout(timer); throw err; }
    );
  }

  function postJson(path, body, timeoutMs) { return requestJson("POST", path, body, timeoutMs); }
  function getJson(path) { return requestJson("GET", path); }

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
    if (err.kind === "signed_out") { return "Your session has ended. Sign in again to continue."; }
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
  var composerWrap = $("composer-wrap");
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
  var reattachButton = $("reattach");
  var dropzone = $("dropzone");

  /* The upload surface on the empty state */
  var uploadEmpty = $("upload-empty");
  var uploadForm = $("upload-form");
  var uploadThumb = $("upload-thumb");
  var uploadName = $("upload-name");
  var uploadGoal = $("upload-goal");
  var uploadSubmit = $("upload-submit");
  var uploadRemove = $("upload-remove");
  var uploadError = $("upload-error");
  var uploadChoose = $("upload-choose");
  var welcomeStatus = $("welcome-status");
  var examples = $("examples");

  var busy = false;
  var turnCount = 0;
  var turnSeq = 0;
  var attachment = null;   /* { dataUrl, name, bytes } - in memory only */
  var lastImage = null;    /* the open conversation's screenshot, while this tab lives */

  /* Who is here (GET /me) and which saved conversation is open. */
  var account = { enabled: false, user: null, quota: null, limits: null };
  var conversationId = null;
  var returnMessage = "";  /* e.g. "Sign-in was cancelled", shown until the first review */

  function onWelcome() { return !welcome.hidden; }

  /* Where a message about an attachment belongs: the upload card or the composer. */
  function errorTarget() { return onWelcome() ? uploadError : composerError; }

  /* The composer grows with its text up to its CSS max-height, and only past that
     scrolls (.is-scrollable). While hidden it has no size to measure: measuring
     then pinned it below its own line height, which showed a needless scrollbar. */
  function autoGrow() {
    if (!promptInput.offsetWidth) { return; }
    promptInput.classList.remove("is-scrollable");
    promptInput.style.height = "auto";
    var max = parseFloat(window.getComputedStyle(promptInput).maxHeight) || 220;
    var full = promptInput.scrollHeight;
    promptInput.style.height = Math.min(full, max) + "px";
    promptInput.classList.toggle("is-scrollable", full > max);
    /* Typing at the end: keep the bottom padding in view, not just the caret's line. */
    if (full > max && promptInput.selectionEnd === promptInput.value.length) {
      promptInput.scrollTop = full;
    }
  }

  /* Measure again when the composer appears and whenever its width changes the
     line wrapping (window resize, phone rotation). Height changes are ignored. */
  if (window.ResizeObserver) {
    var promptWidth = 0;
    new ResizeObserver(function () {
      var width = promptInput.offsetWidth;   /* 0 while hidden */
      if (width !== promptWidth) { promptWidth = width; autoGrow(); }
    }).observe(promptInput);
  }

  function setBusy(state) {
    busy = state;
    sendButton.disabled = state;
    sendButton.classList.toggle("is-busy", state);
    promptInput.readOnly = state;
    attachButton.disabled = state;
    attachmentRemove.disabled = state;
    uploadSubmit.disabled = state;
    uploadChoose.disabled = state;
    uploadRemove.disabled = state;
    reattachButton.disabled = state;
  }

  /* A saved conversation has no image to show: screenshots are never stored. */
  function appendUserMessage(text, image, storedScreenshot) {
    var parts = [];
    if (image) {
      parts.push(el("img", { className: "bubble__image",
                             attrs: { src: image.dataUrl, alt: "Your screenshot: " + image.name } }));
    } else if (storedScreenshot) {
      parts.push(el("p", { className: "bubble__placeholder",
                           text: "Screenshot \u00b7 not stored" }));
    }
    parts.push(text ? el("p", { text: text })
                    : el("p", { className: "bubble__muted", text: "Review this screenshot" }));
    var message = el("article", { className: "msg msg--user" }, [
      el("div", { className: "bubble" + (image || storedScreenshot ? " bubble--image" : "") }, parts)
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

  /* One attachment, shown where the user is: in the upload card on the empty state,
     in the composer during a conversation. */
  function renderAttachment() {
    var hero = onWelcome();
    var next = attachment;
    uploadEmpty.hidden = !!(next && hero);
    uploadForm.hidden = !(next && hero);
    if (next && hero) {
      uploadThumb.src = next.dataUrl;
      uploadThumb.alt = "Preview of " + next.name;
      uploadName.textContent = next.name + " \u00b7 " + formatSize(next.bytes);
    } else {
      uploadThumb.removeAttribute("src");
    }
    var inComposer = !!next && !hero;
    attachmentBox.hidden = !inComposer;
    composer.classList.toggle("has-attachment", inComposer);
    if (inComposer) {
      attachmentThumb.src = next.dataUrl;
      attachmentName.textContent = next.name + " \u00b7 " + formatSize(next.bytes);
    } else {
      attachmentThumb.removeAttribute("src");
      attachmentName.textContent = "";
    }
    promptInput.placeholder = placeholderFor(inComposer);
    reattachButton.hidden = !(lastImage && !next && !hero && conversationId);
  }

  function setAttachment(next) {
    attachment = next;
    renderAttachment();
  }

  function attachFile(file, notice) {
    if (busy || !file) { return; }
    var target = errorTarget();
    target.textContent = "";
    attachButton.classList.add("is-busy");
    prepareImage(file)
      .then(function (prepared) {
        /* Text typed into the composer before choosing an image on the empty state
           becomes the "what to improve" note, so nothing is lost. */
        if (onWelcome() && promptInput.value.trim() && !uploadGoal.value.trim()) {
          uploadGoal.value = promptInput.value.trim();
          promptInput.value = "";
          autoGrow();
        }
        setAttachment(prepared);
        if (notice) { errorTarget().textContent = notice; }
        (onWelcome() ? uploadGoal : promptInput).focus();
      })
      .catch(function (err) {
        target.textContent = (err && err.message) || "That image could not be attached.";
      })
      .then(function () { attachButton.classList.remove("is-busy"); });
  }

  function firstImage(files) {
    var list = Array.prototype.slice.call(files || []);
    var images = list.filter(function (f) { return /^image\//.test(f.type); });
    return { file: images[0] || list[0] || null, extra: list.length > 1 };
  }

  attachButton.addEventListener("click", function () { if (!busy) { fileInput.click(); } });
  uploadChoose.addEventListener("click", function () { if (!busy) { fileInput.click(); } });

  fileInput.addEventListener("change", function () {
    if (fileInput.files && fileInput.files[0]) { attachFile(fileInput.files[0]); }
    fileInput.value = "";   /* choosing the same file again still fires change */
  });

  attachmentRemove.addEventListener("click", function () {
    setAttachment(null);
    promptInput.focus();
  });

  uploadRemove.addEventListener("click", function () {
    setAttachment(null);
    uploadError.textContent = "";
    uploadChoose.focus();
  });

  reattachButton.addEventListener("click", function () {
    if (lastImage && !busy) {
      setAttachment(lastImage);
      promptInput.focus();
    }
  });

  /* Paste a screenshot straight from the clipboard. */
  document.addEventListener("paste", function (event) {
    var target = event.target;
    if (target && target !== promptInput && target !== uploadGoal &&
        /^(INPUT|TEXTAREA)$/.test(target.tagName)) { return; }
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
    return turnApi(body);
  }

  /* add() appends below everything so far; slot() reserves a place for content that
     arrives later (visual examples asked for after the actions row was drawn). */
  function turnApi(body) {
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
      },
      slot: function () {
        var box = el("div", { className: "slot" });
        body.appendChild(box);
        return turnApi(box);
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

  /* ------------------------------------------------------------- UX Score */

  var CONFIDENCE_LABEL = { high: "High confidence", medium: "Medium confidence",
                           low: "Low confidence" };
  // Mirrors score.SEVERITY_LABEL: the worst problem's severity sets the dimension score.
  var SEVERITY_LABEL = { minor: "minor", friction: "slows users down",
                         errors: "likely to cause errors", blocking: "blocks or excludes users" };

  function formatScore(value) { return String(Math.round(value * 10) / 10); }

  /* Whole and half stars; the number is always printed next to them, so the stars are
     decoration for sighted readers and the accessible name carries the value. */
  function stars(value, label) {
    var wrap = el("span", { className: "stars", attrs: { role: "img", "aria-label": label } });
    for (var i = 1; i <= 5; i += 1) {
      var cls = value >= i ? "star star--full" : (value >= i - 0.5 ? "star star--half" : "star");
      wrap.appendChild(el("span", { className: cls, text: "\u2605", attrs: { "aria-hidden": "true" } }));
    }
    return wrap;
  }

  function dimensionItem(d) {
    if (d.status !== "assessed") {
      return el("li", { className: "dim dim--na" }, [
        el("div", { className: "dim__top" }, [
          el("span", { className: "dim__label", text: d.label }),
          el("span", { className: "dim__na", text: "Not assessed" })
        ]),
        d.note ? el("p", { className: "dim__note", text: d.note }) : null
      ]);
    }
    return el("li", { className: "dim" }, [
      el("div", { className: "dim__top" }, [
        el("span", { className: "dim__label", text: d.label }),
        stars(d.score, d.label + ": " + d.score + " out of 5"),
        el("span", { className: "dim__value", text: d.score + "/5" })
      ]),
      el("p", { className: "dim__note" }, [
        document.createTextNode(d.note || ""),
        el("span", { className: "dim__conf", text: CONFIDENCE_LABEL[d.confidence] || "" })
      ]),
      el("ul", { className: "factors" }, (d.factors || []).map(function (f) {
        var positive = f.effect === "positive";
        return el("li", { className: "factor factor--" + (positive ? "positive" : "negative") }, [
          el("span", { className: "factor__sign", text: positive ? "+" : "\u2212",
                       attrs: { "aria-hidden": "true" } }),
          el("span", { className: "sr-only", text: positive ? "Strength: " : "Issue: " }),
          el("span", { className: "factor__text" }, [
            document.createTextNode(f.text),
            !positive && SEVERITY_LABEL[f.severity]
              ? el("span", { className: "factor__sev factor__sev--" + f.severity,
                             text: SEVERITY_LABEL[f.severity] })
              : null
          ])
        ]);
      }))
    ]);
  }

  function scoreCard(score) {
    var how = el("a", { className: "score__how", text: "How it\u2019s scored",
                        attrs: { href: "/ux-score", target: "_blank", rel: "noopener" } });
    var dims = Array.isArray(score.dimensions) ? score.dimensions : [];
    if (score.overall == null && !dims.length) {
      return el("section", { className: "score score--withheld", attrs: { "aria-label": "UX Score" } }, [
        el("p", { className: "score__eyebrow", text: "UX Score" }),
        el("p", { className: "score__none" }, [
          document.createTextNode((score.withheld_reason || "No score for this review.") + " "),
          how
        ])
      ]);
    }
    var main = score.overall != null
      ? el("div", { className: "score__main" }, [
          stars(score.overall, "UX Score " + formatScore(score.overall) + " out of 5"),
          el("p", { className: "score__value" }, [
            el("strong", { text: formatScore(score.overall) }),
            document.createTextNode(" / 5")
          ]),
          score.band ? el("span", { className: "score__band", text: score.band }) : null
        ])
      : el("p", { className: "score__none", text: score.withheld_reason || "" });
    return el("section", { className: "score", attrs: { "aria-label": "UX Score" } }, [
      el("p", { className: "score__eyebrow", text: "UX Score" }),
      main,
      el("p", { className: "score__note" }, [
        document.createTextNode("AI heuristic estimate from one screenshot, not a validated " +
                                "usability metric. "),
        how
      ]),
      dims.length ? el("details", { className: "score__details" }, [
        el("summary", { text: "Score breakdown \u00b7 " + (score.assessed || 0) +
                              " of 5 areas assessed" }),
        el("ul", { className: "dims" }, dims.map(dimensionItem))
      ]) : null
    ]);
  }

  /* The review reads like a short article: the summary as the lede, a quiet line on
     what it is based on, then points. A theme gets its own heading only when it holds
     two or more points; a single point stands on its own heading. */
  function renderStructured(turn, data, ctx) {
    var r = data.review;
    if (data.score) { turn.add(scoreCard(data.score)); }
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
      context: "Every point below builds on the earlier review.",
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

  function scrollToNode(node) {
    node.scrollIntoView({ behavior: reducedMotion() ? "auto" : "smooth", block: "start" });
  }

  function showConversationView() {
    welcome.hidden = true;
    composerWrap.hidden = false;
    examples.hidden = true;
    renderAttachment();
  }

  function clearLog() {
    Array.prototype.slice.call(log.children).forEach(function (child) {
      if (child !== welcome) { child.remove(); }
    });
  }

  /* Back to the empty state: a new review. */
  function showWelcome() {
    clearLog();
    conversationId = null;
    lastImage = null;
    welcome.hidden = false;
    composerWrap.hidden = true;
    examples.hidden = true;
    uploadError.textContent = "";
    composerError.textContent = "";
    renderAttachment();
    markActiveConversation();
    updateQuotaNote();
  }

  function signInLink(text) {
    var a = el("a", { className: "btn btn--ghost btn--small", text: text || "Sign in with Google",
                      attrs: { href: "/auth/login" } });
    if (window.top !== window.self) {   /* Google refuses to sign in inside a frame */
      a.setAttribute("target", "_blank");
      a.setAttribute("rel", "noopener");
    }
    return a;
  }

  function researchUnavailable(turn, text, tone) {
    turn.add(el("div", { className: "visuals" }, [
      sectionLabel(VISUALS_TITLE), note(text, tone || "note--muted")
    ]));
  }

  /* Guests: the review, then the visual research from the browser, as before. */
  function guestAnswer(turn, review, query, turnId) {
    renderReview(turn, review, turnId);
    if (review.status !== "completed") { return null; }
    if (account.enabled) {
      turn.add(el("p", { className: "note note--muted note--invite" }, [
        document.createTextNode("Sign in to save this review and ask follow-up questions about it. "),
        signInLink()
      ]));
    }
    var payload = deriveResearchInput(review, query);
    if (!payload) {
      researchUnavailable(turn, "No strong visual references found for this recommendation.");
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
        turn.endStatus();
        researchUnavailable(turn, failureText(err), "note--warn");
        turnActions(turn, payload, review, null);
      });
  }

  /* Signed in: the server runs the research for a stored answer and keeps it with it. */
  function storedResearch(slot, cid, messageId) {
    slot.status("Finding relevant visual examples…");
    return postJson("/conversations/" + cid + "/messages/" + messageId + "/research", {},
                    VISUAL_TIMEOUT_MS)
      .then(function (data) {
        slot.endStatus();
        var research = data.research || {};
        if (research.status === "no_input") {
          researchUnavailable(slot, "No strong visual references found for this answer.");
        } else {
          renderVisual(slot, research);
        }
      })
      .catch(function (err) {
        slot.endStatus();
        researchUnavailable(slot, failureText(err), "note--warn");
      });
  }

  /* One stored answer (live or loaded from history). auto: run the visual research
     now (the first review of a conversation); otherwise offer it, to keep follow-ups
     cheap. */
  function storedAnswer(turn, message, query, turnId, auto) {
    var result = message.result || {};
    renderReview(turn, result, turnId);
    if (result.status !== "completed") { return null; }
    var payload = deriveResearchInput(result, query);
    var cid = conversationId;
    var slot = turn.slot();
    var pending = null;
    if (message.research) {
      if (message.research.status === "no_input") {
        researchUnavailable(slot, "No strong visual references found for this answer.");
      } else {
        renderVisual(slot, message.research);
      }
    } else if (!message.id || !payload) {
      if (!payload) { researchUnavailable(slot, "No strong visual references found for this answer."); }
    } else if (auto) {
      pending = storedResearch(slot, cid, message.id);
    } else {
      var offer = el("button", { className: "btn btn--ghost btn--small",
                                 text: "Find visual examples", attrs: { type: "button" } });
      var box = el("div", { className: "visuals visuals--offer" }, [offer]);
      offer.addEventListener("click", function () {
        if (busy) { return; }
        box.remove();
        setBusy(true);
        storedResearch(slot, cid, message.id).then(function () { setBusy(false); });
      });
      slot.add(box);
    }
    turnActions(turn, payload, result, message.research || null);
    return pending;
  }

  /* What a follow-up knows about a screenshot that is no longer there. */
  function screenshotNotice(description) {
    var parts = [el("p", { text: "Screenshots aren\u2019t saved. Follow-up questions use the " +
                                 "written review and a short description of the screen. To ask " +
                                 "about visual details, attach the screenshot again." })];
    if (description) {
      parts.push(el("details", { className: "point__more" }, [
        el("summary", { text: "What follow-ups know about this screen" }),
        el("p", { text: description })
      ]));
    }
    return el("div", { className: "notice" }, parts);
  }

  function ask(query, image) {
    setBusy(true);
    returnMessage = "";
    var followUp = !!conversationId;
    var signedIn = !!account.user;
    showConversationView();
    turnSeq += 1;
    var turnId = turnSeq;
    if (image) { lastImage = image; }

    var userMessage = appendUserMessage(query, image);
    scrollToNode(userMessage);

    var turn = appendAssistantTurn();
    turn.status(image ? "Reviewing the screenshot…"
                      : (followUp ? "Thinking it through…" : "Reviewing the UX…"));

    var body = { query: query };
    if (image) { body.image = image.dataUrl; }
    var path = !signedIn ? "/review"
             : (followUp ? "/conversations/" + conversationId + "/messages" : "/conversations");

    postJson(path, body, REVIEW_TIMEOUT_MS)
      .then(function (data) {
        turn.endStatus();
        if (!signedIn) { return guestAnswer(turn, data, query, turnId); }
        if (data.warning) { turn.add(note(data.warning, "note--warn")); }
        if (data.conversation) {
          var isNew = !conversationId;
          conversationId = data.conversation.id;
          upsertConversation(data.conversation);
          if (isNew && image && data.message && data.message.result &&
              data.message.result.status === "completed") {
            turn.add(screenshotNotice(data.message.screen_description));
          }
        }
        return storedAnswer(turn, data.message || {}, query, turnId, !followUp);
      })
      .catch(function (err) {
        turn.endStatus();
        turn.add(note(failureText(err), "note--warn"));
        if (err && err.limit && !signedIn && account.enabled) {
          turn.add(el("p", { className: "note note--invite" }, [signInLink()]));
        }
        if (err && err.kind === "signed_out") { loadAccount(); }
      })
      .then(function () {
        setBusy(false);
        renderAttachment();
        refreshQuota();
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
    attachment = null;
    ask(query, image);
  });

  uploadForm.addEventListener("submit", function (event) {
    event.preventDefault();
    if (busy || !attachment) { return; }
    var query = uploadGoal.value.trim();
    var image = attachment;
    attachment = null;
    uploadGoal.value = "";
    uploadError.textContent = "";
    ask(query, image);
  });

  uploadGoal.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      uploadForm.requestSubmit ? uploadForm.requestSubmit() : uploadSubmit.click();
    }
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

  /* The secondary path: a text question without a screenshot. */
  $("text-mode").addEventListener("click", function () {
    composerWrap.hidden = false;
    examples.hidden = false;
    promptInput.focus();
  });

  /* Example prompts: fill the composer, let the user send it. */
  Array.prototype.forEach.call(examples.querySelectorAll(".chip"), function (chip) {
    chip.addEventListener("click", function () {
      promptInput.value = chip.textContent.trim().replace(/\s+/g, " ");
      autoGrow();
      promptInput.focus();
    });
  });

  /* ======================================================= saved reviews */

  var sidebar = $("sidebar");
  var scrim = $("sidebar-scrim");
  var historyToggle = $("history-toggle");
  var convList = $("conv-list");
  var convEmpty = $("conv-empty");
  var conversations = [];
  var DRAWER = window.matchMedia("(max-width: 1023px)");

  function setDrawer(open) {
    document.body.classList.toggle("drawer-open", open);
    historyToggle.setAttribute("aria-expanded", open ? "true" : "false");
    scrim.hidden = !open;
    if (open) { $("new-review").focus(); }
  }

  historyToggle.addEventListener("click", function () {
    setDrawer(!document.body.classList.contains("drawer-open"));
  });
  scrim.addEventListener("click", function () { setDrawer(false); });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && document.body.classList.contains("drawer-open")) {
      setDrawer(false);
      historyToggle.focus();
    }
  });

  function closeDrawerOnSmall() { if (DRAWER.matches) { setDrawer(false); } }

  $("new-review").addEventListener("click", function () {
    if (busy) { return; }
    showWelcome();
    closeDrawerOnSmall();
    $("upload-choose").focus();
  });

  $("home").addEventListener("click", function (event) {
    if (!account.user || busy) { return; }
    event.preventDefault();
    showWelcome();
  });

  var DAY_FORMAT = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
  var TIME_FORMAT = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });

  function shortDate(iso) {
    var date = new Date(iso);
    if (isNaN(date)) { return ""; }
    return date.toDateString() === new Date().toDateString()
      ? TIME_FORMAT.format(date) : DAY_FORMAT.format(date);
  }

  function markActiveConversation() {
    Array.prototype.forEach.call(convList.children, function (item) {
      var open = item.querySelector(".conv__open");
      if (!open) { return; }
      if (item.dataset.id === conversationId) {
        open.setAttribute("aria-current", "page");
      } else {
        open.removeAttribute("aria-current");
      }
    });
  }

  function conversationItem(conv) {
    var item = el("li", { className: "conv", attrs: { "data-id": conv.id } });
    var open = el("button", { className: "conv__open", attrs: { type: "button" } }, [
      el("span", { className: "conv__title", text: conv.title }),
      el("span", { className: "conv__meta",
                   text: shortDate(conv.updated_at) + (conv.has_screenshot ? " \u00b7 Screenshot" : "") })
    ]);
    var rename = el("button", { className: "conv__tool", text: "Rename",
                                attrs: { type: "button", "aria-label": "Rename \u201c" + conv.title + "\u201d" } });
    var remove = el("button", { className: "conv__tool conv__tool--danger", text: "Delete",
                                attrs: { type: "button", "aria-label": "Delete \u201c" + conv.title + "\u201d" } });
    var tools = el("div", { className: "conv__tools" }, [rename, remove]);
    item.appendChild(open);
    item.appendChild(tools);

    open.addEventListener("click", function () { openConversation(conv.id); });

    rename.addEventListener("click", function () {
      var input = el("input", { className: "conv__input",
                                attrs: { type: "text", maxlength: "80", value: conv.title,
                                         "aria-label": "New title" } });
      var done = false;
      function finish(save) {
        if (done) { return; }
        done = true;
        var title = input.value.trim();
        if (!save || !title || title === conv.title) { renderConversations(); return; }
        requestJson("PATCH", "/conversations/" + conv.id, { title: title })
          .then(function (data) { upsertConversation(data.conversation, true); })
          .catch(function (err) { renderConversations(); welcomeStatus.textContent = failureText(err); });
      }
      input.addEventListener("keydown", function (event) {
        if (event.key === "Enter") { event.preventDefault(); finish(true); }
        if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); finish(false); }
      });
      input.addEventListener("blur", function () { finish(true); });
      item.replaceChild(input, open);
      tools.hidden = true;
      input.focus();
      input.select();
    });

    remove.addEventListener("click", function () {
      var yes = el("button", { className: "btn btn--danger btn--small", text: "Delete",
                               attrs: { type: "button" } });
      var no = el("button", { className: "btn btn--ghost btn--small", text: "Keep",
                              attrs: { type: "button" } });
      var confirmBox = el("div", { className: "conv__confirm", attrs: { role: "group",
                                   "aria-label": "Confirm delete" } }, [
        el("p", { text: "Delete this review for good?" }),
        el("div", { className: "actions" }, [yes, no])
      ]);
      tools.hidden = true;
      item.appendChild(confirmBox);
      no.focus();
      no.addEventListener("click", function () {
        confirmBox.remove();
        tools.hidden = false;
        remove.focus();
      });
      yes.addEventListener("click", function () {
        yes.disabled = true;
        requestJson("DELETE", "/conversations/" + conv.id)
          .then(function () {
            conversations = conversations.filter(function (c) { return c.id !== conv.id; });
            if (conversationId === conv.id) { showWelcome(); }
            renderConversations();
            $("new-review").focus();
          })
          .catch(function (err) {
            yes.disabled = false;
            confirmBox.firstChild.textContent = failureText(err);
          });
      });
    });
    return item;
  }

  function renderConversations() {
    convList.textContent = "";
    conversations.forEach(function (conv) { convList.appendChild(conversationItem(conv)); });
    convEmpty.hidden = conversations.length > 0;
    markActiveConversation();
  }

  /* Put a new or changed conversation at the top (or keep its place on rename). */
  function upsertConversation(conv, keepPlace) {
    var index = -1;
    conversations.forEach(function (c, i) { if (c.id === conv.id) { index = i; } });
    if (index >= 0 && keepPlace) {
      conversations[index] = conv;
    } else {
      if (index >= 0) { conversations.splice(index, 1); }
      conversations.unshift(conv);
    }
    renderConversations();
  }

  function refreshConversations() {
    return getJson("/conversations")
      .then(function (data) {
        conversations = Array.isArray(data.conversations) ? data.conversations : [];
        renderConversations();
      })
      .catch(function () { convEmpty.textContent = "Saved reviews could not be loaded."; });
  }

  function openConversation(id) {
    if (busy) { return; }
    setBusy(true);
    getJson("/conversations/" + encodeURIComponent(id))
      .then(function (data) {
        clearLog();
        conversationId = data.conversation.id;
        lastImage = null;
        attachment = null;
        showConversationView();
        var question = "";
        var noticeShown = false;
        (data.messages || []).forEach(function (message) {
          if (message.role === "user") {
            question = message.content || "";
            appendUserMessage(question, null, message.had_screenshot);
            return;
          }
          turnSeq += 1;
          var turn = appendAssistantTurn();
          storedAnswer(turn, message, question, turnSeq, false);
          if (!noticeShown && data.conversation.has_screenshot && message.screen_description) {
            turn.add(screenshotNotice(message.screen_description));
            noticeShown = true;
          }
        });
        markActiveConversation();
        closeDrawerOnSmall();
        var last = log.lastElementChild;
        if (last) { last.scrollIntoView({ block: "start" }); }
      })
      .catch(function (err) {
        if (err && err.status === 404) { refreshConversations(); }
        showWelcome();
        welcomeStatus.textContent = failureText(err);
      })
      .then(function () {
        setBusy(false);
        renderAttachment();
      });
  }

  /* ============================================================= account */

  var accountBox = $("account");
  var signInButton = $("sign-in");
  var accountButton = $("account-button");
  var accountMenu = $("account-menu");
  var consentBox = $("consent");

  if (/Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)) {
    $("paste-key").textContent = "\u2318V";
  }
  if (window.top !== window.self) {
    signInButton.setAttribute("target", "_blank");
    signInButton.setAttribute("rel", "noopener");
  }

  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  function quotaText() {
    var q = account.quota;
    if (!q) { return ""; }
    var reviews = Math.max(0, q.reviews.limit - q.reviews.used);
    var shots = Math.min(reviews, Math.max(0, q.screenshots.limit - q.screenshots.used));
    if (!reviews) {
      return account.user ? "You\u2019ve used today\u2019s reviews. They reset at midnight UTC."
                          : "You\u2019ve used today\u2019s guest reviews.";
    }
    return plural(reviews, "review") + " left today, " + shots + " with a screenshot.";
  }

  function updateQuotaNote() {
    var text = quotaText();
    if (account.enabled && !account.user && account.limits) {
      text += " Signed-in users get " + account.limits.user.reviews + " a day and saved reviews.";
    }
    welcomeStatus.textContent = [returnMessage, text].filter(Boolean).join(" ");
    $("account-quota").textContent = quotaText();
  }

  function refreshQuota() {
    if (!account.enabled) { return; }
    getJson("/me").then(function (me) {
      account.quota = me.quota;
      if (account.user && !me.user) {   /* signed out elsewhere, or account deleted */
        account.user = null;
        renderAccount();
      }
      updateQuotaNote();
    }).catch(function () {});
  }

  function setMenu(open) {
    accountMenu.hidden = !open;
    accountButton.setAttribute("aria-expanded", open ? "true" : "false");
    if (!open) {
      $("delete-account-confirm").hidden = true;
      $("delete-account").hidden = false;
    }
  }

  accountButton.addEventListener("click", function (event) {
    event.stopPropagation();
    setMenu(accountMenu.hidden);
  });
  document.addEventListener("click", function (event) {
    if (!accountMenu.hidden && !accountMenu.contains(event.target)) { setMenu(false); }
  });
  accountMenu.addEventListener("keydown", function (event) {
    if (event.key === "Escape") { setMenu(false); accountButton.focus(); }
  });

  consentBox.addEventListener("change", function () {
    var wanted = consentBox.checked;
    consentBox.disabled = true;
    requestJson("PATCH", "/me", { analytics_consent: wanted })
      .then(function (data) { account.user.analytics_consent = data.analytics_consent; })
      .catch(function () { consentBox.checked = !wanted; })
      .then(function () { consentBox.disabled = false; });
  });

  $("sign-out").addEventListener("click", function () {
    postJson("/auth/logout", {}).then(function () { window.location.href = "/"; },
                                      function () { window.location.href = "/"; });
  });

  $("delete-account").addEventListener("click", function () {
    $("delete-account").hidden = true;
    $("delete-account-confirm").hidden = false;
    $("delete-account-no").focus();
  });
  $("delete-account-no").addEventListener("click", function () {
    $("delete-account-confirm").hidden = true;
    $("delete-account").hidden = false;
    $("delete-account").focus();
  });
  $("delete-account-yes").addEventListener("click", function () {
    var button = $("delete-account-yes");
    button.disabled = true;
    requestJson("DELETE", "/me")
      .then(function () { window.location.href = "/?account=deleted"; })
      .catch(function (err) {
        button.disabled = false;
        $("delete-account-confirm").firstElementChild.textContent = failureText(err);
      });
  });

  function renderAccount() {
    var user = account.user;
    accountBox.hidden = !account.enabled;
    signInButton.hidden = !!user;
    accountButton.hidden = !user;
    sidebar.hidden = !user;
    historyToggle.hidden = !user;
    document.body.classList.toggle("has-sidebar", !!user);
    if (user) {
      var avatar = $("account-avatar");
      var initial = $("account-initial");
      if (/^https:\/\//.test(user.avatar_url || "")) {
        avatar.src = user.avatar_url;
        avatar.hidden = false;
        initial.hidden = true;
      } else {
        avatar.hidden = true;
        initial.hidden = false;
        initial.textContent = (user.name || user.email || "?").charAt(0).toUpperCase();
      }
      $("account-name").textContent = user.name || "Signed in";
      $("account-email").textContent = user.email;
      consentBox.checked = !!user.analytics_consent;
      $("admin-link").hidden = !user.is_admin;
    }
    updateQuotaNote();
  }

  function loadAccount() {
    return getJson("/me")
      .then(function (me) {
        account.enabled = !!me.accounts_enabled;
        account.user = me.user || null;
        account.quota = me.quota || null;
        account.limits = me.limits || null;
        renderAccount();
        if (account.user) { refreshConversations(); }
      })
      .catch(function () { renderAccount(); });
  }

  /* Messages from the sign-in round trip (and account deletion), shown once. */
  var SIGNIN_MESSAGES = {
    cancelled: "Sign-in was cancelled. You can keep using the Copilot as a guest.",
    failed: "Sign-in didn\u2019t work. Please try again.",
    unverified: "That Google account has no verified email address, so it can\u2019t be used here."
  };
  (function showReturnMessage() {
    var params = new URLSearchParams(window.location.search);
    var message = SIGNIN_MESSAGES[params.get("signin")] ||
      (params.get("account") === "deleted" ? "Your account and saved reviews were deleted." : "");
    if (!message) { return; }
    window.history.replaceState(null, "", window.location.pathname);
    returnMessage = message;
  })();

  promptInput.placeholder = placeholderFor(false);
  if (NARROW.addEventListener) {
    NARROW.addEventListener("change", function () { renderAttachment(); });
  }
  autoGrow();
  renderAttachment();
  loadAccount();
})();
