// Shared page helpers for the SMB4 tools: safe element building, dialogs, toasts, API calls, Python events.
// Text from mods and catalogs is only ever set as textContent (never parsed as markup).

function el(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "text") e.textContent = v;
    else if (k === "cls") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "style") Object.assign(e.style, v);
    else if (k in e && typeof v !== "string") e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) {
    if (c === null || c === undefined || c === false) continue;
    e.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return e;
}

function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }

const ui = {
  handlers: {},
  on(kind, fn) { (this.handlers[kind] = this.handlers[kind] || []).push(fn); },
  // Python -> page: Bridge._emit calls ui.onEvent({kind, data})
  onEvent(ev) { for (const fn of this.handlers[ev.kind] || []) { try { fn(ev.data); } catch (e) { console.error(e); } } },

  // A modal: resolves with the value of the button clicked (Escape = the button marked cancel, else null).
  modal(title, body, buttons, opts) {
    return new Promise((resolve) => {
      const done = (v) => { document.removeEventListener("keydown", key); ov.remove(); resolve(v); };
      const cancel = (buttons.find((b) => b.cancel) || {}).value ?? null;
      const key = (e) => { if (e.key === "Escape") { e.preventDefault(); done(cancel); } };
      const bodyEl = typeof body === "string" ? el("div", { cls: "body", text: body }) : el("div", { cls: "body" }, body);
      const row = el("div", { cls: "buttons" }, buttons.map((b) =>
        el("button", { cls: "btn " + (b.cls || ""), text: b.text, onclick: () => done(b.value) })));
      const ov = el("div", { cls: "overlay" },
        el("div", { cls: "card modal", style: opts && opts.width ? { width: opts.width } : null },
          el("h2", { text: title }), bodyEl, row));
      document.addEventListener("keydown", key);
      document.body.appendChild(ov);
      const first = row.querySelector(".btn.primary, .btn.go") || row.lastChild;
      if (first) first.focus();
      if (opts && opts.onOpen) opts.onOpen(done);
    });
  },
  alert(title, text, error) {
    return this.modal(title, text, [{ text: "OK", value: true, cls: error ? "" : "primary", cancel: true }]);
  },
  confirm(title, text, yes, no) {
    return this.modal(title, text, [{ text: no || "Cancel", value: false, cancel: true },
                                    { text: yes || "OK", value: true, cls: "primary" }]);
  },
  prompt(title, label, initial) {
    const input = el("input", { type: "text", value: initial || "", style: { width: "100%", marginTop: "8px" } });
    const body = el("div", null, el("div", { text: label }), input);
    return this.modal(title, body, [{ text: "Cancel", value: null, cancel: true },
                                    { text: "OK", value: "ok", cls: "primary" }], {
      onOpen: (done) => {
        setTimeout(() => { input.focus(); input.select(); }, 0);
        input.addEventListener("keydown", (e) => { if (e.key === "Enter") done("ok"); });
      },
    }).then((v) => (v === "ok" ? input.value.trim() || null : null));
  },
  toast(text, error) {
    const t = el("div", { cls: "card toast" + (error ? " error" : ""), text });
    document.body.appendChild(t);
    setTimeout(() => t.remove(), error ? 8000 : 4000);
  },

  // Call a Python method's result ({ok} / {error}); errors are shown and give undefined.
  async result(promise, title) {
    let r;
    try { r = await promise; } catch (e) { r = { error: String(e) }; }
    if (r && "error" in r) { await this.alert(title || document.title, r.error, true); return undefined; }
    return r ? r.ok : undefined;
  },
};

// Start once pywebview's API is there (or the ?mock stand-in, which sets window.pywebview itself).
function whenApiReady(fn) {
  if (window.pywebview && window.pywebview.api && Object.keys(window.pywebview.api).length) fn();
  else window.addEventListener("pywebviewready", fn, { once: true });
}
